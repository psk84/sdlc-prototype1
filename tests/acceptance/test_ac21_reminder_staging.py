"""S21 리마인더: 대화 루프 중 같은 할 일이 바뀔 때 (KAN-49 PR 3a, AC21-4 취소 상태·AC21-1).

기대값: docs/specs/KAN-47/spec.md 4.5(모아 둔 변경 위에서: 규칙 1 알림 칸은 한 덩어리,
규칙 2 취소는 지금 값이 `SCHEDULED`일 때만, 변경 이력 2026-12-15 "시각이 달라도 CANCELLED"),
6.6 경합 표 3·4행, 3.1(`SCHEDULED`는 언제나 `OPEN`), 3.2.

하네스: CLAUDE.md "가짜 어댑터 사용법"의 "LLM에서 막아 두기 (동시성)"(`Gate`),
"파일 SQLite (동시성)", "알림 있는 할 일 직접 넣기 (KAN-49)". 확인 작업(3b)이 할 일을
`SENT`로 바꾸는 일은 PR #43 "QA에 넘길 것"대로 저장소로 만든다.
애플리케이션 코드는 읽지 않았다.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from app.config import Settings
from app.domain.models import ReminderState
from tests.acceptance.helpers import create_conversation, h, send, todos, tool_call, tool_response

WAIT_S = 5.0


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path}/app.db", llm_provider="fake"
    )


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


def seed(container, title: str, **reminder: Any) -> str:
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, "alice", title, None, **reminder)
        uow.commit()
    return todo.id


def set_sent(container, clock, todo_id: str) -> None:
    with container.uow_factory(write=True) as uow:
        todo = uow.todos.get(todo_id, "alice")
        todo.reminder_state = ReminderState.SENT
        todo.reminder_fired_at = clock.now()
        uow.todos.save(todo)
        uow.commit()


def item(client, todo_id: str) -> dict[str, Any]:
    (found,) = [t for t in todos(client) if t["id"] == todo_id]
    return found


def run_turn_with_hold(client, fake_llm, conv_id: str, call, during: Callable[[], None]):
    """도구 호출 뒤 마지막 LLM 단계에서 막아 두고(모아 둔 변경이 아직 적용 전),
    그사이 `during`을 한 뒤 놓는다."""
    gate = Gate()
    fake_llm.queue(tool_response(call))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="처리했어요."))])
    bg = Background(lambda: send(client, conv_id, "처리해줘"))
    assert gate.reached.wait(WAIT_S), "LLM 단계에 닿지 않았다"
    try:
        during()
    finally:
        gate.set()
    resp = bg.join()
    assert resp.status_code == 201, resp.text


def test_ac21_4_complete_in_loop_cancels_even_if_time_changed_meanwhile(
    client, fake_llm, container
):
    # 4.5 규칙 2(2026-12-15): 적용 때 지금 값이 SCHEDULED면 시각이 달라도 CANCELLED,
    # remind_at은 지금 값(API로 바꾼 새 시각)을 둔다
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    conv_id = create_conversation(client)

    def change_time() -> None:
        resp = client.patch(
            f"/v1/todos/{todo_id}", json={"remind_at": "2026-12-14T09:00:00+09:00"}, headers=h()
        )
        assert resp.status_code == 200, resp.text

    run_turn_with_hold(
        client, fake_llm, conv_id, tool_call("complete_todo", todo_id=todo_id), change_time
    )
    got = item(client, todo_id)
    assert got["status"] == "DONE"
    assert (got["remind_at"], got["reminder_state"]) == ("2026-12-14T00:00:00Z", "CANCELLED")


def test_ac21_4_complete_in_loop_after_reminder_was_sent_keeps_sent(
    client, fake_llm, container, clock
):
    # 6.6 3행: 확인이 먼저 보내면 적용 때 취소를 쓰지 않아 SENT가 남고 할 일은 DONE
    todo_id = seed(container, "보고서", remind_at="2026-12-12T12:30:00+09:00")
    conv_id = create_conversation(client)
    run_turn_with_hold(
        client,
        fake_llm,
        conv_id,
        tool_call("complete_todo", todo_id=todo_id),
        lambda: set_sent(container, clock, todo_id),
    )
    got = item(client, todo_id)
    assert got["status"] == "DONE"
    assert got["completed_at"] is not None
    assert (got["remind_at"], got["reminder_state"]) == ("2026-12-12T03:30:00Z", "SENT")


def test_ac21_4_complete_in_loop_after_reminder_turned_off_keeps_none(client, fake_llm, container):
    # 4.5 규칙 2: 지금 값에 알림이 없으면 알림 칸 4개만 빼고 나머지(DONE)는 쓴다
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    conv_id = create_conversation(client)

    def turn_off() -> None:
        resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": None}, headers=h())
        assert resp.status_code == 200, resp.text

    run_turn_with_hold(
        client, fake_llm, conv_id, tool_call("complete_todo", todo_id=todo_id), turn_off
    )
    got = item(client, todo_id)
    assert got["status"] == "DONE"
    assert (got["remind_at"], got["reminder_state"]) == (None, None)


def test_ac21_1_new_time_in_loop_over_sent_reminder_writes_whole_block(
    client, fake_llm, container, clock
):
    # 4.5 규칙 1, 6.6 4행: 적용이 알림 칸 4개를 함께 써서 새 SCHEDULED ("SENT + 새 시각"이 아님)
    todo_id = seed(container, "보고서", remind_at="2026-12-12T12:30:00+09:00")
    conv_id = create_conversation(client)
    run_turn_with_hold(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo_id, remind_at="2026-12-13T09:00:00+09:00"),
        lambda: set_sent(container, clock, todo_id),
    )
    got = item(client, todo_id)
    assert got["status"] == "OPEN"
    assert (got["remind_at"], got["reminder_state"]) == ("2026-12-13T00:00:00Z", "SCHEDULED")


def test_ac21_1_turn_off_in_loop_over_sent_reminder_clears_whole_block(
    client, fake_llm, container, clock
):
    # 4.5 규칙 1: 끄기도 한 덩어리 → 네 칸 모두 None
    todo_id = seed(container, "보고서", remind_at="2026-12-12T12:30:00+09:00")
    conv_id = create_conversation(client)
    run_turn_with_hold(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo_id, remind_at=None),
        lambda: set_sent(container, clock, todo_id),
    )
    got = item(client, todo_id)
    assert (got["remind_at"], got["reminder_state"]) == (None, None)
