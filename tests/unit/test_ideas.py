"""해볼 만한 일 고르기 (KAN-47 spec 7장). 오늘은 2026-12-12(KST, FixedClock 기본값)."""

from __future__ import annotations

import itertools
from datetime import UTC, date, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.ideas import IDEAS, IdeaService, pick_ids
from app.application.todo_service import TodoService
from app.domain.models import ReminderState, Todo, TodoStatus

TODAY = date(2026, 12, 12)
CREATED = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
RANK = ("overdue", "today", "soon", "remind", "set_due", "review")

# 7.4 문장 표를 글자 그대로 옮김
TABLE = {
    "overdue": ("기한 지난 일 정리하기", "기한이 지난 할 일을 보여 주고 정리하는 걸 도와줘"),
    "today": ("오늘 브리핑 받기", "오늘 뭐 해야 해?"),
    "soon": ("이번 주 다가오는 일 보기", "이번 주에 마감인 거 뭐 있어?"),
    "remind": ("알림 정하기", "가장 급한 할 일에 내일 오전 9시 알림을 정해줘"),
    "set_due": ("기한 정하기", "기한이 없는 할 일을 보여 주고 기한을 정하게 도와줘"),
    "review": ("남은 할 일 보기", "남은 할 일 뭐 있어?"),
    "add_todo": ("할 일 추가하기", "내일까지 견적서 보내기 추가해줘"),
    "add_repeat": ("반복 할 일 만들기", "매주 월요일 주간 보고 추가해줘"),
    "first_reminder": ("알림 정하기", "운동하기 할 일을 만들고 내일 오전 7시에 알려줘"),
}


def todo(n: int, due: date | None, scheduled: bool = False) -> Todo:
    return Todo(
        id=f"t{n}",
        user_id="a",
        title=f"할 일 {n}",
        status=TodoStatus.OPEN,
        due_date=due,
        created_at=CREATED,
        remind_at=CREATED + timedelta(days=1) if scheduled else None,
        reminder_state=ReminderState.SCHEDULED if scheduled else None,
    )


def test_sentence_table_is_fixed():
    assert {k: (v.title, v.prompt) for k, v in IDEAS.items()} == TABLE
    assert all(v.id == k for k, v in IDEAS.items())


def test_no_open_todo_gives_starter_set():
    assert pick_ids([], TODAY) == ["add_todo", "add_repeat", "first_reminder"]


# 조건 다섯(기한 지남, 오늘, 곧, 보내기 전 알림 있음, 기한 없음)의 모든 조합. review는 늘 참.
@pytest.mark.parametrize("flags", list(itertools.product([False, True], repeat=5)))
def test_every_condition_combination(flags):
    overdue, today, soon, scheduled, no_due = flags
    todos = [todo(0, TODAY + timedelta(days=30), scheduled=scheduled)]  # 어느 조건에도 안 듦
    if overdue:
        todos.append(todo(1, TODAY - timedelta(days=1)))
    if today:
        todos.append(todo(2, TODAY))
    if soon:
        todos.append(todo(3, TODAY + timedelta(days=3)))
    if no_due:
        todos.append(todo(4, None))
    true_ids = [
        i
        for i, ok in zip(RANK, (overdue, today, soon, not scheduled, no_due, True), strict=True)
        if ok
    ]
    expected = true_ids[:3]
    for filler in ("add_todo", "add_repeat"):
        if len(expected) < 3:
            expected.append(filler)

    got = pick_ids(todos, TODAY)

    assert got == expected
    assert len(got) == 3 and len(set(got)) == 3
    if overdue:
        assert got[0] == "overdue"  # AC19-1


@pytest.mark.parametrize(
    ("todos", "expected"),
    [
        # 7.2 예: 기한 지남 1개, 기한 없음 1개, 알림 없음
        ([todo(1, date(2026, 12, 10)), todo(2, None)], ["overdue", "remind", "set_due"]),
        # 7.2 예: 오늘 마감 1개, 알림 1개
        ([todo(1, TODAY, scheduled=True)], ["today", "review", "add_todo"]),
        # 조건이 review 하나뿐이면 채움 둘
        (
            [todo(1, TODAY + timedelta(days=30), scheduled=True)],
            ["review", "add_todo", "add_repeat"],
        ),
        # 넷 이상 참이면 앞의 셋
        (
            [
                todo(1, TODAY - timedelta(days=1)),
                todo(2, TODAY),
                todo(3, TODAY + timedelta(days=1)),
            ],
            ["overdue", "today", "soon"],
        ),
    ],
)
def test_spec_examples(todos, expected):
    assert pick_ids(todos, TODAY) == expected


@pytest.mark.parametrize(
    ("days", "is_soon"),
    [(1, True), (6, True), (7, False), (0, False)],
)
def test_soon_is_tomorrow_through_six_days(days, is_soon):
    got = pick_ids([todo(1, TODAY + timedelta(days=days), scheduled=True)], TODAY)
    assert ("soon" in got) is is_soon


@pytest.mark.parametrize(
    "state", [ReminderState.SENT, ReminderState.MISSED, ReminderState.CANCELLED]
)
def test_sent_or_missed_reminder_does_not_count_as_scheduled(state):
    # 7.1 scheduled는 SCHEDULED만 센다. 나머지 상태만 있으면 remind가 나온다 (Review R-1)
    t = todo(1, TODAY + timedelta(days=30))
    t.remind_at, t.reminder_state = CREATED, state
    assert pick_ids([t], TODAY) == ["remind", "review", "add_todo"]
    # SCHEDULED가 하나라도 있으면 remind는 빠진다
    other = todo(2, TODAY + timedelta(days=30), scheduled=True)
    assert pick_ids([t, other], TODAY) == ["review", "add_todo", "add_repeat"]


# 서비스: 저장소에서 OPEN만 읽고 오늘은 KST 날짜 (7.1, 10장)


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))  # 12:00 KST
    yield SqlUnitOfWorkFactory(engine), TodoService(clock), IdeaService(clock), clock
    engine.dispose()


def seed(env, user, title, due, done=False, **kw):
    uow_factory, todos, _, clock = env
    with uow_factory() as uow:
        t = todos.add(uow, user, title, due, **kw)
        if done:
            todos.complete(uow, user, t.id)
        uow.commit()
    clock.advance(seconds=1)  # 만든 순서를 시계로 만든다 (I-15)
    return t


def suggest(env, user="a"):
    uow_factory, _, svc, _ = env
    with uow_factory() as uow:
        return [i.id for i in svc.suggest(uow, user)]


def test_service_ignores_done_and_other_users(env):
    seed(env, "a", "끝낸 지난 일", "2026-12-10", done=True)
    seed(env, "b", "남의 지난 일", "2026-12-10")
    assert suggest(env) == ["add_todo", "add_repeat", "first_reminder"]


def test_service_uses_kst_date_and_scheduled_state(env):
    seed(env, "a", "보고서", "2026-12-13", remind_at="2026-12-13T09:00:00+09:00")
    assert suggest(env) == ["soon", "review", "add_todo"]
    _, _, _, clock = env
    clock.set(datetime(2026, 12, 12, 15, 30, tzinfo=UTC))  # KST 12-13 00:30 → 오늘 마감
    assert suggest(env) == ["today", "review", "add_todo"]


def test_service_output_has_no_todo_title(env):
    seed(env, "a", "비밀 프로젝트 칠", None)
    uow_factory, _, svc, _ = env
    with uow_factory() as uow:
        items = svc.suggest(uow, "a")
    assert [i.id for i in items] == ["remind", "set_due", "review"]
    assert all("비밀" not in i.title + i.prompt for i in items)
