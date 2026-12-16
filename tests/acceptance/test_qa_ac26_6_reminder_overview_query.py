"""KAN-55 PR 3 인수 테스트 (QA): `AC26-6` 알림 목록 조회 좁히기와 색인 마이그레이션.

AC26-6 (docs/planning/01-requirements.md S26): Given 할 일이 많은 사용자, When 알림 목록을
조회하면, Then 알림이 있는 할 일만 좁혀 읽고(KAN-49 리뷰 R-4), 결과는 지금과 같다.

기대값은 KAN-55 spec 5.5(`reminder_state IN ('SCHEDULED','SENT','MISSED')`, 색인
`ix_todos_user_reminder (user_id, reminder_state)`, 결과 같음, `pg` 실행 계획), 8.1(마이그레이션,
downgrade `drop_index`, ORM에도 같은 색인), 14장(인덱스 만들기), KAN-47 spec 5.3(`upcoming`·`fired`
규칙, `late`, `FIRED_MAX` 20, `since` 엄격 비교, 다른 사용자 안 보임, 지운 할 일 빠짐)에서 가져온다.
마이그레이션 번호는 PR 본문 "마이그레이션"(`0009_todo_user_reminder_index`, `down_revision =
"0008_calls"`)을 따른다. "결과는 지금과 같다"의 기준은 테스트 안의 기준 함수(할 일 행을 모두 읽고
KAN-47 5.3 규칙으로 거름 = 이전 방식)다.
쓰는 것: 공개 HTTP API, 하네스(FixedClock, `db`·`pg_admin` fixture, CLAUDE.md "알림 있는 할 일
직접 넣기"·"알림 보내기"·"알림 목록 읽기"), `tests/pg.py`가 쓰는 `build_engine`·`run_migrations`,
`migrations/env.py` 첫 줄에 적힌 연결 넘기기(`config.attributes["connection"]`)로 부르는 alembic
downgrade. 애플리케이션 코드와 Dev의 테스트(`test_ac26_reminder_overview_query.py`,
`test_migrations.py`)는 읽지 않았다.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, event, inspect, select, text

import app.adapters.outbound.persistence.migrate as migrate_module
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.orm import Base, TodoRow
from app.adapters.outbound.persistence.repositories import build_engine
from app.config import Settings
from tests.acceptance.helpers import h, parse_utc, todos

# KAN-47 spec 5.3, W-13
FIRED_MAX = 20
FIRED_WINDOW = timedelta(hours=24)
LATE = timedelta(minutes=5)
INDEX = "ix_todos_user_reminder"
# 기대 바뀜(I-28): 0009 → 0010_push_subscriptions(KAN-54 7a) → 0011_call_lines(KAN-56 10a)
# → 0012_morning_brief_settings(KAN-54 8a) → 0013_call_access_logs(KAN-56 10b)
HEAD = "0013_call_access_logs"
PREV = "0008_calls"
REMINDER_STATES = {"SCHEDULED", "SENT", "MISSED"}


@pytest.fixture
def settings(db: str) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


# ---------------------------------------------------------------- 준비


def _add(container, user: str, title: str, remind: datetime | None = None, n: int = 1) -> None:
    with container.uow_factory(write=True) as uow:
        for i in range(n):
            container.todo_service.add(
                uow,
                user,
                f"{title} {i}" if n > 1 else title,
                None,
                remind_at=None if remind is None else remind.isoformat(),
            )
        uow.commit()


def _ids(client, user: str, prefix: str) -> list[str]:
    return [t["id"] for t in todos(client, user) if t["title"].startswith(prefix)]


def build_many(client, container, clock, user: str = "alice") -> None:
    """할 일이 많은 사용자: 알림 없는 할 일 220개(열림 170, 끝냄 50)와 상태가 섞인 알림 41개.

    - MISSED 6개: 12-12 03:30Z 알림을 24시간 1분 뒤 확인 → fired 12-13 03:31Z
    - SENT(늦음) 8개: 03:40Z 알림을 03:46Z에 보냄(6분 늦음), 그중 2개는 지움
    - SENT 12개: 03:50Z 알림을 03:50:30Z에 보냄(같은 fired_at, id 내림차순), 그중 3개는 끝냄
    - SCHEDULED 15개: 12-14, 같은 시각 5개(같은 created_at 포함), 그중 3개는 끝냄(CANCELLED)
    """
    t0 = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
    _add(container, user, "그냥 일", n=170)
    _add(container, user, "끝낸 일", n=50)
    with container.uow_factory(write=True) as uow:
        for tid in _ids(client, user, "끝낸 일"):
            container.todo_service.complete(uow, user, tid)
        uow.commit()
    _add(container, user, "놓친 알림", t0 + timedelta(minutes=30), n=6)
    clock.set(datetime(2026, 12, 13, 3, 31, tzinfo=UTC))
    container.reminders.run_due()
    _add(container, user, "늦은 알림", datetime(2026, 12, 13, 3, 40, tzinfo=UTC), n=8)
    clock.set(datetime(2026, 12, 13, 3, 46, tzinfo=UTC))
    container.reminders.run_due()
    _add(container, user, "보낸 알림", datetime(2026, 12, 13, 3, 50, tzinfo=UTC), n=12)
    clock.set(datetime(2026, 12, 13, 3, 50, 30, tzinfo=UTC))
    container.reminders.run_due()
    for tid in _ids(client, user, "늦은 알림")[:2]:
        assert client.delete(f"/v1/todos/{tid}", headers=h(user)).status_code in (200, 204)
    with container.uow_factory(write=True) as uow:
        for tid in _ids(client, user, "보낸 알림")[:3]:
            container.todo_service.complete(uow, user, tid)
        uow.commit()
    same = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    _add(container, user, "같은 시각", same, n=3)  # 같은 created_at
    clock.advance(seconds=1)
    _add(container, user, "같은 시각 뒤", same, n=2)
    clock.advance(seconds=1)
    for i in range(10):
        _add(
            container,
            user,
            f"다가올 {i}",
            same + timedelta(minutes=random.Random(i).randint(1, 600)),
        )
    with container.uow_factory(write=True) as uow:
        for tid in _ids(client, user, "다가올")[:3]:
            container.todo_service.complete(uow, user, tid)
        uow.commit()


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def all_rows(container, user: str) -> list[dict[str, Any]]:
    """이전 방식: 그 사용자의 할 일을 **모두** 읽는다."""
    table = TodoRow.__table__
    with container.engine.connect() as conn:
        rows = conn.execute(select(table).where(table.c.user_id == user)).mappings().all()
    return [dict(r) for r in rows]


def reference(container, user: str, now: datetime, since: datetime | None) -> dict[str, list]:
    """KAN-47 spec 5.3 규칙을 모두 읽은 행에 적용한 기준 결과."""
    rows = all_rows(container, user)

    def out(r: dict[str, Any]) -> tuple:
        remind, fired = _utc(r["remind_at"]), _utc(r["reminder_fired_at"])
        state = str(r["reminder_state"])
        late = state == "SENT" and fired is not None and fired - remind >= LATE
        return (r["id"], r["title"], remind, state, r["reminder_conversation_id"], fired, late)

    upcoming = sorted(
        (r for r in rows if str(r["reminder_state"]) == "SCHEDULED"),
        key=lambda r: (_utc(r["remind_at"]), _utc(r["created_at"]), r["id"]),
    )
    floor = now - FIRED_WINDOW if since is None else max(since, now - FIRED_WINDOW)
    fired = [
        r
        for r in rows
        if str(r["reminder_state"]) in ("SENT", "MISSED") and _utc(r["reminder_fired_at"]) > floor
    ]
    fired.sort(key=lambda r: r["id"], reverse=True)
    fired.sort(key=lambda r: _utc(r["reminder_fired_at"]), reverse=True)
    return {"upcoming": [out(r) for r in upcoming], "fired": [out(r) for r in fired[:FIRED_MAX]]}


def api_result(client, user: str, since: str | None) -> dict[str, list]:
    params = {} if since is None else {"since": since}
    resp = client.get("/v1/reminders", params=params, headers=h(user))
    assert resp.status_code == 200, resp.text

    def out(item: dict[str, Any]) -> tuple:
        fired = None if item["fired_at"] is None else parse_utc(item["fired_at"])
        return (
            item["todo_id"],
            item["title"],
            parse_utc(item["remind_at"]),
            item["state"],
            item["conversation_id"],
            fired,
            item["late"],
        )

    body = resp.json()
    return {
        "upcoming": [out(i) for i in body["upcoming"]],
        "fired": [out(i) for i in body["fired"]],
    }


# ---------------------------------------------------------------- 결과는 지금과 같다


@pytest.mark.parametrize(
    ("now", "since"),
    [
        (datetime(2026, 12, 13, 4, 0, tzinfo=UTC), None),
        (datetime(2026, 12, 13, 4, 0, tzinfo=UTC), "2026-12-12T00:00:00Z"),
        (datetime(2026, 12, 13, 4, 0, tzinfo=UTC), "2026-12-13T03:31:00Z"),
        (datetime(2026, 12, 13, 4, 0, tzinfo=UTC), "2026-12-13T03:46:00Z"),
        (datetime(2026, 12, 13, 4, 0, tzinfo=UTC), "2026-12-13T12:50:29+09:00"),
        (datetime(2026, 12, 14, 3, 40, tzinfo=UTC), None),
        (datetime(2026, 12, 14, 3, 46, tzinfo=UTC), None),
    ],
    ids=["no-since", "old-since", "since-missed", "since-late", "since-kst", "day-after", "edge"],
)
def test_ac26_6_overview_of_many_todos_matches_reading_all_rows(
    client, container, clock, now, since
):
    """5.5 "그 뒤 거르기·정렬·FIRED_MAX는 그대로(결과 같음)": 알림 없는 할 일 220개와 상태가 섞인
    알림이 있는 사용자(다른 사용자 bob도 있음)에서 `GET /v1/reminders` = 모든 행을 읽고 KAN-47 5.3
    규칙으로 거른 결과. `fired` 24개 중 20개만, 같은 시각·같은 created_at은 id로."""
    build_many(client, container, clock, "alice")
    _add(container, "bob", "bob 알림", datetime(2026, 12, 14, 0, 0, tzinfo=UTC), n=3)
    clock.set(now)
    since_dt = None if since is None else parse_utc_any(since)

    got = api_result(client, "alice", since)
    want = reference(container, "alice", now, since_dt)
    assert got == want
    assert len(got["upcoming"]) == 12
    assert {r[3] for r in got["fired"]} <= {"SENT", "MISSED"}
    if since is None and now.day == 13:
        assert len(got["fired"]) == FIRED_MAX  # 6 + 6 + 12 = 24개 중 20개
    assert all(not r[1].startswith("bob") for r in got["upcoming"] + got["fired"])


def parse_utc_any(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


# ---------------------------------------------------------------- 좁혀 읽는다


class Statements:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.items: list[tuple[str, Any]] = []

    def __enter__(self) -> Statements:
        event.listen(self.engine, "before_cursor_execute", self._on)
        return self

    def __exit__(self, *exc: object) -> None:
        event.remove(self.engine, "before_cursor_execute", self._on)

    def _on(self, conn, cursor, statement, parameters, context, executemany) -> None:
        self.items.append((statement, parameters))

    def todo_selects(self) -> list[tuple[str, Any]]:
        return [
            (s, p)
            for s, p in self.items
            if s.lstrip().upper().startswith("SELECT") and " todos" in s.lower()
        ]


def test_ac26_6_overview_reads_only_rows_that_have_a_reminder(client, container, clock):
    """5.5: 알림 목록 조회가 todos에서 읽는 행은 알림이 있는(SCHEDULED·SENT·MISSED) 그 사용자의
    행뿐이다. 조회 중 실행된 todos SELECT를 같은 매개변수로 다시 돌려 돌아오는 행 수를 센다
    (이전 방식이면 그 사용자의 할 일 전부)."""
    build_many(client, container, clock, "alice")
    clock.set(datetime(2026, 12, 13, 4, 0, tzinfo=UTC))
    rows = all_rows(container, "alice")
    with_reminder = [r for r in rows if str(r["reminder_state"]) in REMINDER_STATES]
    assert len(rows) > 5 * len(with_reminder)  # 할 일이 많은 사용자

    with Statements(container.engine) as stmts:
        assert client.get("/v1/reminders", headers=h("alice")).status_code == 200
    selects = stmts.todo_selects()
    assert selects, stmts.items

    counts = []
    with container.engine.connect() as conn:
        for statement, params in selects:
            counts.append(len(conn.exec_driver_sql(statement, params).fetchall()))
    assert max(counts) == len(with_reminder), (counts, len(with_reminder), len(rows))
    assert all("reminder_state" in s.lower() for s, _ in selects), selects


@pytest.mark.pg
@pytest.mark.parametrize("db", ["pg"], indirect=True)
def test_ac26_6_pg_plan_for_overview_uses_user_reminder_index(client, container, clock):
    """5.5 `test_ac26_6_pg_plan_uses_index`: 조회가 실제로 실행한 todos SELECT의 실행 계획
    (`SET enable_seqscan = off`)이 `ix_todos_user_reminder`를 쓴다. 운영처럼 사용자가 여럿이고
    통계(`ANALYZE`)가 있는 상태로 본다(사용자 하나뿐이면 `user_id` 조건이 거르는 것이 없어
    플래너가 기존 `ix_todos_reminder_due`를 고를 수 있다)."""
    build_many(client, container, clock, "alice")
    for i in range(40):
        _add(container, f"u{i}", "다른 사람 알림", datetime(2026, 12, 15, 0, 0, tzinfo=UTC), n=8)
    clock.set(datetime(2026, 12, 13, 4, 0, tzinfo=UTC))
    with Statements(container.engine) as stmts:
        assert client.get("/v1/reminders", headers=h("alice")).status_code == 200
    (statement, params), *_ = stmts.todo_selects()

    with container.engine.connect() as conn:
        conn.exec_driver_sql("ANALYZE todos")
        conn.exec_driver_sql("SET enable_seqscan = off")
        plan = "\n".join(r[0] for r in conn.exec_driver_sql("EXPLAIN " + statement, params))
    assert INDEX in plan, plan


# ---------------------------------------------------------------- 마이그레이션 (8.1)


def alembic_config(conn) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(migrate_module.__file__).parent / "migrations"))
    cfg.attributes["connection"] = conn
    return cfg


def todo_indexes(engine: Engine) -> dict[str, list[str]]:
    return {ix["name"]: ix["column_names"] for ix in inspect(engine).get_indexes("todos")}


def version(engine: Engine) -> str:
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


def test_ac26_6_migration_up_down_up_keeps_data_and_toggles_index(client, container, clock, db):
    """8.1: head는 `0009_todo_user_reminder_index`, 색인 `ix_todos_user_reminder (user_id,
    reminder_state)`. `0008_calls`로 내리면 그 색인만 지워지고(다른 색인·테이블·자료 그대로),
    다시 올리면 돌아온다. 앱은 내리기 전과 같은 알림 목록을 준다. ORM 메타데이터와 색인 차이
    없음."""
    _add(container, "alice", "알림 하나", datetime(2026, 12, 14, 0, 0, tzinfo=UTC), n=3)
    _add(container, "alice", "알림 없음", n=4)
    before = client.get("/v1/reminders", headers=h("alice")).json()
    engine = container.engine
    assert version(engine) == HEAD
    indexes = todo_indexes(engine)
    assert indexes.get(INDEX) == ["user_id", "reminder_state"], indexes
    others = {k: v for k, v in indexes.items() if k != INDEX}

    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), PREV)
    assert version(engine) == PREV
    assert INDEX not in todo_indexes(engine)
    assert {k: v for k, v in todo_indexes(engine).items()} == others
    assert "calls" in inspect(engine).get_table_names()  # 0008은 그대로
    assert len(todos(client, "alice")) == 7

    run_migrations(engine)
    assert version(engine) == HEAD
    assert todo_indexes(engine) == indexes
    after = client.get("/v1/reminders", headers=h("alice")).json()
    assert after == before
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert [d for d in diff if INDEX in repr(d)] == [], diff


def test_ac26_6_fresh_database_upgrades_to_head_with_index(db, tmp_path):
    """빈 데이터베이스에서 `run_migrations`가 0009까지 올리고 두 번째 실행은 아무것도 안 한다."""
    engine = build_engine(db)
    try:
        run_migrations(engine)
        run_migrations(engine)
        assert version(engine) == HEAD
        assert todo_indexes(engine)[INDEX] == ["user_id", "reminder_state"]
    finally:
        engine.dispose()
