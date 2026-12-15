"""적용 단계 알림 한도 다시 세기 (KAN-55 spec 5.3.2·5.3.3, `AC26-4`). SQLite."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.harness.activity import ActivityLog, ActivityRecorder, ActivityState
from app.application.harness.registry import Decision
from app.application.harness.staging import (
    AddOp,
    DeleteOp,
    OpGroup,
    Skipped,
    StagedTodos,
    StagedUnitOfWork,
    UpdateOp,
    apply_groups,
    sets_scheduled,
)
from app.application.todo_service import TodoService
from app.domain.models import ReminderState, Repeat, RepeatKind, Todo, TodoStatus

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)  # 2026-12-12 12:00 KST
LATER = NOW + timedelta(hours=1)
SCHEDULE = {"remind_at": LATER, "reminder_state": ReminderState.SCHEDULED}


class _NoDb:
    """불리면 실패하는 팩토리. 잠금이 DB를 열지 않음을 본다."""

    def __call__(self, write: bool = False):
        raise AssertionError("StagedTodos.lock_reminder_quota must not open a unit of work")


@pytest.fixture
def uow_factory():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _todo(todo_id: str, state: ReminderState | None = None, seconds: int = 0, **kw) -> Todo:
    return Todo(
        id=todo_id,
        user_id=kw.pop("user", "alice"),
        title=f"할 일 {todo_id}",
        status=kw.pop("status", TodoStatus.OPEN),
        due_date=kw.pop("due_date", None),
        created_at=NOW + timedelta(seconds=seconds),
        remind_at=LATER if state is not None else None,
        reminder_state=state,
        **kw,
    )


def _seed(uow_factory, *todos: Todo) -> None:
    with uow_factory(write=True) as uow:
        for todo in todos:
            uow.todos.add(todo)
        uow.commit()


def _scheduled(uow_factory, user: str = "alice") -> list[str]:
    with uow_factory() as uow:
        return [
            t.id
            for t in uow.todos.list(user, TodoStatus.OPEN)
            if t.reminder_state is ReminderState.SCHEDULED
        ]


def _apply(uow_factory, groups, reminder_max: int | None) -> list[Skipped]:
    with uow_factory(write=True) as uow:
        skipped = apply_groups(uow.todos, groups, reminder_max)
        uow.commit()
    return skipped


def test_ac26_4_staged_lock_does_nothing():
    staged = StagedTodos(_NoDb())  # type: ignore[arg-type]
    assert staged.lock_reminder_quota("alice") is None
    assert staged.groups == []


@pytest.mark.parametrize(
    ("op", "current", "expected"),
    [
        (AddOp(_todo("n", ReminderState.SCHEDULED)), None, True),
        (AddOp(_todo("n")), None, False),
        (UpdateOp("t", "alice", SCHEDULE), None, True),  # DB를 보지 않은 판정
        (UpdateOp("t", "alice", SCHEDULE), _todo("t"), True),
        (UpdateOp("t", "alice", SCHEDULE), _todo("t", ReminderState.SENT), True),
        (UpdateOp("t", "alice", SCHEDULE), _todo("t", ReminderState.CANCELLED), True),
        (UpdateOp("t", "alice", SCHEDULE), _todo("t", ReminderState.SCHEDULED), False),
        (UpdateOp("t", "alice", {"title": "고침"}), _todo("t"), False),
        (
            UpdateOp("t", "alice", {"reminder_state": ReminderState.CANCELLED}),
            _todo("t", ReminderState.SCHEDULED),
            False,
        ),
        (DeleteOp("t", "alice"), _todo("t", ReminderState.SCHEDULED), False),
    ],
    ids=[
        "add-scheduled",
        "add-plain",
        "update-unknown-current",
        "update-from-none",
        "update-from-sent",
        "update-from-cancelled",
        "update-time-only",
        "update-title",
        "update-cancel",
        "delete",
    ],
)
def test_ac26_4_sets_scheduled_table(op, current, expected):
    assert sets_scheduled(op, current) is expected


def test_ac26_4_new_reminder_over_limit_skips_whole_group(uow_factory):
    _seed(uow_factory, _todo("a", ReminderState.SCHEDULED), _todo("b", ReminderState.SCHEDULED, 1))
    _seed(uow_factory, _todo("plain", seconds=2))
    add = OpGroup("c1", [AddOp(_todo("new", ReminderState.SCHEDULED, 3))], "add_todo")
    update = OpGroup("c2", [UpdateOp("plain", "alice", {"title": "고침", **SCHEDULE})])
    skipped = _apply(uow_factory, [add, update], reminder_max=2)
    assert skipped == [Skipped(add, "REMINDER_LIMIT"), Skipped(update, "REMINDER_LIMIT")]
    with uow_factory() as uow:
        assert uow.todos.get("new", "alice") is None  # 할 일도 안 생김 (W-1)
        assert uow.todos.get("plain", "alice").title == "할 일 plain"  # 묶음 전체
    assert _scheduled(uow_factory) == ["a", "b"]


def test_ac26_4_earlier_group_in_same_transaction_is_counted(uow_factory):
    _seed(uow_factory, _todo("a", ReminderState.SCHEDULED))
    first = OpGroup("c1", [AddOp(_todo("n1", ReminderState.SCHEDULED, 1))])
    second = OpGroup("c2", [AddOp(_todo("n2", ReminderState.SCHEDULED, 2))])
    skipped = _apply(uow_factory, [first, second], reminder_max=2)
    assert skipped == [Skipped(second, "REMINDER_LIMIT")]
    assert _scheduled(uow_factory) == ["a", "n1"]


def test_ac26_4_time_change_of_scheduled_and_other_users_are_not_counted(uow_factory):
    _seed(
        uow_factory,
        _todo("a", ReminderState.SCHEDULED),
        _todo("b", ReminderState.SCHEDULED, 1),
        _todo("bob", ReminderState.SCHEDULED, 2, user="bob"),
        _todo("done", ReminderState.SCHEDULED, 3, status=TodoStatus.DONE),  # OPEN만 센다
    )
    moved = {**SCHEDULE, "remind_at": LATER + timedelta(minutes=5)}
    retime = OpGroup("c1", [UpdateOp("a", "alice", moved)])
    bob = OpGroup("c2", [AddOp(_todo("bob2", ReminderState.SCHEDULED, 4, user="bob"))])
    assert _apply(uow_factory, [retime, bob], reminder_max=2) == []
    with uow_factory() as uow:
        assert uow.todos.get("a", "alice").remind_at == LATER + timedelta(minutes=5)
    assert _scheduled(uow_factory, "bob") == ["bob", "bob2"]


def test_ac26_4_groups_without_new_reminder_are_applied_when_full(uow_factory):
    _seed(uow_factory, _todo("a", ReminderState.SCHEDULED), _todo("b", seconds=1))
    groups = [
        OpGroup("c1", [AddOp(_todo("plain", seconds=2))]),
        OpGroup("c2", [UpdateOp("b", "alice", {"title": "고침"})]),
        OpGroup("c3", [UpdateOp("a", "alice", {"reminder_state": ReminderState.CANCELLED})]),
    ]
    assert _apply(uow_factory, groups, reminder_max=1) == []
    assert _scheduled(uow_factory) == []


def test_ac26_4_without_reminder_max_behaves_as_before(uow_factory):
    _seed(uow_factory, _todo("a", ReminderState.SCHEDULED))
    group = OpGroup("c1", [AddOp(_todo("new", ReminderState.SCHEDULED, 1))])
    assert _apply(uow_factory, [group], reminder_max=None) == []
    assert _scheduled(uow_factory) == ["a", "new"]


def test_ac26_4_target_missing_comes_before_reminder_limit(uow_factory):
    group = OpGroup("c1", [UpdateOp("gone", "alice", SCHEDULE)])
    assert _apply(uow_factory, [group], reminder_max=0) == [Skipped(group, "TARGET_MISSING")]


def _repeat_done_in_loop(uow_factory) -> StagedUnitOfWork:
    """루프에서는 자리가 있어(상한 50) 다음 회차가 알림을 이어받은 묶음을 만든다."""
    repeat = _todo(
        "r", ReminderState.SCHEDULED, due_date=date(2026, 12, 12), repeat=Repeat(RepeatKind.DAILY)
    )
    repeat.remind_at = NOW - timedelta(hours=2)  # 12-12 10:00 KST → 다음 회차 12-13 10:00 KST
    _seed(uow_factory, repeat)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1", "complete_todo")
    result = TodoService(FixedClock(NOW)).complete(staged, "alice", "r")  # type: ignore[arg-type]
    staged.end_group()
    assert result.next is not None and result.next.reminder_state is ReminderState.SCHEDULED
    return staged


def test_ac26_4_repeat_carry_drops_only_the_reminder_when_full(uow_factory):
    staged = _repeat_done_in_loop(uow_factory)
    _seed(uow_factory, _todo("other", ReminderState.SCHEDULED, 5))  # 그사이 다른 요청
    groups = staged.groups
    assert _apply(uow_factory, groups, reminder_max=1) == []
    with uow_factory() as uow:
        upcoming = [t for t in uow.todos.list("alice", TodoStatus.OPEN) if t.id != "other"]
    assert len(upcoming) == 1 and upcoming[0].due_date == date(2026, 12, 13)
    assert upcoming[0].remind_at is None and upcoming[0].reminder_state is None
    assert _scheduled(uow_factory) == ["other"]
    # 모아 둔 변경은 바꾸지 않는다 (순번 충돌로 적용을 다시 해도 같은 판단)
    carried = groups[0].ops[-1]
    assert isinstance(carried, AddOp) and carried.todo.reminder_state is ReminderState.SCHEDULED


def test_ac26_4_repeat_carry_keeps_reminder_when_room(uow_factory):
    staged = _repeat_done_in_loop(uow_factory)
    assert _apply(uow_factory, staged.groups, reminder_max=1) == []
    scheduled = _scheduled(uow_factory)
    assert len(scheduled) == 1 and scheduled[0] != "r"  # 완료한 회차는 빠지고 다음 회차만


def _record(log, recorder, name):
    class _Def:
        risk = type("R", (), {"value": "WRITE"})()

    return recorder.attempt(log, "u", "c", name, _Def(), Decision("ALLOW"), NOW)


def test_ac26_4_finalize_reminder_limit_is_not_applicable_with_its_code():
    recorder = ActivityRecorder()
    log = ActivityLog("r")
    limited, missing, kept = OpGroup("c1"), OpGroup("c2"), OpGroup("c3")
    for name, group in (("add_todo", limited), ("update_todo", missing), ("add_todo", kept)):
        record = _record(log, recorder, name)
        recorder.result(record, {"todo": {"id": "t", "title": "가"}}, "t", group)
    skipped = [Skipped(limited, "REMINDER_LIMIT"), Skipped(missing, "TARGET_MISSING")]
    recorder.finalize(log.records, skipped, NOW)
    assert [(r.state, r.result_code) for r in log.records] == [
        (ActivityState.NOT_APPLICABLE, "REMINDER_LIMIT"),
        (ActivityState.TARGET_MISSING, "OK"),
        (ActivityState.APPLIED, "OK"),
    ]
