"""알림 시각 해석·검사와 반복 이어받기 계산 (POL-50·52, KAN-47 spec 3.3·3.5). 한국 시간 기준."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta

from app.application.time_utils import KST
from app.domain.errors import InvalidRequestError

REMIND_AT_MAX_LEN = 40
REMIND_IN_MAX = 525_600  # 365일 (W-1)
REMIND_AHEAD_MAX = timedelta(days=365)  # W-2
# YYYY-MM-DDTHH:MM[:SS[.ffffff]](Z|±HH:MM). \d는 다른 문자 체계의 숫자도 받으므로 [0-9]
ISO_WITH_TZ = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?(Z|[+-][0-9]{2}:[0-9]{2})"
)


class ReminderRuleError(InvalidRequestError):
    """`TodoValidationError`와 같은 모양(tool_code, message). 서비스가 그대로 올린다."""

    def __init__(self, tool_code: str, message: str) -> None:
        self.tool_code = tool_code
        super().__init__(message)


def _invalid_at() -> ReminderRuleError:
    return ReminderRuleError(
        "INVALID_REMIND_AT", "알림 시각은 2026-12-15T09:00:00+09:00처럼 시간대를 붙여 주세요."
    )


def _parse_at(value: object) -> datetime:
    if (
        not isinstance(value, str)
        or len(value) > REMIND_AT_MAX_LEN
        or not ISO_WITH_TZ.fullmatch(value)
    ):
        raise _invalid_at()
    try:
        parsed = datetime.fromisoformat(value)
        at = parsed.astimezone(UTC)
    except (ValueError, OverflowError) as exc:  # 13월, 25시, +24:00, UTC로 1년 앞·9999년 뒤
        raise _invalid_at() from exc
    if parsed.second or parsed.microsecond:
        raise ReminderRuleError("INVALID_REMIND_AT", "알림 시각은 분 단위로 정해 주세요.")  # W-3
    return at


def _parse_in(value: object, now: datetime) -> datetime:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= REMIND_IN_MAX:
        raise ReminderRuleError("INVALID_REMIND_IN", "몇 분 뒤는 1분부터 365일까지 정할 수 있어요.")
    return (now + timedelta(minutes=value)).replace(second=0, microsecond=0)


def both_given() -> ReminderRuleError:
    return ReminderRuleError("REMIND_BOTH_GIVEN", "알림 시각과 몇 분 뒤 중 하나만 정해 주세요.")


def parse_remind_at(
    now: datetime, remind_at: object = None, remind_in_minutes: object = None
) -> datetime:
    """정할 알림 시각(UTC)을 돌려준다. 둘 중 하나 이상이 None이 아니어야 한다 (spec 3.3 순서)."""
    if remind_at is not None and remind_in_minutes is not None:
        raise both_given()
    now = now.astimezone(UTC)
    at = _parse_at(remind_at) if remind_at is not None else _parse_in(remind_in_minutes, now)
    if at <= now:
        shown = now.astimezone(KST).strftime("%Y-%m-%d %H:%M")
        raise ReminderRuleError(
            "REMIND_AT_IN_PAST", f"지금({shown})보다 늦은 시각으로 정해 주세요."
        )
    if at > now + REMIND_AHEAD_MAX:
        raise ReminderRuleError("REMIND_AT_TOO_FAR", "알림은 365일 안으로만 정할 수 있어요.")
    return at


def _kst_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=KST)


def carried_remind_at(old_remind_at: datetime, old_due: date, next_due: date) -> datetime:
    """다음 회차의 알림 시각 (spec 3.5): 기한 KST 00:00과의 간격을 그대로 옮긴다. 음수도 된다.

    한국은 일광 절약 시간이 없어 같은 벽시계 시각이 된다.
    """
    offset = old_remind_at.astimezone(KST) - _kst_midnight(old_due)
    return (_kst_midnight(next_due) + offset).astimezone(UTC)
