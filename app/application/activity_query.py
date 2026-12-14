"""활동 기록 조회 (KAN-42 spec 3.2·3.3·4장, POL-41).

읽기만 한다. 승인 요청의 만료 상태도 바꾸지 않고 표시만 계산한다(spec 4장 "쓰기").
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.application.ports import ActivityView, Clock, UnitOfWorkFactory
from app.domain.errors import InvalidRequestError

LIMIT_DEFAULT = 20
LIMIT_MAX = 100

# outcome 값 (spec 3.3)
APPROVAL_PENDING = "APPROVAL_PENDING"
APPROVAL_EXPIRED = "APPROVAL_EXPIRED"
APPROVAL_ALLOWED = "APPROVAL_ALLOWED"
APPROVAL_DENIED = "APPROVAL_DENIED"
REFUSED = "REFUSED"
CANCELLED = "CANCELLED"
TARGET_MISSING = "TARGET_MISSING"
DONE = "DONE"
FAILED = "FAILED"


def outcome(view: ActivityView, now: datetime) -> str:
    """spec 3.3 표를 위에서부터 처음 맞는 줄로 계산한다."""
    if view.decision == "ASK":
        status = view.approval_status
        if status == "PENDING":
            expires = view.approval_expires_at
            return APPROVAL_PENDING if expires is not None and expires > now else APPROVAL_EXPIRED
        if status == "EXPIRED":
            return APPROVAL_EXPIRED
        if status == "ALLOWED":
            return APPROVAL_ALLOWED
        if status == "DENIED":
            return APPROVAL_DENIED
        return CANCELLED if view.state == "CANCELLED" else REFUSED
    if view.decision == "DENY":
        return REFUSED
    if view.state == "CANCELLED":
        return CANCELLED
    if view.state == "TARGET_MISSING":
        return TARGET_MISSING
    if view.result_code == "OK":
        return DONE
    return FAILED


def encode_cursor(at: datetime, record_id: str) -> str:
    raw = f"{at.astimezone(UTC).isoformat()}|{record_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    """형식이 틀리면 InvalidRequestError (spec 4장 `cursor`)."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        text = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        at_text, record_id = text.split("|", 1)
        at = datetime.fromisoformat(at_text)
        if at.tzinfo is None or not record_id:
            raise ValueError("cursor needs a timezone and an id")
        # UTC로 바꿀 때 날짜 범위를 넘으면 OverflowError (예: 0001-01-01T00:00+05:00, Review R-2)
        return at.astimezone(UTC), record_id
    except (ValueError, OverflowError, UnicodeError, binascii.Error) as e:
        raise InvalidRequestError("cursor 형식이 맞지 않아요.") from e


@dataclass(frozen=True)
class ActivityItem:
    view: ActivityView
    outcome: str


@dataclass(frozen=True)
class ActivityPage:
    items: Sequence[ActivityItem]
    next_cursor: str | None


class ActivityQueryService:
    def __init__(self, uow_factory: UnitOfWorkFactory, clock: Clock, retention_days: int) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._retention = timedelta(days=retention_days)

    def list(
        self, user_id: str, limit: int = LIMIT_DEFAULT, cursor: str | None = None
    ) -> ActivityPage:
        if not 1 <= limit <= LIMIT_MAX:
            raise InvalidRequestError("limit은 1에서 100 사이여야 해요.")
        before = decode_cursor(cursor) if cursor is not None else None
        now = self._clock.now()
        with self._uow_factory() as uow:
            rows = list(uow.activity_reads.page(user_id, now - self._retention, before, limit + 1))
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = (
            encode_cursor(rows[-1].attempted_at, rows[-1].id) if has_more and rows else None
        )
        return ActivityPage(
            items=[ActivityItem(v, outcome(v, now)) for v in rows], next_cursor=next_cursor
        )
