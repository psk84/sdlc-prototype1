"""KST 하루 경계·시각 계산 (spec 7장, KAN-54 spec 10장). 저장은 UTC, 하루는 KST 자정 기준."""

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


def kst_minute(now_utc: datetime) -> int:
    """now의 한국 시각을 하루의 분으로(초는 버림). 브리핑 시각과 비교한다 (KAN-54 spec 10장)."""
    local = now_utc.astimezone(KST)
    return local.hour * 60 + local.minute


def kst_at(day: date, minute: int) -> datetime:
    """한국 날짜 `day`의 `minute`분을 UTC 시각으로 (KAN-54 spec 10장)."""
    local = datetime.combine(day, time.min, tzinfo=KST) + timedelta(minutes=minute)
    return local.astimezone(UTC)
