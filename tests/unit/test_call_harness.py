"""통화 도구의 하네스 규칙 (KAN-56 spec 4.2·4.3, POL-55·56·62, 9a 리뷰 S-1)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.call_rules import CALL_APPROVAL_TTL, reject
from app.application.call_service import CallCard
from app.application.harness.activity import ActivityLog, ActivityRecorder
from app.application.harness.approvals import ApprovalDraft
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
from app.domain.models import CallMode, CallPurpose, CallStatus, ShareItem

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
CARD = CallCard(
    call_id="call-1",
    number="01012345678",
    callee_name="정비소",
    purpose=CallPurpose.INQUIRY,
    task="수리 끝났는지 묻기",
    share=(ShareItem("차량 번호", "12가 3456"),),
    caller_name="박서준",
    expected_minutes=3,
)
GATE = PolicyGate({"call": Decision.ASK, "asked": Decision.ASK})


def _call_def(preview=None, run=None, **kw) -> ToolDefinition:
    return ToolDefinition(
        name="call",
        description="call",
        input_schema={"type": "object", "properties": {}},
        risk=Risk.IRREVERSIBLE,
        run=run or (lambda ctx, args: {"ran": True}),
        preview=preview or (lambda ctx, args: {"call": CARD}),
        user_turn_only=True,
        **kw,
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


def _executor(defs, gate=GATE) -> RegistryExecutor:
    return RegistryExecutor(ToolRegistry(defs), gate, ActivityRecorder(), FixedClock(NOW))


def _run(executor, ctx, args=None) -> dict:
    return json.loads(executor.execute(ToolCall("c1", "call", args or {}), ctx))


# ---- 규칙 0, 규칙 4 (spec 4.2) ----


def test_rule_0_unattended_turn_denies_user_turn_only_tool():
    assert GATE.decide(_call_def(), _ctx(origin=TurnOrigin.UNATTENDED)) is Decision.DENY
    assert GATE.decide(_call_def(), _ctx()) is Decision.ASK


def test_rule_0_comes_before_unattended_write_rule_even_for_allow_base():
    gate = PolicyGate({"call": Decision.ALLOW})
    assert gate.decide(_call_def(), _ctx(origin=TurnOrigin.UNATTENDED)) is Decision.DENY


def test_rule_4_conversation_grant_does_not_apply_to_calls():
    grants = frozenset({"call", "asked"})
    assert GATE.decide(_call_def(), _ctx(grants=grants)) is Decision.ASK
    asked = ToolDefinition("asked", "a", {}, Risk.IRREVERSIBLE, lambda c, a: {})
    assert GATE.decide(asked, _ctx(grants=grants)) is Decision.GRANTED  # 다른 도구는 그대로


def test_unattended_call_is_denied_without_preview_or_draft(uow_factory):
    seen = []
    definition = _call_def(preview=lambda c, a: seen.append(a) or {"call": CARD})
    ctx = _ctx(uow_factory, origin=TurnOrigin.UNATTENDED, activity=ActivityLog("req"))
    out = _run(_executor([definition]), ctx, {"phone_number": "010-1234-5678"})
    assert out["error"] == "TOOL_DENIED"
    assert seen == [] and ctx.approvals == []
    (record,) = ctx.activity.records
    assert (record.decision, record.result_code) == ("DENY", "TOOL_DENIED")


# ---- 미리 보기와 초안 (spec 4.3) ----


def test_call_ask_makes_short_draft_with_card(uow_factory):
    ran = []
    definition = _call_def(run=lambda c, a: ran.append(a) or {})
    ctx = _ctx(uow_factory, activity=ActivityLog("req"))
    args = {"phone_number": "010-1234-5678", "callee_name": "정비소", "caller_id": "02-000-0000"}
    out = _run(_executor([definition]), ctx, args)

    assert ran == []
    assert out["approval_required"] is True and out["kind"] == "CALL"
    assert out["title"] == "정비소"
    assert "01012345678" not in json.dumps(out) and "1234" not in json.dumps(out)
    (draft,) = ctx.approvals
    assert draft.id == out["approval_id"]
    assert draft.tool_input == {"call_id": "call-1"}  # 번호 없음 (POL-62)
    assert (draft.target_todo_id, draft.target_title) == (None, "정비소")
    assert draft.ttl == CALL_APPROVAL_TTL == timedelta(minutes=30)
    assert draft.call == CARD
    (record,) = ctx.activity.records
    assert record.decision == "ASK"
    assert record.result_code == "APPROVAL_PENDING"
    assert record.target_title == "정비소" and record.target_todo_id is None


def test_call_rejected_in_preview_becomes_tool_result_not_http_error(uow_factory):
    """9a 리뷰 S-1: CallRejectedError(InvalidRequestError, 400)는 도구 결과 코드가 된다."""

    def preview(ctx, args):
        raise reject("CALL_EMERGENCY_NUMBER")

    ctx = _ctx(uow_factory, activity=ActivityLog("req"))
    out = _run(_executor([_call_def(preview=preview)]), ctx, {"phone_number": "112"})
    assert out == {
        "error": "CALL_EMERGENCY_NUMBER",
        "message": "긴급·특수번호(112, 119 등)에는 비서가 전화를 걸 수 없어요. "
        "급한 일이면 직접 전화해 주세요.",
    }
    assert ctx.approvals == []
    (record,) = ctx.activity.records
    assert (record.decision, record.result_code) == ("ASK", "CALL_EMERGENCY_NUMBER")


def test_call_rejected_in_run_becomes_tool_result(uow_factory):
    def run(ctx, args):
        raise reject("CALLING_DISABLED")

    executor = _executor([_call_def(run=run)], PolicyGate({"call": Decision.ALLOW}))
    out = _run(executor, _ctx(uow_factory))
    assert out["error"] == "CALLING_DISABLED"


def test_pending_limit_still_comes_first(uow_factory):
    seen = []
    definition = _call_def(preview=lambda c, a: seen.append(a) or {"call": CARD})
    executor = RegistryExecutor(
        ToolRegistry([definition]), GATE, ActivityRecorder(), FixedClock(NOW), pending_max=1
    )
    out = _run(executor, _ctx(uow_factory, pending_count=1))
    assert out["error"] == "APPROVAL_LIMIT" and seen == []


# ---- 초안 만료와 통화 행 (spec 4.3의 5, 4.4) ----


def test_draft_ttl_overrides_default_ttl():
    default = timedelta(hours=24)
    call = ApprovalDraft("a1", "r1", "call", {"call_id": "c"}, ttl=CALL_APPROVAL_TTL, call=CARD)
    other = ApprovalDraft("a2", "r2", "asked", {"todo_id": "t"})
    assert call.to_approval("alice", "conv", NOW, default).expires_at == NOW + timedelta(minutes=30)
    assert other.to_approval("alice", "conv", NOW, default).expires_at == NOW + default


def test_card_to_call_is_requested_practice_call():
    call = CARD.to_call("alice", "conv", "appr-1", NOW)
    assert (call.id, call.user_id, call.conversation_id, call.approval_id) == (
        "call-1",
        "alice",
        "conv",
        "appr-1",
    )
    assert call.status is CallStatus.REQUESTED and call.mode is CallMode.PRACTICE
    assert call.callee_number == "01012345678" and call.created_at == NOW
    assert call.placed_at is None and call.share == CARD.share


def test_staged_unit_of_work_refuses_calls(uow_factory):
    with pytest.raises(RuntimeError, match="calls"):
        _ = StagedUnitOfWork(uow_factory).calls
