"""도구 get_briefing·list_upcoming (KAN-28 spec 4.2·4.3). 오늘은 2026-12-13 10:00 KST."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.assistant_tools import TOOL_RESULT_ITEMS_MAX, TOOL_SPECS, AssistantTools
from app.application.ports import ToolCall
from app.application.todo_service import TodoService


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 13, 1, 0, tzinfo=UTC))
    tools = AssistantTools(TodoService(clock))
    yield SqlUnitOfWorkFactory(engine), tools, clock
    engine.dispose()


def run(env, name, args=None, user="a"):
    uow_factory, tools, _ = env
    with uow_factory() as uow:
        out = json.loads(tools.execute(uow, user, ToolCall("c", name, args or {})))
        uow.commit()
    return out


def add(env, title, due=None, user="a"):
    todo = run(env, "add_todo", {"title": title, "due_date": due}, user)["todo"]
    env[2].advance(seconds=1)
    return todo


def test_new_tools_take_no_input():
    specs = {s.name: s for s in TOOL_SPECS}
    for name in ("get_briefing", "list_upcoming"):
        assert specs[name].input_schema == {"type": "object", "properties": {}}
        assert specs[name].description


def test_get_briefing_result_shape(env):
    add(env, "지난 일", "2026-12-12")
    add(env, "오늘", "2026-12-13")
    add(env, "다음 주", "2026-12-20")
    add(env, "기한 없음")
    done = add(env, "완료", "2026-12-13")
    run(env, "complete_todo", {"todo_id": done["id"]})

    out = run(env, "get_briefing")
    assert set(out) == {"today", "overdue", "due_today", "rest"}
    assert out["today"] == "2026-12-13"
    assert out["overdue"]["count"] == 1 and out["overdue"]["more"] == 0
    assert out["overdue"]["items"][0]["title"] == "지난 일"
    assert out["overdue"]["items"][0]["repeat"] is None
    assert [t["title"] for t in out["due_today"]["items"]] == ["오늘"]
    assert out["rest"] == {"count": 2}


def test_get_briefing_ignores_arguments(env):
    out = run(env, "get_briefing", {"user_id": "b", "anything": 1})
    assert out["overdue"] == {"count": 0, "items": [], "more": 0}
    assert out["due_today"] == {"count": 0, "items": [], "more": 0}
    assert out["rest"] == {"count": 0}


def test_list_upcoming_result_shape(env):
    add(env, "20일", "2026-12-20")
    add(env, "19일", "2026-12-19")
    add(env, "10일", "2026-12-10")
    add(env, "13일", "2026-12-13")
    add(env, "남의 것", "2026-12-14", user="b")

    out = run(env, "list_upcoming")
    assert out["today"] == "2026-12-13"
    assert out["until"] == "2026-12-19"
    assert [t["due_date"] for t in out["items"]] == ["2026-12-10", "2026-12-13", "2026-12-19"]
    assert out["truncated"] is False
    assert out["total"] == 3


def test_list_upcoming_caps_at_fifty(env):
    for i in range(TOOL_RESULT_ITEMS_MAX + 2):
        add(env, f"할 일 {i}", "2026-12-15")
    out = run(env, "list_upcoming")
    assert len(out["items"]) == TOOL_RESULT_ITEMS_MAX == 50
    assert out["items"][0]["title"] == "할 일 0"  # 같은 기한은 먼저 만든 순
    assert out["truncated"] is True
    assert out["total"] == 52


def test_list_upcoming_exactly_fifty_is_not_truncated(env):
    for i in range(TOOL_RESULT_ITEMS_MAX):
        add(env, f"할 일 {i}", "2026-12-15")
    out = run(env, "list_upcoming")
    assert (len(out["items"]), out["truncated"], out["total"]) == (50, False, 50)
