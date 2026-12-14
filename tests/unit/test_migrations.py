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
        # create_all을 쓰던 때(KAN-23 전)의 todos에는 0004의 칼럼이 없었다.
        conn.execute(text("ALTER TABLE todos DROP COLUMN repeat_rule"))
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


def test_0004_adds_repeat_rule_to_existing_db_with_rows(tmp_path):
    """0003까지 올라간 기존 DB에 행이 있어도 0004가 칼럼을 더하고 기존 행은 NULL(보통 할 일)."""
    from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory

    engine = build_engine(f"sqlite:///{tmp_path}/e.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0003_activity_records")
        assert "repeat_rule" not in {c["name"] for c in inspect(conn).get_columns("todos")}
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, due_date, created_at) "
                "VALUES ('t1', 'alice', '우유', 'OPEN', '2026-12-14', '2026-12-12 03:00:00')"
            )
        )
    run_migrations(engine)
    assert _head_revision(engine) == "0005_approval_requests"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT repeat_rule FROM todos")).scalar_one() is None
    with SqlUnitOfWorkFactory(engine)() as uow:
        todo = uow.todos.get("t1", "alice")
        assert todo is not None and todo.repeat is None and todo.title == "우유"
    assert _diff(engine) == []
    engine.dispose()


def test_0004_downgrade_drops_repeat_rule_and_keeps_rows(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/f.db")
    run_migrations(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, created_at, repeat_rule) "
                "VALUES ('t1', 'alice', '보고', 'OPEN', '2026-12-12 03:00:00', 'DAILY')"
            )
        )
        command.downgrade(alembic_config(conn), "0003_activity_records")
        assert "repeat_rule" not in {c["name"] for c in inspect(conn).get_columns("todos")}
        assert conn.execute(text("SELECT count(*) FROM todos")).scalar_one() == 1
    engine.dispose()


def test_0005_adds_approval_requests_to_existing_db(tmp_path):
    """0004까지 올라간 기존 DB에 0005가 승인 요청 테이블과 인덱스를 더한다 (KAN-36 spec 3.2)."""
    engine = build_engine(f"sqlite:///{tmp_path}/g.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0004_todo_repeat_rule")
        assert "approval_requests" not in inspect(conn).get_table_names()
    run_migrations(engine)
    assert _head_revision(engine) == "0005_approval_requests"
    with engine.connect() as conn:
        indexes = {i["name"]: i["unique"] for i in inspect(conn).get_indexes("approval_requests")}
    assert indexes == {
        "ix_approvals_user_status_created": False,
        "ix_approvals_user_conv_tool": False,
        "ux_approvals_activity": True,
    }
    assert _diff(engine) == []
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0004_todo_repeat_rule")
        assert "approval_requests" not in inspect(conn).get_table_names()
    engine.dispose()
