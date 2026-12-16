"""아침 브리핑 설정 저장소 (KAN-54 spec 9.1·9.3·9.4, POL-67). SQLite와 PostgreSQL(`[pg]`)에서."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import text

from app.adapters.outbound.persistence.orm import MorningBriefRow
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.application.ports import BriefCandidate
from app.domain.models import BriefResult, MorningBrief
from tests.pg import memory_or_pg

NOW = datetime(2026, 12, 12, 20, 0, tzinfo=UTC)  # 12-13 05:00 KST
TODAY = date(2026, 12, 13)
YESTERDAY = date(2026, 12, 12)


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def save(uow_factory, user: str, enabled: bool, minute: int, at: datetime = NOW) -> None:
    with uow_factory(write=True) as uow:
        uow.morning_briefs.save_settings(user, enabled, minute, at)
        uow.commit()


def claim(uow_factory, user: str, minute: int, result=BriefResult.SENT, day=TODAY) -> bool:
    with uow_factory(write=True) as uow:
        ok = uow.morning_briefs.claim(user, day, minute, result)
        uow.commit()
    return ok


def get(uow_factory, user: str = "alice") -> MorningBrief | None:
    with uow_factory() as uow:
        return uow.morning_briefs.get(user)


def updated_at(uow_factory, user: str = "alice") -> datetime:
    with uow_factory() as uow:
        row = uow.session.get(MorningBriefRow, user)
        assert row is not None
        return row.updated_at


def test_get_without_row_is_none(uow_factory):
    assert get(uow_factory) is None


def test_locked_get_reads_the_same_row(uow_factory):
    """`lock=True`는 PostgreSQL에서 `FOR UPDATE`(8a 리뷰 R-4), SQLite에서는 같은 읽기."""
    with uow_factory(write=True) as uow:
        assert uow.morning_briefs.get("alice", lock=True) is None
    save(uow_factory, "alice", True, 450)
    with uow_factory(write=True) as uow:
        assert uow.morning_briefs.get("alice", lock=True) == MorningBrief("alice", True, 450)


def test_save_inserts_one_row_with_no_last_result(uow_factory):
    save(uow_factory, "alice", True, 450)
    assert get(uow_factory) == MorningBrief("alice", True, 450, None, None)
    assert updated_at(uow_factory) == NOW


def test_save_again_updates_enabled_minute_and_time_only(uow_factory):
    """spec 6.4-2·9.4: 다시 저장해도 확인 작업이 쓴 `last_*`를 덮지 않는다."""
    save(uow_factory, "alice", True, 480)
    assert claim(uow_factory, "alice", 480, BriefResult.EMPTY)
    later = NOW + timedelta(hours=1)
    save(uow_factory, "alice", False, 600, later)
    assert get(uow_factory) == MorningBrief("alice", False, 600, TODAY, BriefResult.EMPTY)
    assert updated_at(uow_factory) == later
    with uow_factory() as uow:
        count = uow.session.execute(text("SELECT count(*) FROM morning_brief_settings"))
        assert count.scalar_one() == 1


def test_get_in_same_unit_of_work_sees_save_and_claim(uow_factory):
    """6.4: 한 트랜잭션에서 읽고, 저장하고, 잡고, 다시 읽는다."""
    with uow_factory(write=True) as uow:
        repo = uow.morning_briefs
        assert repo.get("alice") is None
        repo.save_settings("alice", True, 480, NOW)
        assert repo.get("alice") == MorningBrief("alice", True, 480)
        repo.save_settings("alice", True, 510, NOW)
        assert repo.get("alice") == MorningBrief("alice", True, 510)
        assert repo.claim("alice", TODAY, 510, BriefResult.SET_AFTER)
        assert repo.get("alice") == MorningBrief("alice", True, 510, TODAY, BriefResult.SET_AFTER)
        uow.commit()
    assert get(uow_factory) == MorningBrief("alice", True, 510, TODAY, BriefResult.SET_AFTER)


def test_users_are_separate(uow_factory):
    save(uow_factory, "alice", True, 450)
    save(uow_factory, "bob", False, 600)
    assert get(uow_factory, "alice") == MorningBrief("alice", True, 450)
    assert get(uow_factory, "bob") == MorningBrief("bob", False, 600)


@pytest.mark.parametrize("result", list(BriefResult))
def test_claim_writes_day_and_result(uow_factory, result):
    save(uow_factory, "alice", True, 480)
    assert claim(uow_factory, "alice", 480, result)
    assert get(uow_factory) == MorningBrief("alice", True, 480, TODAY, result)


def test_claim_is_once_per_day(uow_factory):
    """6.1: 조건부 갱신이라 같은 날 두 번째는 0행."""
    save(uow_factory, "alice", True, 480)
    assert claim(uow_factory, "alice", 480)
    assert not claim(uow_factory, "alice", 480, BriefResult.LATE)
    assert get(uow_factory).last_result is BriefResult.SENT
    assert claim(uow_factory, "alice", 480, BriefResult.EMPTY, TODAY + timedelta(days=1))
    assert get(uow_factory) == MorningBrief(
        "alice", True, 480, TODAY + timedelta(days=1), BriefResult.EMPTY
    )


def test_claim_after_earlier_day(uow_factory):
    save(uow_factory, "alice", True, 480)
    assert claim(uow_factory, "alice", 480, day=YESTERDAY)
    assert claim(uow_factory, "alice", 480)
    assert get(uow_factory).last_date == TODAY


@pytest.mark.parametrize(
    ("enabled", "saved_minute", "claimed_minute"),
    [(False, 480, 480), (True, 510, 480)],
    ids=["turned_off", "time_changed"],
)
def test_claim_needs_enabled_and_same_minute(uow_factory, enabled, saved_minute, claimed_minute):
    """6.1: 읽은 뒤 설정을 끄거나 시각을 바꾸면 잡지 않는다(9.4 둘째 줄, 저장이 먼저)."""
    save(uow_factory, "alice", enabled, saved_minute)
    assert not claim(uow_factory, "alice", claimed_minute)
    assert get(uow_factory).last_date is None


def test_claim_without_row_is_false(uow_factory):
    assert not claim(uow_factory, "alice", 480)
    assert get(uow_factory) is None


def test_candidates_filter_and_order(uow_factory):
    """6.1 ①: 켜짐, 시각이 됨, 오늘 아직 처리 안 함. `minute`, `user_id` 오름차순."""
    save(uow_factory, "carol", True, 480)
    save(uow_factory, "alice", True, 480)
    save(uow_factory, "bob", True, 300)
    save(uow_factory, "dave", True, 510)  # 아직
    save(uow_factory, "erin", False, 300)  # 꺼짐
    save(uow_factory, "fred", True, 300)
    assert claim(uow_factory, "fred", 300)  # 오늘 처리함
    save(uow_factory, "gina", True, 330)
    assert claim(uow_factory, "gina", 330, day=YESTERDAY)  # 어제 처리함
    with uow_factory() as uow:
        found = uow.morning_briefs.candidates(TODAY, 480, 100)
    assert found == [
        BriefCandidate("bob", 300),
        BriefCandidate("gina", 330),
        BriefCandidate("alice", 480),
        BriefCandidate("carol", 480),
    ]


def test_candidates_limit_keeps_earliest(uow_factory):
    for i, minute in enumerate((480, 300, 330)):
        save(uow_factory, f"u{i}", True, minute)
    with uow_factory() as uow:
        found = uow.morning_briefs.candidates(TODAY, 660, 2)
    assert found == [BriefCandidate("u1", 300), BriefCandidate("u2", 330)]
