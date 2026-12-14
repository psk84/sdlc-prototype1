from datetime import UTC, datetime

import pytest

from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.domain.models import Todo, TodoStatus

NOW = datetime(2026, 12, 13, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _add(uow_factory, todo_id, user):
    with uow_factory() as uow:
        uow.todos.add(Todo(todo_id, user, "t", TodoStatus.OPEN, None, NOW))
        uow.commit()


def test_delete_removes_only_owned_row(uow_factory):
    _add(uow_factory, "t1", "alice")
    _add(uow_factory, "t2", "bob")
    with uow_factory() as uow:
        assert uow.todos.delete("t2", "alice") is False
        assert uow.todos.delete("t1", "alice") is True
        uow.commit()
    with uow_factory() as uow:
        assert uow.todos.get("t1", "alice") is None
        assert uow.todos.get("t2", "bob") is not None
        assert uow.todos.delete("t1", "alice") is False


def test_delete_without_commit_rolls_back(uow_factory):
    _add(uow_factory, "t1", "alice")
    with uow_factory() as uow:
        assert uow.todos.delete("t1", "alice") is True
    with uow_factory() as uow:
        assert uow.todos.get("t1", "alice") is not None


# ---- 반복 규칙 저장 (KAN-28 spec 7장) ----


def _repeat_rule(uow_factory, todo_id):
    from sqlalchemy import text

    with uow_factory() as uow:
        return uow.session.execute(
            text("SELECT repeat_rule FROM todos WHERE id = :i"), {"i": todo_id}
        ).scalar_one()


def test_repeat_rule_is_stored_as_string_and_read_back(uow_factory):
    from app.domain.models import Repeat, RepeatKind, Weekday

    weekly = Repeat(RepeatKind.WEEKLY, (Weekday.MON, Weekday.THU))
    with uow_factory() as uow:
        uow.todos.add(Todo("w", "alice", "주간 보고", TodoStatus.OPEN, None, NOW, repeat=weekly))
        uow.todos.add(Todo("p", "alice", "보통", TodoStatus.OPEN, None, NOW))
        uow.commit()
    assert _repeat_rule(uow_factory, "w") == "WEEKLY:MON,THU"
    assert _repeat_rule(uow_factory, "p") is None
    with uow_factory() as uow:
        assert uow.todos.get("w", "alice").repeat == weekly
        assert uow.todos.get("p", "alice").repeat is None
        todo = uow.todos.get("w", "alice")
        todo.repeat = Repeat(RepeatKind.DAILY)
        uow.todos.save(todo)
        plain = uow.todos.get("p", "alice")
        plain.repeat = weekly
        uow.todos.save(plain)
        uow.commit()
    assert _repeat_rule(uow_factory, "w") == "DAILY"
    assert _repeat_rule(uow_factory, "p") == "WEEKLY:MON,THU"
    with uow_factory() as uow:
        todo = uow.todos.get("w", "alice")
        todo.repeat = None
        uow.todos.save(todo)
        uow.commit()
    assert _repeat_rule(uow_factory, "w") is None


def test_unknown_repeat_rule_is_a_data_error(uow_factory):
    from sqlalchemy import text

    _add(uow_factory, "t1", "alice")
    with uow_factory() as uow:
        uow.session.execute(text("UPDATE todos SET repeat_rule = 'MONTHLY' WHERE id = 't1'"))
        uow.commit()
    with uow_factory() as uow, pytest.raises(ValueError):
        uow.todos.get("t1", "alice")


# ---- 알림 칸 저장 (KAN-47 spec 9.1·9.2, SQ-1) ----


@pytest.fixture
def engine():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield engine
    engine.dispose()


def _updates(engine, todo, change):
    """save가 낸 UPDATE todos 문."""
    from sqlalchemy import event

    uow_factory = SqlUnitOfWorkFactory(engine)
    statements: list[str] = []

    def _capture(_conn, _cursor, statement, *_args):
        if statement.startswith("UPDATE todos"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", _capture)
    try:
        with uow_factory() as uow:
            current = uow.todos.get(todo.id, todo.user_id)
            change(current)
            uow.todos.save(current)
            uow.commit()
    finally:
        event.remove(engine, "before_cursor_execute", _capture)
    return statements


def _reminded(uow_factory, **kwargs):
    from app.domain.models import ReminderState

    todo = Todo(
        "t1",
        "alice",
        "보고서",
        TodoStatus.OPEN,
        None,
        NOW,
        remind_at=datetime(2026, 12, 14, 0, 0, tzinfo=UTC),
        reminder_state=ReminderState.SCHEDULED,
        reminder_conversation_id="c1",
        **kwargs,
    )
    with uow_factory() as uow:
        uow.todos.add(todo)
        uow.commit()
    return todo


def test_reminder_fields_round_trip(uow_factory):
    from app.domain.models import ReminderState

    _reminded(uow_factory, reminder_fired_at=datetime(2026, 12, 14, 0, 1, tzinfo=UTC))
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert found.remind_at == datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    assert found.remind_at.tzinfo is not None
    assert found.reminder_state is ReminderState.SCHEDULED
    assert found.reminder_conversation_id == "c1"
    assert found.reminder_fired_at == datetime(2026, 12, 14, 0, 1, tzinfo=UTC)


def test_todo_without_reminder_reads_all_none(uow_factory):
    from app.domain.models import REMINDER_FIELDS

    _add(uow_factory, "t1", "alice")
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert all(getattr(found, name) is None for name in REMINDER_FIELDS)


def test_changing_only_remind_at_writes_all_four_reminder_columns(engine):
    uow_factory = SqlUnitOfWorkFactory(engine)
    """SQ-1: 시각만 바꿔도 넷 모두 UPDATE에 들어가 다른 쓰기의 SENT 위에 새 시각만 남지 않는다."""
    todo = _reminded(uow_factory)
    new_at = datetime(2026, 12, 15, 0, 0, tzinfo=UTC)
    (statement,) = _updates(engine, todo, lambda t: setattr(t, "remind_at", new_at))
    for name in ("remind_at", "reminder_state", "reminder_conversation_id", "reminder_fired_at"):
        assert f"{name}=" in statement
    with uow_factory() as uow:
        assert uow.todos.get("t1", "alice").remind_at == new_at


def test_clearing_reminder_writes_all_four_as_null(engine):
    uow_factory = SqlUnitOfWorkFactory(engine)
    from app.domain.models import REMINDER_FIELDS

    todo = _reminded(uow_factory)

    def clear(t):
        for name in REMINDER_FIELDS:
            setattr(t, name, None)

    (statement,) = _updates(engine, todo, clear)
    assert "reminder_fired_at=" in statement
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert all(getattr(found, name) is None for name in REMINDER_FIELDS)


def test_title_only_change_does_not_touch_reminder_columns(engine):
    uow_factory = SqlUnitOfWorkFactory(engine)
    todo = _reminded(uow_factory)
    (statement,) = _updates(engine, todo, lambda t: setattr(t, "title", "새 제목"))
    assert "title=" in statement
    assert "remind" not in statement
