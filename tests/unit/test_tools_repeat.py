"""도구의 반복 인자·결과 (KAN-28 spec 4.1, 4.4, 3.3 오류 코드). 오늘 = 2026-12-12(토) KST."""

from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application import system_prompt
from app.application.todo_service import TodoService
from app.application.tools.todo_tools import repeat_to_dict
from app.domain.models import Repeat, RepeatKind, Weekday
from tests.unit.tool_helpers import ToolRunner, make_executor, tool_specs

MON_THU = {"kind": "WEEKLY", "weekdays": ["THU", "MON"]}


@pytest.fixture
def run():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))
    runner = ToolRunner(SqlUnitOfWorkFactory(engine), make_executor(TodoService(clock)), clock)
    yield runner
    engine.dispose()


def _spec(name):
    return next(s for s in tool_specs() if s.name == name)


def test_repeat_to_dict():
    assert repeat_to_dict(None) is None
    assert repeat_to_dict(Repeat(RepeatKind.DAILY)) == {"kind": "DAILY", "weekdays": []}
    weekly = Repeat(RepeatKind.WEEKLY, (Weekday.MON, Weekday.THU))
    assert repeat_to_dict(weekly) == {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}


def test_schemas_offer_repeat():
    add = _spec("add_todo").input_schema["properties"]["repeat"]
    assert add["properties"]["kind"]["enum"] == ["DAILY", "WEEKLY"]
    assert add["properties"]["weekdays"]["maxItems"] == 7
    assert add["required"] == ["kind"]
    update = _spec("update_todo").input_schema["properties"]["repeat"]
    assert {"type": "null"} in update["anyOf"]
    assert "repeat에 null" in _spec("update_todo").description
    assert "repeat" in _spec("add_todo").description
    assert "다음 회차" in _spec("complete_todo").description


def test_add_weekly_without_due_gets_first_matching_day(run):
    todo = run("a", "add_todo", {"title": "주간 보고", "repeat": MON_THU})["todo"]
    assert todo["due_date"] == "2026-12-14"
    assert todo["repeat"] == {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}
    assert run("a", "list_todos", {})["items"][0]["repeat"] == todo["repeat"]


def test_complete_returns_next_and_is_idempotent(run):
    todo = run("a", "add_todo", {"title": "주간 보고", "repeat": MON_THU})["todo"]
    done = run("a", "complete_todo", {"todo_id": todo["id"]})
    assert done["todo"]["status"] == "DONE"
    assert done["next"]["due_date"] == "2026-12-17"
    assert done["next"]["title"] == "주간 보고"
    assert done["next"]["repeat"] == todo["repeat"]
    again = run("a", "complete_todo", {"todo_id": todo["id"]})
    assert again["next"] is None
    assert len(run("a", "list_todos", {"status": "OPEN"})["items"]) == 1


def test_complete_plain_todo_has_null_next(run):
    todo = run("a", "add_todo", {"title": "우유"})["todo"]
    assert run("a", "complete_todo", {"todo_id": todo["id"]})["next"] is None


@pytest.mark.parametrize(
    ("args", "code"),
    [
        ({"repeat": {"kind": "WEEKLY"}}, "INVALID_REPEAT"),
        ({"repeat": {"kind": "WEEKLY", "weekdays": []}}, "INVALID_REPEAT"),
        ({"repeat": {"kind": "MONTHLY"}}, "INVALID_REPEAT"),
        ({"repeat": {"kind": "DAILY", "weekdays": ["MON"]}}, "INVALID_REPEAT"),
        ({"repeat": "DAILY"}, "INVALID_REPEAT"),
        (
            {"repeat": {"kind": "WEEKLY", "weekdays": ["MON"]}, "due_date": "2026-12-15"},
            "DUE_DATE_NOT_IN_REPEAT",
        ),
    ],
)
def test_add_repeat_errors(run, args, code):
    out = run("a", "add_todo", {"title": "x", **args})
    assert out["error"] == code
    assert out["message"]
    assert run("a", "list_todos", {})["items"] == []


def test_update_repeat_off_and_errors(run):
    todo = run("a", "add_todo", {"title": "운동", "repeat": {"kind": "DAILY"}})["todo"]
    assert todo["due_date"] == "2026-12-12"
    bad = run("a", "update_todo", {"todo_id": todo["id"], "due_date": None})
    assert bad["error"] == "REPEAT_NEEDS_DUE_DATE"
    bad = run("a", "update_todo", {"todo_id": todo["id"], "repeat": {"kind": "WEEKLY"}})
    assert bad["error"] == "INVALID_REPEAT"
    off = run("a", "update_todo", {"todo_id": todo["id"], "repeat": None})["todo"]
    assert off["repeat"] is None
    assert off["due_date"] == "2026-12-12"
    assert run("a", "complete_todo", {"todo_id": todo["id"]})["next"] is None
    done = run("a", "update_todo", {"todo_id": todo["id"], "repeat": {"kind": "DAILY"}})
    assert done["error"] == "REPEAT_ON_DONE"


def test_update_rule_only_moves_due(run):
    todo = run("a", "add_todo", {"title": "청소", "due_date": "2026-12-15"})["todo"]
    moved = run("a", "update_todo", {"todo_id": todo["id"], "repeat": MON_THU})["todo"]
    assert moved["due_date"] == "2026-12-14"  # W-3: 오늘 이후 첫 맞는 날
    bad = run("a", "update_todo", {"todo_id": todo["id"], "due_date": "2026-12-16"})
    assert bad["error"] == "DUE_DATE_NOT_IN_REPEAT"


def test_system_prompt_has_repeat_lines():
    text = system_prompt.build(datetime(2026, 12, 12).date()).text()
    assert "add_todo의 repeat로 만들어" in text
    assert "다른 반복(매월, 격주 등)은 아직 안 된다고 알려" in text
    assert "반복 할 일을 완료했으면 다음 회차의 마감일을 알려" in text
