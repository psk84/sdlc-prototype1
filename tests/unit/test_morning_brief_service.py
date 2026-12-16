"""아침 브리핑 설정 서비스 (KAN-54 spec 3.4·6.4·10장, POL-67, Q-40, W-10·W-18)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.application.morning_brief_service import (
    TIME_MESSAGE,
    MorningBriefService,
    format_brief_time,
    parse_brief_time,
)
from app.application.time_utils import kst_at, kst_minute
from app.domain.errors import InvalidRequestError
from app.domain.models import BriefResult, MorningBrief
from tests.pg import memory_or_pg

TODAY = date(2026, 12, 13)
AT_0500 = datetime(2026, 12, 12, 20, 0, tzinfo=UTC)  # 12-13 05:00 KST
AT_0800 = datetime(2026, 12, 12, 23, 0, tzinfo=UTC)  # 12-13 08:00 KST
AT_0900 = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)  # 12-13 09:00 KST


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(AT_0500)


@pytest.fixture
def service(uow_factory, clock) -> MorningBriefService:
    return MorningBriefService(uow_factory, clock)


def stored(uow_factory, user: str = "alice") -> MorningBrief | None:
    with uow_factory() as uow:
        return uow.morning_briefs.get(user)


# ---- 3.4 시각 글자 ----


@pytest.mark.parametrize(
    ("text", "minute"),
    [("05:00", 300), ("05:30", 330), ("07:30", 450), ("08:00", 480), ("11:00", 660)],
)
def test_parse_accepts_half_hours_from_five_to_eleven(text, minute):
    assert parse_brief_time(text) == minute
    assert format_brief_time(minute) == text


@pytest.mark.parametrize(
    "text",
    [
        "04:30",
        "11:30",
        "08:15",
        "08:01",
        "8:00",
        "08:00:00",
        "",
        "0800",
        "08-00",
        " 08:00",
        "08:00\n",
        "24:00",
        "99:99",
        "０８:００",  # 전각 숫자
        "٠٨:٠٠",  # 아랍 숫자
    ],
)
def test_parse_rejects_other_text_with_one_message(text):
    with pytest.raises(InvalidRequestError) as err:
        parse_brief_time(text)
    assert err.value.message == TIME_MESSAGE
    assert TIME_MESSAGE == "time은 05:00부터 11:00까지 30분 단위로 적어 주세요."


@pytest.mark.parametrize(
    "text",
    [
        # 분이 60 이상: 합친 분은 30의 배수이고 범위 안이라 예전에는 다른 시각으로 통과했다 (D-1)
        "05:60",  # → 06:00이 되면 안 된다
        "07:90",  # → 08:30
        "04:60",  # 범위 밖 시가 05:00으로 들어오면 안 된다
        "10:60",  # → 11:00
        "06:90",
        "05:99",
        # 00·30이 아닌 다른 분
        "07:01",
        "07:15",
        "07:29",
        "07:31",
        "07:45",
        "07:59",
        "11:01",
    ],
)
def test_parse_rejects_minutes_other_than_00_or_30(text):
    with pytest.raises(InvalidRequestError) as err:
        parse_brief_time(text)
    assert err.value.message == TIME_MESSAGE


@pytest.mark.parametrize("minute", [300, 330, 480, 630, 660])
def test_format_is_two_digit_24_hour(minute):
    text = format_brief_time(minute)
    assert len(text) == 5 and parse_brief_time(text) == minute


# ---- 10장 시각 도우미 ----


@pytest.mark.parametrize(
    ("now", "minute"),
    [
        (AT_0500, 300),
        (datetime(2026, 12, 12, 22, 29, 59, tzinfo=UTC), 449),  # 07:29:59 초는 버림
        (datetime(2026, 12, 12, 22, 30, 5, tzinfo=UTC), 450),
        (datetime(2026, 12, 12, 15, 0, tzinfo=UTC), 0),  # KST 자정
    ],
)
def test_kst_minute(now, minute):
    assert kst_minute(now) == minute


def test_kst_at_is_utc():
    assert kst_at(TODAY, 480) == AT_0800
    assert kst_at(TODAY, 0) == datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
    assert kst_at(TODAY, 660).tzinfo is UTC


# ---- 4.4 보기 ----


def test_settings_without_row_is_default_and_writes_nothing(service, uow_factory):
    assert service.settings("alice") == MorningBrief("alice", False, 480, None, None)
    assert stored(uow_factory) is None


def test_settings_reads_saved_row(service):
    service.update("alice", True, "07:30")
    assert service.settings("alice") == MorningBrief("alice", True, 450)
    assert service.settings("bob") == MorningBrief("bob")


# ---- 6.4 저장 ----


def test_update_saves_and_returns_settings(service, uow_factory):
    assert service.update("alice", True, "07:30") == MorningBrief("alice", True, 450)
    assert stored(uow_factory) == MorningBrief("alice", True, 450)


def test_update_without_time_keeps_current_or_default(service):
    """W-18: `time`이 없으면 지금 값, 줄이 없으면 08:00."""
    assert service.update("alice", True, None).minute == 480
    service.update("alice", True, "10:00")
    assert service.update("alice", False, None) == MorningBrief("alice", False, 600)


def test_invalid_time_writes_nothing(service, uow_factory):
    service.update("alice", True, "07:30")
    with pytest.raises(InvalidRequestError):
        service.update("alice", False, "11:30")
    assert stored(uow_factory) == MorningBrief("alice", True, 450)
    with pytest.raises(InvalidRequestError):
        service.update("bob", True, "08:15")
    assert stored(uow_factory, "bob") is None


def test_enable_before_time_does_not_mark_today(service, uow_factory):
    assert service.update("alice", True, None).last_date is None


@pytest.mark.parametrize("now", [AT_0800, AT_0900], ids=["exactly_at", "after"])
def test_enable_at_or_after_time_starts_tomorrow(service, clock, now):
    """W-10: 오늘 시각이 이미 됐으면 오늘을 `SET_AFTER`로 잡아 다음 날부터."""
    clock.set(now)
    assert service.update("alice", True, "08:00") == MorningBrief(
        "alice", True, 480, TODAY, BriefResult.SET_AFTER
    )


def test_enable_one_minute_before_time_keeps_today(service, clock):
    clock.set(datetime(2026, 12, 12, 22, 59, 59, tzinfo=UTC))  # 07:59:59
    assert service.update("alice", True, "08:00").last_date is None


def test_changing_time_to_a_passed_one_marks_today(service, clock):
    service.update("alice", True, "10:00")
    clock.set(AT_0900)
    assert service.update("alice", True, "08:30").last_result is BriefResult.SET_AFTER


def test_changing_time_to_a_later_one_keeps_today(service, clock):
    service.update("alice", True, "08:00")
    clock.set(datetime(2026, 12, 12, 22, 0, tzinfo=UTC))  # 07:00
    assert service.update("alice", True, "10:00").last_date is None


def test_saving_same_settings_again_does_not_block_today(service, clock):
    """6.4: 그대로 다시 저장하면 표시하지 않아 그날의 브리핑을 막지 않는다."""
    service.update("alice", True, "08:00")
    clock.set(AT_0900)
    assert service.update("alice", True, None).last_date is None
    assert service.update("alice", True, "08:00").last_date is None


def test_turning_off_never_marks(service, clock):
    service.update("alice", True, "08:00")
    clock.set(AT_0900)
    assert service.update("alice", False, "07:00").last_date is None


def test_already_handled_day_is_kept(service, clock, uow_factory):
    """하루 한 번: 오늘 보낸 뒤 시각을 바꿔도 `last_*`는 그대로(잡기 0행)."""
    service.update("alice", True, "08:00")
    with uow_factory(write=True) as uow:
        assert uow.morning_briefs.claim("alice", TODAY, 480, BriefResult.SENT)
        uow.commit()
    clock.set(AT_0900)
    assert service.update("alice", True, "08:30") == MorningBrief(
        "alice", True, 510, TODAY, BriefResult.SENT
    )
    assert service.update("alice", True, "11:00").last_result is BriefResult.SENT


def test_marks_only_today_in_kst(service, clock):
    """12-13 23:30 KST(UTC로는 12-13 14:30)에 켜면 표시하는 날은 한국 날짜 12-13."""
    clock.set(datetime(2026, 12, 13, 14, 30, tzinfo=UTC))
    assert service.update("alice", True, "05:00").last_date == TODAY
