"""마이그레이션 검사 (KAN-23 spec 3장, H-12)."""

from __future__ import annotations

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.adapters.outbound.persistence.migrate import alembic_config, run_migrations
from app.adapters.outbound.persistence.orm import Base
from app.adapters.outbound.persistence.repositories import build_engine


def _head_revision(engine) -> str:
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


def _diff(engine) -> list:
    with engine.connect() as conn:
        return compare_metadata(MigrationContext.configure(conn), Base.metadata)


def test_upgrade_on_empty_db_matches_orm_metadata(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/a.db")
    run_migrations(engine)
    assert _diff(engine) == []
    engine.dispose()


def test_db_made_by_create_all_is_stamped_then_upgraded(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/b.db")
    initial = [Base.metadata.tables[n] for n in ("conversations", "messages", "todos")]
    Base.metadata.create_all(engine, tables=initial)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, created_at) "
                "VALUES ('t1', 'alice', '우유', 'OPEN', '2026-12-12 03:00:00')"
            )
        )
    run_migrations(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM todos")).scalar_one() == 1
    assert _diff(engine) == []
    engine.dispose()


def test_run_twice_is_noop(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/c.db")
    run_migrations(engine)
    head = _head_revision(engine)
    run_migrations(engine)
    assert _head_revision(engine) == head
    engine.dispose()


def test_downgrade_base_then_upgrade_head_roundtrip(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/d.db")
    run_migrations(engine)
    head = _head_revision(engine)
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "base")
    with engine.connect() as conn:
        assert set(inspect(conn).get_table_names()) <= {"alembic_version"}
    run_migrations(engine)
    assert _head_revision(engine) == head
    assert _diff(engine) == []
    engine.dispose()


def test_memory_db_migrates_on_same_connection():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    with engine.connect() as conn:
        assert {"conversations", "messages", "todos"} <= set(inspect(conn).get_table_names())
    engine.dispose()
