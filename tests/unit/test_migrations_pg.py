"""PostgreSQL 마이그레이션 검사 (KAN-55 spec 5.1.4, `AC26-1`). 모두 `pg` 표시.

SQLite 판은 `test_migrations.py`. 여기서는 운영과 같은 PostgreSQL에서 빈 DB 올리기, 왕복,
두 번 실행, 여러 파드가 동시에 시작할 때의 권고 잠금(`23_0001`)을 본다.
"""

from __future__ import annotations

import os
import threading

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text

from app.adapters.outbound.persistence.migrate import alembic_config, run_migrations
from app.adapters.outbound.persistence.orm import Base
from app.adapters.outbound.persistence.repositories import build_engine
from tests.pg import PG_URL_ENV

pytestmark = pytest.mark.pg


def _schema(engine) -> dict[str, tuple[set[str], set[str]]]:
    """표 이름 → (칼럼 이름, 인덱스 이름). alembic_version은 뺀다."""
    with engine.connect() as conn:
        insp = inspect(conn)
        return {
            name: (
                {c["name"] for c in insp.get_columns(name)},
                {i["name"] for i in insp.get_indexes(name)},
            )
            for name in insp.get_table_names()
            if name != "alembic_version"
        }


def _metadata_schema() -> dict[str, tuple[set[str], set[str]]]:
    return {
        name: ({c.name for c in table.columns}, {i.name for i in table.indexes})
        for name, table in Base.metadata.tables.items()
    }


def _head(engine) -> str:
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


@pytest.fixture
def engine(pg_url):
    engine = build_engine(pg_url)
    yield engine
    engine.dispose()


def test_ac26_1_pg_url_is_reachable():
    """`TEST_PG_URL` 오타로 `pg` 잡이 모두 건너뛰지 않게 이것만은 건너뛰지 않는다(5.1.4)."""
    url = os.environ.get(PG_URL_ENV)
    assert url, f"{PG_URL_ENV} 없음: pg 테스트가 모두 건너뛰어진다"
    admin = create_engine(url)
    try:
        with admin.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
            assert conn.dialect.name == "postgresql"
    finally:
        admin.dispose()


def test_ac26_1_upgrade_on_empty_db_matches_orm_metadata(engine):
    run_migrations(engine)
    assert _schema(engine) == _metadata_schema()


def test_ac26_1_downgrade_base_then_upgrade_head_roundtrip(engine):
    run_migrations(engine)
    head = _head(engine)
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "base")
    with engine.connect() as conn:
        assert set(inspect(conn).get_table_names()) <= {"alembic_version"}
    run_migrations(engine)
    assert _head(engine) == head
    assert _schema(engine) == _metadata_schema()


def test_ac26_1_run_twice_is_noop(engine):
    run_migrations(engine)
    head = _head(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, created_at) "
                "VALUES ('t1', 'alice', '우유', 'OPEN', '2026-12-12 03:00:00+00')"
            )
        )
    run_migrations(engine)
    assert _head(engine) == head
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM todos")).scalar_one() == 1


def test_ac26_1_concurrent_run_migrations(pg_url):
    """두 파드가 동시에 시작: 권고 잠금으로 하나만 적용하고 둘 다 예외 없이 끝난다(8.2)."""
    engines = [build_engine(pg_url) for _ in range(2)]
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def start(engine) -> None:
        try:
            barrier.wait(5)
            run_migrations(engine)
        except BaseException as exc:  # 스레드 밖에서 확인한다
            errors.append(exc)

    threads = [threading.Thread(target=start, args=(e,)) for e in engines]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        assert not any(t.is_alive() for t in threads)
        assert errors == []
        with engines[0].connect() as conn:
            versions = conn.execute(text("SELECT version_num FROM alembic_version")).all()
        assert len(versions) == 1
        assert _schema(engines[0]) == _metadata_schema()
    finally:
        for e in engines:
            e.dispose()
