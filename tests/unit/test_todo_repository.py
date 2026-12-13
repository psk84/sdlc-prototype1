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
