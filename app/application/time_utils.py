"""KST 하루 경계 계산 (spec 7장). 저장은 UTC, 사용량 하루는 KST 자정 기준."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")


def kst_today(now_utc: datetime) -> date:
    return now_utc.astimezone(KST).date()


def kst_day_bounds_utc(now_utc: datetime) -> tuple[datetime, datetime]:
    """now가 속한 KST 하루의 [시작, 끝)을 UTC로 돌려준다."""
    day = kst_today(now_utc)
    start = datetime.combine(day, time.min, tzinfo=KST)
    end = start + timedelta(days=1)
    return start.astimezone(UTC), end.astimezone(UTC)
