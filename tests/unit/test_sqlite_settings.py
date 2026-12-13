"""SQLite 설정 (KAN-23 spec 4.6): WAL, busy_timeout, 쓰기 UnitOfWork의 BEGIN IMMEDIATE."""

from __future__ import annotations

import pytest
from sqlalchemy import event, text

from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine


@pytest.fixture
def file_engine(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/s.db")
    run_migrations(engine)
    yield engine
    engine.dispose()


def _begins(engine) -> list[str]:
    seen: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def _capture(conn, cursor, statement, *args):  # type: ignore[no-untyped-def]
        if statement.startswith("BEGIN"):
            seen.append(statement)

    return seen


def test_file_db_uses_wal_and_busy_timeout(file_engine):
    with file_engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000


def test_memory_db_does_not_use_wal():
    engine = build_engine("sqlite://")
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "memory"
    engine.dispose()


def test_write_uow_begins_immediate_and_read_uow_deferred(file_engine):
    seen = _begins(file_engine)
    factory = SqlUnitOfWorkFactory(file_engine)
    with factory(write=True) as uow:
        uow.session.execute(text("SELECT 1"))
    with factory() as uow:
        uow.session.execute(text("SELECT 1"))
    assert seen == ["BEGIN IMMEDIATE", "BEGIN"]


def test_write_uow_holds_write_lock_from_the_start(file_engine):
    import sqlite3

    factory = SqlUnitOfWorkFactory(file_engine)
    path = file_engine.url.database
    with factory(write=True):
        other = sqlite3.connect(path, timeout=0, isolation_level=None)
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            other.execute("BEGIN IMMEDIATE")
        other.execute("SELECT count(*) FROM todos").fetchone()  # WAL: 읽기는 막히지 않는다
        other.close()


def test_rolled_back_write_leaves_no_rows(file_engine):
    factory = SqlUnitOfWorkFactory(file_engine)
    with factory(write=True) as uow:
        uow.session.execute(
            text(
                "INSERT INTO send_leases (user_id, lease_id, expires_at) "
                "VALUES ('a', 'l', '2026-12-12 03:00:00')"
            )
        )
    with factory() as uow:
        assert uow.session.execute(text("SELECT count(*) FROM send_leases")).scalar() == 0
