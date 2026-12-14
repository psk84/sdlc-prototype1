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
    text = system_prompt.build(date(2026, 12, 12)).text()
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
    text = system_prompt.build(date(2026, 12, 13)).text()
    assert "분명히 말했을 때만" in text
    assert "지우지 말고 되물어" in text
    assert "지운 할 일의 제목" in text
    assert "수정, 삭제" in text


def test_system_prompt_has_briefing_rules():
    # KAN-28 spec 4.6 (POL-31). AC10-5의 "물을 때만" 조각.
    text = system_prompt.build(date(2026, 12, 13)).text()
    assert (
        "- 사용자가 오늘 할 일이나 급한 일을 물으면 get_briefing으로 확인하고, "
        "기한 지남과 오늘 마감을 먼저 알려." in text
    )
    assert "- 브리핑은 사용자가 물을 때만 해. 묻지 않았는데 먼저 브리핑하지 마." in text
    assert "- 이번 주 마감이나 다가오는 일을 물으면 list_upcoming을 써." in text


def test_system_prompt_has_truncated_rule():
    # KAN-23 spec 5.4 (DH-7)
    text = system_prompt.build(date(2026, 12, 13)).text()
    assert "- 도구 결과에 truncated가 true면 일부만 보인다고 알리고, 범위를 좁혀 달라고 해." in text


def test_system_prompt_splits_stable_and_date_blocks():
    # KAN-46 spec 4.2 (W-19): 날짜 줄만 두 번째 블록, 고정 블록은 날이 바뀌어도 같다
    first = system_prompt.build(date(2026, 12, 12))
    second = system_prompt.build(date(2026, 12, 13))
    assert first.stable == second.stable
    assert first.context == "오늘은 2026-12-12 (토요일), 한국 시간 기준이야."
    assert "2026-12" not in first.stable
    assert first.stable.startswith("너는 사용자의 할 일을 관리해 주는 한국어 AI 비서야.\n규칙:\n")
    assert first.text() == f"{first.stable}\n{first.context}"
