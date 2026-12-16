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


def test_system_prompt_has_reminder_rules_after_delete_rule():
    # KAN-47 spec 4.6: 삭제 승인 줄 다음, 날짜 말고 바뀌는 값 없음(캐시)
    stable = system_prompt.build(date(2026, 12, 13)).stable
    lines = [
        "- 사용자가 정한 시각에 할 일을 알려 달라고 하면 add_todo나 update_todo의 remind_at에 "
        "한국 시간으로 +09:00을 붙여 넘겨. '30분 뒤'처럼 지금부터의 시간이면 "
        "remind_in_minutes를 써.",
        "- 알림을 그만 받겠다고 하면 update_todo의 remind_at에 null을 넣어.",
        "- 알림 시각을 정했으면 한국 시간 날짜와 시각을 답변에 알려.",
        "- 도구 결과가 REMIND_AT_IN_PAST면 결과에 있는 지금 시각을 보고 더 늦은 시각을 물어. "
        "REMINDER_LIMIT이면 보내기 전 알림이 꽉 찼다고 알려.",
        "- 알림은 정한 시각에 서비스가 대화에 남겨. 네가 나중에 먼저 말을 걸 수는 없어.",
    ]
    # 알림 줄들 뒤에 아침 브리핑 한 줄(KAN-54 spec 6.6, W-16), 그다음 기존 줄
    block = "승인됐다고 말하지 마.\n" + "\n".join(lines) + "\n" + BRIEF_LINE
    assert block + "\n- 도구 결과에 error가 있으면" in stable
    assert stable == system_prompt.build(date(2027, 1, 1)).stable


BRIEF_LINE = (
    '- 아침 브리핑과 앱 밖 알림은 화면의 "알림과 기록"에서 켜고 끌 수 있어. '
    "대화로는 켜거나 바꿀 수 없다고 알려."
)


def test_system_prompt_says_brief_is_turned_on_in_the_screen_only():
    """KAN-54 spec 6.6(W-16): 한 줄을 더하고, "물을 때만" 브리핑 문장은 그대로(AC10-5)."""
    stable = system_prompt.build(date(2026, 12, 13)).stable
    assert stable.count(BRIEF_LINE) == 1
    assert "- 브리핑은 사용자가 물을 때만 해. 묻지 않았는데 먼저 브리핑하지 마." in stable
