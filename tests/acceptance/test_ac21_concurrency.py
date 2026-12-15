"""S21 리마인더 보내기의 동시성 인수 테스트 (KAN-49 PR 3b): AC21-2(동시 확인에도 메시지 하나),
6.6 경합 표(①·② 사이 변경, 확인과 완료), W-8(답하는 중 미룸), 리드 G2 위임 결정
(계획서 07:52 행: 완료와 확인 작업은 서로 덮어쓰지 않는다).

기대값: docs/specs/KAN-47/spec.md 6.1(조건부 잡기, `remind_at = :remind_at` 조건, 결과 칸),
6.6 표 전 행(마지막 행 2026-12-15 결정), 14장 `AC21-2`(동시) 행, 16장 W-8, 17.1 SQ-1,
정책서 POL-51("알림은 한 번만 보낸다"), 기획서 AC21-2·AC21-4.

하네스: CLAUDE.md "가짜 어댑터 사용법"의 "파일 SQLite (동시성)", "알림 보내기 (KAN-49 3b)"
(`ReminderService(container.uow_factory, clock)` 둘을 `threading.Barrier` 뒤 `run_due()`),
"LLM에서 막아 두기 (동시성)"(`Gate`), PR #46 "QA에 넘길 것"의 "①과 ② 사이 변경은 첫 쓰기
트랜잭션 직전에 변경을 넣는 UnitOfWork 팩토리 감싸개". 감싸개는 QA가 공개 호출 모양
(`uow_factory(write=True)`)만으로 따로 썼다. 애플리케이션 코드와 Dev 테스트는 읽지 않았다.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from app.application.reminder_service import ReminderService, RunResult
from app.config import Settings
from app.domain.models import ReminderState
from tests.acceptance.helpers import (
    create_conversation,
    h,
    history,
    send,
    todos,
    tool_call,
    tool_response,
)

WAIT_S = 10.0
REMIND_KST = "2026-12-13T09:00:00+09:00"
REMIND_UTC = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
NORMAL_TEXT = "알림: 보고서"


@pytest.fixture
def settings(db) -> Settings:
    # KAN-55 spec 5.1.4: 같은 테스트를 [sqlite](파일 SQLite, 이전과 같음)·[pg]로 돈다
    # 메모리 SQLite는 연결 하나를 같이 써서 동시 확인을 재현하지 못한다
    return Settings(
        _env_file=None,
        database_url=db,
        llm_provider="fake",
        reminder_pending_max=200,
    )


# 도우미 ---------------------------------------------------------------------------


def seed(container, title: str, *, user: str = "alice", **rem: Any) -> str:
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None, **rem)
        uow.commit()
    return todo.id


def stored(container, todo_id: str, user: str = "alice"):
    with container.uow_factory() as uow:
        return uow.todos.get(todo_id, user)


def notices(client, conv_id: str, user: str = "alice") -> list[dict[str, Any]]:
    return [m for m in history(client, conv_id, user) if m["role"] == "notice"]


def item(client, todo_id: str, user: str = "alice") -> dict[str, Any]:
    (found,) = [t for t in todos(client, user) if t["id"] == todo_id]
    return found


def total(results: list[RunResult]) -> RunResult:
    fields = ("sent", "late", "missed", "deferred", "skipped", "failed")
    return RunResult(**{f: sum(getattr(r, f) for r in results) for f in fields})


def run_together(fns: list[Callable[[], Any]]) -> list[Any]:
    """`threading.Barrier` 뒤 함수들을 동시에 부르고 결과를 순서대로 돌려준다."""
    barrier = threading.Barrier(len(fns))
    results: list[Any] = [None] * len(fns)
    errors: list[BaseException] = []

    def worker(i: int, fn: Callable[[], Any]) -> None:
        try:
            barrier.wait(WAIT_S)
            results[i] = fn()
        except BaseException as exc:  # pragma: no cover - 실패 진단용
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=(i, fn), daemon=True) for i, fn in enumerate(fns)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(WAIT_S)
        assert not t.is_alive(), "동시 호출이 시간 안에 끝나지 않았다"
    assert not errors, errors
    return results


class Gate(threading.Event):
    """CLAUDE.md "LLM에서 막아 두기": 가짜 LLM이 이 줄에서 기다리기 시작하면 reached가 켜진다."""

    def __init__(self) -> None:
        super().__init__()
        self.reached = threading.Event()

    def wait(self, timeout: float | None = None) -> bool:
        self.reached.set()
        return super().wait(timeout)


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
        assert not self.thread.is_alive(), "백그라운드 요청이 시간 안에 끝나지 않았다"
        if self.error is not None:
            raise self.error
        return self.result


class BeforeFirstWrite:
    """PR #46 "QA에 넘길 것": 확인 ①(읽기) 뒤 ②(첫 쓰기 트랜잭션) 직전에 변경을 넣는 감싸개."""

    def __init__(self, inner, hook: Callable[[], None]) -> None:
        self.inner = inner
        self.hook = hook
        self.fired = False

    def __call__(self, *args: Any, **kwargs: Any):
        write = kwargs.get("write", args[0] if args else False)
        if write and not self.fired:
            self.fired = True
            self.hook()
        return self.inner(*args, **kwargs)


# AC21-2 확인 작업이 동시에 두 번 돌아도 메시지는 하나 -----------------------------------


def test_ac21_2_two_concurrent_runs_send_one_message(client, container, clock):
    # spec 14장 AC21-2(동시): 파일 SQLite, 알림 1개, 시각 지남, 스레드 2개가 Barrier 뒤 run_due()
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    results = run_together([container.reminders.run_due, container.reminders.run_due])

    assert total(results).sent == 1
    assert total(results).failed == 0
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]
    assert item(client, todo_id)["reminder_state"] == "SENT"
    assert container.reminders.run_due() == RunResult()


@pytest.mark.parametrize("workers", [2, 4])
def test_ac21_2_separate_services_like_two_pods_send_each_reminder_once(
    client, container, clock, workers
):
    # SQ-3·6.5: 파드마다 확인 작업이 돌아도 조건부 갱신으로 한 번만. 알림 여러 개·사용자 둘
    convs = {"alice": create_conversation(client), "bob": create_conversation(client, "bob")}
    ids: dict[str, list[str]] = {"alice": [], "bob": []}
    for i in range(6):
        for user in ids:
            ids[user].append(
                seed(
                    container,
                    f"{user} 할 일 {i}",
                    user=user,
                    remind_at=(REMIND_UTC + timedelta(minutes=i % 3)).isoformat(),
                )
            )
    clock.set(REMIND_UTC + timedelta(minutes=2, seconds=30))  # 모두 5분 미만 늦음
    services = [ReminderService(container.uow_factory, clock) for _ in range(workers)]

    results = run_together([s.run_due for s in services])

    assert total(results).sent == 12
    assert total(results).failed == 0
    for user, conv_id in convs.items():
        got = sorted(m["content"] for m in notices(client, conv_id, user))
        assert got == sorted(f"알림: {user} 할 일 {i}" for i in range(6)), got
        assert {t["reminder_state"] for t in todos(client, user)} == {"SENT"}


def test_ac21_2_repeated_concurrent_rounds_never_duplicate(client, container, clock):
    # 경합이 잘 드러나도록 여러 번: 매 회 새 알림 하나를 두 확인이 동시에 잡는다
    conv_id = create_conversation(client)
    services = [ReminderService(container.uow_factory, clock) for _ in range(2)]
    base = REMIND_UTC
    for n in range(15):
        at = base + timedelta(minutes=n)
        seed(container, f"보고서 {n}", remind_at=at.isoformat())
        clock.set(at + timedelta(seconds=1))
        results = run_together([s.run_due for s in services])
        assert total(results).sent == 1, (n, results)
    contents = [m["content"] for m in notices(client, conv_id)]
    assert sorted(contents) == sorted(f"알림: 보고서 {n}" for n in range(15))


# 6.6 확인 ①(읽기)과 ②(쓰기) 사이의 변경 ------------------------------------------------


def _run_with_change_between(container, clock, change: Callable[[], None]) -> RunResult:
    service = ReminderService(BeforeFirstWrite(container.uow_factory, change), clock)
    return service.run_due()


def test_ac21_2_race_time_changed_between_read_and_write_is_skipped(client, container, clock):
    # 6.1 `remind_at = :remind_at` 조건: 새 시각은 그때 다시 due에 들어온다
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    def change() -> None:
        resp = client.patch(
            f"/v1/todos/{todo_id}", json={"remind_at": "2026-12-13T10:00:00+09:00"}, headers=h()
        )
        assert resp.status_code == 200, resp.text

    assert _run_with_change_between(container, clock, change) == RunResult(skipped=1)
    assert notices(client, conv_id) == []
    got = item(client, todo_id)
    assert (got["remind_at"], got["reminder_state"]) == ("2026-12-13T01:00:00Z", "SCHEDULED")

    clock.set(REMIND_UTC + timedelta(hours=1, seconds=5))
    assert container.reminders.run_due() == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]


def test_ac21_2_race_turned_off_between_read_and_write_is_skipped(client, container, clock):
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    def change() -> None:
        resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": None}, headers=h())
        assert resp.status_code == 200, resp.text

    assert _run_with_change_between(container, clock, change) == RunResult(skipped=1)
    assert notices(client, conv_id) == []
    got = item(client, todo_id)
    assert (got["remind_at"], got["reminder_state"]) == (None, None)


def test_ac21_4_g2_completed_between_read_and_write_is_skipped_and_stays_cancelled(
    client, container, clock
):
    # 6.6 마지막 행: 완료가 먼저면 claim이 0행이라 건너뜀, 확인은 CANCELLED를 덮지 않는다
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    def change() -> None:
        with container.uow_factory(write=True) as uow:
            container.todo_service.complete(uow, "alice", todo_id)
            uow.commit()

    assert _run_with_change_between(container, clock, change) == RunResult(skipped=1)
    assert notices(client, conv_id) == []
    got = item(client, todo_id)
    assert (got["status"], got["reminder_state"]) == ("DONE", "CANCELLED")
    assert stored(container, todo_id).reminder_fired_at is None


def test_ac21_4_race_deleted_between_read_and_write_is_skipped(client, container, clock):
    # 6.6 "지우기가 먼저면 due에 없거나 claim 0행"
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    def change() -> None:
        assert client.delete(f"/v1/todos/{todo_id}", headers=h()).status_code == 204

    assert _run_with_change_between(container, clock, change) == RunResult(skipped=1)
    assert notices(client, conv_id) == []
    assert todos(client) == []


def test_ac21_2_race_title_changed_between_read_and_write_sends_current_title(
    client, container, clock
):
    # 6.1 ②-5 "지금 제목": 제목만 바뀐 경우는 잡기 조건이 맞아 새 제목으로 보낸다
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    def change() -> None:
        resp = client.patch(f"/v1/todos/{todo_id}", json={"title": "최종 보고서"}, headers=h())
        assert resp.status_code == 200, resp.text

    assert _run_with_change_between(container, clock, change) == RunResult(sent=1)
    assert [m["content"] for m in notices(client, conv_id)] == ["알림: 최종 보고서"]


# G2 위임 결정: 확인 작업과 완료가 동시에 돌아도 서로 덮어쓰지 않는다 ----------------------


def test_ac21_4_g2_job_and_completion_at_the_same_time_never_overwrite(client, container, clock):
    # 매 회 할 일 하나를 확인과 완료가 동시에 다룬다. 어느 쪽이 먼저든
    # (메시지 1개 ⇔ SENT)이고, 메시지 0개 ⇔ CANCELLED, 할 일은 언제나 DONE
    conv_id = create_conversation(client)
    service = ReminderService(container.uow_factory, clock)
    outcomes: set[str] = set()
    for n in range(15):
        at = REMIND_UTC + timedelta(minutes=n)
        title = f"보고서 {n}"
        todo_id = seed(container, title, remind_at=at.isoformat())
        clock.set(at + timedelta(seconds=1))

        def complete(tid: str = todo_id) -> None:
            with container.uow_factory(write=True) as uow:
                container.todo_service.complete(uow, "alice", tid)
                uow.commit()

        run_together([service.run_due, complete])
        got = item(client, todo_id)
        sent = [m for m in notices(client, conv_id) if m["content"] == f"알림: {title}"]
        assert got["status"] == "DONE", (n, got)
        if sent:
            assert (len(sent), got["reminder_state"]) == (1, "SENT"), (n, got)
        else:
            assert got["reminder_state"] == "CANCELLED", (n, got)
        outcomes.add(got["reminder_state"])
        assert service.run_due() == RunResult()
    assert outcomes <= {"SENT", "CANCELLED"}


# W-8 답하는 중(전송 표시)인 사용자의 알림은 미룸 ---------------------------------------


def _hold_turn(client, fake_llm, conv_id: str, first=None):
    """메시지 전송을 마지막 LLM 단계에서 막아 둔다(전송 표시를 쥔 채).

    (gate, 백그라운드)를 돌려준다.
    """
    gate = Gate()
    if first is not None:
        fake_llm.queue(first)
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="처리했어요."))])
    bg = Background(lambda: send(client, conv_id, "처리해줘"))
    assert gate.reached.wait(WAIT_S), "LLM 단계에 닿지 않았다"
    return gate, bg


def test_ac21_2_w8_reminder_waits_while_assistant_is_answering(client, fake_llm, container, clock):
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    gate, bg = _hold_turn(client, fake_llm, conv_id)
    try:
        assert container.reminders.run_due() == RunResult(deferred=1)
        assert item(client, todo_id)["reminder_state"] == "SCHEDULED"
    finally:
        gate.set()
    assert bg.join().status_code == 201

    # 답이 끝나면(표시가 풀리면) 다음 확인에서 보낸다. 알림은 답 뒤에 붙는다
    assert container.reminders.run_due() == RunResult(sent=1)
    msgs = history(client, conv_id)
    assert [m["role"] for m in msgs] == ["user", "assistant", "notice"]
    assert msgs[-1]["content"] == NORMAL_TEXT
    assert item(client, todo_id)["reminder_state"] == "SENT"


def test_ac21_2_w8_other_users_turn_does_not_defer(client, fake_llm, container, clock):
    bob_conv = create_conversation(client, "bob")
    conv_id = create_conversation(client)
    seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))
    gate = Gate()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="네"))])
    bg = Background(lambda: send(client, bob_conv, "안녕", user="bob"))
    assert gate.reached.wait(WAIT_S)
    try:
        assert container.reminders.run_due() == RunResult(sent=1)
    finally:
        gate.set()
    assert bg.join().status_code == 201
    assert [m["content"] for m in notices(client, conv_id)] == [NORMAL_TEXT]


def test_ac21_4_g2_complete_in_turn_while_due_defers_then_cancels_without_message(
    client, fake_llm, container, clock
):
    # AC21-4 + W-8 + 6.6 3행: 루프 중 완료하는 동안 확인은 미루고, 적용 뒤에는 CANCELLED라 건너뜀
    conv_id = create_conversation(client)
    todo_id = seed(container, "보고서", remind_at=REMIND_KST)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    gate, bg = _hold_turn(
        client, fake_llm, conv_id, first=tool_response(tool_call("complete_todo", todo_id=todo_id))
    )
    try:
        assert container.reminders.run_due() == RunResult(deferred=1)
    finally:
        gate.set()
    assert bg.join().status_code == 201

    got = item(client, todo_id)
    assert (got["status"], got["reminder_state"]) == ("DONE", "CANCELLED")
    assert container.reminders.run_due() == RunResult()
    assert notices(client, conv_id) == []
    assert stored(container, todo_id).reminder_state is ReminderState.CANCELLED
