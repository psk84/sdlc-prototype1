"""KAN-54 PR 8a 인수 테스트 (QA): 아침 브리핑 설정 테이블, 마이그레이션, 설정 저장 경합.

SQLite 파일과 PostgreSQL(`db` fixture, `-m pg`) 둘로 돈다.
기대값은 docs/specs/KAN-54/spec.md 9.1(테이블 `morning_brief_settings`, 인덱스
`ix_morning_brief_due(enabled, minute)`), 9.2(새 테이블만, downgrade는 인덱스와 테이블을 지움),
9.3(`save_settings`는 `ON CONFLICT DO UPDATE`, `last_*`는 넣을 때만 NULL, `claim`은 조건부 갱신),
9.4(브리핑 확인과 설정 저장이 겹침, 처음 저장 둘이 동시에), 6.4-2(저장은 `last_*`를 쓰지 않음)에서
가져온다. 마이그레이션 번호는 PR 본문 "마이그레이션"(`0012_morning_brief_settings`,
down `0011_call_lines`)을 따른다.
쓰는 것: 공개 HTTP API, 하네스(`db`·`pg_url`·`pg_admin` fixture, FixedClock,
`tests/pg.py`의 `wait_for_lock_wait`), PR 본문 "QA에 넘길 것"의 `uow.morning_briefs.get`·`claim`,
`run_migrations`, alembic downgrade(기존 QA 테스트 `test_qa_ac24_push_storage.py`와 같은 방식).
애플리케이션 코드와 Dev 테스트는 읽지 않았다.
"""

from __future__ import annotations

import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, text
from sqlalchemy import types as sqltypes
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

import app.adapters.outbound.persistence.migrate as migrate_module
from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.orm import Base
from app.adapters.outbound.persistence.repositories import build_engine
from app.adapters.outbound.push.fake import FakePush
from app.config import Settings
from app.domain.models import BriefResult
from app.main import create_app
from tests.acceptance.helpers import h
from tests.pg import wait_for_lock_wait
from tests.push_keys import subscription_body

# 기대 바뀜(I-28): head가 0012 → 0013_call_access_logs (KAN-56 10b가 0012 뒤에 이어짐).
# 0011로 내리면 0013이 만든 call_access_logs도 함께 내려간다
HEAD = "0013_call_access_logs"
LATER_TABLES = {"call_access_logs"}
PREV = "0011_call_lines"
TABLE = "morning_brief_settings"
DUE = "ix_morning_brief_due"
PATH = "/v1/morning-brief"
DEC13 = date(2026, 12, 13)


def kst(day: int, hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, second, tzinfo=UTC) - timedelta(hours=9)


@pytest.fixture
def settings(db: str) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


def alembic_config(conn) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(migrate_module.__file__).parent / "migrations"))
    cfg.attributes["connection"] = conn
    return cfg


def version(engine: Engine) -> str:
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


def stored(container, user: str = "alice"):
    with container.uow_factory() as uow:
        return uow.morning_briefs.get(user)


def _run_together(n: int, fn) -> list:
    barrier = threading.Barrier(n)
    results: list = [None] * n
    errors: list = []

    def worker(i: int) -> None:
        try:
            barrier.wait(timeout=10)
            results[i] = fn(i)
        except Exception as exc:  # noqa: BLE001 - 테스트가 아래에서 확인
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == [], errors
    return results


# ---------------------------------------------------------------- 9.1·9.2 마이그레이션


def test_ac25_brief_table_matches_spec_and_orm(container):
    """9.1: 칼럼·형·널 허용, PK `user_id`, `ix_morning_brief_due(enabled, minute)`.
    head는 0012. ORM과 차이 없음."""
    engine = container.engine
    assert version(engine) == HEAD
    insp = inspect(engine)
    cols = {c["name"]: c for c in insp.get_columns(TABLE)}
    assert set(cols) == {"user_id", "enabled", "minute", "last_date", "last_result", "updated_at"}
    nullable = {n: c["nullable"] for n, c in cols.items()}
    assert nullable == {
        "user_id": False,
        "enabled": False,
        "minute": False,
        "last_date": True,
        "last_result": True,
        "updated_at": False,
    }
    assert isinstance(cols["user_id"]["type"], sqltypes.String)
    assert cols["user_id"]["type"].length == 64
    assert isinstance(cols["enabled"]["type"], sqltypes.Boolean)
    assert isinstance(cols["minute"]["type"], sqltypes.Integer)
    assert isinstance(cols["last_date"]["type"], sqltypes.Date)
    assert not isinstance(cols["last_date"]["type"], sqltypes.DateTime)
    assert isinstance(cols["last_result"]["type"], sqltypes.String)
    assert cols["last_result"]["type"].length == 10
    assert isinstance(cols["updated_at"]["type"], sqltypes.DateTime)
    assert insp.get_pk_constraint(TABLE)["constrained_columns"] == ["user_id"]
    ix = {i["name"]: (tuple(i["column_names"]), bool(i["unique"])) for i in insp.get_indexes(TABLE)}
    assert ix[DUE] == (("enabled", "minute"), False)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], diff


def test_ac25_brief_migration_down_and_up_only_touches_brief_table(client, container, clock):
    """9.2: 새 테이블만 만들고 기존 행을 바꾸지 않는다. 0011로 내리면 이 테이블만 사라지고
    다른 테이블과 자료(대화, 푸시 등록)는 그대로. 다시 올리면 돌아오고 API가 돈다."""
    engine = container.engine
    clock.set(kst(13, 6))
    conv = client.post("/v1/conversations", json={}, headers=h()).json()["id"]
    sub = client.post(
        "/v1/push/subscriptions",
        json=subscription_body("https://fcm.googleapis.com/fcm/send/brief-mig"),
        headers=h(),
    )
    assert sub.status_code == 201, sub.text
    assert client.put(PATH, json={"enabled": True, "time": "07:30"}, headers=h()).status_code == 200
    tables_before = set(inspect(engine).get_table_names())
    assert TABLE in tables_before

    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), PREV)
    assert version(engine) == PREV
    assert set(inspect(engine).get_table_names()) == tables_before - {TABLE} - LATER_TABLES
    assert client.get(f"/v1/conversations/{conv}/messages", headers=h()).status_code == 200
    assert [s["id"] for s in client.get("/v1/push", headers=h()).json()["subscriptions"]] == [
        sub.json()["id"]
    ]

    run_migrations(engine)
    assert version(engine) == HEAD
    assert set(inspect(engine).get_table_names()) == tables_before
    ix = {i["name"]: tuple(i["column_names"]) for i in inspect(engine).get_indexes(TABLE)}
    assert ix[DUE] == ("enabled", "minute")
    # 테이블이 새로 만들어져 설정은 기본값
    assert client.get(PATH, headers=h()).json() == {"enabled": False, "time": "08:00"}
    assert client.put(PATH, json={"enabled": True, "time": "09:00"}, headers=h()).status_code == 200
    assert client.get(PATH, headers=h()).json() == {"enabled": True, "time": "09:00"}
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], diff


def test_ac25_fresh_database_upgrades_to_0012_twice(db):
    """빈 데이터베이스에서 head까지, 두 번째 실행은 아무것도 안 한다. 사슬 0011 → 0012."""
    engine = build_engine(db)
    try:
        run_migrations(engine)
        run_migrations(engine)
        assert version(engine) == HEAD
        assert TABLE in inspect(engine).get_table_names()
        with engine.begin() as conn:
            command.downgrade(alembic_config(conn), PREV)
        assert version(engine) == PREV
        assert TABLE not in inspect(engine).get_table_names()
        run_migrations(engine)
        assert version(engine) == HEAD
    finally:
        engine.dispose()


def test_ac25_one_settings_row_per_user_in_the_database(container):
    """3.3·9.1: 사용자당 한 줄(PK `user_id`). 같은 사용자 줄을 둘 넣으면 DB가 막는다."""
    sql = text(
        f"INSERT INTO {TABLE} (user_id, enabled, minute, updated_at) "
        "VALUES (:u, :e, 480, '2026-12-12 03:00:00')"
    )
    with container.engine.begin() as conn:
        conn.execute(sql, {"u": "alice", "e": False})
    with pytest.raises(IntegrityError), container.engine.begin() as conn:
        conn.execute(sql, {"u": "alice", "e": True})


# ---------------------------------------------------------------- 9.4 경합


def test_ac25_5_first_put_twice_concurrently_keeps_one_row(client, container, clock):
    """9.4 셋째 줄: 줄 없는 사용자의 처음 저장 둘이 동시에 → 둘 다 200, 한 줄, 값은 둘 중 하나
    (나중 값). 500 없음. 사용자 여럿으로 다섯 번."""
    clock.set(kst(13, 6))
    bodies = [{"enabled": True, "time": "07:30"}, {"enabled": False, "time": "10:00"}]
    for n in range(5):
        user = f"race{n}"
        resps = _run_together(
            2, lambda i, user=user: client.put(PATH, json=bodies[i], headers=h(user))
        )
        assert [r.status_code for r in resps] == [200, 200], [r.text for r in resps]
        assert [r.json() for r in resps] == bodies
        final = client.get(PATH, headers=h(user)).json()
        assert final in bodies
        row = stored(container, user)
        assert (row.enabled, row.minute) == (final["enabled"], 450 if final["enabled"] else 600)
        assert row.last_date is None and row.last_result is None
        with container.engine.connect() as conn:
            count = conn.execute(
                text(f"SELECT count(*) FROM {TABLE} WHERE user_id = :u"), {"u": user}
            ).scalar_one()
        assert count == 1


def test_ac25_5_claim_and_turning_off_together(client, container, clock):
    """9.4 둘째 줄: 확인(잡기)과 저장(끄기)이 겹침. 잡기가 먼저면 그날 `SENT`이고 저장이 그것을
    덮지 않는다. 저장이 먼저면 잡기는 0행(`False`)이고 아무것도 쓰지 않는다. 어느 쪽이든 끝은
    꺼짐이고, `last_result`는 잡기가 성공했을 때만 `SENT`. 다섯 번."""
    for n in range(5):
        user = f"overlap{n}"
        clock.set(kst(13, 6))
        assert client.put(PATH, json={"enabled": True}, headers=h(user)).status_code == 200
        clock.set(kst(13, 8, 0, 5))

        def act(i: int, user=user):
            if i == 0:
                with container.uow_factory(write=True) as uow:
                    ok = uow.morning_briefs.claim(user, DEC13, 480, BriefResult.SENT)
                    uow.commit()
                return ok
            return client.put(PATH, json={"enabled": False}, headers=h(user))

        claimed, resp = _run_together(2, act)
        assert resp.status_code == 200, resp.text
        row = stored(container, user)
        assert row.enabled is False
        if claimed:
            assert (row.last_date, row.last_result) == (DEC13, BriefResult.SENT)
        else:
            assert (row.last_date, row.last_result) == (None, None)


@pytest.mark.pg
def test_ac25_5_put_waits_for_uncommitted_claim_and_keeps_it_pg(pg_admin, pg_url):
    """9.4 둘째 줄을 PostgreSQL 두 세션으로: 잡기가 커밋 전이면 저장(시각 늦춤)은 그 줄 잠금을
    기다리고, 잡기가 커밋된 뒤 저장이 끝나도 `last_*`는 `SENT` 그대로, 설정은 새 값."""
    clock = FixedClock(kst(13, 6))
    settings = Settings(_env_file=None, database_url=pg_url, llm_provider="fake")
    app = create_app(settings=settings, llm=FakeLlm(), clock=clock, push=FakePush())
    container = app.state.container
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            assert client.put(PATH, json={"enabled": True}, headers=h()).status_code == 200
            clock.set(kst(13, 8, 0, 5))
            result: dict = {}
            with container.uow_factory(write=True) as uow:
                assert uow.morning_briefs.claim("alice", DEC13, 480, BriefResult.SENT) is True

                def do_put() -> None:
                    result["resp"] = client.put(
                        PATH, json={"enabled": True, "time": "10:00"}, headers=h()
                    )

                t = threading.Thread(target=do_put)
                t.start()
                wait_for_lock_wait(pg_admin, make_url(pg_url).database)
                assert "resp" not in result  # 잠금을 기다린다
                uow.commit()
            t.join(timeout=10)
            assert result["resp"].status_code == 200, result["resp"].text
            row = stored(container)
            assert (row.enabled, row.minute) == (True, 600)
            assert (row.last_date, row.last_result) == (DEC13, BriefResult.SENT)
            assert client.get(PATH, headers=h()).json() == {"enabled": True, "time": "10:00"}
    finally:
        container.engine.dispose()
