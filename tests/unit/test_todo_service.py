from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.todo_service import TodoService, TodoValidationError
from app.domain.errors import TodoNotFoundError
from app.domain.models import TodoStatus


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 13, 3, 0, tzinfo=UTC))
    yield SqlUnitOfWorkFactory(engine), TodoService(clock), clock
    engine.dispose()


def _add(env, user="alice", title="견적서", due="2026-12-14"):
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        todo = svc.add(uow, user, title, due)
        uow.commit()
    return todo


def _get(env, todo_id, user="alice"):
    uow_factory, _, _ = env
    with uow_factory() as uow:
        return uow.todos.get(todo_id, user)


def test_update_title_only_keeps_due(env):
    todo = _add(env)
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        out = svc.update(uow, "alice", todo.id, title="  새 제목  ")
        uow.commit()
    assert out.title == "새 제목"
    saved = _get(env, todo.id)
    assert saved.title == "새 제목"
    assert saved.due_date == date(2026, 12, 14)


def test_update_due_none_clears(env):
    todo = _add(env)
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        svc.update(uow, "alice", todo.id, due_date=None)
        uow.commit()
    assert _get(env, todo.id).due_date is None
    assert _get(env, todo.id).title == "견적서"


def test_update_done_keeps_status_and_completed_at(env):
    todo = _add(env)
    uow_factory, svc, clock = env
    with uow_factory() as uow:
        done = svc.complete(uow, "alice", todo.id)
        uow.commit()
    clock.advance(seconds=5)
    with uow_factory() as uow:
        svc.update(uow, "alice", todo.id, title="바뀐")
        uow.commit()
    saved = _get(env, todo.id)
    assert saved.status is TodoStatus.DONE
    assert saved.completed_at == done.todo.completed_at
    assert saved.created_at == todo.created_at


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({}, "NO_CHANGES"),
        ({"title": None}, "INVALID_TITLE"),
        ({"title": "   "}, "INVALID_TITLE"),
        ({"title": "x" * 201}, "TITLE_TOO_LONG"),
        ({"due_date": "2026/12/31"}, "INVALID_DUE_DATE"),
        ({"due_date": "2026-02-30"}, "INVALID_DUE_DATE"),
    ],
)
def test_update_validation(env, kwargs, code):
    todo = _add(env)
    uow_factory, svc, _ = env
    with uow_factory() as uow, pytest.raises(TodoValidationError) as exc:
        svc.update(uow, "alice", todo.id, **kwargs)
    assert exc.value.tool_code == code
    assert _get(env, todo.id).title == "견적서"


def test_update_validation_before_lookup(env):
    uow_factory, svc, _ = env
    with uow_factory() as uow, pytest.raises(TodoValidationError):
        svc.update(uow, "alice", "missing", title="")


@pytest.mark.parametrize("todo_id", ["missing", None, 123])
def test_update_and_delete_not_found(env, todo_id):
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        with pytest.raises(TodoNotFoundError):
            svc.update(uow, "alice", todo_id, title="x")
        with pytest.raises(TodoNotFoundError):
            svc.delete(uow, "alice", todo_id)


def test_other_users_todo_is_not_found(env):
    todo = _add(env, user="bob")
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        with pytest.raises(TodoNotFoundError):
            svc.update(uow, "alice", todo.id, title="x")
        with pytest.raises(TodoNotFoundError):
            svc.delete(uow, "alice", todo.id)
    assert _get(env, todo.id, "bob").title == "견적서"


def test_delete_returns_deleted_and_removes(env):
    todo = _add(env)
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        out = svc.delete(uow, "alice", todo.id)
        uow.commit()
    assert out.title == "견적서"
    assert _get(env, todo.id) is None
    with uow_factory() as uow, pytest.raises(TodoNotFoundError):
        svc.delete(uow, "alice", todo.id)
