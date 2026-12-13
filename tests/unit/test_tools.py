import json
from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.assistant_tools import TOOL_SPECS, AssistantTools
from app.application.ports import ToolCall
from app.application.todo_service import TodoService


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))
    tools = AssistantTools(TodoService(clock))
    yield SqlUnitOfWorkFactory(engine), tools, clock
    engine.dispose()


def run(env, user, name, args):
    uow_factory, tools, _ = env
    with uow_factory() as uow:
        out = json.loads(tools.execute(uow, user, ToolCall("c", name, args)))
        uow.commit()
    return out


def test_specs_have_no_user_id_input():
    for spec in TOOL_SPECS:
        assert "user_id" not in spec.input_schema.get("properties", {})


@pytest.mark.parametrize(
    ("args", "code"),
    [
        ({"title": "  "}, "INVALID_TITLE"),
        ({}, "INVALID_TITLE"),
        ({"title": 3}, "INVALID_TITLE"),
        ({"title": "가" * 201}, "TITLE_TOO_LONG"),
        ({"title": "x", "due_date": "내일"}, "INVALID_DUE_DATE"),
        ({"title": "x", "due_date": 20261213}, "INVALID_DUE_DATE"),
        # R-8: YYYY-MM-DD만 받는다 (fromisoformat이 받는 다른 ISO 형식은 거른다)
        ({"title": "x", "due_date": "20261213"}, "INVALID_DUE_DATE"),
        ({"title": "x", "due_date": "2026-W50-1"}, "INVALID_DUE_DATE"),
        ({"title": "x", "due_date": "2026-02-30"}, "INVALID_DUE_DATE"),
    ],
)
def test_add_todo_errors(env, args, code):
    assert run(env, "a", "add_todo", args)["error"] == code
    assert run(env, "a", "list_todos", {})["items"] == []


def test_add_list_complete_idempotent(env):
    _, _, clock = env
    added = run(env, "a", "add_todo", {"title": " 책 반납 ", "due_date": "2026-12-15"})["todo"]
    assert added["title"] == "책 반납"
    assert added["status"] == "OPEN"
    assert added["due_date"] == "2026-12-15"

    clock.advance(minutes=5)
    first = run(env, "a", "complete_todo", {"todo_id": added["id"]})["todo"]
    clock.advance(minutes=5)
    second = run(env, "a", "complete_todo", {"todo_id": added["id"]})["todo"]
    assert first["status"] == second["status"] == "DONE"
    assert first["completed_at"] == second["completed_at"]

    assert len(run(env, "a", "list_todos", {"status": "DONE"})["items"]) == 1
    assert run(env, "a", "list_todos", {"status": "OPEN"})["items"] == []
    assert run(env, "a", "list_todos", {"status": "open"})["error"] == "INVALID_STATUS"


def test_tools_are_scoped_to_user(env):
    bob = run(env, "bob", "add_todo", {"title": "bob"})["todo"]
    assert run(env, "alice", "complete_todo", {"todo_id": bob["id"]})["error"] == "TODO_NOT_FOUND"
    assert run(env, "alice", "complete_todo", {"todo_id": None})["error"] == "TODO_NOT_FOUND"
    assert run(env, "alice", "list_todos", {})["items"] == []


def test_unknown_tool_and_bad_args(env):
    assert run(env, "a", "delete_everything", {})["error"] == "UNKNOWN_TOOL"
    uow_factory, tools, _ = env
    with uow_factory() as uow:
        out = json.loads(tools.execute(uow, "a", ToolCall("c", "list_todos", "nope")))  # type: ignore[arg-type]
    assert out == {"items": []}


def test_tool_names_kan13_kan28():
    assert [s.name for s in TOOL_SPECS] == [
        "add_todo",
        "list_todos",
        "complete_todo",
        "update_todo",
        "delete_todo",
        "get_briefing",
        "list_upcoming",
    ]


def test_update_todo_due_only_and_clear(env):
    added = run(env, "a", "add_todo", {"title": "견적서", "due_date": "2026-12-13"})["todo"]
    out = run(env, "a", "update_todo", {"todo_id": added["id"], "due_date": "2026-12-14"})
    assert out["todo"]["due_date"] == "2026-12-14"
    assert out["todo"]["title"] == "견적서"
    cleared = run(env, "a", "update_todo", {"todo_id": added["id"], "due_date": None})
    assert cleared["todo"]["due_date"] is None


@pytest.mark.parametrize(
    ("args", "code"),
    [
        ({}, "NO_CHANGES"),
        ({"title": "x" * 201}, "TITLE_TOO_LONG"),
        ({"title": None}, "INVALID_TITLE"),
        ({"due_date": "내일"}, "INVALID_DUE_DATE"),
    ],
)
def test_update_todo_errors(env, args, code):
    added = run(env, "a", "add_todo", {"title": "t"})["todo"]
    out = run(env, "a", "update_todo", {"todo_id": added["id"], **args})
    assert out["error"] == code
    assert out["message"]


def test_delete_todo_returns_deleted(env):
    added = run(env, "a", "add_todo", {"title": "지울 것"})["todo"]
    out = run(env, "a", "delete_todo", {"todo_id": added["id"]})
    assert out["deleted"]["title"] == "지울 것"
    assert run(env, "a", "list_todos", {})["items"] == []
    again = run(env, "a", "delete_todo", {"todo_id": added["id"]})
    assert again["error"] == "TODO_NOT_FOUND"


def test_update_and_delete_other_users_todo(env):
    bob = run(env, "bob", "add_todo", {"title": "bob"})["todo"]
    assert run(env, "a", "update_todo", {"todo_id": bob["id"], "title": "x"})["error"] == (
        "TODO_NOT_FOUND"
    )
    assert run(env, "a", "delete_todo", {"todo_id": bob["id"]})["error"] == "TODO_NOT_FOUND"
    assert run(env, "bob", "list_todos", {})["items"][0]["title"] == "bob"
