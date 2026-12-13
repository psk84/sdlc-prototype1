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


def test_response_times_are_normalized_to_utc_z():
    # R-9: 시계가 다른 시간대를 돌려줘도 응답은 UTC Z (POL-18)
    from app.adapters.inbound.http.schemas import _iso_utc
    from app.application.time_utils import KST

    assert _iso_utc(datetime(2026, 12, 12, 12, 0, tzinfo=KST)) == "2026-12-12T03:00:00Z"
    assert _iso_utc(datetime(2026, 12, 12, 3, 0, tzinfo=UTC)) == "2026-12-12T03:00:00Z"


def test_system_prompt_has_delete_rules():
    text = system_prompt.build(date(2026, 12, 13))
    assert "분명히 말했을 때만" in text
    assert "지우지 말고 되물어" in text
    assert "지운 할 일의 제목" in text
    assert "수정, 삭제" in text
