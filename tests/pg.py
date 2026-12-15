"""PostgreSQL 테스트 도우미 (KAN-55 spec 5.1.3, `AC26-1`).

- `pg_url`: 테스트마다 새 데이터베이스를 만들어 그 URL을 준다(W-9). `TEST_PG_URL`이 없으면
  건너뛴다(W-10). CI `pg` 잡에서는 `test_ac26_1_pg_url_is_reachable`이 건너뜀을 막는다.
- `memory_or_pg(db)`: 저장소 단위 테스트용 엔진. sqlite는 메모리, pg는 `pg_url`. 둘 다 마이그레이션.
- `wait_for_lock_wait`: 상대 세션이 잠금에서 기다리는지 `pg_stat_activity`로 본다(고정 sleep 없음).
- `hold_message_insert`: 다른 연결에서 그 대화의 다음 순번 알림 메시지를 넣고 커밋하지 않은 채
  붙잡는다. 리뷰어의 "두 세션 재현"을 테스트로 옮긴 것(I-43).

데이터베이스 이름은 `t_<uuid 12자리>`라 사용자 정보가 없다(spec 12장).
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import build_engine

PG_URL_ENV = "TEST_PG_URL"


def admin_url() -> str | None:
    """관리 연결 URL. 테스트·CI 전용이라 앱 `Settings`에 넣지 않는다(spec 10장)."""
    return os.environ.get(PG_URL_ENV) or None


def skips_fail_pg_run(markexpr: str, url: str | None, skipped: int) -> bool:
    """`TEST_PG_URL`이 있는 `-m pg` 실행(CI `pg` 잡)에서 건너뜀이 하나라도 있으면 참.

    spec 5.1.2 "CI `pg` 잡에서는 건너뜀이 0개여야 한다". 도달 검사는 URL이 없을 때만 막으므로,
    다른 사유의 건너뜀도 잡을 실패시킨다(리뷰 R-1). `tests/conftest.py`의 `pytest_sessionfinish`.
    """
    return markexpr.strip() == "pg" and url is not None and skipped > 0


def database_name(url: str) -> str:
    name = make_url(url).database
    assert name, url
    return name


@pytest.fixture
def pg_admin() -> Iterator[Engine]:
    """`TEST_PG_URL`로 연 AUTOCOMMIT 관리 엔진. 없으면 건너뛴다(W-10)."""
    url = admin_url()
    if url is None:
        pytest.skip(f"{PG_URL_ENV} 없음")
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    yield engine
    engine.dispose()


@pytest.fixture
def pg_url(pg_admin: Engine) -> Iterator[str]:
    """테스트마다 새 데이터베이스 `t_<hex12>`의 URL. 끝나면 남은 연결째 지운다."""
    name = f"t_{uuid.uuid4().hex[:12]}"
    with pg_admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield make_url(pg_admin.url).set(database=name).render_as_string(hide_password=False)
    finally:
        with pg_admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def memory_or_pg(db: str) -> Engine:
    """`db` fixture 값으로 마이그레이션한 엔진. sqlite는 지금처럼 메모리 DB를 쓴다."""
    engine = build_engine("sqlite://" if db.startswith("sqlite") else db)
    run_migrations(engine)
    return engine


def lock_waiters(admin: Engine, dbname: str) -> int:
    with admin.connect() as conn:
        return int(
            conn.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = :d AND wait_event_type = 'Lock'"
                ),
                {"d": dbname},
            ).scalar_one()
        )


def wait_for_lock_wait(admin: Engine, dbname: str, timeout: float = 5, count: int = 1) -> None:
    """그 데이터베이스에서 잠금을 기다리는 세션이 `count`개 생길 때까지 기다린다."""
    deadline = time.monotonic() + timeout
    while lock_waiters(admin, dbname) < count:
        if time.monotonic() > deadline:
            raise AssertionError(f"{timeout}초 안에 잠금 대기 세션 {count}개가 생기지 않음")
        time.sleep(0.01)


class HeldInsert:
    """`hold_message_insert`가 주는 손잡이. `seq`는 붙잡은 순번."""

    def __init__(self, conn: Connection, seq: int) -> None:
        self._conn = conn
        self.seq = seq
        self.done = False

    def commit(self) -> None:
        self._conn.commit()
        self.done = True

    def rollback(self) -> None:
        self._conn.rollback()
        self.done = True


@contextmanager
def hold_message_insert(engine: Engine, conversation_id: str, user_id: str) -> Iterator[HeldInsert]:
    """다른 연결에서 그 대화의 다음 순번으로 `notice` 메시지를 넣고 커밋하지 않은 채 둔다.

    같은 순번을 넣으려는 다른 트랜잭션은 유일 인덱스에서 이 트랜잭션이 끝나기를 기다린다.
    `commit()`하면 상대는 `UniqueViolation`(앱에서는 `SeqConflictError`)을 받는다.
    부르지 않고 나가면 되돌린다.
    """
    with engine.connect() as conn:
        seq = conn.execute(
            text("SELECT coalesce(max(seq), 0) + 1 FROM messages WHERE conversation_id = :c"),
            {"c": conversation_id},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO messages (id, conversation_id, user_id, role, content, seq, "
                "created_at) VALUES (:id, :c, :u, 'notice', :content, :seq, :at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "c": conversation_id,
                "u": user_id,
                "content": "다른 알림",
                "seq": seq,
                "at": datetime.now(UTC),
            },
        )
        held = HeldInsert(conn, int(seq))
        try:
            yield held
        finally:
            if not held.done:
                conn.rollback()
