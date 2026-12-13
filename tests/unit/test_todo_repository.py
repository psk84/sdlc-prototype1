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
