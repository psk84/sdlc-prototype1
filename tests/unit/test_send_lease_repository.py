"""사용자별 전송 표시 저장소와 설정 (KAN-23 spec 4.2, POL-39)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.adapters.outbound.persistence.orm import SendLeaseRow
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.config import Settings
from app.domain.errors import SendInProgressError
from tests.pg import memory_or_pg

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
LATER = NOW + timedelta(seconds=60)


@pytest.fixture
def uow_factory(db):
    """sqlite는 메모리, pg는 새 데이터베이스 (KAN-55 spec 5.1.4)."""
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _acquire(uow_factory, user, lease, now=NOW, expires=LATER) -> bool:
    with uow_factory() as uow:
        ok = uow.send_leases.acquire(user, lease, now, expires)
        uow.commit()
    return ok


def _leases(uow_factory) -> dict[str, str]:
    with uow_factory() as uow:
        return {r.user_id: r.lease_id for r in uow.session.query(SendLeaseRow)}


def test_acquire_when_free_then_busy(uow_factory):
    assert _acquire(uow_factory, "alice", "L1")
    assert not _acquire(uow_factory, "alice", "L2")
    assert _acquire(uow_factory, "bob", "L3")  # 사용자 단위 (SQ-5)
    assert _leases(uow_factory) == {"alice": "L1", "bob": "L3"}


def test_expired_lease_is_taken_over(uow_factory):
    assert _acquire(uow_factory, "alice", "L1")
    assert not _acquire(uow_factory, "alice", "L2", now=LATER - timedelta(seconds=1))
    assert _acquire(uow_factory, "alice", "L2", now=LATER, expires=LATER + timedelta(seconds=60))
    assert _leases(uow_factory) == {"alice": "L2"}


def test_release_only_own_lease(uow_factory):
    assert _acquire(uow_factory, "alice", "L1")
    with uow_factory() as uow:
        uow.send_leases.release("alice", "OTHER")
        uow.commit()
    assert _leases(uow_factory) == {"alice": "L1"}
    with uow_factory() as uow:
        uow.send_leases.release("alice", "L1")
        uow.commit()
    assert _leases(uow_factory) == {}


def test_insert_race_returns_false_and_keeps_outer_transaction(uow_factory):
    with uow_factory() as uow:
        # 다른 요청이 SELECT와 INSERT 사이에 먼저 넣은 상황을 만든다.
        uow.session.add(SendLeaseRow(user_id="alice", lease_id="L0", expires_at=LATER))
        uow.session.flush()
        real_execute = uow.session.execute
        calls = {"n": 0}

        def first_select_sees_nothing(stmt, *a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:

                class Empty:
                    def first(self):
                        return None

                return Empty()
            return real_execute(stmt, *a, **kw)

        uow.session.execute = first_select_sees_nothing
        assert uow.send_leases.acquire("alice", "L1", NOW, LATER) is False
        uow.session.execute = real_execute
        uow.commit()  # 세이브포인트만 되돌려 바깥 트랜잭션은 살아 있다
    assert _leases(uow_factory) == {"alice": "L0"}


def test_takeover_race_loses_when_row_changed(uow_factory):
    assert _acquire(uow_factory, "alice", "L1")
    with uow_factory() as uow:
        real_execute = uow.session.execute
        calls = {"n": 0}

        def stale_select(stmt, *a, **kw):
            calls["n"] += 1
            if calls["n"] == 1:

                class Stale:
                    def first(self):
                        return ("GONE", NOW - timedelta(seconds=1))

                return Stale()
            return real_execute(stmt, *a, **kw)

        uow.session.execute = stale_select
        assert uow.send_leases.acquire("alice", "L2", NOW, LATER) is False
    assert _leases(uow_factory) == {"alice": "L1"}


def test_send_in_progress_error_shape():
    err = SendInProgressError()
    assert (err.code, err.http_status) == ("SEND_IN_PROGRESS", 409)
    assert err.message == "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."


def test_settings_default_lease_is_90_seconds():
    assert Settings(_env_file=None).send_lease_seconds == 90


@pytest.mark.parametrize("lease", [30, 10])
def test_settings_reject_lease_not_longer_than_llm_timeout(lease):
    with pytest.raises(ValidationError, match="SEND_LEASE_SECONDS"):
        Settings(_env_file=None, llm_timeout_seconds=30, send_lease_seconds=lease)


def test_holds_only_own_unexpired_lease(uow_factory):
    """적용 전 소유 확인 (KAN-36 spec 6.2, R-6)."""
    assert _acquire(uow_factory, "alice", "L1")
    with uow_factory() as uow:
        assert uow.send_leases.holds("alice", "L1", NOW)
        assert uow.send_leases.holds("alice", "L1", LATER - timedelta(seconds=1))
        assert not uow.send_leases.holds("alice", "L1", LATER)  # 만료 시각부터는 아님
        assert not uow.send_leases.holds("alice", "OTHER", NOW)
        assert not uow.send_leases.holds("bob", "L1", NOW)


# ---- 실제 두 세션 경합 (KAN-55 spec 5.1.4, PostgreSQL READ COMMITTED) ----
# 위 두 경합 테스트는 한 세션 안에서 SELECT 결과를 바꿔 재현해 PostgreSQL에서도 그대로 돈다.
# 여기서는 스레드 둘이 각자 세션으로 동시에 잡아 하나만 이기는지 본다.


def _race(uow_factory, user: str, now: datetime, expires: datetime) -> list[bool]:
    import threading

    barrier = threading.Barrier(2)
    results: list[bool] = []
    errors: list[BaseException] = []

    def acquire(lease: str) -> None:
        try:
            with uow_factory(write=True) as uow:
                barrier.wait(5)
                ok = uow.send_leases.acquire(user, lease, now, expires)
                uow.commit()
            results.append(ok)
        except BaseException as exc:  # 스레드 밖에서 확인한다
            errors.append(exc)

    threads = [threading.Thread(target=acquire, args=(f"{user}-{n}",)) for n in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert errors == []
    return results


@pytest.mark.pg
def test_insert_race_in_two_sessions_one_wins(pg_url):
    engine = memory_or_pg(pg_url)
    try:
        uow_factory = SqlUnitOfWorkFactory(engine)
        for n in range(10):
            assert sorted(_race(uow_factory, f"u{n}", NOW, LATER)) == [False, True]
        leases = _leases(uow_factory)
        assert len(leases) == 10
    finally:
        engine.dispose()


@pytest.mark.pg
def test_takeover_race_in_two_sessions_one_wins(pg_url):
    engine = memory_or_pg(pg_url)
    try:
        uow_factory = SqlUnitOfWorkFactory(engine)
        for n in range(10):
            assert _acquire(uow_factory, f"u{n}", "OLD")  # LATER에 만료
            new_expires = LATER + timedelta(seconds=60)
            assert sorted(_race(uow_factory, f"u{n}", LATER, new_expires)) == [False, True]
            assert _leases(uow_factory)[f"u{n}"] != "OLD"
    finally:
        engine.dispose()
