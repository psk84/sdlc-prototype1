"""알림 시각 해석·검사와 반복 이어받기 계산 (KAN-47 spec 3.3·3.5, POL-50·52)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.application.reminder_rules import (
    REMIND_IN_MAX,
    ReminderRuleError,
    carried_remind_at,
    parse_remind_at,
)
from app.domain.models import REMINDER_FIELDS, ReminderState, Todo, TodoStatus

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)  # FixedClock 기본값, 12:00 KST


def _code(**kwargs) -> tuple[str, str]:
    with pytest.raises(ReminderRuleError) as info:
        parse_remind_at(kwargs.pop("now", NOW), **kwargs)
    assert info.value.code == "INVALID_REQUEST"  # API에서는 400 INVALID_REQUEST
    return info.value.tool_code, info.value.message


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-15T09:00:00+09:00", datetime(2026, 12, 15, 0, 0, tzinfo=UTC)),
        ("2026-12-15T09:00+09:00", datetime(2026, 12, 15, 0, 0, tzinfo=UTC)),
        ("2026-12-15T00:00:00Z", datetime(2026, 12, 15, 0, 0, tzinfo=UTC)),
        ("2026-12-14T19:00:00-05:00", datetime(2026, 12, 15, 0, 0, tzinfo=UTC)),
        ("2026-12-15T09:00:00.000000+09:00", datetime(2026, 12, 15, 0, 0, tzinfo=UTC)),
    ],
)
def test_offsets_become_utc(value, expected):
    result = parse_remind_at(NOW, remind_at=value)
    assert result == expected
    assert result.tzinfo is UTC


def test_both_given_is_first_even_with_bad_values():
    assert _code(remind_at="x", remind_in_minutes=0)[0] == "REMIND_BOTH_GIVEN"
    assert _code(remind_at="2026-12-15T09:00:00+09:00", remind_in_minutes=30) == (
        "REMIND_BOTH_GIVEN",
        "알림 시각과 몇 분 뒤 중 하나만 정해 주세요.",
    )


@pytest.mark.parametrize(
    "value",
    [
        123,
        "",
        "2026-12-15T09:00:00",  # 시간대 없음
        "2026-12-15",  # 시각 없음
        "09:00+09:00",  # 날짜 없음
        "2026-12-15 09:00:00+09:00",  # T 없음
        "2026-13-15T09:00:00+09:00",  # 13월
        "2026-12-15T25:00:00+09:00",  # 25시
        "2026-12-15T09:00:00+24:00",  # 오프셋 범위 밖
        "2026-12-15T09:00:00+0900",  # 콜론 없는 오프셋
        "2026-12-15T09:00:00.1234567+09:00",  # 소수 7자리
        "２０２６-12-15T09:00:00+09:00",  # 전각 숫자
        "2026-12-15T09:00:00+09:00" + " " * 20,  # 40자 넘음
    ],
)
def test_invalid_format(value):
    assert _code(remind_at=value) == (
        "INVALID_REMIND_AT",
        "알림 시각은 2026-12-15T09:00:00+09:00처럼 시간대를 붙여 주세요.",
    )


@pytest.mark.parametrize("value", ["2026-12-15T09:00:30+09:00", "2026-12-15T09:00:00.5+09:00"])
def test_seconds_must_be_zero(value):
    assert _code(remind_at=value) == ("INVALID_REMIND_AT", "알림 시각은 분 단위로 정해 주세요.")


@pytest.mark.parametrize("value", [0, -1, REMIND_IN_MAX + 1, True, 1.5, "30"])
def test_invalid_minutes(value):
    assert _code(remind_in_minutes=value) == (
        "INVALID_REMIND_IN",
        "몇 분 뒤는 1분부터 365일까지 정할 수 있어요.",
    )


def test_minutes_bounds_accepted():
    assert parse_remind_at(NOW, remind_in_minutes=1) == NOW + timedelta(minutes=1)
    assert parse_remind_at(NOW, remind_in_minutes=REMIND_IN_MAX) == NOW + timedelta(days=365)


def test_minutes_drop_seconds():
    now = datetime(2026, 12, 12, 3, 0, 30, 123, tzinfo=UTC)
    assert parse_remind_at(now, remind_in_minutes=30) == datetime(2026, 12, 12, 3, 30, tzinfo=UTC)


def test_past_and_now_message_has_kst_now():
    expected = ("REMIND_AT_IN_PAST", "지금(2026-12-12 12:00)보다 늦은 시각으로 정해 주세요.")
    assert _code(remind_at="2026-12-12T11:59:00+09:00") == expected
    assert _code(remind_at="2026-12-12T12:00:00+09:00") == expected  # now와 같음


def test_past_message_uses_minutes_when_now_has_seconds():
    now = datetime(2026, 12, 12, 3, 0, 30, tzinfo=UTC)
    assert _code(now=now, remind_at="2026-12-12T03:00:00Z")[1] == (
        "지금(2026-12-12 12:00)보다 늦은 시각으로 정해 주세요."
    )
    assert parse_remind_at(now, remind_at="2026-12-12T03:01:00Z") == now.replace(minute=1, second=0)


def test_too_far_boundary():
    assert parse_remind_at(NOW, remind_at="2027-12-12T03:00:00Z") == NOW + timedelta(days=365)
    assert _code(remind_at="2027-12-12T03:01:00Z") == (
        "REMIND_AT_TOO_FAR",
        "알림은 365일 안으로만 정할 수 있어요.",
    )


@pytest.mark.parametrize(
    ("remind_at", "old_due", "next_due", "expected"),
    [
        # spec 3.5 예: 기한 하루 전 18:00 KST (음수 간격)
        (
            datetime(2026, 12, 13, 9, 0, tzinfo=UTC),
            date(2026, 12, 14),
            date(2026, 12, 21),
            datetime(2026, 12, 20, 9, 0, tzinfo=UTC),
        ),
        # 양수 간격: 기한 당일 09:00 KST
        (
            datetime(2026, 12, 14, 0, 0, tzinfo=UTC),
            date(2026, 12, 14),
            date(2026, 12, 15),
            datetime(2026, 12, 15, 0, 0, tzinfo=UTC),
        ),
        # 연 넘김, KST 자정 직후 (UTC로는 전날)
        (
            datetime(2026, 12, 30, 15, 30, tzinfo=UTC),
            date(2026, 12, 31),
            date(2027, 1, 7),
            datetime(2027, 1, 6, 15, 30, tzinfo=UTC),
        ),
    ],
)
def test_carried_remind_at_keeps_wall_clock_offset(remind_at, old_due, next_due, expected):
    result = carried_remind_at(remind_at, old_due, next_due)
    assert result == expected
    assert result.tzinfo is UTC


def test_todo_reminder_fields_default_to_none():
    todo = Todo("t1", "alice", "보고서", TodoStatus.OPEN, None, NOW)
    assert all(getattr(todo, name) is None for name in REMINDER_FIELDS)
    assert [s.value for s in ReminderState] == ["SCHEDULED", "SENT", "MISSED", "CANCELLED"]
