"""KAN-56 PR 9c 인수 테스트: 통화 승인 경합 (spec 10.4 #1~#3, I-43).

기준: spec `docs/specs/KAN-56/spec.md` 5.2(결정 표), 6.1(전송 표시 → 다시 검사 → 조건부 잡기,
한 통 색인 충돌이면 `BLOCKED` + `CALL_IN_PROGRESS`), 6.2(커밋 뒤 한 번만 걸기), 10.1
`ux_calls_user_active`, 10.4 표, 16장 "경합" 행(`pg` 표시, 두 스레드), POL-55·60.

하네스: CLAUDE.md "가짜 어댑터 사용법"의 "통화 승인·걸기 (KAN-56 9c)" 줄. 3단계 앞에서 세우기는
`container.approvals._apply_call`, 다시 검사 뒤는 `container.calls.recheck`를 감싼다. 연습 어댑터
`container.telephony.calls`로 `place` 수를 센다. 같은 테스트를 `[sqlite]`(파일)·`[pg]`로 돌리고
(KAN-55 spec 5.1.4), 두 세션이 함께 쓰는 깊은 길(조건부 UPDATE·한 통 색인)은 PostgreSQL만
(SQLite는 쓰기 트랜잭션이 하나라 만들 수 없음). QA는 애플리케이션 코드를 읽지 않았다.
"""

from __future__ import annotations

import threading
from typing import Any

import pytest
from sqlalchemy import text

from app.config import Settings
from app.domain.models import CallStatus
from tests.acceptance.approval_helpers import approval_row, decide
from tests.acceptance.helpers import history
from tests.acceptance.test_ac27_call_request import (
    calls,
    places,
    requested_call,
    seed_call,
)
from tests.acceptance.test_h_harness_concurrency import Background

RACE_OK = {"SEND_IN_PROGRESS", "APPROVAL_ALREADY_DECIDED"}  # 10.4 #1의 진 쪽


@pytest.fixture
def settings(db) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)


class Gate:
    """감싼 함수에 들어오면 `entered`를 켜고 `release`까지 기다린다(처음 한 번만)."""

    def __init__(self) -> None:
        self.entered = threading.Event()
        self.release = threading.Event()
        self._first = True
        self._lock = threading.Lock()

    def hold(self) -> bool:
        with self._lock:
            first, self._first = self._first, False
        if first:
            self.entered.set()
            assert self.release.wait(10), "gate가 풀리지 않았다"
        return first


def hold_inside_apply_call(monkeypatch, container) -> Gate:
    """전송 표시를 잡은 채 3단계 앞에서 첫 결정을 세운다."""
    gate = Gate()
    original = container.approvals._apply_call

    def wrapped(held):
        gate.hold()
        return original(held)

    monkeypatch.setattr(container.approvals, "_apply_call", wrapped)
    return gate


def error_code(resp) -> str | None:
    return None if resp.status_code == 200 else resp.json()["error"]["code"]


def active_calls(container) -> list[dict[str, Any]]:
    return [c for c in calls(container) if c["status"] in ("DIALING", "IN_PROGRESS", "TAKEN_OVER")]


def decide_together(client, approval_ids: list[str], n_each: int = 1) -> list[Any]:
    """여러 결정을 장벽으로 맞춰 동시에 보낸다."""
    ids = [a for a in approval_ids for _ in range(n_each)]
    barrier = threading.Barrier(len(ids))

    def go(approval_id: str):
        barrier.wait(5)
        return approval_id, decide(client, approval_id, "ONCE")

    workers = [Background(lambda a=a: go(a)) for a in ids]
    return [w.join() for w in workers]


# --- #1 같은 통화 승인을 두 번 -----------------------------------------------------------


def test_race1_second_click_while_first_is_deciding_gets_409_and_places_once(
    client, fake_llm, container, monkeypatch
):
    # 첫 결정이 전송 표시를 쥔 채 멈춤 → 둘째는 409 SEND_IN_PROGRESS, 풀면 첫째 200, 걸기 1번
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    gate = hold_inside_apply_call(monkeypatch, container)
    first = Background(lambda: decide(client, approval_id, "ONCE"))
    assert gate.entered.wait(10)
    second = decide(client, approval_id, "ONCE")
    assert error_code(second) == "SEND_IN_PROGRESS", second.text
    assert places(container) == []
    gate.release.set()
    resp = first.join()
    assert resp.status_code == 200, resp.text
    assert places(container) == [call_id]
    # 다시 눌러도 이미 결정됨, 걸기 그대로 1번
    assert error_code(decide(client, approval_id, "ONCE")) == "APPROVAL_ALREADY_DECIDED"
    assert places(container) == [call_id]
    assert call_row_status(container, call_id) == "IN_PROGRESS"


def test_race1_deny_while_once_is_deciding_gets_409_and_once_wins(
    client, fake_llm, container, monkeypatch
):
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    gate = hold_inside_apply_call(monkeypatch, container)
    first = Background(lambda: decide(client, approval_id, "ONCE"))
    assert gate.entered.wait(10)
    assert error_code(decide(client, approval_id, "DENY")) == "SEND_IN_PROGRESS"
    gate.release.set()
    assert first.join().status_code == 200
    assert places(container) == [call_id]
    assert approval_row(container, approval_id)["status"] == "ALLOWED"


def test_race1_many_simultaneous_clicks_place_exactly_once(client, fake_llm, container):
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    results = decide_together(client, [approval_id], n_each=4)
    codes = [error_code(r) for _, r in results]
    assert codes.count(None) == 1, [r.text for _, r in results]
    assert set(codes) - {None} <= RACE_OK, codes
    assert places(container) == [call_id]
    assert [c["id"] for c in active_calls(container)] == [call_id]


# --- #2 서로 다른 통화 승인 두 개를 동시에 허용 ---------------------------------------------


def test_race2_second_approval_during_first_gets_409_then_blocked(
    client, fake_llm, container, monkeypatch
):
    # 첫 허용이 표시를 쥔 동안 다른 통화 허용은 409 SEND_IN_PROGRESS(승인 PENDING 그대로),
    # 첫째가 걸린 뒤 다시 누르면 200 BLOCKED + CALL_IN_PROGRESS
    _, a_id, a_call = requested_call(client, fake_llm, container)
    _, b_id, b_call = requested_call(client, fake_llm, container, callee_name="세탁소")
    gate = hold_inside_apply_call(monkeypatch, container)
    first = Background(lambda: decide(client, a_id, "ONCE"))
    assert gate.entered.wait(10)
    assert error_code(decide(client, b_id, "ONCE")) == "SEND_IN_PROGRESS"
    assert approval_row(container, b_id)["status"] == "PENDING"
    gate.release.set()
    assert first.join().status_code == 200
    again = decide(client, b_id, "ONCE")
    assert again.status_code == 200, again.text
    assert again.json()["approval"]["result_code"] == "CALL_IN_PROGRESS"
    assert call_row_status(container, b_call) == "BLOCKED"
    assert places(container) == [a_call]


def test_race2_two_simultaneous_approvals_leave_one_active_call(client, fake_llm, container):
    _, a_id, _ = requested_call(client, fake_llm, container)
    _, b_id, _ = requested_call(client, fake_llm, container, callee_name="세탁소")
    results = dict(decide_together(client, [a_id, b_id]))
    winners = [a for a, r in results.items() if r.status_code == 200 and won(r)]
    assert len(winners) == 1, {a: r.text for a, r in results.items()}
    (loser,) = [a for a in results if a not in winners]
    lose = results[loser]
    if lose.status_code == 200:
        assert lose.json()["approval"]["result_code"] == "CALL_IN_PROGRESS", lose.text
    else:
        assert error_code(lose) == "SEND_IN_PROGRESS", lose.text
    assert len(active_calls(container)) == 1
    assert len(places(container)) == 1


def won(resp) -> bool:
    return resp.json()["approval"]["result_code"] == "OK"


@pytest.mark.pg
def test_race2_pg_other_session_starts_a_call_after_recheck_blocks(
    pg_url, fake_llm, clock, monkeypatch
):
    # 6.1 3-4: 다시 검사(진행 중 없음)를 지난 뒤 다른 세션이 진행 중 통화를 커밋 →
    # 잡기가 한 통 색인에 걸림 → 200 BLOCKED + CALL_IN_PROGRESS, 걸지 않음
    from fastapi.testclient import TestClient

    from app.main import create_app

    s = Settings(_env_file=None, database_url=pg_url, llm_provider="fake", calling_enabled=True)
    application = create_app(settings=s, llm=fake_llm, clock=clock)
    container = application.state.container
    try:
        with TestClient(application, raise_server_exceptions=False) as client:
            conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
            original = container.calls.recheck
            seeded: list[str] = []

            def recheck(uow, call, now):
                code = original(uow, call, now)
                if not seeded:  # 처음 한 번만: 다른 세션이 진행 중 통화를 넣고 커밋
                    seeded.append(
                        seed_call(container, clock, CallStatus.DIALING, placed_at=clock.now())
                    )
                return code

            monkeypatch.setattr(container.calls, "recheck", recheck)
            resp = decide(client, approval_id, "ONCE")
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["approval"]["result_code"] == "CALL_IN_PROGRESS", body
            assert body["approval"]["call"]["status"] == "BLOCKED", body
            assert call_row_status(container, call_id) == "BLOCKED"
            assert places(container) == []
            assert [c["id"] for c in active_calls(container)] == seeded
            notes = [m["content"] for m in history(client, conv_id) if m["role"] == "notice"]
            assert notes == ["진행 중인 통화가 있어 걸지 않았어요: 정비소"]
    finally:
        container.engine.dispose()


# --- #3 하루 5통 경합 -------------------------------------------------------------------


def test_race3_fourth_call_today_two_simultaneous_approvals_place_only_the_fifth(
    client, fake_llm, container, clock
):
    for _ in range(4):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now())
    _, a_id, _ = requested_call(client, fake_llm, container)
    _, b_id, _ = requested_call(client, fake_llm, container, callee_name="세탁소")
    results = dict(decide_together(client, [a_id, b_id]))
    winners = [a for a, r in results.items() if r.status_code == 200 and won(r)]
    assert len(winners) == 1, {a: r.text for a, r in results.items()}
    (loser,) = [a for a in results if a not in winners]
    lose = results[loser]
    if lose.status_code == 200:
        assert lose.json()["approval"]["result_code"] == "CALL_IN_PROGRESS", lose.text
    else:
        assert error_code(lose) == "SEND_IN_PROGRESS", lose.text
    assert placed_today(container) == 5
    assert len(places(container)) == 1

    # 5통째가 끝난 뒤에도 6통째는 생기지 않는다: 남은 승인(진 쪽이 409였다면)은 CALL_DAILY_LIMIT
    with container.engine.begin() as conn:
        conn.execute(text("UPDATE calls SET status = 'ENDED' WHERE status = 'IN_PROGRESS'"))
    if lose.status_code != 200:
        again = decide(client, loser, "ONCE")
        assert again.status_code == 200, again.text
        assert again.json()["approval"]["result_code"] == "CALL_DAILY_LIMIT", again.text
    assert placed_today(container) == 5
    assert len(places(container)) == 1


# --- 도우미 --------------------------------------------------------------------------


def call_row_status(container, call_id: str) -> str:
    with container.engine.connect() as conn:
        return conn.execute(
            text("SELECT status FROM calls WHERE id = :id"), {"id": call_id}
        ).scalar_one()


def placed_today(container) -> int:
    with container.engine.connect() as conn:
        return conn.execute(
            text("SELECT COUNT(*) FROM calls WHERE user_id = 'alice' AND placed_at IS NOT NULL")
        ).scalar_one()
