"""판단 2차와 실행기의 묻기 처리 (KAN-36 spec 4.2·4.3, POL-42·43·45)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.harness.activity import ActivityLog, ActivityRecorder
from app.application.harness.approvals import TOOL_INPUT_MAX
from app.application.harness.loop import ToolContext, TurnOrigin
from app.application.harness.policy import PolicyGate
from app.application.harness.registry import (
    Decision,
    RegistryExecutor,
    Risk,
    ToolDefinition,
    ToolRegistry,
)
from app.application.harness.staging import StagedUnitOfWork
from app.application.ports import ToolCall
from app.domain.errors import TodoNotFoundError

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def _def(name: str, risk: Risk, **kw) -> ToolDefinition:
    return ToolDefinition(
        name=name,
        description=name,
        input_schema={"type": "object", "properties": {}},
        risk=risk,
        run=kw.pop("run", lambda ctx, args: {"ok": True}),
        **kw,
    )


READ = _def("read", Risk.READ)
WRITE = _def("write", Risk.WRITE)
IRREV = _def("irrev", Risk.IRREVERSIBLE)
ASKED = _def("asked", Risk.IRREVERSIBLE)
BLOCKED = _def("blocked", Risk.WRITE)
GATE = PolicyGate(
    {
        "read": Decision.ALLOW,
        "write": Decision.ALLOW,
        "irrev": Decision.ALLOW,
        "asked": Decision.ASK,
        "blocked": Decision.DENY,
    }
)


@pytest.fixture
def uow_factory():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _ctx(uow_factory=None, **kw) -> ToolContext:
    uow = StagedUnitOfWork(uow_factory) if uow_factory else None
    return ToolContext("alice", "conv", uow, date(2026, 12, 12), **kw)  # type: ignore[arg-type]


# ---- 판단 순서 (spec 4.2) ----


def test_order_1_unknown_or_unlisted_tool_is_denied():
    assert GATE.decide(None, _ctx()) is Decision.DENY
    assert GATE.decide(_def("other", Risk.READ), _ctx()) is Decision.DENY


@pytest.mark.parametrize("definition", [WRITE, IRREV, ASKED])
def test_order_2_unattended_write_asks(definition):
    assert GATE.decide(definition, _ctx(origin=TurnOrigin.UNATTENDED)) is Decision.ASK


def test_order_2_unattended_read_runs_and_deny_stays_deny():
    assert GATE.decide(READ, _ctx(origin=TurnOrigin.UNATTENDED)) is Decision.ALLOW
    # 거절 도구는 묻기로 풀어 주지 않는다 (Dev 해석: 순서 2는 기본 판단이 거절이 아닐 때만)
    assert GATE.decide(BLOCKED, _ctx(origin=TurnOrigin.UNATTENDED)) is Decision.DENY


def test_order_3_tainted_write_asks_read_runs():
    assert GATE.decide(WRITE, _ctx(tainted=True)) is Decision.ASK
    assert GATE.decide(IRREV, _ctx(tainted=True)) is Decision.ASK
    assert GATE.decide(READ, _ctx(tainted=True)) is Decision.ALLOW


def test_order_4_conversation_grant():
    grants = frozenset({"asked"})
    assert GATE.decide(ASKED, _ctx(grants=grants)) is Decision.GRANTED
    # W-5 사용자 없는 턴, W-6 오염된 요청에서는 범위 허용을 쓰지 않는다
    assert GATE.decide(ASKED, _ctx(grants=grants, origin=TurnOrigin.UNATTENDED)) is Decision.ASK
    assert GATE.decide(ASKED, _ctx(grants=grants, tainted=True)) is Decision.ASK
    # 다른 도구의 허용은 쓰지 않는다
    assert GATE.decide(ASKED, _ctx(grants=frozenset({"write"}))) is Decision.ASK


def test_order_5_base_decision():
    assert GATE.decide(WRITE, _ctx()) is Decision.ALLOW
    assert GATE.decide(ASKED, _ctx()) is Decision.ASK
    assert GATE.decide(BLOCKED, _ctx()) is Decision.DENY


# ---- 실행기 묻기 처리 (spec 4.3) ----


def _executor(defs, pending_max: int = 20) -> RegistryExecutor:
    return RegistryExecutor(
        ToolRegistry(defs), GATE, ActivityRecorder(), FixedClock(NOW), pending_max=pending_max
    )


def _run(executor, ctx, name="asked", args=None) -> dict:
    return json.loads(executor.execute(ToolCall("c1", name, args or {}), ctx))


def test_ask_makes_draft_and_does_not_run(uow_factory):
    ran = []
    defs = [_def("asked", Risk.IRREVERSIBLE, run=lambda c, a: ran.append(a) or {})]
    ctx = _ctx(uow_factory, activity=ActivityLog("req"))
    out = _run(_executor(defs), ctx, args={"todo_id": "t1"})

    assert out["approval_required"] is True
    assert out["title"] is None
    assert "승인했다고 말하지 마세요" in out["message"]
    (draft,) = ctx.approvals
    (record,) = ctx.activity.records
    assert (draft.id, draft.activity_id, draft.tool_name, draft.tool_input) == (
        out["approval_id"],
        record.id,
        "asked",
        {"todo_id": "t1"},
    )
    assert (record.decision, record.result_code) == ("ASK", "APPROVAL_PENDING")
    assert ran == [] and ctx.uow.groups == []


def test_ask_uses_preview_target(uow_factory):
    todo = {"id": "t1", "title": "보고서"}
    defs = [_def("asked", Risk.IRREVERSIBLE, preview=lambda c, a: {"todo": todo})]
    ctx = _ctx(uow_factory, activity=ActivityLog("req"))
    out = _run(_executor(defs), ctx)
    assert out["title"] == "보고서"
    assert (ctx.approvals[0].target_todo_id, ctx.approvals[0].target_title) == ("t1", "보고서")
    record = ctx.activity.records[0]
    assert (record.target_todo_id, record.target_title) == ("t1", "보고서")


def test_w8_preview_error_makes_no_draft(uow_factory):
    def missing(ctx, args):
        raise TodoNotFoundError()

    defs = [_def("asked", Risk.IRREVERSIBLE, preview=missing)]
    ctx = _ctx(uow_factory, activity=ActivityLog("req"))
    out = _run(_executor(defs), ctx)
    assert out["error"] == "TODO_NOT_FOUND"
    assert ctx.approvals == []
    assert (ctx.activity.records[0].decision, ctx.activity.records[0].result_code) == (
        "ASK",
        "TODO_NOT_FOUND",
    )


def test_limit_counts_saved_and_this_request_drafts(uow_factory):
    defs = [_def("asked", Risk.IRREVERSIBLE)]
    ctx = _ctx(uow_factory, activity=ActivityLog("req"), pending_count=1)
    executor = _executor(defs, pending_max=2)
    assert _run(executor, ctx)["approval_required"] is True  # 저장된 1 + 0 < 2
    out = _run(executor, ctx)  # 저장된 1 + 이번 요청 1 = 2
    assert out["error"] == "APPROVAL_LIMIT"
    assert "승인 영역" in out["message"]
    assert len(ctx.approvals) == 1
    second = ctx.activity.records[1]
    assert (second.decision, second.result_code) == ("DENY", "APPROVAL_LIMIT")


def test_w1_long_input_is_refused(uow_factory):
    ctx = _ctx(uow_factory, activity=ActivityLog("req"))
    out = _run(_executor([_def("asked", Risk.IRREVERSIBLE)]), ctx, args={"x": "a" * TOOL_INPUT_MAX})
    assert out["error"] == "APPROVAL_LIMIT"
    assert ctx.approvals == []
    assert ctx.activity.records[0].decision == "DENY"  # 1번과 같은 거절 (spec 3.3)


def test_w1_length_is_checked_after_preview(uow_factory):
    """spec 4.3 순서: 대상 찾기(2) 다음에 입력 길이(3). 대상이 없으면 TODO_NOT_FOUND가 먼저다."""

    def missing(ctx, args):
        raise TodoNotFoundError()

    defs = [_def("asked", Risk.IRREVERSIBLE, preview=missing)]
    ctx = _ctx(uow_factory, activity=ActivityLog("req"))
    out = _run(_executor(defs), ctx, args={"x": "a" * TOOL_INPUT_MAX})
    assert out["error"] == "TODO_NOT_FOUND"
    assert ctx.approvals == []


def test_granted_runs_and_external_content_taints(uow_factory):
    external = _def("fetch", Risk.READ, external_content=True)
    gate = PolicyGate({"fetch": Decision.ALLOW, "write": Decision.ALLOW})
    executor = RegistryExecutor(ToolRegistry([external, WRITE]), gate, ActivityRecorder(), None)  # type: ignore[arg-type]
    ctx = _ctx(uow_factory)
    assert _run(executor, ctx, "write") == {"ok": True}  # 오염 전에는 바로 실행
    assert ctx.tainted is False
    _run(executor, ctx, "fetch")
    assert ctx.tainted is True
    assert _run(executor, ctx, "write")["approval_required"] is True  # POL-45


def test_execute_approved_skips_policy(uow_factory):
    gate = PolicyGate({"blocked": Decision.DENY})
    executor = RegistryExecutor(ToolRegistry([BLOCKED]), gate, ActivityRecorder(), None)  # type: ignore[arg-type]
    result, group, _ = executor.execute_approved("blocked", {}, _ctx(uow_factory))
    assert result == {"ok": True} and group is not None
    result, group, _ = executor.execute_approved("gone", {}, _ctx(uow_factory))
    assert result["error"] == "UNKNOWN_TOOL" and group is None
