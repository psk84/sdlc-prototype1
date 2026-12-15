"""통화 승인 경합, 전송 표시 길 (KAN-56 spec 10.4 #1~#3). `[sqlite]`·`[pg]` 둘로 돈다.

첫 결정을 표시를 쥔 채 3단계 앞에서 세우고 두 번째를 보낸다. 표시가 결정을 한 줄로 세운다.
표시 뒤의 깊은 길(조건부 UPDATE, 한 통 색인)은 `test_call_approval_races_pg.py`가 본다.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from app.config import Settings
from app.domain.models import CallStatus
from tests.api.call_helpers import ask_call, call_rows, decide, new_conversation, pending
from tests.unit.test_call_repository import make_call

WAIT_S = 10
ACTIVE = {"DIALING", "IN_PROGRESS", "TAKEN_OVER"}


@pytest.fixture
def settings(db) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)


class Background:
    def __init__(self, fn: Callable[[], Any]) -> None:
        self.result: Any = None
        self.error: BaseException | None = None

        def run() -> None:
            try:
                self.result = fn()
            except BaseException as exc:  # pragma: no cover - 실패 진단용
                self.error = exc

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def join(self) -> Any:
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive(), "요청이 시간 안에 끝나지 않았다"
        if self.error is not None:
            raise self.error
        return self.result


class Pause:
    """감싼 함수의 첫 호출만 `release()`까지 세운다. `reached`는 그 호출이 닿았을 때 켜진다."""

    def __init__(self, fn: Callable[..., Any], after: bool) -> None:
        self._fn = fn
        self._after = after
        self._used = False
        self.reached = threading.Event()
        self._go = threading.Event()

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        first, self._used = not self._used, True
        if first and not self._after:
            self._hold()
        result = self._fn(*args, **kwargs)
        if first and self._after:
            self._hold()
        return result

    def _hold(self) -> None:
        self.reached.set()
        assert self._go.wait(WAIT_S), "멈춘 결정이 풀리지 않았다"

    def release(self) -> None:
        self._go.set()


_PAUSES: list[Pause] = []


@pytest.fixture(autouse=True)
def _release_pauses():
    """실패한 테스트가 멈춘 요청을 남기지 않게 끝에 모두 푼다."""
    yield
    while _PAUSES:
        _PAUSES.pop().release()


def pause_before_apply(container, monkeypatch) -> Pause:
    """표시를 쥔 채, 트랜잭션 없이 3단계 앞에서 세운다."""
    pause = Pause(container.approvals._apply_call, after=False)
    monkeypatch.setattr(container.approvals, "_apply_call", pause)
    _PAUSES.append(pause)
    return pause


def pause_after_recheck(container, monkeypatch) -> Pause:
    """3단계 트랜잭션 안, 다시 검사를 통과한 뒤(잡기 전)에 세운다."""
    pause = Pause(container.calls.recheck, after=True)
    monkeypatch.setattr(container.calls, "recheck", pause)
    _PAUSES.append(pause)
    return pause


def new_call_approval(client, fake_llm, **args) -> str:
    before = {i["id"] for i in pending(client)}
    ask_call(client, fake_llm, new_conversation(client), **args)
    (approval_id,) = {i["id"] for i in pending(client)} - before
    return approval_id


def expire_lease(container, clock) -> None:
    clock.advance(seconds=container.settings.send_lease_seconds + 1)


def code(resp) -> str:
    return resp.json()["error"]["code"]


def active_calls(container) -> list:
    return [c for c in call_rows(container) if c.status in ACTIVE]


def placed(container) -> list[str]:
    return [cid for kind, cid in container.telephony.calls if kind == "place"]


# ---- #1 같은 통화 승인을 두 번 ----


def test_race1_same_approval_twice_while_lease_is_held(client, fake_llm, container, monkeypatch):
    approval_id = new_call_approval(client, fake_llm)
    pause = pause_before_apply(container, monkeypatch)
    first = Background(lambda: decide(client, approval_id, "ONCE"))
    assert pause.reached.wait(WAIT_S)

    second = decide(client, approval_id, "ONCE")
    assert (second.status_code, code(second)) == (409, "SEND_IN_PROGRESS")

    pause.release()
    resp = first.join()
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["call"]["status"] == "IN_PROGRESS"
    again = decide(client, approval_id, "ONCE")
    assert (again.status_code, code(again)) == (409, "APPROVAL_ALREADY_DECIDED")
    (call,) = call_rows(container)
    assert placed(container) == [call.id]  # 한 번만 걸었다


# ---- #2 서로 다른 통화 승인 둘을 동시에 ----


def test_race2_two_approvals_while_lease_is_held(client, fake_llm, container, monkeypatch):
    first_id = new_call_approval(client, fake_llm)
    second_id = new_call_approval(client, fake_llm, callee_name="세탁소", task="옷 찾을 날")
    pause = pause_before_apply(container, monkeypatch)
    first = Background(lambda: decide(client, first_id, "ONCE"))
    assert pause.reached.wait(WAIT_S)

    resp = decide(client, second_id, "ONCE")
    assert (resp.status_code, code(resp)) == (409, "SEND_IN_PROGRESS")
    pause.release()
    assert first.join().status_code == 200

    later = decide(client, second_id, "ONCE")  # 다시 누르면 다시 검사가 막는다
    assert later.status_code == 200, later.text
    assert later.json()["approval"]["result_code"] == "CALL_IN_PROGRESS"
    assert later.json()["approval"]["call"]["status"] == "BLOCKED"
    assert len(active_calls(container)) == 1 and len(placed(container)) == 1


# ---- #3 하루 5통 경합 ----


def _seed_placed_today(container, clock, count: int) -> None:
    with container.uow_factory(write=True) as uow:
        for n in range(count):
            uow.calls.add(make_call(100 + n, status=CallStatus.ENDED, placed_at=clock.now()))
        uow.commit()


def _placed_today(container, clock) -> int:
    with container.uow_factory() as uow:
        start = clock.now() - timedelta(hours=1)
        return uow.calls.count_placed("alice", start, start + timedelta(hours=2))


def test_race3_fifth_call_once_while_lease_is_held(client, fake_llm, container, clock, monkeypatch):
    _seed_placed_today(container, clock, 4)
    first_id = new_call_approval(client, fake_llm)
    second_id = new_call_approval(client, fake_llm, callee_name="세탁소", task="옷 찾을 날")
    pause = pause_before_apply(container, monkeypatch)
    first = Background(lambda: decide(client, first_id, "ONCE"))
    assert pause.reached.wait(WAIT_S)
    assert code(decide(client, second_id, "ONCE")) == "SEND_IN_PROGRESS"
    pause.release()
    assert first.join().json()["approval"]["result_code"] == "OK"

    later = decide(client, second_id, "ONCE")
    assert later.json()["approval"]["result_code"] == "CALL_IN_PROGRESS"
    assert _placed_today(container, clock) == 5  # 6통째는 없다
