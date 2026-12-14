"""활동 기록 조회의 outcome 계산과 커서 (KAN-42 spec 3.3·4장)."""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta

import pytest

from app.application.activity_query import (
    APPROVAL_ALLOWED,
    APPROVAL_DENIED,
    APPROVAL_EXPIRED,
    APPROVAL_PENDING,
    CANCELLED,
    DONE,
    FAILED,
    REFUSED,
    TARGET_MISSING,
    decode_cursor,
    encode_cursor,
    outcome,
)
from app.application.ports import ActivityView
from app.domain.errors import InvalidRequestError

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def view(**kw) -> ActivityView:
    base = dict(
        id="a1",
        conversation_id="c1",
        tool_name="delete_todo",
        risk="IRREVERSIBLE",
        decision="ALLOW",
        target_title="보고서",
        result_code="OK",
        state="APPLIED",
        attempted_at=NOW,
    )
    base.update(kw)
    return ActivityView(**base)


@pytest.mark.parametrize(
    ("kw", "expected"),
    [
        (
            dict(
                decision="ASK",
                approval_status="PENDING",
                approval_expires_at=NOW + timedelta(seconds=1),
            ),
            APPROVAL_PENDING,
        ),
        (
            dict(decision="ASK", approval_status="PENDING", approval_expires_at=NOW),
            APPROVAL_EXPIRED,
        ),
        (
            dict(
                decision="ASK",
                approval_status="EXPIRED",
                approval_expires_at=NOW + timedelta(hours=1),
            ),
            APPROVAL_EXPIRED,
        ),
        (dict(decision="ASK", approval_status="ALLOWED"), APPROVAL_ALLOWED),
        (dict(decision="ASK", approval_status="DENIED"), APPROVAL_DENIED),
        (dict(decision="ASK", result_code="TODO_NOT_FOUND", state="NOT_APPLICABLE"), REFUSED),
        (dict(decision="ASK", result_code="APPROVAL_PENDING", state="CANCELLED"), CANCELLED),
        (dict(decision="DENY", result_code="APPROVAL_LIMIT", state="NOT_APPLICABLE"), REFUSED),
        (dict(state="CANCELLED", result_code="OK"), CANCELLED),
        (dict(state="TARGET_MISSING", result_code="OK"), TARGET_MISSING),
        (dict(decision="APPROVED", state="APPLIED", result_code="OK"), DONE),
        (dict(decision="GRANTED", state="APPLIED", result_code="OK"), DONE),
        (dict(state="NOT_APPLICABLE", result_code="TODO_NOT_FOUND"), FAILED),
    ],
)
def test_outcome_follows_spec_table(kw, expected):
    assert outcome(view(**kw), NOW) == expected


def test_cursor_round_trip_keeps_time_and_id():
    at = datetime(2026, 12, 12, 3, 0, 1, 123456, tzinfo=UTC)
    cursor = encode_cursor(at, "id-9")
    assert "=" not in cursor
    assert decode_cursor(cursor) == (at, "id-9")


@pytest.mark.parametrize(
    "cursor",
    [
        "!!!",
        "",
        base64.urlsafe_b64encode(b"no-separator").decode(),
        base64.urlsafe_b64encode(b"not-a-time|id").decode(),
        base64.urlsafe_b64encode(b"2026-12-12T03:00:00|id").decode(),  # 시간대 없음
        base64.urlsafe_b64encode(b"2026-12-12T03:00:00+00:00|").decode(),  # id 없음
        base64.urlsafe_b64encode(b"\xff\xfe|x").decode(),
        # UTC로 바꾸면 날짜 범위를 넘는 시각 (Review R-2)
        base64.urlsafe_b64encode(b"0001-01-01T00:00:00+05:00|id").decode(),
        base64.urlsafe_b64encode(b"9999-12-31T23:59:59-05:00|id").decode(),
    ],
)
def test_bad_cursor_is_invalid_request(cursor):
    with pytest.raises(InvalidRequestError):
        decode_cursor(cursor)
