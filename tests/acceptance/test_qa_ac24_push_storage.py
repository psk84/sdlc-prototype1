"""KAN-54 PR 7a 인수 테스트 (QA): 푸시 등록 저장소, 마이그레이션, 동시 등록.

SQLite 파일과 PostgreSQL(`db` fixture, `-m pg`) 둘로 돈다.
기대값은 docs/specs/KAN-54/spec.md 9.1(테이블 `push_subscriptions`, 유일 인덱스
`ux_push_endpoint`, 인덱스 `ix_push_user_created`), 9.2(새 테이블만, downgrade는 인덱스와
테이블을 지움), 9.3(`register` 순서, 유일 위반 한 번 다시), 9.4(같은 사용자 동시 6번째 → 5개,
같은 주소 동시 둘 → 201 하나와 200 같은 id), 3.1(사용자당 5개)에서 가져온다.
마이그레이션 번호는 PR 본문 "마이그레이션"(`0010_push_subscriptions`,
down `0009_todo_user_reminder_index`)을 따른다.
쓰는 것: 공개 HTTP API, 하네스(`db`·`pg_url` fixture, FixedClock, `tests/push_keys.py`,
PR 본문의 `container.push_subscriptions.register`), `run_migrations`, `migrations/env.py`의
연결 넘기기로 부르는 alembic downgrade(기존 QA 테스트 `test_qa_ac26_6_*`와 같은 방식).
애플리케이션 코드와 Dev 테스트는 읽지 않았다.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError

import app.adapters.outbound.persistence.migrate as migrate_module
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.orm import Base
from app.adapters.outbound.persistence.repositories import build_engine
from app.config import Settings
from tests.acceptance.helpers import h, todos
from tests.push_keys import subscription_body, ua_keys

# 기대 바뀜(I-28): head가 0010 → 0011_call_lines (KAN-56 10a)
# → 0012_morning_brief_settings (KAN-54 8a) → 0013_call_access_logs (KAN-56 10b).
# 0009로 내리면 뒤 마이그레이션이 만든 테이블도 함께 내려간다
HEAD = "0013_call_access_logs"
LATER_TABLES = {"call_lines", "morning_brief_settings", "call_access_logs"}
PREV = "0009_todo_user_reminder_index"
TABLE = "push_subscriptions"
UNIQUE = "ux_push_endpoint"
BY_USER = "ix_push_user_created"
FCM = "https://fcm.googleapis.com/fcm/send/"
ID1 = "00000000-0000-4000-8000-000000000001"
ID2 = "00000000-0000-4000-8000-000000000002"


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


def push_indexes(engine: Engine) -> dict[str, tuple[tuple[str, ...], bool]]:
    insp = inspect(engine)
    out = {
        ix["name"]: (tuple(ix["column_names"]), bool(ix["unique"]))
        for ix in insp.get_indexes(TABLE)
    }
    for uc in insp.get_unique_constraints(TABLE):  # 방언에 따라 유일 제약으로 보일 수 있다
        out.setdefault(uc["name"], (tuple(uc["column_names"]), True))
    return out


def register(client, tag: str, user: str = "alice"):
    return client.post("/v1/push/subscriptions", json=subscription_body(FCM + tag), headers=h(user))


def listed(client, user: str = "alice") -> list[str]:
    return [s["id"] for s in client.get("/v1/push", headers=h(user)).json()["subscriptions"]]


# ---------------------------------------------------------------- 9.1·9.2 마이그레이션


def test_ac24_push_table_matches_spec_and_orm(container):
    """9.1: 칼럼·널 허용·길이, 유일 인덱스 `ux_push_endpoint(endpoint)`, `ix_push_user_created
    (user_id, created_at)`. head는 0010. ORM과 차이 없음(`_diff == []`와 같은 뜻)."""
    engine = container.engine
    assert version(engine) == HEAD
    cols = {c["name"]: c for c in inspect(engine).get_columns(TABLE)}
    assert set(cols) == {"id", "user_id", "endpoint", "p256dh", "auth", "created_at"}
    assert all(not c["nullable"] for c in cols.values())
    lengths = {n: getattr(cols[n]["type"], "length", None) for n in cols}
    assert lengths["id"] == 36
    assert lengths["user_id"] == 64
    assert lengths["endpoint"] == 2048
    assert lengths["p256dh"] == 100
    assert lengths["auth"] == 40
    assert inspect(engine).get_pk_constraint(TABLE)["constrained_columns"] == ["id"]
    ix = push_indexes(engine)
    assert ix[UNIQUE] == (("endpoint",), True)
    assert ix[BY_USER] == (("user_id", "created_at"), False)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], diff


def test_ac24_migration_down_and_up_only_touches_push_table(client, container, clock):
    """9.2: 새 테이블만 만들고 기존 행을 바꾸지 않는다. downgrade(0009로)는 인덱스와 테이블을
    지우고, 다른 테이블과 자료는 그대로. 다시 올리면 테이블·인덱스가 돌아오고 API가 다시 돈다."""
    engine = container.engine
    conv = client.post("/v1/conversations", json={}, headers=h()).json()["id"]
    with container.uow_factory(write=True) as uow:  # 할 일은 API로 만들 수 없다(대화 도구)
        container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    assert register(client, "before-down").status_code == 201
    tables_before = set(inspect(engine).get_table_names())
    assert TABLE in tables_before

    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), PREV)
    assert version(engine) == PREV
    assert set(inspect(engine).get_table_names()) == tables_before - {TABLE} - LATER_TABLES
    assert client.get(f"/v1/conversations/{conv}/messages", headers=h()).status_code == 200
    assert len(todos(client)) == 1

    run_migrations(engine)
    assert version(engine) == HEAD
    assert set(inspect(engine).get_table_names()) == tables_before
    assert push_indexes(engine)[UNIQUE] == (("endpoint",), True)
    assert push_indexes(engine)[BY_USER] == (("user_id", "created_at"), False)
    assert listed(client) == []  # 테이블이 새로 만들어졌다
    assert register(client, "after-up").status_code == 201
    assert len(listed(client)) == 1
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], diff


def test_ac24_fresh_database_upgrades_to_0010_twice(db):
    """빈 데이터베이스에서 head까지, 두 번째 실행은 아무것도 안 한다. 사슬 0009 → 0010."""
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


def test_ac24_endpoint_is_unique_in_the_database(container):
    """9.1·W-2: 주소는 전체에서 하나. 다른 사용자라도 같은 endpoint 줄은 DB가 막는다."""
    sql = text(
        f"INSERT INTO {TABLE} (id, user_id, endpoint, p256dh, auth, created_at) "
        "VALUES (:id, :u, :e, 'p', 'a', '2026-12-12 03:00:00')"
    )
    with container.engine.begin() as conn:
        conn.execute(
            sql, {"id": "00000000-0000-4000-8000-000000000001", "u": "alice", "e": FCM + "u"}
        )
    with pytest.raises(IntegrityError), container.engine.begin() as conn:
        conn.execute(
            sql, {"id": "00000000-0000-4000-8000-000000000002", "u": "bob", "e": FCM + "u"}
        )


# ---------------------------------------------------------------- 9.4 동시 등록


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


def test_ac24_6_concurrent_sixth_registrations_keep_five(client, container, clock):
    """9.4: 같은 사용자가 이미 4개 이상일 때 동시에 둘 등록 → 5개(`lock_user`로 차례)."""
    for i in range(4):
        assert register(client, f"base{i}").status_code == 201
        clock.advance(seconds=1)
    svc = container.push_subscriptions
    keys = [ua_keys(), ua_keys()]
    results = _run_together(
        2, lambda i: svc.register("alice", f"{FCM}race{i}", keys[i].p256dh, keys[i].auth)
    )
    assert all(r.created for r in results)
    ids = listed(client)
    assert len(ids) == 5, ids
    assert {r.subscription.id for r in results} <= set(ids)


def test_ac24_1_same_endpoint_twice_concurrently_gives_one_registration(client, container):
    """9.4: 같은 주소를 동시에 둘(두 탭) → 하나는 새로(201), 하나는 다시 해서 같은 id(200)."""
    svc = container.push_subscriptions
    keys = ua_keys()
    results = _run_together(
        2, lambda i: svc.register("alice", f"{FCM}two-tabs", keys.p256dh, keys.auth)
    )
    assert sorted(r.created for r in results) == [False, True]
    assert results[0].subscription.id == results[1].subscription.id
    assert listed(client) == [results[0].subscription.id]


def test_ac24_1_same_endpoint_concurrently_over_http(client):
    """같은 경합을 공개 API로: 상태 코드 {201, 200}, 같은 id, 500 없음."""
    body = subscription_body(FCM + "two-tabs-http")
    resps = _run_together(
        2, lambda i: client.post("/v1/push/subscriptions", json=body, headers=h())
    )
    assert sorted(r.status_code for r in resps) == [200, 201], [r.text for r in resps]
    assert resps[0].json()["id"] == resps[1].json()["id"]
    assert len(listed(client)) == 1
