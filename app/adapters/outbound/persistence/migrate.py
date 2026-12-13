"""Alembic 마이그레이션 실행 (KAN-23 spec 3장, DH-6).

`alembic.ini` 없이 코드로 설정을 만든다. 앱 시작 시(`container.py`)와 개발자 명령
`uv run python -m app.adapters.outbound.persistence.migrate`가 이 함수를 부른다.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, inspect, text

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
INITIAL_REVISION = "0001_initial"
# PostgreSQL에서 파드 여러 개가 동시에 시작해도 한 번만 실행되게 잡는 잠금 키 (SQ-1).
ADVISORY_LOCK_KEY = 23_0001


def alembic_config(connection: Connection) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["connection"] = connection
    return config


def run_migrations(engine: Engine) -> None:
    """DB를 최신(head)으로 올린다. `create_all`로 만든 기존 DB는 0001로 stamp한 뒤 올린다."""
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY})
        config = alembic_config(connection)
        tables = set(inspect(connection).get_table_names())
        if "todos" in tables and "alembic_version" not in tables:
            command.stamp(config, INITIAL_REVISION)
        command.upgrade(config, "head")


def main() -> None:  # pragma: no cover - 개발자 명령
    from app.adapters.outbound.persistence.repositories import build_engine
    from app.config import get_settings

    engine = build_engine(get_settings().database_url)
    try:
        run_migrations(engine)
    finally:
        engine.dispose()


if __name__ == "__main__":  # pragma: no cover
    main()
