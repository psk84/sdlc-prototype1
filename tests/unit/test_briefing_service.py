"""BriefingService (KAN-28 spec 3.1). 오늘은 FixedClock 2026-12-13 10:00 KST."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.briefing_service import BriefingService
from app.application.todo_service import TodoService

TODAY_10_KST = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(TODAY_10_KST)
    yield SqlUnitOfWorkFactory(engine), TodoService(clock), BriefingService(clock), clock
    engine.dispose()


def seed(env, user, title, due, done=False):
    uow_factory, todos, _, clock = env
    with uow_factory() as uow:
        todo = todos.add(uow, user, title, due)
        if done:
            todos.complete(uow, user, todo.id)
        uow.commit()
    clock.advance(seconds=1)  # 만든 순서를 시계로 만든다 (I-15)
    return todo


def briefing(env, user="a"):
    uow_factory, _, svc, _ = env
    with uow_factory() as uow:
        return svc.briefing(uow, user)


def upcoming(env, user="a"):
    uow_factory, _, svc, _ = env
    with uow_factory() as uow:
        return svc.upcoming(uow, user)


def test_briefing_groups_open_todos(env):
    seed(env, "a", "지난 일", "2026-12-12")
    seed(env, "a", "오늘 1", "2026-12-13")
    seed(env, "a", "오늘 2", "2026-12-13")
    seed(env, "a", "다음 주", "2026-12-20")
    seed(env, "a", "기한 없음", None)
    seed(env, "a", "완료한 오늘", "2026-12-13", done=True)
    seed(env, "b", "남의 지난 일", "2026-12-01")

    b = briefing(env)
    assert b.today == date(2026, 12, 13)
    assert (b.overdue.count, b.due_today.count, b.rest_count) == (1, 2, 2)
    assert [t.title for t in b.overdue.items] == ["지난 일"]
    assert [t.title for t in b.due_today.items] == ["오늘 1", "오늘 2"]
    assert b.overdue.more == b.due_today.more == 0


def test_briefing_caps_titles_at_ten_in_due_order(env):
    # 기한이 늦은 것부터 넣어서 만든 순서와 기한 순서를 다르게 한다.
    for day in range(12, 0, -1):
        seed(env, "a", f"지난 {day}", f"2026-12-{day:02d}")
    b = briefing(env)
    assert b.overdue.count == 12
    assert [t.due_date.day for t in b.overdue.items] == list(range(1, 11))
    assert b.overdue.more == 2


def test_briefing_same_due_orders_by_created_at(env):
    first = seed(env, "a", "먼저", "2026-12-13")
    second = seed(env, "a", "나중", "2026-12-13")
    assert [t.id for t in briefing(env).due_today.items] == [first.id, second.id]


def test_briefing_empty(env):
    b = briefing(env)
    assert (b.overdue.count, b.due_today.count, b.rest_count) == (0, 0, 0)
    assert b.overdue.items == b.due_today.items == []


def test_briefing_uses_kst_day_boundary(env):
    seed(env, "a", "13일", "2026-12-13")
    seed(env, "a", "14일", "2026-12-14")
    env[3].set(datetime(2026, 12, 13, 15, 30, tzinfo=UTC))  # KST 12-14 00:30
    b = briefing(env)
    assert b.today == date(2026, 12, 14)
    assert [t.title for t in b.overdue.items] == ["13일"]
    assert [t.title for t in b.due_today.items] == ["14일"]


def test_upcoming_window_and_order(env):
    seed(env, "a", "19일", "2026-12-19")
    seed(env, "a", "20일", "2026-12-20")
    seed(env, "a", "13일", "2026-12-13")
    seed(env, "a", "10일", "2026-12-10")
    seed(env, "a", "기한 없음", None)
    seed(env, "a", "완료 14일", "2026-12-14", done=True)
    seed(env, "b", "남의 15일", "2026-12-15")

    u = upcoming(env)
    assert (u.today, u.until) == (date(2026, 12, 13), date(2026, 12, 19))
    assert [t.title for t in u.items] == ["10일", "13일", "19일"]


def test_upcoming_same_due_orders_by_created_at(env):
    first = seed(env, "a", "먼저", "2026-12-15")
    second = seed(env, "a", "나중", "2026-12-15")
    assert [t.id for t in upcoming(env).items] == [first.id, second.id]


def test_briefing_and_upcoming_do_not_change_todos(env):
    seed(env, "a", "지난 일", "2026-12-12")
    seed(env, "a", "오늘", "2026-12-13")
    uow_factory, todos, _, _ = env
    with uow_factory() as uow:
        before = list(todos.list(uow, "a", None))
    briefing(env)
    upcoming(env)
    with uow_factory() as uow:
        assert list(todos.list(uow, "a", None)) == before
