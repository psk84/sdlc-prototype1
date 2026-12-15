"""StagedTodos·StagedUnitOfWork 단위 테스트 (KAN-23 spec 4.3, H-11)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.harness.staging import (
    AddOp,
    DeleteOp,
    StagedUnitOfWork,
    UpdateOp,
)
from app.application.todo_service import TodoService
from app.domain.models import Todo, TodoStatus

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(NOW)
    yield SqlUnitOfWorkFactory(engine), TodoService(clock), clock
    engine.dispose()


def _seed(uow_factory, todo_id, title, user="alice", status=TodoStatus.OPEN, at=NOW):
    with uow_factory() as uow:
        uow.todos.add(Todo(todo_id, user, title, status, None, at))
        uow.commit()


def _db_titles(uow_factory, user="alice"):
    with uow_factory() as uow:
        return [t.title for t in uow.todos.list(user, None)]


def test_add_save_delete_cancel_out(env):
    uow_factory, svc, _ = env
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    todo = svc.add(staged, "alice", "우유", None)
    staged.end_group()
    staged.begin_group("c2")
    svc.update(staged, "alice", todo.id, title="두유")
    staged.end_group()
    assert [op.todo.title for g in staged.groups for op in g.ops] == ["두유"]
    staged.begin_group("c3")
    svc.delete(staged, "alice", todo.id)
    staged.end_group()
    assert staged.groups == []
    assert staged.todos.get(todo.id, "alice") is None
    assert staged.todos.delete(todo.id, "alice") is False
    assert _db_titles(uow_factory) == []  # DB엔 아무것도 쓰지 않았다


def test_update_merges_fields_into_one_op(env):
    uow_factory, svc, _ = env
    _seed(uow_factory, "x", "원래")
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.update(staged, "alice", "x", title="새 제목")
    staged.end_group()
    staged.begin_group("c2")
    svc.update(staged, "alice", "x", due_date="2026-12-20")
    svc.complete(staged, "alice", "x")
    staged.end_group()
    (group,) = staged.groups
    (op,) = group.ops
    assert isinstance(op, UpdateOp) and group.call_id == "c1"
    assert op.fields == {
        "title": "새 제목",
        "due_date": date(2026, 12, 20),
        "status": TodoStatus.DONE,
        "completed_at": NOW,
    }
    assert _db_titles(uow_factory) == ["원래"]


def test_update_back_to_previous_value_is_recorded(env):
    uow_factory, svc, _ = env
    _seed(uow_factory, "x", "A")
    staged = StagedUnitOfWork(uow_factory)
    svc.update(staged, "alice", "x", title="B")
    svc.update(staged, "alice", "x", title="A")
    (op,) = staged.groups[0].ops
    assert op.fields == {"title": "A"}


def test_save_without_change_adds_nothing(env):
    uow_factory, _, _ = env
    _seed(uow_factory, "x", "A", status=TodoStatus.DONE)
    staged = StagedUnitOfWork(uow_factory)
    todo = staged.todos.get("x", "alice")
    staged.todos.save(todo)
    assert staged.groups == []


def test_save_unknown_or_deleted_todo_is_ignored(env):
    uow_factory, _, _ = env
    _seed(uow_factory, "x", "A")
    staged = StagedUnitOfWork(uow_factory)
    staged.todos.save(Todo("ghost", "alice", "?", TodoStatus.OPEN, None, NOW))
    todo = staged.todos.get("x", "alice")
    assert staged.todos.delete("x", "alice") is True
    todo.title = "B"
    staged.todos.save(todo)
    assert [type(op) for g in staged.groups for op in g.ops] == [DeleteOp]


def test_list_overlays_changes_filters_and_sorts(env):
    uow_factory, svc, clock = env
    _seed(uow_factory, "b", "둘째", at=NOW + timedelta(seconds=2))
    _seed(uow_factory, "a", "첫째", at=NOW + timedelta(seconds=1))
    _seed(uow_factory, "c", "셋째", at=NOW + timedelta(seconds=3))
    _seed(uow_factory, "z", "남의 것", user="bob")
    staged = StagedUnitOfWork(uow_factory)
    clock.advance(seconds=10)
    added = svc.add(staged, "alice", "새것", None)
    svc.complete(staged, "alice", "a")
    svc.update(staged, "alice", "b", title="둘째 고침")
    svc.delete(staged, "alice", "c")
    assert [t.title for t in staged.todos.list("alice", None)] == ["첫째", "둘째 고침", "새것"]
    assert [t.id for t in staged.todos.list("alice", TodoStatus.OPEN)] == ["b", added.id]
    assert [t.id for t in staged.todos.list("alice", TodoStatus.DONE)] == ["a"]
    assert staged.todos.list("bob", None)[0].id == "z"


def test_get_returns_copies_and_hides_other_users(env):
    uow_factory, svc, _ = env
    _seed(uow_factory, "x", "A")
    staged = StagedUnitOfWork(uow_factory)
    first = staged.todos.get("x", "alice")
    first.title = "몰래"
    assert staged.todos.get("x", "alice").title == "A"
    assert staged.todos.get("x", "bob") is None
    added = svc.add(staged, "alice", "새것", None)
    svc.update(staged, "alice", "x", title="B")
    assert staged.todos.get(added.id, "bob") is None
    assert staged.todos.get("x", "bob") is None
    assert staged.todos.delete(added.id, "bob") is False
    assert staged.todos.delete("missing", "alice") is False
    assert staged.todos.get("missing", "alice") is None


def test_changes_are_grouped_per_tool_call(env):
    uow_factory, svc, _ = env
    _seed(uow_factory, "x", "A")
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.list(staged, "alice", None)  # 읽기 도구: 빈 묶음은 빠진다
    staged.end_group()
    staged.begin_group("c2")
    svc.add(staged, "alice", "새것", None)
    staged.end_group()
    staged.begin_group("c3")
    svc.delete(staged, "alice", "x")
    staged.end_group()
    svc.add(staged, "alice", "묶음 밖", None)
    assert [(g.call_id, [type(op) for op in g.ops]) for g in staged.groups] == [
        ("c2", [AddOp]),
        ("c3", [DeleteOp]),
        (None, [AddOp]),
    ]


@pytest.mark.parametrize("name", ["conversations", "messages", "send_leases", "activities"])
def test_tools_cannot_reach_other_repositories(env, name):
    staged = StagedUnitOfWork(env[0])
    with pytest.raises(RuntimeError):
        getattr(staged, name)


def test_commit_and_rollback_do_nothing(env):
    uow_factory, svc, _ = env
    with StagedUnitOfWork(uow_factory) as staged:
        svc.add(staged, "alice", "새것", None)
        staged.commit()
        staged.rollback()
    assert len(staged.groups) == 1
    assert _db_titles(uow_factory) == []


def test_apply_skips_whole_group_when_one_target_is_missing(env):
    from app.application.harness.staging import OpGroup, apply_groups

    uow_factory, _, _ = env
    _seed(uow_factory, "keep", "남김")
    new = Todo("n1", "alice", "다음 회차", TodoStatus.OPEN, None, NOW)
    other = Todo("n2", "alice", "다른 묶음", TodoStatus.OPEN, None, NOW + timedelta(seconds=1))
    groups = [
        OpGroup("c1", [UpdateOp("gone", "alice", {"status": TodoStatus.DONE}), AddOp(new)]),
        OpGroup("c2", [AddOp(other), UpdateOp("keep", "alice", {"title": "고침"})]),
        OpGroup("c3", [DeleteOp("gone", "alice")]),
    ]
    with uow_factory() as uow:
        skipped = apply_groups(uow.todos, groups)
        uow.commit()
    assert [(s.group.call_id, s.reason) for s in skipped] == [
        ("c1", "TARGET_MISSING"),
        ("c3", "TARGET_MISSING"),
    ]
    assert _db_titles(uow_factory) == ["고침", "다른 묶음"]


def test_repeat_change_is_staged_as_field_and_applied(env):
    """반복 규칙도 필드 단위 변경으로 모아 두고 적용한다 (KAN-28 spec 4.5)."""
    from app.application.harness.staging import apply_groups
    from app.domain.models import Repeat, RepeatKind

    uow_factory, _, _ = env
    _seed(uow_factory, "x", "보고")
    staged = StagedUnitOfWork(uow_factory)
    todo = staged.todos.get("x", "alice")
    todo.repeat = Repeat(RepeatKind.DAILY)
    staged.todos.save(todo)
    (group,) = staged.groups
    (op,) = group.ops
    assert isinstance(op, UpdateOp) and op.fields == {"repeat": Repeat(RepeatKind.DAILY)}
    with uow_factory() as uow:
        assert uow.todos.get("x", "alice").repeat is None  # 아직 DB에 없다
        assert apply_groups(uow.todos, staged.groups) == []
        uow.commit()
    with uow_factory() as uow:
        assert uow.todos.get("x", "alice").repeat == Repeat(RepeatKind.DAILY)


# ---- 반복 할 일 완료 (KAN-28 spec 4.5) ----


def _seed_repeat(uow_factory, todo_id, title="주간 보고"):
    from app.domain.models import Repeat, RepeatKind, Weekday

    rule = Repeat(RepeatKind.WEEKLY, (Weekday.MON, Weekday.THU))
    with uow_factory() as uow:
        uow.todos.add(
            Todo(todo_id, "alice", title, TodoStatus.OPEN, date(2026, 12, 14), NOW, None, rule)
        )
        uow.commit()
    return rule


def _delete_in_db(uow_factory, todo_id):
    with uow_factory() as uow:
        uow.todos.delete(todo_id, "alice")
        uow.commit()


def test_complete_repeat_stages_next_in_same_group_and_applies(env):
    from app.application.harness.staging import apply_groups

    uow_factory, svc, _ = env
    rule = _seed_repeat(uow_factory, "r")
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1", "complete_todo")
    result = svc.complete(staged, "alice", "r")
    staged.end_group()
    (group,) = staged.groups
    update, add = group.ops
    assert isinstance(update, UpdateOp) and update.fields["status"] is TodoStatus.DONE
    assert isinstance(add, AddOp) and add.todo.id == result.next.id
    assert add.requires == (("r", "alice"),)
    # 같은 메시지 안의 목록에 다음 회차가 보인다
    assert [t.id for t in staged.todos.list("alice", TodoStatus.OPEN)] == [result.next.id]
    with uow_factory() as uow:
        assert apply_groups(uow.todos, staged.groups) == []
        uow.commit()
    with uow_factory() as uow:
        (nxt,) = uow.todos.list("alice", TodoStatus.OPEN)
        assert nxt.due_date == date(2026, 12, 17) and nxt.repeat == rule


def test_next_occurrence_is_skipped_with_missing_target(env):
    from app.application.harness.staging import apply_groups

    uow_factory, svc, _ = env
    _seed_repeat(uow_factory, "r")
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1", "complete_todo")
    svc.complete(staged, "alice", "r")
    staged.end_group()
    _delete_in_db(uow_factory, "r")  # 루프 중 화면에서 지움
    with uow_factory() as uow:
        skipped = apply_groups(uow.todos, staged.groups)
        uow.commit()
    assert [s.group for s in skipped] == staged.groups
    assert _db_titles(uow_factory) == []


def test_next_occurrence_is_skipped_even_if_update_merged_into_earlier_group(env):
    """앞 호출(c1)이 고친 회차를 c2가 완료하면 상태 변경은 c1의 변경에 합쳐진다.
    대상이 없어지면 c2의 다음 회차 추가도 건너뛴다."""
    from app.application.harness.staging import apply_groups

    uow_factory, svc, _ = env
    _seed_repeat(uow_factory, "r")
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1", "update_todo")
    svc.update(staged, "alice", "r", title="주간 보고서")
    staged.end_group()
    staged.begin_group("c2", "complete_todo")
    result = svc.complete(staged, "alice", "r")
    staged.end_group()
    first, second = staged.groups
    assert [type(op) for op in second.ops] == [AddOp]
    assert result.next.title == "주간 보고서"
    _delete_in_db(uow_factory, "r")
    with uow_factory() as uow:
        skipped = apply_groups(uow.todos, staged.groups)
        uow.commit()
    assert [s.group for s in skipped] == [first, second]
    assert _db_titles(uow_factory) == []


def test_complete_repeat_added_in_same_request(env):
    """같은 메시지에서 만든 반복 할 일을 완료하면 두 추가가 모두 적용된다."""
    from app.application.harness.staging import apply_groups

    uow_factory, svc, _ = env
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1", "add_todo")
    added = svc.add(staged, "alice", "운동", None, {"kind": "DAILY"})
    staged.end_group()
    staged.begin_group("c2", "complete_todo")
    result = svc.complete(staged, "alice", added.id)
    staged.end_group()
    # 앞 묶음(c1)의 추가에 묶인다. c1은 대상 없음으로 건너뛸 일이 없어 둘 다 적용된다 (R-4)
    assert staged.groups[1].ops[0].requires == ((added.id, "alice"),)
    with uow_factory() as uow:
        assert apply_groups(uow.todos, staged.groups) == []
        uow.commit()
    with uow_factory() as uow:
        assert uow.todos.get(added.id, "alice").status is TodoStatus.DONE
        assert uow.todos.get(result.next.id, "alice").status is TodoStatus.OPEN


def test_next_of_next_is_skipped_when_first_next_was_skipped(env):
    """c1이 r을 완료해 만든 다음 회차 n1을 c2가 완료하면 n2는 n1에 묶인다. 루프 중 r이
    지워져 c1(n1 추가 포함)을 건너뛰면 c2의 n2 추가도 건너뛴다 (spec 4.5, R-4)."""
    from app.application.harness.staging import apply_groups

    uow_factory, svc, _ = env
    _seed_repeat(uow_factory, "r")
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1", "complete_todo")
    first = svc.complete(staged, "alice", "r")
    staged.end_group()
    staged.begin_group("c2", "complete_todo")
    second = svc.complete(staged, "alice", first.next.id)
    staged.end_group()
    c1, c2 = staged.groups
    (add,) = c2.ops
    assert add.todo.id == second.next.id
    assert add.requires == ((first.next.id, "alice"),)
    _delete_in_db(uow_factory, "r")
    with uow_factory() as uow:
        skipped = apply_groups(uow.todos, staged.groups)
        uow.commit()
    assert [s.group for s in skipped] == [c1, c2]
    assert _db_titles(uow_factory) == []


# ---- 알림 칸 (KAN-47 spec 4.5) ----

AT = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)


def _seed_reminder(uow_factory, todo_id="r", at=AT):
    from app.domain.models import ReminderState

    with uow_factory() as uow:
        uow.todos.add(
            Todo(
                todo_id,
                "alice",
                "보고서",
                TodoStatus.OPEN,
                None,
                NOW,
                remind_at=at,
                reminder_state=ReminderState.SCHEDULED,
                reminder_conversation_id="c1",
            )
        )
        uow.commit()


def _db_set(uow_factory, todo_id="r", **values):
    """루프 중 다른 쓰기(확인 작업, API)가 DB를 바꾼 것처럼 한다."""
    with uow_factory(write=True) as uow:
        todo = uow.todos.get(todo_id, "alice")
        for name, value in values.items():
            setattr(todo, name, value)
        uow.todos.save(todo)
        uow.commit()


def _apply(uow_factory, staged):
    from app.application.harness.staging import apply_groups

    with uow_factory(write=True) as uow:
        skipped = apply_groups(uow.todos, staged.groups)
        uow.commit()
    with uow_factory() as uow:
        return skipped, uow.todos.get("r", "alice")


def test_reminder_fields_are_staged_as_one_block(env):
    from app.domain.models import REMINDER_FIELDS, ReminderState

    uow_factory, svc, _ = env
    _seed_reminder(uow_factory)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.update(
        staged, "alice", "r", remind_at="2026-12-14T09:00:00+09:00", reminder_conversation_id="c1"
    )
    staged.end_group()
    ((op,),) = [g.ops for g in staged.groups]
    assert set(op.fields) == set(REMINDER_FIELDS)
    assert op.fields["reminder_state"] is ReminderState.SCHEDULED
    assert op.fields["reminder_fired_at"] is None


def test_new_time_over_sent_row_becomes_scheduled(env):
    """규칙 1: 루프 중 확인 작업이 SENT로 바꿔도 적용 뒤 'SENT + 새 시각'이 남지 않는다."""
    from app.domain.models import ReminderState

    uow_factory, svc, _ = env
    _seed_reminder(uow_factory)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.update(
        staged, "alice", "r", remind_at="2026-12-14T09:00:00+09:00", reminder_conversation_id="c1"
    )
    staged.end_group()
    _db_set(uow_factory, reminder_state=ReminderState.SENT, reminder_fired_at=AT)
    skipped, todo = _apply(uow_factory, staged)
    assert skipped == []
    assert (todo.remind_at, todo.reminder_state) == (LATER, ReminderState.SCHEDULED)
    assert todo.reminder_fired_at is None


def test_cancel_is_written_while_still_scheduled(env):
    from app.domain.models import ReminderState

    uow_factory, svc, _ = env
    _seed_reminder(uow_factory)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.complete(staged, "alice", "r")
    staged.end_group()
    _, todo = _apply(uow_factory, staged)
    assert todo.status is TodoStatus.DONE
    assert (todo.reminder_state, todo.remind_at) == (ReminderState.CANCELLED, AT)


def test_cancel_is_dropped_when_already_sent(env):
    """규칙 2: 확인 작업이 먼저 보냈으면 SENT가 남고 할 일은 DONE (spec 6.6)."""
    from app.domain.models import ReminderState

    uow_factory, svc, _ = env
    _seed_reminder(uow_factory)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.complete(staged, "alice", "r")
    staged.end_group()
    _db_set(uow_factory, reminder_state=ReminderState.SENT, reminder_fired_at=AT)
    skipped, todo = _apply(uow_factory, staged)
    assert skipped == []  # 묶음은 건너뛰지 않는다
    assert (todo.status, todo.completed_at) == (TodoStatus.DONE, NOW)
    assert (todo.reminder_state, todo.reminder_fired_at) == (ReminderState.SENT, AT)


def test_cancel_keeps_api_time_when_time_changed_by_api(env):
    """규칙 2: API로 다른 시각을 정했어도 완료되면 CANCELLED, 시각·대화는 지금 값 (3.1)."""
    from app.domain.models import ReminderState

    uow_factory, svc, _ = env
    _seed_reminder(uow_factory)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.complete(staged, "alice", "r")
    staged.end_group()
    _db_set(uow_factory, remind_at=LATER, reminder_conversation_id=None)
    _, todo = _apply(uow_factory, staged)
    assert todo.status is TodoStatus.DONE
    assert (todo.remind_at, todo.reminder_state) == (LATER, ReminderState.CANCELLED)
    assert todo.reminder_conversation_id is None
    assert todo.reminder_fired_at is None


def test_set_then_complete_in_one_loop_leaves_no_scheduled_on_done(env):
    """규칙 2: 한 루프에서 시각을 바꾸고 완료해도 DONE + SCHEDULED가 남지 않는다 (3.1)."""
    from app.domain.models import ReminderState

    uow_factory, svc, _ = env
    _seed_reminder(uow_factory)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.update(staged, "alice", "r", remind_at="2026-12-14T09:00:00+09:00")
    svc.complete(staged, "alice", "r")
    staged.end_group()
    _, todo = _apply(uow_factory, staged)
    assert todo.status is TodoStatus.DONE
    assert (todo.reminder_state, todo.remind_at) == (ReminderState.CANCELLED, AT)


@pytest.mark.parametrize("before", [None, "SENT", "MISSED"])
def test_complete_cancels_reminder_set_by_api_during_loop(env, before):
    """규칙 2 (R-1): 루프 시작 때 예정이 아니던 할 일을 완료하는데 루프 중 API가 새 시각을 정했어도
    적용 뒤 DONE + SCHEDULED가 남지 않는다 (3.1). 시각·대화는 지금 값."""
    from app.domain.models import ReminderState

    uow_factory, svc, _ = env
    if before is None:
        _seed(uow_factory, "r", "보고서")
    else:
        _seed_reminder(uow_factory)
        _db_set(uow_factory, reminder_state=ReminderState(before), reminder_fired_at=AT)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.complete(staged, "alice", "r")
    staged.end_group()
    ((op,),) = [g.ops for g in staged.groups]
    assert "reminder_state" not in op.fields  # 루프가 본 값은 예정이 아니어서 취소를 담지 않는다
    _db_set(
        uow_factory,
        remind_at=LATER,
        reminder_state=ReminderState.SCHEDULED,
        reminder_conversation_id=None,
        reminder_fired_at=None,
    )
    skipped, todo = _apply(uow_factory, staged)
    assert skipped == []
    assert (todo.status, todo.completed_at) == (TodoStatus.DONE, NOW)
    assert (todo.reminder_state, todo.remind_at) == (ReminderState.CANCELLED, LATER)
    assert (todo.reminder_conversation_id, todo.reminder_fired_at) == (None, None)


def test_complete_after_turning_off_in_same_loop_writes_off_over_api_time(env):
    """규칙 2 (R-1): 한 루프에서 완료 뒤 끄면 끄기가 쓰인다(루프 중 API가 새 시각을 정했어도)."""
    from app.domain.models import REMINDER_FIELDS, ReminderState

    uow_factory, svc, _ = env
    _seed_reminder(uow_factory)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.complete(staged, "alice", "r")
    svc.update(staged, "alice", "r", remind_at=None)
    staged.end_group()
    _db_set(uow_factory, remind_at=LATER, reminder_state=ReminderState.SCHEDULED)
    _, todo = _apply(uow_factory, staged)
    assert todo.status is TodoStatus.DONE
    assert all(getattr(todo, name) is None for name in REMINDER_FIELDS)


def test_limit_counts_staged_reminders(env):
    uow_factory, _, clock = env
    svc = TodoService(clock, reminder_pending_max=1)
    staged = StagedUnitOfWork(uow_factory)
    staged.begin_group("c1")
    svc.add(staged, "alice", "하나", None, remind_in_minutes=10)
    staged.end_group()
    from app.application.todo_service import TodoValidationError

    with pytest.raises(TodoValidationError) as info:
        svc.add(staged, "alice", "둘", None, remind_in_minutes=20)
    assert info.value.tool_code == "REMINDER_LIMIT"


def test_staged_uow_blocks_reminders(env):
    uow_factory, _, _ = env
    with pytest.raises(RuntimeError):
        _ = StagedUnitOfWork(uow_factory).reminders
