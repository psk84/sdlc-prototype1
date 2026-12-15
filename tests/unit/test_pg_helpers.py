"""PostgreSQL 테스트 도우미와 `db` fixture 검사 (KAN-55 spec 5.1.3, `AC26-1`).

`[pg]`와 `pg` 표시 테스트는 CI `pg` 잡(`-m pg`)에서 돈다. 로컬은 `TEST_PG_URL`이 있을 때만.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect, text

from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.application.ports import SeqConflictError
from app.domain.models import Conversation, Message, Role
from tests.pg import (
    PG_URL_ENV,
    admin_url,
    database_name,
    hold_message_insert,
    lock_waiters,
    memory_or_pg,
    skips_fail_pg_run,
    wait_for_lock_wait,
)

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def test_ac26_1_admin_url_comes_only_from_test_pg_url(monkeypatch):
    monkeypatch.delenv(PG_URL_ENV, raising=False)
    assert admin_url() is None
    monkeypatch.setenv(PG_URL_ENV, "")
    assert admin_url() is None
    monkeypatch.setenv(PG_URL_ENV, "postgresql+psycopg://u:p@h:5432/postgres")
    assert admin_url() == "postgresql+psycopg://u:p@h:5432/postgres"
    assert database_name(admin_url()) == "postgres"


def test_ac26_1_db_fixture_gives_a_working_url(db):
    if db.startswith("sqlite"):
        assert db.startswith("sqlite:///") and db.endswith("/app.db")
    else:
        assert db.startswith("postgresql+psycopg://")
        assert database_name(db).startswith("t_") and len(database_name(db)) == 14


def test_ac26_1_memory_or_pg_runs_migrations(db):
    engine = memory_or_pg(db)
    try:
        with engine.connect() as conn:
            tables = set(inspect(conn).get_table_names())
            head = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert {"conversations", "messages", "todos", "send_leases"} <= tables
        assert head
        assert engine.dialect.name == ("sqlite" if db.startswith("sqlite") else "postgresql")
    finally:
        engine.dispose()


def _conversation(uow_factory) -> None:
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("c1", "alice", "대화", NOW, NOW))
        uow.messages.add(Message("m1", "c1", "alice", Role.USER, "안녕", 1, NOW))
        uow.commit()


def _insert_next(uow_factory, result: dict) -> None:
    """앱 저장소로 그 대화의 다음 순번 메시지를 넣는다(스레드에서)."""
    try:
        with uow_factory(write=True) as uow:
            seq = uow.messages.next_seq("c1")
            uow.messages.add(Message("m-app", "c1", "alice", Role.NOTICE, "알림", seq, NOW))
            uow.commit()
        result["seq"] = seq
    except Exception as exc:  # 스레드 밖에서 확인한다
        result["error"] = exc


@pytest.mark.pg
@pytest.mark.parametrize("ending", ["commit", "rollback"])
def test_ac26_1_held_insert_makes_the_other_session_wait(pg_admin, pg_url, ending):
    """두 세션 재현(I-43): 붙잡은 순번을 넣으려는 쪽은 기다리고, 붙잡은 쪽이 커밋하면 충돌한다."""
    engine = memory_or_pg(pg_url)
    uow_factory = SqlUnitOfWorkFactory(engine)
    dbname = database_name(pg_url)
    try:
        _conversation(uow_factory)
        result: dict = {}
        with hold_message_insert(engine, "c1", "alice") as held:
            assert held.seq == 2
            worker = threading.Thread(target=_insert_next, args=(uow_factory, result))
            worker.start()
            wait_for_lock_wait(pg_admin, dbname)
            assert lock_waiters(pg_admin, dbname) == 1
            assert worker.is_alive() and result == {}
            if ending == "commit":
                held.commit()
            else:
                held.rollback()
            worker.join(10)
        assert not worker.is_alive()
        with engine.connect() as conn:
            seqs = conn.execute(text("SELECT seq FROM messages ORDER BY seq")).scalars().all()
        if ending == "commit":
            assert isinstance(result.get("error"), SeqConflictError)
            assert seqs == [1, 2]
        else:
            assert result == {"seq": 2}
            assert seqs == [1, 2]
    finally:
        engine.dispose()


@pytest.mark.pg
def test_ac26_1_held_insert_rolls_back_when_left_open(pg_url):
    engine = memory_or_pg(pg_url)
    try:
        _conversation(SqlUnitOfWorkFactory(engine))
        with hold_message_insert(engine, "c1", "alice") as held:
            assert held.seq == 2
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM messages")).scalar_one() == 1
    finally:
        engine.dispose()


@pytest.mark.pg
def test_ac26_1_wait_for_lock_wait_times_out_without_waiters(pg_admin, pg_url):
    with pytest.raises(AssertionError, match="잠금 대기"):
        wait_for_lock_wait(pg_admin, database_name(pg_url), timeout=0.05)


def test_ac26_1_skips_fail_only_a_pg_run_with_test_pg_url():
    """spec 5.1.2: CI `pg` 잡(`-m pg`, `TEST_PG_URL` 있음)은 건너뜀 0이어야 한다(리뷰 R-1)."""
    url = "postgresql+psycopg://u:p@h:5432/postgres"
    assert skips_fail_pg_run("pg", url, 1)
    assert skips_fail_pg_run(" pg ", url, 3)
    assert not skips_fail_pg_run("pg", url, 0)
    # URL이 없으면 도달 검사가 실패를 맡고, 나머지는 W-10대로 건너뛴다
    assert not skips_fail_pg_run("pg", None, 20)
    # 기본 실행·다른 표시의 건너뜀(live 등)은 그대로
    assert not skips_fail_pg_run("not ui and not perf and not live and not pg", url, 3)
    assert not skips_fail_pg_run("live", url, 3)
    assert not skips_fail_pg_run("", url, 3)
