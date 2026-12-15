"""KAN-55 PR 3: 보내기 전 알림 51개 경합 (`AC26-4`, spec 5.3, 8.2 경합 표).

준비: alice의 `OPEN`·`SCHEDULED` 알림 49개(저장소 직접)와 알림 없는 할 일 A·B. 상한은 기본 50.

- `[sqlite]`·`[pg]` 둘로 도는 테스트는 `db` fixture(`tests/conftest.py`).
- 대화는 도구를 실행한 뒤 두 번째 LLM 호출에서 `FakeStep(wait=Event)`로 기다린다(루프는 49개를
  보고 정함). 그사이 API가 50번째를 커밋하면 적용 단계가 다시 세어 그 묶음을 건너뛴다(꼴 A).
- PostgreSQL에서 두 트랜잭션이 잠금에서 기다리는지는 `tests.pg.wait_for_lock_wait`(sleep 없음).
"""

from __future__ import annotations

import threading
import uuid
from datetime import timedelta

import pytest

import app.application.chat_service as chat_module
from app.adapters.outbound.llm.fake import FakeStep
from app.adapters.outbound.persistence.repositories import SqlTodoRepository
from app.application.ports import LlmResponse
from app.config import Settings
from app.domain.models import ReminderState, Todo, TodoStatus
from tests.acceptance.approval_helpers import activity_rows
from tests.acceptance.helpers import create_conversation, h, send, tool_call, tool_response
from tests.acceptance.test_h_harness_concurrency import Background, wait_llm_calls
from tests.pg import database_name, wait_for_lock_wait

LIMIT = 50  # POL-50 REMINDER_PENDING_MAX 기본
ROUNDS = 20  # spec 5.3.4 Barrier 회수
AT = "2026-12-13T09:00:00+09:00"
AT_UTC_HOUR = 0  # 2026-12-13 00:00 UTC
LIMIT_MESSAGE = f"보내기 전 알림이 {LIMIT}개라 더 정할 수 없어요"

pg_only = pytest.mark.parametrize("db", [pytest.param("pg", marks=pytest.mark.pg)], indirect=True)


@pytest.fixture
def settings(db) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


def _seed_scheduled(container, clock, user: str, n: int) -> list[str]:
    """그 사용자의 `OPEN`·`SCHEDULED` 알림 n개를 저장소에 직접 넣는다."""
    now = clock.now()
    ids = [str(uuid.uuid4()) for _ in range(n)]
    with container.uow_factory(write=True) as uow:
        for i, todo_id in enumerate(ids):
            uow.todos.add(
                Todo(
                    id=todo_id,
                    user_id=user,
                    title=f"채움 {i}",
                    status=TodoStatus.OPEN,
                    due_date=None,
                    created_at=now + timedelta(seconds=i),
                    remind_at=now + timedelta(days=1, minutes=i),
                    reminder_state=ReminderState.SCHEDULED,
                )
            )
        uow.commit()
    assert _pending(container, user) == n
    return ids


def _plain(container, user: str, title: str) -> str:
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
    return todo.id


def _pending(container, user: str = "alice") -> int:
    with container.uow_factory() as uow:
        return sum(
            1
            for t in uow.todos.list(user, TodoStatus.OPEN)
            if t.reminder_state is ReminderState.SCHEDULED
        )


def _stored(container, todo_id: str, user: str = "alice") -> Todo:
    with container.uow_factory() as uow:
        todo = uow.todos.get(todo_id, user)
    assert todo is not None
    return todo


def _patch(client, todo_id: str, user: str = "alice"):
    return client.patch(f"/v1/todos/{todo_id}", json={"remind_at": AT}, headers=h(user))


def _assert_limit_400(resp) -> None:
    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "INVALID_REQUEST" and LIMIT_MESSAGE in error["message"]


def _held_chat(client, fake_llm, conv_id: str, call) -> tuple[Background, threading.Event]:
    """도구를 실행한 뒤 두 번째 LLM 호출에서 멈춘 대화 전송."""
    gate = threading.Event()
    fake_llm.queue(tool_response(call))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="정했어요."))])
    chat = Background(lambda: send(client, conv_id, "알림 정해 줘"))
    wait_llm_calls(fake_llm, 2)
    return chat, gate


def _assert_chat_skipped(client, container, resp, todo_id: str) -> None:
    assert resp.status_code == 201, resp.text
    assert _stored(container, todo_id).remind_at is None
    row = activity_rows(container)[-1]
    assert (row["tool_name"], row["state"], row["result_code"]) == (
        "update_todo",
        "NOT_APPLICABLE",
        "REMINDER_LIMIT",
    )
    items = client.get("/v1/activities", headers=h()).json()["items"]
    assert items[0]["tool_name"] == "update_todo" and items[0]["outcome"] == "FAILED"
    assert _pending(container) == LIMIT


def test_ac26_4_chat_then_api_during_llm_wait(client, fake_llm, container, clock):
    """대화가 LLM에서 기다리는 동안 API가 50번째를 커밋 → 대화 적용은 그 묶음을 건너뛴다."""
    _seed_scheduled(container, clock, "alice", LIMIT - 1)
    a, b = _plain(container, "alice", "A"), _plain(container, "alice", "B")
    conv = create_conversation(client)
    chat, gate = _held_chat(
        client, fake_llm, conv, tool_call("update_todo", todo_id=a, remind_in_minutes=30)
    )
    try:
        assert _patch(client, b).status_code == 200
    finally:
        gate.set()
        resp = chat.join()  # 실패해도 요청을 남겨 두지 않는다
    _assert_chat_skipped(client, container, resp, a)
    assert _stored(container, b).reminder_state is ReminderState.SCHEDULED


def test_ac26_4_api_then_chat_apply(client, fake_llm, container, clock, monkeypatch, db, request):
    """API가 세고 커밋하기 전에 대화가 적용을 시작 → 대화 적용은 API 커밋 뒤에 세어 건너뛴다."""
    _seed_scheduled(container, clock, "alice", LIMIT - 1)
    a, b = _plain(container, "alice", "A"), _plain(container, "alice", "B")
    conv = create_conversation(client)
    chat, gate = _held_chat(
        client, fake_llm, conv, tool_call("update_todo", todo_id=a, remind_in_minutes=30)
    )
    counted, release, applying = threading.Event(), threading.Event(), threading.Event()
    original_pending_full = container.todo_service._pending_full

    def hold_after_count(uow, user_id, todo_id):
        full = original_pending_full(uow, user_id, todo_id)
        if isinstance(uow.todos, SqlTodoRepository):  # API 트랜잭션만(루프는 StagedTodos)
            counted.set()
            assert release.wait(10)
        return full

    original_factory = container.chat._uow

    def watch_apply(write: bool = False):
        if write:
            applying.set()
        return original_factory(write)

    monkeypatch.setattr(container.todo_service, "_pending_full", hold_after_count)
    monkeypatch.setattr(container.chat, "_uow", watch_apply)
    api = Background(lambda: _patch(client, b))
    try:
        assert counted.wait(5)  # API는 잠금을 잡고 49개를 셌고 아직 커밋 전
        gate.set()
        assert applying.wait(5)  # 대화는 적용 트랜잭션을 연다
        if db.startswith("postgresql"):  # 대화 적용이 API의 한도 잠금에서 기다린다
            pg_url = request.getfixturevalue("pg_url")
            wait_for_lock_wait(request.getfixturevalue("pg_admin"), database_name(pg_url))
    finally:
        gate.set()
        release.set()
        api_resp, chat_resp = api.join(), chat.join()
    assert api_resp.status_code == 200
    _assert_chat_skipped(client, container, chat_resp, a)


def _barrier_round(client, container, clock, user: str) -> list[tuple[int, str]]:
    _seed_scheduled(container, clock, user, LIMIT - 1)
    targets = [_plain(container, user, "A"), _plain(container, user, "B")]
    barrier = threading.Barrier(2)

    def go(todo_id: str):
        barrier.wait(5)
        return _patch(client, todo_id, user)

    workers = [Background(lambda t=t: go(t)) for t in targets]
    return [(r.status_code, r.text) for r in (w.join() for w in workers)]


def test_ac26_4_two_api_requests_barrier(client, container, clock):
    """같은 사용자의 PATCH 둘을 Barrier로 동시에 20회. 회마다 200 하나와 400 하나, 50개 이하."""
    for round_no in range(ROUNDS):
        user = f"user{round_no:02d}"  # 회마다 새 사용자
        results = _barrier_round(client, container, clock, user)
        statuses = sorted(status for status, _ in results)
        assert statuses == [200, 400], (round_no, results)
        assert LIMIT_MESSAGE in next(text for status, text in results if status == 400)
        assert _pending(container, user) == LIMIT, round_no


@pg_only
def test_ac26_4_api_waits_for_chat_apply(
    client, fake_llm, container, clock, monkeypatch, pg_url, pg_admin
):
    """대화 적용이 잠금을 쥔 채 멈춘 동안 API PATCH는 기다렸다가 400 REMINDER_LIMIT."""
    _seed_scheduled(container, clock, "alice", LIMIT - 1)
    a, b = _plain(container, "alice", "A"), _plain(container, "alice", "B")
    applied, release = threading.Event(), threading.Event()
    original_apply = chat_module.apply_groups

    def hold_after_apply(todos, groups, reminder_max=None):
        skipped = original_apply(todos, groups, reminder_max)
        applied.set()  # 잠금을 쥐고 A의 알림을 썼고 아직 커밋 전
        assert release.wait(10)
        return skipped

    monkeypatch.setattr(chat_module, "apply_groups", hold_after_apply)
    conv = create_conversation(client)
    fake_llm.queue(
        tool_response(tool_call("update_todo", todo_id=a, remind_in_minutes=30)), "정했어요."
    )
    chat = Background(lambda: send(client, conv, "알림 정해 줘"))
    api: Background | None = None
    try:
        assert applied.wait(5)
        api = Background(lambda: _patch(client, b))
        wait_for_lock_wait(pg_admin, database_name(pg_url))
        assert api.thread.is_alive()
    finally:
        release.set()
        chat_resp = chat.join()
        api_resp = api.join() if api is not None else None
    assert chat_resp.status_code == 201
    _assert_limit_400(api_resp)
    assert _stored(container, a).reminder_state is ReminderState.SCHEDULED
    assert _stored(container, b).remind_at is None
    assert _pending(container) == LIMIT


def test_ac26_4_time_change_of_scheduled_is_not_counted(client, fake_llm, container, clock):
    """50개가 꽉 찬 채 그중 하나의 시각을 대화로 바꾸면 적용된다(건너뛰지 않음)."""
    ids = _seed_scheduled(container, clock, "alice", LIMIT)
    conv = create_conversation(client)
    fake_llm.queue(
        tool_response(tool_call("update_todo", todo_id=ids[0], remind_at=AT)), "옮겼어요."
    )
    assert send(client, conv, "시각 바꿔 줘").status_code == 201
    moved = _stored(container, ids[0])
    assert (moved.remind_at.hour, moved.remind_at.day) == (AT_UTC_HOUR, 13)
    row = activity_rows(container)[-1]
    assert (row["state"], row["result_code"]) == ("APPLIED", "OK")
    assert _pending(container) == LIMIT


def test_ac26_4_repeat_carry_drops_reminder_at_apply(client, fake_llm, container, clock):
    """알림을 보낸(SENT) 반복 할 일을 대화로 완료하는 동안 API로 50번째 → 다음 회차는 알림 없음.

    보낸 회차는 수에 들지 않지만 다음 회차는 간격을 이어받는다(KAN-47 spec 3.5). 루프는 49개를
    보고 이어받기를 정하고, 적용 단계는 API가 채운 50개를 보고 알림만 뺀다(W-1).
    """
    _seed_scheduled(container, clock, "alice", LIMIT - 1)
    b = _plain(container, "alice", "B")
    now = clock.now()
    with container.uow_factory(write=True) as uow:
        repeat = container.todo_service.add(
            uow, "alice", "운동", "2026-12-12", {"kind": "DAILY"}, remind_in_minutes=30
        )
        uow.commit()
    with container.uow_factory(write=True) as uow:
        stored = uow.todos.get(repeat.id, "alice")
        stored.remind_at = now - timedelta(hours=2)  # 12-12 10:00 KST에 보냄
        stored.reminder_state = ReminderState.SENT
        stored.reminder_fired_at = now - timedelta(hours=2)
        uow.todos.save(stored)
        uow.commit()
    assert _pending(container) == LIMIT - 1
    conv = create_conversation(client)
    chat, gate = _held_chat(client, fake_llm, conv, tool_call("complete_todo", todo_id=repeat.id))
    try:
        assert _patch(client, b).status_code == 200
    finally:
        gate.set()
        resp = chat.join()
    assert resp.status_code == 201
    with container.uow_factory() as uow:
        upcoming = [t for t in uow.todos.list("alice", TodoStatus.OPEN) if t.title == "운동"]
    assert len(upcoming) == 1 and upcoming[0].id != repeat.id
    assert upcoming[0].remind_at is None and upcoming[0].reminder_state is None
    assert _stored(container, repeat.id).status is TodoStatus.DONE
    row = activity_rows(container)[-1]
    assert (row["tool_name"], row["state"], row["result_code"]) == (
        "complete_todo",
        "APPLIED",
        "OK",
    )
    assert _pending(container) == LIMIT
