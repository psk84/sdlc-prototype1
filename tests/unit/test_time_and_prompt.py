from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock, SystemClock
from app.application import system_prompt
from app.application.time_utils import kst_day_bounds_utc, kst_today


def test_kst_day_boundaries():
    # 2026-12-12 23:30 KST = 14:30 UTC
    now = datetime(2026, 12, 12, 14, 30, tzinfo=UTC)
    assert kst_today(now) == date(2026, 12, 12)
    start, end = kst_day_bounds_utc(now)
    assert start == datetime(2026, 12, 11, 15, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
    # 00:00 KST는 새 날이다
    assert kst_today(datetime(2026, 12, 12, 15, 0, tzinfo=UTC)) == date(2026, 12, 13)


def test_system_prompt_has_today_and_weekday():
    text = system_prompt.build(date(2026, 12, 12))
    assert "2026-12-12 (토요일)" in text
    assert "YYYY-MM-DD" in text


def test_clocks():
    assert SystemClock().now().tzinfo is not None
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 1, 1))
    c = FixedClock(datetime(2026, 1, 1, tzinfo=UTC))
    c.advance(hours=1)
    assert c.now().hour == 1
