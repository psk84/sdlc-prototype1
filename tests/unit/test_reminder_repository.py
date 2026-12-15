"""알림 보내기 저장소 (KAN-47 spec 6.1, 9.2): due, claim, set_conversation, 전송 표시 active."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.domain.models import ReminderState, Todo, TodoStatus
from tests.pg import memory_or_pg

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory(db):
    """sqlite는 메모리, pg는 새 데이터베이스 (KAN-55 spec 5.1.4)."""
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _todo(
    todo_id: str,
    remind_at: datetime | None,
    state: ReminderState | None = ReminderState.SCHEDULED,
    status: TodoStatus = TodoStatus.OPEN,
    user: str = "alice",
    conversation_id: str | None = None,
) -> Todo:
    return Todo(
        id=todo_id,
        user_id=user,
        title=f"할 일 {todo_id}",
        status=status,
        due_date=None,
        created_at=NOW - timedelta(days=1),
        completed_at=NOW if status is TodoStatus.DONE else None,
        remind_at=remind_at,
        reminder_state=state if remind_at else None,
        reminder_conversation_id=conversation_id,
    )


def _seed(uow_factory, *todos: Todo) -> None:
    with uow_factory(write=True) as uow:
        for todo in todos:
            uow.todos.add(todo)
        uow.commit()


def _get(uow_factory, todo_id: str, user: str = "alice") -> Todo:
    with uow_factory() as uow:
        todo = uow.todos.get(todo_id, user)
    assert todo is not None
    return todo


def test_due_returns_only_scheduled_open_and_past_in_time_then_id_order(uow_factory):
    _seed(
        uow_factory,
        _todo("b", NOW - timedelta(minutes=5)),
        _todo("a", NOW - timedelta(minutes=5), conversation_id="c1"),
        _todo("c", NOW - timedelta(hours=2), user="bob"),
        _todo("d", NOW),  # 경계: remind_at == now는 보낼 때
        _todo("future", NOW + timedelta(minutes=1)),
        _todo("sent", NOW - timedelta(minutes=1), state=ReminderState.SENT),
        _todo("missed", NOW - timedelta(days=2), state=ReminderState.MISSED),
        _todo("cancelled", NOW - timedelta(minutes=1), state=ReminderState.CANCELLED),
        _todo("none", None),
        # 3.1에 어긋나는 행(DONE + SCHEDULED)이 있어도 보내지 않는다
        _todo("done", NOW - timedelta(minutes=1), status=TodoStatus.DONE),
    )
    with uow_factory() as uow:
        due = list(uow.reminders.due(NOW, limit=100))
    assert [d.todo_id for d in due] == ["c", "a", "b", "d"]
    assert due[0].user_id == "bob"
    assert due[1].conversation_id == "c1"
    assert due[2].conversation_id is None
    assert due[0].remind_at == NOW - timedelta(hours=2)


def test_due_limit(uow_factory):
    _seed(uow_factory, *(_todo(f"t{i}", NOW - timedelta(minutes=i)) for i in range(5)))
    with uow_factory() as uow:
        due = list(uow.reminders.due(NOW, limit=2))
    assert [d.todo_id for d in due] == ["t4", "t3"]  # 늦을수록 먼저


def test_claim_once_sets_state_and_fired_at(uow_factory):
    at = NOW - timedelta(minutes=1)
    _seed(uow_factory, _todo("a", at))
    with uow_factory(write=True) as uow:
        assert uow.reminders.claim("a", at, ReminderState.SENT, NOW) is True
        uow.commit()
    with uow_factory(write=True) as uow:
        assert uow.reminders.claim("a", at, ReminderState.SENT, NOW) is False
        uow.commit()
    todo = _get(uow_factory, "a")
    assert todo.reminder_state is ReminderState.SENT
    assert todo.reminder_fired_at == NOW
    assert todo.remind_at == at


def test_claim_missed(uow_factory):
    at = NOW - timedelta(days=2)
    _seed(uow_factory, _todo("a", at))
    with uow_factory(write=True) as uow:
        assert uow.reminders.claim("a", at, ReminderState.MISSED, NOW) is True
        uow.commit()
    todo = _get(uow_factory, "a")
    assert (todo.reminder_state, todo.reminder_fired_at) == (ReminderState.MISSED, NOW)


@pytest.mark.parametrize(
    "todo",
    [
        _todo("a", NOW - timedelta(minutes=2)),  # 읽은 뒤 시각이 바뀜
        _todo("a", NOW - timedelta(minutes=1), state=ReminderState.CANCELLED),
        _todo("a", NOW - timedelta(minutes=1), status=TodoStatus.DONE),
    ],
    ids=["time_changed", "cancelled", "done"],
)
def test_claim_skips_when_condition_no_longer_holds(uow_factory, todo):
    _seed(uow_factory, todo)
    with uow_factory(write=True) as uow:
        claimed = uow.reminders.claim("a", NOW - timedelta(minutes=1), ReminderState.SENT, NOW)
        uow.commit()
    assert claimed is False
    assert _get(uow_factory, "a").reminder_fired_at is None


def test_claim_missing_todo(uow_factory):
    with uow_factory(write=True) as uow:
        assert uow.reminders.claim("nope", NOW, ReminderState.SENT, NOW) is False


def test_set_conversation(uow_factory):
    _seed(uow_factory, _todo("a", NOW + timedelta(minutes=1)))
    with uow_factory(write=True) as uow:
        uow.reminders.set_conversation("a", "conv-1")
        uow.commit()
    assert _get(uow_factory, "a").reminder_conversation_id == "conv-1"


def test_send_lease_active(uow_factory):
    with uow_factory(write=True) as uow:
        assert uow.send_leases.active("alice", NOW) is False
        uow.send_leases.acquire("alice", "lease-1", NOW, NOW + timedelta(seconds=90))
        uow.commit()
    with uow_factory() as uow:
        assert uow.send_leases.active("alice", NOW) is True
        assert uow.send_leases.active("bob", NOW) is False
        # 만료된 표시는 없는 것과 같다 (경계: expires_at == now는 만료)
        assert uow.send_leases.active("alice", NOW + timedelta(seconds=90)) is False


def test_ac26_6_list_for_user_reads_only_listed_states_in_created_order(uow_factory):
    """알림이 SCHEDULED·SENT·MISSED인 그 사용자의 할 일만, created_at·id 순 (KAN-55 spec 5.5)."""
    at = NOW + timedelta(minutes=1)
    rows = [
        _todo("sent", at, ReminderState.SENT),
        _todo("none", None),
        _todo("sched", at),
        _todo("cancel", at, ReminderState.CANCELLED, TodoStatus.DONE),
        _todo("missed", at, ReminderState.MISSED),
        _todo("done-sent", at, ReminderState.SENT, TodoStatus.DONE),
        _todo("bob", at, user="bob"),
    ]
    _seed(
        uow_factory,
        *(replace(t, created_at=NOW + timedelta(seconds=i)) for i, t in enumerate(rows)),
    )
    with uow_factory() as uow:
        listed = uow.reminders.list_for_user("alice")
    assert [t.id for t in listed] == ["sent", "sched", "missed", "done-sent"]
    assert listed[0].reminder_state is ReminderState.SENT
