"""도구 레지스트리와 실행기 (KAN-23 spec 5.1·5.4)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.call_service import CallService
from app.application.harness.activity import ActivityRecorder
from app.application.harness.loop import ToolContext
from app.application.harness.policy import DECISIONS, PolicyGate
from app.application.harness.registry import (
    Decision,
    RegistryExecutor,
    Risk,
    ToolDefinition,
    ToolRegistry,
    cap_items,
)
from app.application.harness.staging import StagedUnitOfWork
from app.application.ports import ToolCall
from app.application.todo_service import TodoService
from app.application.tools import call_tools, todo_tools

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def _definition(name: str, risk: Risk = Risk.READ, run=None, **kw) -> ToolDefinition:
    return ToolDefinition(
        name=name,
        description=f"{name} 설명",
        input_schema={"type": "object", "properties": {}},
        risk=risk,
        run=run or (lambda ctx, args: {"ok": True}),
        **kw,
    )


def _executor(defs, gate, cap: int = 50) -> RegistryExecutor:
    return RegistryExecutor(ToolRegistry(defs), gate, ActivityRecorder(), FixedClock(NOW), cap)


def _allow(*names: str) -> PolicyGate:
    return PolicyGate({n: Decision.ALLOW for n in names})


@pytest.fixture
def uow_factory():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _ctx(uow_factory) -> ToolContext:
    return ToolContext("alice", "conv", StagedUnitOfWork(uow_factory), date(2026, 12, 12))


def test_duplicate_names_are_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        ToolRegistry([_definition("a"), _definition("a")])


def test_get_and_specs_keep_registration_order():
    registry = ToolRegistry([_definition("b"), _definition("a")])
    assert registry.get("a").name == "a"
    assert registry.get("zzz") is None
    specs = registry.specs()
    assert [s.name for s in specs] == ["b", "a"]
    assert specs[0].description == "b 설명"


def test_todo_tool_risks_match_policy_table():
    # spec 5.2 등급표 (DH-2), KAN-28 도구는 READ
    defs = {d.name: d.risk for d in todo_tools.definitions(TodoService(FixedClock(NOW)))}
    assert defs == {
        "add_todo": Risk.WRITE,
        "list_todos": Risk.READ,
        "complete_todo": Risk.WRITE,
        "update_todo": Risk.WRITE,
        "delete_todo": Risk.IRREVERSIBLE,
        "get_briefing": Risk.READ,
        "list_upcoming": Risk.READ,
    }


def test_unexpected_exception_propagates_and_closes_group(uow_factory):
    def boom(ctx, args):
        raise RuntimeError("boom")

    executor = _executor([_definition("boom", run=boom)], _allow("boom"))
    ctx = _ctx(uow_factory)
    with pytest.raises(RuntimeError):
        executor.execute(ToolCall("c1", "boom", {}), ctx)
    assert ctx.uow.staged._group is None  # 묶음이 닫혔다


def test_non_dict_arguments_become_empty(uow_factory):
    seen = {}

    def capture(ctx, args):
        seen.update(args=args)
        return {}

    executor = _executor([_definition("t", run=capture)], _allow("t"))
    out = executor.execute(ToolCall("c1", "t", "nope"), _ctx(uow_factory))  # type: ignore[arg-type]
    assert json.loads(out) == {}
    assert seen["args"] == {}


# ---- 정책 판단 (spec 5.2, POL-37, H-13) ----


def test_policy_table_covers_every_registered_todo_tool(uow_factory):
    gate = PolicyGate()
    ctx = _ctx(uow_factory)
    for definition in todo_tools.definitions(TodoService(FixedClock(NOW))):
        expected = Decision.ASK if definition.name == "delete_todo" else Decision.ALLOW
        assert gate.decide(definition, ctx) is expected  # KAN-36 Q-15: 삭제만 묻기
    # 기대 바뀜 (KAN-56 spec 16.1): 표 = 할 일 도구 ∪ 통화 도구
    calls = CallService(uow_factory, FixedClock(NOW), False, PracticeTelephony())
    names = {d.name for d in todo_tools.definitions(TodoService(FixedClock(NOW)))}
    assert set(DECISIONS) == names | {d.name for d in call_tools.definitions(calls)}


def test_unknown_and_unlisted_tools_are_denied():
    gate = PolicyGate()
    assert gate.decide(None, None) is Decision.DENY  # type: ignore[arg-type]
    assert gate.decide(_definition("new_tool"), None) is Decision.DENY  # type: ignore[arg-type]


def test_h13_unknown_tool_keeps_code(uow_factory):
    executor = _executor([_definition("t")], PolicyGate())
    out = json.loads(executor.execute(ToolCall("c1", "delete_everything", {}), _ctx(uow_factory)))
    assert out == {"error": "UNKNOWN_TOOL", "message": "알 수 없는 도구예요."}


@pytest.mark.parametrize("decision", [Decision.DENY, Decision.ASK])
def test_h13_denied_or_ask_tool_is_not_run(uow_factory, decision):
    calls = []

    def run(ctx, args):
        calls.append(args)
        return {}

    gate = PolicyGate({"list_todos": decision})  # 판단표를 바꾼 게이트
    executor = _executor([_definition("list_todos", run=run)], gate)
    ctx = _ctx(uow_factory)
    out = json.loads(executor.execute(ToolCall("c1", "list_todos", {}), ctx))
    if decision is Decision.DENY:
        assert out["error"] == "TOOL_DENIED"
    else:  # 묻기는 실행하지 않고 승인 요청 초안을 만든다 (KAN-36 spec 4.3)
        assert out["approval_required"] is True
        assert [d.id for d in ctx.approvals] == [out["approval_id"]]
    assert out["message"]
    assert calls == []
    assert ctx.uow.groups == []


# ---- 결과 상한 (spec 5.1, DH-7) ----


def test_cap_items_leaves_non_lists_alone():
    assert cap_items({"todo": {"id": "x"}}, 1) == {"todo": {"id": "x"}}
    assert cap_items({"error": "X", "message": "m"}, 1) == {"error": "X", "message": "m"}
    assert cap_items({"items": "nope"}, 1) == {"items": "nope"}


def test_tool_cap_wins_over_default(uow_factory):
    items = {"items": list(range(5)), "extra": 1}
    defs = [
        _definition("own", run=lambda c, a: dict(items), result_cap=2),
        _definition("plain", run=lambda c, a: dict(items)),
    ]
    executor = _executor(defs, _allow("own", "plain"), cap=3)
    own = json.loads(executor.execute(ToolCall("c1", "own", {}), _ctx(uow_factory)))
    plain = json.loads(executor.execute(ToolCall("c2", "plain", {}), _ctx(uow_factory)))
    assert own == {"items": [0, 1], "extra": 1, "truncated": True, "total": 5}
    assert plain == {"items": [0, 1, 2], "extra": 1, "truncated": True, "total": 5}


def test_tool_result_cap_setting():
    from pydantic import ValidationError

    from app.config import Settings

    assert Settings(_env_file=None).tool_result_cap == 50
    assert Settings(_env_file=None, tool_result_cap=10).tool_result_cap == 10
    with pytest.raises(ValidationError):
        Settings(_env_file=None, tool_result_cap=0)


def test_activity_retention_setting():
    from pydantic import ValidationError

    from app.config import Settings

    assert Settings(_env_file=None).activity_retention_days == 90
    with pytest.raises(ValidationError):
        Settings(_env_file=None, activity_retention_days=0)
