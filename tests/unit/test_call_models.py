"""통화 도메인 모델 (KAN-56 spec 3.1·3.2, PR 9a)."""

from datetime import UTC, datetime

import pytest

from app.domain.errors import CallRejectedError, InvalidRequestError
from app.domain.models import (
    ACTIVE_CALL_STATUSES,
    Call,
    CallEndReason,
    CallLine,
    CallMode,
    CallPurpose,
    CallSpeaker,
    CallStatus,
    ShareItem,
)

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def _call(status: CallStatus) -> Call:
    return Call(
        id="c1",
        user_id="alice",
        conversation_id="conv",
        approval_id="ap1",
        mode=CallMode.PRACTICE,
        status=status,
        purpose=CallPurpose.INQUIRY,
        callee_number="01012345678",
        callee_name="정비소",
        task="수리 끝났는지 확인",
        share=(ShareItem("차량 번호", "12가3456"),),
        caller_name=None,
        expected_minutes=3,
        created_at=NOW,
    )


def test_status_values_match_spec_table():
    assert [s.value for s in CallStatus] == [
        "REQUESTED",
        "DENIED",
        "BLOCKED",
        "DIALING",
        "IN_PROGRESS",
        "TAKEN_OVER",
        "ENDED",
    ]


def test_active_statuses_are_dialing_in_progress_taken_over():
    assert {
        CallStatus.DIALING,
        CallStatus.IN_PROGRESS,
        CallStatus.TAKEN_OVER,
    } == ACTIVE_CALL_STATUSES


@pytest.mark.parametrize("status", list(CallStatus))
def test_is_active_follows_status(status):
    assert _call(status).is_active is (status in ACTIVE_CALL_STATUSES)


def test_new_call_defaults():
    call = _call(CallStatus.REQUESTED)
    assert call.mode is CallMode.PRACTICE
    assert call.event_seq == 0
    assert call.placed_at is None and call.end_reason is None
    assert call.summary is None and call.content_deleted_at is None


def test_enums_match_spec():
    assert {p.value for p in CallPurpose} == {"INQUIRY", "RESERVATION", "CONFIRMATION"}
    assert {s.value for s in CallSpeaker} == {"AI", "CALLEE", "SYSTEM"}
    assert {r.value for r in CallEndReason} == {
        "COMPLETED",
        "CALLEE_DECLINED_AI",
        "TIME_LIMIT",
        "HUNG_UP",
        "PLACE_FAILED",
        "DIAL_TIMEOUT",
        "POLICY_STOP",
        "DISABLED",
        "ADAPTER_ERROR",
    }
    # 결과 코드·까닭은 활동 기록 RESULT_CODE_MAX(32)·end_reason 칼럼(24) 안
    assert max(len(r.value) for r in CallEndReason) <= 24


def test_call_line_defaults():
    line = CallLine("c1", 1, CallSpeaker.AI, "안녕하세요", NOW)
    assert line.needs_user_check is None


def test_rejected_error_carries_tool_code_and_message():
    err = CallRejectedError("CALL_DAILY_LIMIT", "오늘은 끝")
    assert isinstance(err, InvalidRequestError)
    assert err.tool_code == "CALL_DAILY_LIMIT"
    assert err.message == "오늘은 끝"
