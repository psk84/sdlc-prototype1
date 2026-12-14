"""도구의 알림 인자·결과 (KAN-47 spec 4.1·4.2·4.3). 지금 = 2026-12-12 12:00 KST."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.ports import ToolCall
from app.application.todo_service import TodoService
from app.application.tools.todo_tools import todo_to_dict
from app.domain.models import ReminderState, Todo, TodoStatus
from tests.unit.tool_helpers import ToolRunner, make_executor, tool_specs

AT = "2026-12-13T09:00:00+09:00"


@pytest.fixture
def run():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))
    runner = ToolRunner(SqlUnitOfWorkFactory(engine), make_executor(TodoService(clock, 2)), clock)
    yield runner
    engine.dispose()


def _stored(run, todo_id, user="alice"):
    with run.uow_factory() as uow:
        return uow.todos.get(todo_id, user)


def _spec(name):
    return next(s for s in tool_specs() if s.name == name)


def test_schemas_and_descriptions():
    add = _spec("add_todo")
    update = _spec("update_todo")
    minutes = {
        "type": "integer",
        "minimum": 1,
        "maximum": 525600,
        "description": (
            "지금부터 몇 분 뒤에 알릴지. '30분 뒤'처럼 말하면 이것을 쓴다. "
            "remind_at과 함께 쓰지 않는다"
        ),
    }
    assert add.input_schema["properties"]["remind_at"] == {
        "type": "string",
        "description": (
            "알림 시각. 한국 시간이면 2026-12-15T09:00:00+09:00처럼 +09:00을 붙인다. 없으면 생략"
        ),
    }
    assert update.input_schema["properties"]["remind_at"] == {
        "type": ["string", "null"],
        "description": "새 알림 시각(형식은 위와 같음). 알림을 끄려면 null",
    }
    assert add.input_schema["properties"]["remind_in_minutes"] == minutes
    assert update.input_schema["properties"]["remind_in_minutes"] == minutes
    assert add.input_schema["required"] == ["title"]
    assert update.input_schema["required"] == ["todo_id"]
    for spec in (add, update):
        assert spec.description.endswith(" 알림 시각을 정하거나 끌 수 있다.")
    assert {s.name for s in tool_specs()} == {
        "add_todo",
        "list_todos",
        "complete_todo",
        "update_todo",
        "delete_todo",
        "get_briefing",
        "list_upcoming",
    }


def test_todo_to_dict_has_kst_remind_at_and_state_only():
    todo = Todo(
        "t1",
        "alice",
        "보고서",
        TodoStatus.OPEN,
        None,
        datetime(2026, 12, 12, 3, 0, tzinfo=UTC),
        remind_at=datetime(2026, 12, 15, 0, 0, tzinfo=UTC),
        reminder_state=ReminderState.SCHEDULED,
        reminder_conversation_id="c1",
        reminder_fired_at=None,
    )
    out = todo_to_dict(todo)
    assert out["remind_at"] == "2026-12-15T09:00:00+09:00"
    assert out["reminder_state"] == "SCHEDULED"
    assert "reminder_conversation_id" not in out and "reminder_fired_at" not in out
    plain = todo_to_dict(Todo("t2", "alice", "a", TodoStatus.OPEN, None, todo.created_at))
    assert (plain["remind_at"], plain["reminder_state"]) == (None, None)


def test_add_todo_with_remind_at_keeps_conversation(run):
    out = run.raw(
        "alice", ToolCall("c", "add_todo", {"title": "보고서", "remind_at": AT}), "conv-7"
    )
    assert out["todo"]["remind_at"] == AT
    assert out["todo"]["reminder_state"] == "SCHEDULED"
    stored = _stored(run, out["todo"]["id"])
    assert stored.remind_at == datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
    assert stored.reminder_conversation_id == "conv-7"


def test_add_todo_with_minutes(run):
    out = run("alice", "add_todo", {"title": "물 마시기", "remind_in_minutes": 30})
    assert out["todo"]["remind_at"] == "2026-12-12T12:30:00+09:00"


def test_update_todo_sets_and_clears(run):
    todo_id = run("alice", "add_todo", {"title": "보고서"})["todo"]["id"]
    out = run.raw(
        "alice", ToolCall("c", "update_todo", {"todo_id": todo_id, "remind_at": AT}), "conv-2"
    )
    assert (out["todo"]["remind_at"], out["todo"]["reminder_state"]) == (AT, "SCHEDULED")
    assert _stored(run, todo_id).reminder_conversation_id == "conv-2"
    cleared = run("alice", "update_todo", {"todo_id": todo_id, "remind_at": None})
    assert (cleared["todo"]["remind_at"], cleared["todo"]["reminder_state"]) == (None, None)
    assert _stored(run, todo_id).reminder_state is None


def test_null_minutes_alone_is_no_changes(run):
    todo_id = run("alice", "add_todo", {"title": "보고서"})["todo"]["id"]
    out = run("alice", "update_todo", {"todo_id": todo_id, "remind_in_minutes": None})
    assert out["error"] == "NO_CHANGES"


def test_past_time_is_error_with_now_and_nothing_changes(run):
    todo_id = run("alice", "add_todo", {"title": "보고서"})["todo"]["id"]
    out = run(
        "alice", "update_todo", {"todo_id": todo_id, "remind_at": "2026-12-12T11:59:00+09:00"}
    )
    assert out == {
        "error": "REMIND_AT_IN_PAST",
        "message": "지금(2026-12-12 12:00)보다 늦은 시각으로 정해 주세요.",
    }
    assert _stored(run, todo_id).remind_at is None


@pytest.mark.parametrize(
    ("args", "code"),
    [
        ({"remind_at": AT, "remind_in_minutes": 5}, "REMIND_BOTH_GIVEN"),
        ({"remind_at": "2026-12-13 09:00"}, "INVALID_REMIND_AT"),
        ({"remind_in_minutes": 0}, "INVALID_REMIND_IN"),
        ({"remind_at": "2028-01-01T09:00:00+09:00"}, "REMIND_AT_TOO_FAR"),
    ],
)
def test_add_todo_errors_add_nothing(run, args, code):
    out = run("alice", "add_todo", {"title": "보고서", **args})
    assert out["error"] == code
    assert run("alice", "list_todos")["items"] == []


def test_limit_and_done_errors(run):
    first = run("alice", "add_todo", {"title": "하나", "remind_in_minutes": 10})["todo"]["id"]
    run("alice", "add_todo", {"title": "둘", "remind_in_minutes": 20})
    third = run("alice", "add_todo", {"title": "셋"})["todo"]["id"]
    assert run("alice", "update_todo", {"todo_id": third, "remind_at": AT})["error"] == (
        "REMINDER_LIMIT"
    )
    done = run("alice", "complete_todo", {"todo_id": first})
    assert done["todo"]["reminder_state"] == "CANCELLED"
    assert done["todo"]["remind_at"] == "2026-12-12T12:10:00+09:00"
    assert run("alice", "update_todo", {"todo_id": first, "remind_at": AT})["error"] == (
        "REMINDER_ON_DONE"
    )
    assert (
        run("alice", "update_todo", {"todo_id": third, "remind_at": AT})["todo"]["reminder_state"]
        == "SCHEDULED"
    )


def test_complete_todo_next_carries_reminder(run):
    run.clock.set(datetime(2026, 12, 13, 1, 0, tzinfo=UTC))  # 12-13(일)
    todo_id = run(
        "alice",
        "add_todo",
        {
            "title": "주간 보고",
            "due_date": "2026-12-14",
            "repeat": {"kind": "WEEKLY", "weekdays": ["MON"]},
            "remind_at": "2026-12-13T18:00:00+09:00",
        },
    )["todo"]["id"]
    out = run("alice", "complete_todo", {"todo_id": todo_id})
    assert out["todo"]["reminder_state"] == "CANCELLED"
    assert out["next"]["due_date"] == "2026-12-21"
    assert out["next"]["remind_at"] == "2026-12-20T18:00:00+09:00"
    assert out["next"]["reminder_state"] == "SCHEDULED"
