"""통화 도구 정의 (KAN-56 spec 4.1·4.2, AC27-9 스키마)."""

from __future__ import annotations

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
from app.application.harness.registry import Decision, RegistryExecutor, Risk, ToolRegistry
from app.application.harness.staging import StagedUnitOfWork
from app.application.tools import call_tools
from app.domain.errors import CallRejectedError

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _definition(uow_factory, enabled=True):
    (definition,) = call_tools.definitions(
        CallService(uow_factory, FixedClock(NOW), enabled, PracticeTelephony())
    )
    return definition


def _ctx(uow_factory) -> ToolContext:
    return ToolContext("alice", "conv", StagedUnitOfWork(uow_factory), date(2026, 12, 12))


def test_schema_has_exactly_the_seven_arguments_and_no_caller_id(uow_factory):
    definition = _definition(uow_factory)
    schema = definition.input_schema
    assert set(schema["properties"]) == {
        "phone_number",
        "callee_name",
        "purpose",
        "task",
        "share",
        "caller_name",
        "expected_minutes",
    }
    assert schema["required"] == ["phone_number", "callee_name", "purpose", "task"]
    assert schema["properties"]["purpose"]["enum"] == ["INQUIRY", "RESERVATION", "CONFIRMATION"]
    assert schema["properties"]["share"]["maxItems"] == 5
    assert schema["properties"]["expected_minutes"]["maximum"] == 5


def test_request_call_is_irreversible_user_turn_only_and_asks(uow_factory):
    definition = _definition(uow_factory)
    assert definition.name == "request_call"
    assert definition.risk is Risk.IRREVERSIBLE
    assert definition.user_turn_only and definition.preview is not None
    assert DECISIONS["request_call"] is Decision.ASK
    assert "바로 걸지 않는다" in definition.description


def test_preview_returns_card_or_rejection(uow_factory):
    definition = _definition(uow_factory)
    args = {"phone_number": "02-123-4567", "callee_name": "식당", "purpose": "RESERVATION"}
    card = definition.preview(_ctx(uow_factory), {**args, "task": "토요일 저녁 2명"})["call"]
    assert card.number == "021234567"
    disabled = _definition(uow_factory, enabled=False)
    with pytest.raises(CallRejectedError) as info:
        disabled.preview(_ctx(uow_factory), args)
    assert info.value.tool_code == "CALLING_DISABLED"


def test_run_without_approval_branch_does_not_call(uow_factory):
    """9c 전에는 승인으로 실행돼도 걸지 않고 결과 코드만 낸다."""
    executor = RegistryExecutor(
        ToolRegistry([_definition(uow_factory)]), PolicyGate(), ActivityRecorder(), FixedClock(NOW)
    )
    result, _group, _target = executor.execute_approved(
        "request_call", {"call_id": "c1"}, _ctx(uow_factory)
    )
    assert result["error"] == "CALLING_DISABLED"
