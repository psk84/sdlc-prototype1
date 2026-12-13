from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.ports import ToolCall
from app.application.todo_service import TodoService
from tests.unit.tool_helpers import ToolRunner, make_executor, tool_specs


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))
    runner = ToolRunner(SqlUnitOfWorkFactory(engine), make_executor(TodoService(clock)), clock)
    yield runner, clock
    engine.dispose()


def run(env, user, name, args):
    return env[0](user, name, args)


def test_specs_have_no_user_id_input():
    for spec in tool_specs():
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
    _, clock = env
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
    out = env[0].raw("a", ToolCall("c", "list_todos", "nope"))  # type: ignore[arg-type]
    assert out == {"items": [], "truncated": False, "total": 0}


def test_tool_names_kan13_kan28():
    assert [s.name for s in tool_specs()] == [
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


# ---- 결과 상한 (KAN-23 spec 5.1, DH-7, H-14) ----


def _seed_todos(env, count):
    _, clock = env
    for i in range(count):
        run(env, "a", "add_todo", {"title": f"할 일 {i}"})
        clock.advance(seconds=1)


def test_h14_list_todos_caps_at_fifty(env):
    _seed_todos(env, 51)
    out = run(env, "a", "list_todos", {})
    assert len(out["items"]) == 50
    assert out["items"][0]["title"] == "할 일 0"  # 앞 50개 (만든 순)
    assert out["truncated"] is True
    assert out["total"] == 51


def test_h14_list_todos_fifty_is_not_truncated(env):
    _seed_todos(env, 50)
    out = run(env, "a", "list_todos", {})
    assert (len(out["items"]), out["truncated"], out["total"]) == (50, False, 50)


def test_result_cap_comes_from_setting():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))
    small = ToolRunner(
        SqlUnitOfWorkFactory(engine), make_executor(TodoService(clock), cap=2), clock
    )
    for title in ("a", "b", "c"):
        small("u", "add_todo", {"title": title, "due_date": "2026-12-13"})
    for name in ("list_todos", "list_upcoming"):
        out = small("u", name, {})
        assert (len(out["items"]), out["truncated"], out["total"]) == (2, True, 3)
    engine.dispose()
