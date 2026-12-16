"""마이그레이션 검사 (KAN-23 spec 3장, H-12)."""

from __future__ import annotations

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.adapters.outbound.persistence.migrate import alembic_config, run_migrations
from app.adapters.outbound.persistence.orm import Base
from app.adapters.outbound.persistence.repositories import build_engine

# 기대 바뀜(I-28): 0009 → 0010_push_subscriptions(KAN-54 7a) → 0011_call_lines(KAN-56 10a)
# → 0012_morning_brief_settings(KAN-54 8a) → 0013_call_access_logs(KAN-56 10b)
HEAD = "0013_call_access_logs"
REMINDER_COLUMNS = {"remind_at", "reminder_state", "reminder_conversation_id", "reminder_fired_at"}
USAGE_COLUMNS = {
    "usage_input_tokens",
    "usage_output_tokens",
    "usage_cache_read_tokens",
    "usage_cache_write_tokens",
}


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
        # messages에도 0006(KAN-46)의 사용량 칼럼이 없었다.
        for name in sorted(USAGE_COLUMNS):
            conn.execute(text(f"ALTER TABLE messages DROP COLUMN {name}"))
        # todos에도 0007(KAN-47)의 알림 칼럼과 인덱스, 0009(KAN-55)의 인덱스가 없었다.
        conn.execute(text("DROP INDEX ix_todos_user_reminder"))
        conn.execute(text("DROP INDEX ix_todos_reminder_due"))
        for name in sorted(REMINDER_COLUMNS):
            conn.execute(text(f"ALTER TABLE todos DROP COLUMN {name}"))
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
    assert _head_revision(engine) == HEAD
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
    assert _head_revision(engine) == HEAD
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


def test_0006_adds_usage_columns_and_keeps_old_rows_null(tmp_path):
    """0005 DB에 0006이 사용량 칼럼 4개를 더하고 기존 행은 NULL (KAN-46 spec 3.2)."""
    from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory

    engine = build_engine(f"sqlite:///{tmp_path}/h.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0005_approval_requests")
        assert not USAGE_COLUMNS & {c["name"] for c in inspect(conn).get_columns("messages")}
        conn.execute(
            text(
                "INSERT INTO conversations (id, user_id, title, created_at, last_message_at) "
                "VALUES ('c1', 'alice', '대화', '2026-12-12 03:00:00', '2026-12-12 03:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO messages (id, conversation_id, user_id, role, content, seq, "
                "created_at) VALUES ('m1', 'c1', 'alice', 'assistant', '답', 1, "
                "'2026-12-12 03:00:00')"
            )
        )
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    with engine.connect() as conn:
        columns = {c["name"]: c["nullable"] for c in inspect(conn).get_columns("messages")}
        assert all(columns[name] for name in USAGE_COLUMNS)
        row = conn.execute(text("SELECT usage_input_tokens, usage_output_tokens FROM messages"))
        assert row.one() == (None, None)
    with SqlUnitOfWorkFactory(engine)() as uow:
        (message,) = uow.messages.list_all("c1")
        assert message.usage is None
    assert _diff(engine) == []
    engine.dispose()


def test_0006_downgrade_drops_usage_columns_and_keeps_rows(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/i.db")
    run_migrations(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO conversations (id, user_id, title, created_at, last_message_at) "
                "VALUES ('c1', 'alice', '대화', '2026-12-12 03:00:00', '2026-12-12 03:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO messages (id, conversation_id, user_id, role, content, seq, "
                "created_at, usage_input_tokens) VALUES ('m1', 'c1', 'alice', 'assistant', "
                "'답', 1, '2026-12-12 03:00:00', 5)"
            )
        )
        command.downgrade(alembic_config(conn), "0005_approval_requests")
        assert not USAGE_COLUMNS & {c["name"] for c in inspect(conn).get_columns("messages")}
        assert conn.execute(text("SELECT count(*) FROM messages")).scalar_one() == 1
    engine.dispose()


def test_0007_adds_reminder_columns_and_keeps_old_rows_null(tmp_path):
    """0006 DB에 0007이 알림 칼럼 4개와 인덱스를 더하고 기존 행은 알림 없음 (KAN-47 spec 9.1)."""
    from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory

    engine = build_engine(f"sqlite:///{tmp_path}/j.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0006_message_usage")
        assert not REMINDER_COLUMNS & {c["name"] for c in inspect(conn).get_columns("todos")}
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, created_at) "
                "VALUES ('t1', 'alice', '보고서', 'OPEN', '2026-12-12 03:00:00')"
            )
        )
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    with engine.connect() as conn:
        columns = {c["name"]: c["nullable"] for c in inspect(conn).get_columns("todos")}
        assert all(columns[name] for name in REMINDER_COLUMNS)
        indexes = {i["name"]: i["column_names"] for i in inspect(conn).get_indexes("todos")}
        assert indexes["ix_todos_reminder_due"] == ["reminder_state", "remind_at"]
    with SqlUnitOfWorkFactory(engine)() as uow:
        todo = uow.todos.get("t1", "alice")
        assert todo is not None and todo.remind_at is None and todo.reminder_state is None
    assert _diff(engine) == []
    engine.dispose()


def test_0007_downgrade_drops_reminder_columns_and_keeps_rows(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/k.db")
    run_migrations(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, created_at, remind_at, "
                "reminder_state) VALUES ('t1', 'alice', '보고서', 'OPEN', "
                "'2026-12-12 03:00:00', '2026-12-13 00:00:00', 'SCHEDULED')"
            )
        )
        command.downgrade(alembic_config(conn), "0006_message_usage")
        assert not REMINDER_COLUMNS & {c["name"] for c in inspect(conn).get_columns("todos")}
        assert "ix_todos_reminder_due" not in {
            i["name"] for i in inspect(conn).get_indexes("todos")
        }
        assert conn.execute(text("SELECT count(*) FROM todos")).scalar_one() == 1
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    assert _diff(engine) == []
    engine.dispose()


def test_0008_adds_calls_table_and_downgrade_drops_it(tmp_path):
    """0007 DB에 0008이 calls 테이블과 색인 넷을 더하고, 내리면 지운다 (KAN-56 spec 10.1·10.2)."""
    engine = build_engine(f"sqlite:///{tmp_path}/a.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0007_todo_reminder")
    assert "calls" not in inspect(engine).get_table_names()
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("calls")}
    assert set(indexes) == {
        "ux_calls_approval",
        "ix_calls_user_placed",
        "ix_calls_status_ended",
        "ux_calls_user_active",
    }
    assert indexes["ux_calls_user_active"]["unique"]
    assert indexes["ux_calls_user_active"]["column_names"] == ["user_id"]
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0007_todo_reminder")
    assert "calls" not in inspect(engine).get_table_names()
    assert _head_revision(engine) == "0007_todo_reminder"
    engine.dispose()


def test_0009_adds_user_reminder_index_and_downgrade_drops_it(tmp_path):
    """0008 DB에 0009가 사용자·알림 상태 인덱스를 더하고, 내리면 지운다 (KAN-55 spec 8.1)."""
    engine = build_engine(f"sqlite:///{tmp_path}/a.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0008_calls")
    assert "ix_todos_user_reminder" not in {i["name"] for i in inspect(engine).get_indexes("todos")}
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("todos")}
    assert indexes["ix_todos_user_reminder"]["column_names"] == ["user_id", "reminder_state"]
    assert _diff(engine) == []
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0008_calls")
    assert "ix_todos_user_reminder" not in {i["name"] for i in inspect(engine).get_indexes("todos")}
    assert _head_revision(engine) == "0008_calls"
    engine.dispose()


def test_0011_adds_call_lines_table_and_downgrade_drops_it(tmp_path):
    """0010 DB에 0011이 call_lines(기본 키 call_id·seq)를 더하고, 내리면 지운다 (spec 10.1)."""
    engine = build_engine(f"sqlite:///{tmp_path}/a.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0010_push_subscriptions")
    assert "call_lines" not in inspect(engine).get_table_names()
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    assert inspect(engine).get_pk_constraint("call_lines")["constrained_columns"] == [
        "call_id",
        "seq",
    ]
    (fk,) = inspect(engine).get_foreign_keys("call_lines")
    assert (fk["referred_table"], fk["options"].get("ondelete")) == ("calls", "CASCADE")
    assert _diff(engine) == []
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0010_push_subscriptions")
    assert "call_lines" not in inspect(engine).get_table_names()


def test_0013_adds_call_access_logs_and_downgrade_drops_it(tmp_path):
    """0011 DB에 0013이 call_access_logs(통화 FK 없음, 색인 call_id·viewed_at)를 더한다 (10.1)."""
    engine = build_engine(f"sqlite:///{tmp_path}/a.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0011_call_lines")
    assert "call_access_logs" not in inspect(engine).get_table_names()
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    columns = {c["name"]: c for c in inspect(engine).get_columns("call_access_logs")}
    assert set(columns) == {"id", "user_id", "call_id", "viewed_at"}
    assert not any(c["nullable"] for c in columns.values())
    assert inspect(engine).get_foreign_keys("call_access_logs") == []
    (index,) = inspect(engine).get_indexes("call_access_logs")
    assert (index["name"], index["column_names"]) == (
        "ix_call_access_logs_call_viewed",
        ["call_id", "viewed_at"],
    )
    assert _diff(engine) == []
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0011_call_lines")
    assert "call_access_logs" not in inspect(engine).get_table_names()
    assert "call_lines" in inspect(engine).get_table_names()
    engine.dispose()


def test_0010_adds_push_subscriptions_and_downgrade_drops_it(tmp_path):
    """0009 DB에 0010이 push_subscriptions와 인덱스 둘을 더하고, 내리면 지운다 (KAN-54 spec 9.1)."""
    engine = build_engine(f"sqlite:///{tmp_path}/a.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0009_todo_user_reminder_index")
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, created_at) "
                "VALUES ('t1', 'alice', '보고서', 'OPEN', '2026-12-12 03:00:00')"
            )
        )
    assert "push_subscriptions" not in inspect(engine).get_table_names()
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("push_subscriptions")}
    assert set(indexes) == {"ux_push_endpoint", "ix_push_user_created"}
    assert indexes["ux_push_endpoint"]["unique"]
    assert indexes["ux_push_endpoint"]["column_names"] == ["endpoint"]
    assert indexes["ix_push_user_created"]["column_names"] == ["user_id", "created_at"]
    assert _diff(engine) == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM todos")).scalar_one() == 1
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0009_todo_user_reminder_index")
    assert "push_subscriptions" not in inspect(engine).get_table_names()
    assert _head_revision(engine) == "0009_todo_user_reminder_index"
    engine.dispose()


def test_0012_adds_morning_brief_settings_and_downgrade_drops_it(tmp_path):
    """0011 DB에 0012가 morning_brief_settings와 인덱스를 더하고, 내리면 지운다 (spec 9.1)."""
    engine = build_engine(f"sqlite:///{tmp_path}/a.db")
    with engine.begin() as conn:
        command.upgrade(alembic_config(conn), "0011_call_lines")
        conn.execute(
            text(
                "INSERT INTO todos (id, user_id, title, status, created_at) "
                "VALUES ('t1', 'alice', '보고서', 'OPEN', '2026-12-12 03:00:00')"
            )
        )
    assert "morning_brief_settings" not in inspect(engine).get_table_names()
    run_migrations(engine)
    assert _head_revision(engine) == HEAD
    columns = {c["name"]: c for c in inspect(engine).get_columns("morning_brief_settings")}
    assert list(columns) == [
        "user_id",
        "enabled",
        "minute",
        "last_date",
        "last_result",
        "updated_at",
    ]
    assert [n for n, c in columns.items() if c["nullable"]] == ["last_date", "last_result"]
    pk = inspect(engine).get_pk_constraint("morning_brief_settings")
    assert pk["constrained_columns"] == ["user_id"]
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("morning_brief_settings")}
    assert set(indexes) == {"ix_morning_brief_due"}
    assert indexes["ix_morning_brief_due"]["column_names"] == ["enabled", "minute"]
    assert not indexes["ix_morning_brief_due"]["unique"]
    assert _diff(engine) == []
    with engine.begin() as conn:
        # 기본값: 꺼짐, 08:00 (spec 9.1)
        conn.execute(
            text(
                "INSERT INTO morning_brief_settings (user_id, updated_at) "
                "VALUES ('alice', '2026-12-12 03:00:00')"
            )
        )
        row = conn.execute(text("SELECT enabled, minute, last_date FROM morning_brief_settings"))
        assert tuple(row.one()) == (0, 480, None)
        assert conn.execute(text("SELECT count(*) FROM todos")).scalar_one() == 1
        command.downgrade(alembic_config(conn), "0011_call_lines")
    assert "morning_brief_settings" not in inspect(engine).get_table_names()
    assert _head_revision(engine) == "0011_call_lines"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM todos")).scalar_one() == 1
    engine.dispose()
