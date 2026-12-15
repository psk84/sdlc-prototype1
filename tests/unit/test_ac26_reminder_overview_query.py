"""알림 조회 좁히기 (KAN-55 spec 5.5, `AC26-6`). `[sqlite]`·`[pg]` 둘, 실행 계획은 `pg`만.

`ReminderService.overview`는 사용자 할 일 전체 대신 알림이 SCHEDULED·SENT·MISSED인 행만 읽고,
결과는 이전 방식(모두 읽고 거르기)과 같다.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, text

from app.application.reminder_service import FIRED_MAX, MISSED_AFTER
from app.config import Settings
from app.domain.models import ReminderState, Todo, TodoStatus

N = 200  # spec 5.5 "할 일 200개"
SINCE = "2026-12-12T09:30:00+09:00"
pg_only = pytest.mark.parametrize("db", [pytest.param("pg", marks=pytest.mark.pg)], indirect=True)


@pytest.fixture
def settings(db) -> Settings:
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


def _seed(container, clock, n: int = N) -> None:
    """상태·시각·사용자를 섞은 할 일 n개. 순서는 created_at(초 단위로 다름)으로 정한다."""
    now = clock.now()
    rng = random.Random(26_0006)
    states = [None, *ReminderState]
    with container.uow_factory(write=True) as uow:
        for i in range(n):
            state = rng.choice(states)
            # SCHEDULED는 언제나 OPEN, CANCELLED는 완료로만 생긴다 (KAN-47 spec 3.1)
            done = state is ReminderState.CANCELLED or (
                state is not ReminderState.SCHEDULED and rng.random() < 0.2
            )
            fired = state in (ReminderState.SENT, ReminderState.MISSED)
            remind_at = now + timedelta(minutes=rng.randint(-2000, 2000))
            uow.todos.add(
                Todo(
                    id=f"t{i:03d}",
                    user_id="bob" if i % 7 == 0 else "alice",
                    title=f"할 일 {i}",
                    status=TodoStatus.DONE if done else TodoStatus.OPEN,
                    due_date=None,
                    created_at=now - timedelta(days=3) + timedelta(seconds=i),
                    remind_at=None if state is None else remind_at,
                    reminder_state=state,
                    reminder_fired_at=(
                        now - timedelta(minutes=rng.randint(0, 2 * 24 * 60)) if fired else None
                    ),
                )
            )
        uow.commit()


def _previous(container, clock, user: str, since: str | None):
    """이전 `overview` 방식 그대로: 사용자 할 일 전체를 읽고 거른다 (비교 기준)."""
    now = clock.now()
    floor = now - MISSED_AFTER
    if since is not None:
        floor = max(floor, datetime.fromisoformat(since).astimezone(UTC))
    with container.uow_factory() as uow:
        todos = list(uow.todos.list(user, None))
    upcoming = [t for t in todos if t.reminder_state is ReminderState.SCHEDULED]
    upcoming.sort(key=lambda t: (t.remind_at, t.created_at, t.id))
    fired = [
        t
        for t in todos
        if t.reminder_state in (ReminderState.SENT, ReminderState.MISSED)
        and t.reminder_fired_at is not None
        and t.reminder_fired_at > floor
    ]
    fired.sort(key=lambda t: (t.reminder_fired_at, t.id), reverse=True)
    return upcoming, fired[:FIRED_MAX]


@pytest.fixture
def statements(container) -> Iterator[list[str]]:
    seen: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):  # noqa: ARG001
        seen.append(" ".join(statement.split()))

    event.listen(container.engine, "before_cursor_execute", record)
    yield seen
    event.remove(container.engine, "before_cursor_execute", record)


def test_ac26_6_overview_reads_only_reminder_rows(container, clock, statements):
    _seed(container, clock, 20)
    statements.clear()
    container.reminders.overview("alice", None)
    todo_reads = [s for s in statements if s.startswith("SELECT") and "FROM todos" in s]
    assert todo_reads, statements
    assert all("todos.reminder_state IN" in s for s in todo_reads), todo_reads


@pytest.mark.parametrize("since", [None, SINCE])
def test_ac26_6_results_match_previous_algorithm(container, clock, since):
    _seed(container, clock)
    counts = [0, 0]
    for user in ("alice", "bob"):
        result = container.reminders.overview(user, since)
        upcoming, fired = _previous(container, clock, user, since)
        assert [t.id for t in result.upcoming] == [t.id for t in upcoming]
        assert [t.id for t in result.fired] == [t.id for t in fired]
        assert result.upcoming == upcoming and result.fired == fired
        counts = [counts[0] + len(upcoming), counts[1] + len(fired)]
    assert all(counts), counts  # 준비가 두 목록을 모두 채웠다 (I-22)


@pg_only
def test_ac26_6_pg_plan_uses_index(container, clock):
    _seed(container, clock)
    with container.engine.connect() as conn:
        conn.execute(text("SET enable_seqscan = off"))
        plan = "\n".join(
            conn.execute(
                text(
                    "EXPLAIN SELECT * FROM todos WHERE user_id = 'alice' "
                    "AND reminder_state IN ('SCHEDULED', 'SENT', 'MISSED') "
                    "ORDER BY created_at, id"
                )
            ).scalars()
        )
    assert "ix_todos_user_reminder" in plan, plan
