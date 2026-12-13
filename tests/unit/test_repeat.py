"""반복 규칙 함수 (KAN-28 spec 3.2, 10장 단위 테스트 필수 목록, POL-33, POL-34)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.domain.models import Repeat, RepeatKind, Weekday
from app.domain.repeat import (
    RepeatError,
    first_on_or_after,
    from_storage,
    label,
    matches,
    next_due,
    parse_repeat,
    to_dict,
    to_storage,
)

DAILY = Repeat(RepeatKind.DAILY)
MON_THU = Repeat(RepeatKind.WEEKLY, (Weekday.MON, Weekday.THU))
SUN = date(2026, 12, 13)  # 일요일
WEEK = [SUN + timedelta(days=i) for i in range(1, 8)]  # 12-14(월) ~ 12-20(일)


def weekly(*days: str) -> Repeat:
    parsed = parse_repeat({"kind": "WEEKLY", "weekdays": list(days)})
    assert parsed is not None
    return parsed


# ---- parse_repeat ----


def test_parse_none_is_none():
    assert parse_repeat(None) is None


def test_parse_daily_without_or_with_empty_weekdays():
    assert parse_repeat({"kind": "DAILY"}) == DAILY
    assert parse_repeat({"kind": "DAILY", "weekdays": []}) == DAILY
    assert parse_repeat({"kind": "DAILY", "weekdays": None}) == DAILY


def test_parse_weekly_sorts_mon_to_sun_and_ignores_unknown_keys():
    assert parse_repeat({"kind": "WEEKLY", "weekdays": ["THU", "MON"], "x": 1}) == MON_THU


def test_parse_weekly_all_seven_days_is_weekly():
    days = ["SUN", "SAT", "FRI", "THU", "WED", "TUE", "MON"]
    parsed = parse_repeat({"kind": "WEEKLY", "weekdays": days})
    assert parsed == Repeat(RepeatKind.WEEKLY, tuple(Weekday))  # W-5


@pytest.mark.parametrize(
    "value",
    [
        {"kind": "WEEKLY"},
        {"kind": "WEEKLY", "weekdays": []},
        {"kind": "WEEKLY", "weekdays": ["MON", "MON"]},
        {"kind": "WEEKLY", "weekdays": ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN", "MON"]},
        {"kind": "WEEKLY", "weekdays": ["mon"]},
        {"kind": "WEEKLY", "weekdays": ["MONDAY"]},
        {"kind": "WEEKLY", "weekdays": [1]},
        {"kind": "WEEKLY", "weekdays": "MON"},
        {"kind": "DAILY", "weekdays": ["MON"]},
        {"kind": "MONTHLY"},
        {"kind": "daily"},
        {"kind": None},
        {"kind": 1},
        {},
        "DAILY",
        ["DAILY"],
    ],
)
def test_parse_rejects_wrong_rules(value):
    with pytest.raises(RepeatError):
        parse_repeat(value)


# ---- matches / first_on_or_after ----


def test_daily_matches_every_day():
    assert all(matches(DAILY, d) for d in WEEK)
    assert first_on_or_after(DAILY, SUN) == SUN


@pytest.mark.parametrize("index", range(7))
def test_each_single_weekday(index):
    name = list(Weekday)[index]
    rule = weekly(name.value)
    target = WEEK[index]
    assert target.isoweekday() == index + 1
    assert [d for d in WEEK if matches(rule, d)] == [target]
    # 이번 주 그 요일 당일·직전·직후에서 찾기
    assert first_on_or_after(rule, target) == target
    assert first_on_or_after(rule, target - timedelta(days=1)) == target
    assert first_on_or_after(rule, target + timedelta(days=1)) == target + timedelta(days=7)


def test_first_on_or_after_multiple_weekdays_and_week_wrap():
    assert first_on_or_after(MON_THU, SUN) == date(2026, 12, 14)  # AC12-1
    assert first_on_or_after(MON_THU, date(2026, 12, 15)) == date(2026, 12, 17)
    assert first_on_or_after(MON_THU, date(2026, 12, 18)) == date(2026, 12, 21)  # 다음 주


def test_first_on_or_after_year_wrap():
    assert first_on_or_after(DAILY, date(2026, 12, 31)) == date(2026, 12, 31)
    # 2026-12-31은 목요일, 2027-01-01은 금요일
    assert first_on_or_after(weekly("FRI"), date(2026, 12, 31)) == date(2027, 1, 1)


def test_first_on_or_after_rule_without_days_raises():
    with pytest.raises(RepeatError):
        first_on_or_after(Repeat(RepeatKind.WEEKLY, ()), SUN)


# ---- next_due ----


def test_next_due_weekly_multiple_days_and_wrap():
    assert next_due(MON_THU, date(2026, 12, 14), SUN) == date(2026, 12, 17)  # AC12-2
    assert next_due(MON_THU, date(2026, 12, 17), SUN) == date(2026, 12, 21)  # 주 넘김


def test_next_due_daily_skips_past_days():
    assert next_due(DAILY, date(2026, 12, 10), SUN) == SUN  # AC12-3
    assert next_due(DAILY, date(2026, 12, 13), SUN) == date(2026, 12, 14)
    assert next_due(DAILY, date(2026, 12, 20), SUN) == date(2026, 12, 21)  # 미래 회차 완료


def test_next_due_weekly_past_due_moves_to_today_or_after():
    # 12-01(화) 회차를 12-13(일)에 완료 → 12-03(목)은 지났으니 오늘 이후 첫 월·목
    assert next_due(MON_THU, date(2026, 12, 1), SUN) == date(2026, 12, 14)
    # 다음 맞는 날이 정확히 오늘이면 오늘
    assert next_due(weekly("SUN"), date(2026, 12, 6), SUN) == SUN


def test_next_due_year_wrap():
    assert next_due(DAILY, date(2026, 12, 31), date(2026, 12, 31)) == date(2027, 1, 1)
    assert next_due(weekly("FRI"), date(2026, 12, 25), date(2026, 12, 31)) == date(2027, 1, 1)


@pytest.mark.parametrize("index", range(7))
def test_next_due_each_weekday_is_one_week_later(index):
    day = list(Weekday)[index]
    due = WEEK[index]
    assert next_due(weekly(day.value), due, SUN) == due + timedelta(days=7)


# ---- 표시·저장 형식 ----


def test_label():
    assert label(DAILY) == "매일"
    assert label(MON_THU) == "매주 월·목"
    assert label(Repeat(RepeatKind.WEEKLY, tuple(Weekday))) == "매주 월·화·수·목·금·토·일"


def test_to_dict():
    assert to_dict(None) is None
    assert to_dict(DAILY) == {"kind": "DAILY", "weekdays": []}
    assert to_dict(MON_THU) == {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}


def test_storage_roundtrip():
    assert to_storage(None) is None
    assert from_storage(None) is None
    assert to_storage(DAILY) == "DAILY"
    assert to_storage(MON_THU) == "WEEKLY:MON,THU"
    for rule in (DAILY, MON_THU, Repeat(RepeatKind.WEEKLY, tuple(Weekday))):
        assert from_storage(to_storage(rule)) == rule


@pytest.mark.parametrize(
    "value",
    [
        "",
        "daily",
        "MONTHLY",
        "WEEKLY",
        "WEEKLY:",
        "WEEKLY:THU,MON",
        "WEEKLY:MON,MON",
        "WEEKLY: MON",
    ],
)
def test_from_storage_rejects_unknown_values(value):
    with pytest.raises(ValueError):
        from_storage(value)
