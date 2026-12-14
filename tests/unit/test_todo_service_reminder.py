"""TodoService 알림 시각 (KAN-47 spec 3.2·3.4·3.5·3.6, POL-50·52). 지금은 2026-12-12 12:00 KST."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.todo_service import TodoService, TodoValidationError
from app.domain.errors import TodoNotFoundError
from app.domain.models import REMINDER_FIELDS, ReminderState, TodoStatus

AT = "2026-12-13T09:00:00+09:00"
AT_UTC = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))
    yield SqlUnitOfWorkFactory(engine), TodoService(clock, reminder_pending_max=3), clock
    engine.dispose()


def _run(env, fn):
    uow_factory, svc, _ = env
    with uow_factory(write=True) as uow:
        out = fn(svc, uow)
        uow.commit()
    return out


def _add(env, title="보고서", due=None, repeat=None, user="alice", **kw):
    return _run(env, lambda s, u: s.add(u, user, title, due, repeat, **kw))


def _update(env, todo_id, user="alice", **kw):
    return _run(env, lambda s, u: s.update(u, user, todo_id, **kw))


def _complete(env, todo_id):
    return _run(env, lambda s, u: s.complete(u, "alice", todo_id))


def _get(env, todo_id, user="alice"):
    uow_factory, _, _ = env
    with uow_factory() as uow:
        return uow.todos.get(todo_id, user)


def _code(env, fn) -> str:
    with pytest.raises(TodoValidationError) as info:
        _run(env, fn)
    return info.value.tool_code


# ---- add ----


def test_add_with_remind_at_is_scheduled_in_that_conversation(env):
    todo = _add(env, remind_at=AT, reminder_conversation_id="c1")
    stored = _get(env, todo.id)
    assert (stored.remind_at, stored.reminder_state) == (AT_UTC, ReminderState.SCHEDULED)
    assert stored.reminder_conversation_id == "c1"
    assert stored.reminder_fired_at is None


def test_add_with_minutes(env):
    todo = _add(env, remind_in_minutes=30)
    assert todo.remind_at == datetime(2026, 12, 12, 3, 30, tzinfo=UTC)
    assert todo.reminder_state is ReminderState.SCHEDULED


def test_add_without_reminder_has_none(env):
    todo = _add(env)
    assert all(getattr(todo, name) is None for name in REMINDER_FIELDS)


def test_add_checks_title_due_repeat_before_reminder(env):
    bad = {"remind_at": "nope"}
    assert _code(env, lambda s, u: s.add(u, "alice", " ", None, **bad)) == "INVALID_TITLE"
    assert _code(env, lambda s, u: s.add(u, "alice", "a", "x", **bad)) == "INVALID_DUE_DATE"
    assert _code(env, lambda s, u: s.add(u, "alice", "a", None, {"kind": "X"}, **bad)) == (
        "INVALID_REPEAT"
    )
    assert _code(env, lambda s, u: s.add(u, "alice", "a", None, **bad)) == "INVALID_REMIND_AT"


def test_add_past_reminder_is_rejected_and_nothing_added(env):
    with pytest.raises(TodoValidationError) as info:
        _add(env, remind_at="2026-12-12T11:59:00+09:00")
    assert info.value.tool_code == "REMIND_AT_IN_PAST"
    assert "지금(2026-12-12 12:00)" in info.value.message
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        assert list(svc.list(uow, "alice", None)) == []


def test_add_limit_counts_only_my_scheduled(env):
    for i in range(3):
        _add(env, f"알림 {i}", remind_in_minutes=10 + i)
    _add(env, "bob 알림", remind_in_minutes=5, user="bob")
    with pytest.raises(TodoValidationError) as info:
        _add(env, "하나 더", remind_in_minutes=60)
    assert info.value.tool_code == "REMINDER_LIMIT"
    assert info.value.message == (
        "보내기 전 알림이 3개라 더 정할 수 없어요. 먼저 다른 알림을 꺼 주세요."
    )
    _add(env, "알림 없는 할 일")  # 알림이 없으면 상한과 상관없다


# ---- update ----


def test_update_sets_and_clears(env):
    todo = _add(env)
    updated = _update(env, todo.id, remind_at=AT, reminder_conversation_id="c9")
    assert (updated.remind_at, updated.reminder_state) == (AT_UTC, ReminderState.SCHEDULED)
    assert _get(env, todo.id).reminder_conversation_id == "c9"
    cleared = _update(env, todo.id, remind_at=None)
    assert all(getattr(cleared, name) is None for name in REMINDER_FIELDS)
    assert all(getattr(_get(env, todo.id), name) is None for name in REMINDER_FIELDS)


def test_clearing_todo_without_reminder_is_ok(env):
    todo = _add(env)
    assert _update(env, todo.id, remind_at=None).remind_at is None


def test_only_null_minutes_is_no_changes(env):
    todo = _add(env)
    assert _code(env, lambda s, u: s.update(u, "alice", todo.id, remind_in_minutes=None)) == (
        "NO_CHANGES"
    )


def test_update_with_minutes(env):
    todo = _add(env)
    updated = _update(env, todo.id, remind_in_minutes=90)
    assert updated.remind_at == datetime(2026, 12, 12, 4, 30, tzinfo=UTC)


@pytest.mark.parametrize("remind_at", [AT, None])
def test_both_given_is_rejected_even_with_null(env, remind_at):
    todo = _add(env)
    code = _code(
        env,
        lambda s, u: s.update(u, "alice", todo.id, remind_at=remind_at, remind_in_minutes=5),
    )
    assert code == "REMIND_BOTH_GIVEN"


def test_format_check_comes_before_find(env):
    assert _code(env, lambda s, u: s.update(u, "alice", "missing", remind_at="bad")) == (
        "INVALID_REMIND_AT"
    )
    with pytest.raises(TodoNotFoundError):
        _update(env, "missing", remind_at=AT)


def test_other_users_todo_is_not_found(env):
    todo = _add(env, user="bob")
    with pytest.raises(TodoNotFoundError):
        _update(env, todo.id, remind_at=AT)
    with pytest.raises(TodoNotFoundError):
        _update(env, todo.id, remind_at=None)


def test_title_check_comes_before_reminder_check(env):
    todo = _add(env)
    assert _code(env, lambda s, u: s.update(u, "alice", todo.id, title="", remind_at="x")) == (
        "INVALID_TITLE"
    )


def test_done_todo_rejects_setting_but_allows_clearing(env):
    todo = _add(env, remind_at=AT)
    _complete(env, todo.id)
    assert _code(env, lambda s, u: s.update(u, "alice", todo.id, remind_at=AT)) == (
        "REMINDER_ON_DONE"
    )
    assert _code(env, lambda s, u: s.update(u, "alice", todo.id, remind_in_minutes=5)) == (
        "REMINDER_ON_DONE"
    )
    cleared = _update(env, todo.id, remind_at=None)
    assert cleared.reminder_state is None and cleared.status is TodoStatus.DONE


def test_repeat_on_done_comes_before_reminder_on_done(env):
    todo = _add(env)
    _complete(env, todo.id)
    code = _code(
        env, lambda s, u: s.update(u, "alice", todo.id, repeat={"kind": "DAILY"}, remind_at=AT)
    )
    assert code == "REPEAT_ON_DONE"


def test_limit_excludes_the_todo_itself(env):
    todos = [_add(env, f"알림 {i}", remind_in_minutes=10 + i) for i in range(3)]
    other = _add(env, "알림 없음")
    assert _code(env, lambda s, u: s.update(u, "alice", other.id, remind_at=AT)) == (
        "REMINDER_LIMIT"
    )
    assert _get(env, other.id).remind_at is None
    moved = _update(env, todos[0].id, remind_at=AT)  # 이미 SCHEDULED면 수가 늘지 않는다
    assert moved.remind_at == AT_UTC
    _update(env, todos[1].id, remind_at=None)  # 하나 끄면 다시 정할 수 있다
    assert _update(env, other.id, remind_at=AT).reminder_state is ReminderState.SCHEDULED


def test_setting_again_after_sent_resets_state(env):
    uow_factory, _, _ = env
    todo = _add(env, remind_at=AT, reminder_conversation_id="c1")
    with uow_factory(write=True) as uow:
        sent = uow.todos.get(todo.id, "alice")
        sent.reminder_state = ReminderState.SENT
        sent.reminder_fired_at = AT_UTC
        uow.todos.save(sent)
        uow.commit()
    again = _update(env, todo.id, remind_in_minutes=60)
    stored = _get(env, todo.id)
    assert again.reminder_state is ReminderState.SCHEDULED
    assert (stored.reminder_state, stored.reminder_fired_at) == (ReminderState.SCHEDULED, None)
    assert stored.reminder_conversation_id is None  # API처럼 대화 없이 정함


def test_title_change_keeps_reminder(env):
    todo = _add(env, remind_at=AT, reminder_conversation_id="c1")
    _update(env, todo.id, title="새 제목", due_date="2026-12-20")
    stored = _get(env, todo.id)
    assert (stored.remind_at, stored.reminder_state) == (AT_UTC, ReminderState.SCHEDULED)
    assert stored.reminder_conversation_id == "c1"


def test_title_and_reminder_in_one_update(env):
    todo = _add(env)
    updated = _update(env, todo.id, title="새 제목", remind_at=AT)
    assert (updated.title, updated.remind_at) == ("새 제목", AT_UTC)


# ---- complete ----


def test_complete_cancels_scheduled_and_keeps_time(env):
    todo = _add(env, remind_at=AT)
    done = _complete(env, todo.id)
    stored = _get(env, todo.id)
    assert done.todo.reminder_state is ReminderState.CANCELLED
    assert (stored.reminder_state, stored.remind_at) == (ReminderState.CANCELLED, AT_UTC)
    assert done.next is None


def test_complete_keeps_sent_and_none(env):
    uow_factory, _, _ = env
    sent = _add(env, remind_at=AT)
    with uow_factory(write=True) as uow:
        row = uow.todos.get(sent.id, "alice")
        row.reminder_state = ReminderState.SENT
        row.reminder_fired_at = AT_UTC
        uow.todos.save(row)
        uow.commit()
    plain = _add(env, "알림 없음")
    assert _complete(env, sent.id).todo.reminder_state is ReminderState.SENT
    assert _complete(env, plain.id).todo.reminder_state is None


# ---- 반복 이어받기 (spec 3.5) ----

WEEKLY_MON = {"kind": "WEEKLY", "weekdays": ["MON"]}


def test_carry_over_example_ac21_6(env):
    _, _, clock = env
    clock.set(datetime(2026, 12, 13, 1, 0, tzinfo=UTC))  # 12-13(일) 10:00 KST
    todo = _add(
        env,
        "주간 보고",
        "2026-12-14",
        WEEKLY_MON,
        remind_at="2026-12-13T18:00:00+09:00",
        reminder_conversation_id="c1",
    )
    done = _complete(env, todo.id)
    assert done.todo.reminder_state is ReminderState.CANCELLED
    nxt = _get(env, done.next.id)
    assert nxt.due_date == date(2026, 12, 21)
    assert nxt.remind_at == datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    assert nxt.reminder_state is ReminderState.SCHEDULED
    assert nxt.reminder_conversation_id == "c1"


def test_carry_over_from_sent(env):
    uow_factory, _, clock = env
    todo = _add(env, "매일", "2026-12-12", {"kind": "DAILY"}, remind_at="2026-12-12T12:30+09:00")
    clock.set(datetime(2026, 12, 12, 4, 0, tzinfo=UTC))  # 13:00 KST, 알림은 이미 감
    with uow_factory(write=True) as uow:
        row = uow.todos.get(todo.id, "alice")
        row.reminder_state = ReminderState.SENT
        row.reminder_fired_at = clock.now()
        uow.todos.save(row)
        uow.commit()
    done = _complete(env, todo.id)
    assert done.todo.reminder_state is ReminderState.SENT
    assert done.next.due_date == date(2026, 12, 13)
    assert done.next.remind_at == datetime(2026, 12, 13, 3, 30, tzinfo=UTC)
    assert done.next.reminder_state is ReminderState.SCHEDULED


def test_carry_over_in_the_past_gives_no_reminder(env):
    _, _, clock = env
    # 기한 당일 12:30 KST 알림. 기한이 한참 지나 완료하면 다음 회차는 오늘(12-20)
    todo = _add(env, "매일", "2026-12-12", {"kind": "DAILY"}, remind_at="2026-12-12T12:30+09:00")
    clock.set(datetime(2026, 12, 20, 3, 0, tzinfo=UTC))  # 12-20 12:00 KST
    done = _complete(env, todo.id)
    assert done.next.due_date == date(2026, 12, 20)
    assert done.next.remind_at == datetime(2026, 12, 20, 3, 30, tzinfo=UTC)  # 아직 안 지남
    clock.set(datetime(2026, 12, 21, 4, 0, tzinfo=UTC))  # 12-21 13:00 KST
    late = _complete(env, done.next.id)
    assert late.next.due_date == date(2026, 12, 21)  # 오늘 12:30 알림은 이미 지났다 (W-5)
    assert late.next.remind_at is None and late.next.reminder_state is None


def test_carry_over_counts_limit_without_the_completed_one(env):
    # 상한 3: 완료한 회차는 이제 CANCELLED라 빼고 센다
    todo = _add(env, "매일", "2026-12-13", {"kind": "DAILY"}, remind_at="2026-12-13T09:00+09:00")
    _add(env, "다른 1", remind_in_minutes=10)
    _add(env, "다른 2", remind_in_minutes=11)
    done = _complete(env, todo.id)
    assert done.next.reminder_state is ReminderState.SCHEDULED
    assert done.next.remind_at == datetime(2026, 12, 14, 0, 0, tzinfo=UTC)


def test_repeat_without_reminder_does_not_carry(env):
    todo = _add(env, "매일", "2026-12-13", {"kind": "DAILY"})
    assert _complete(env, todo.id).next.reminder_state is None


def test_carry_over_skipped_when_limit_full(env):
    uow_factory, _, _ = env
    todo = _add(env, "매일", "2026-12-13", {"kind": "DAILY"}, remind_at="2026-12-13T09:00+09:00")
    _add(env, "다른 1", remind_in_minutes=10)
    _add(env, "다른 2", remind_in_minutes=11)
    # 상한을 넘겨 직접 하나 더 넣어 둔다(경합으로 생길 수 있는 상태)
    extra = _add(env, "다른 3")
    with uow_factory(write=True) as uow:
        row = uow.todos.get(extra.id, "alice")
        row.remind_at = AT_UTC
        row.reminder_state = ReminderState.SCHEDULED
        uow.todos.save(row)
        uow.commit()
    done = _complete(env, todo.id)
    assert done.next.remind_at is None and done.next.reminder_state is None


def test_reminder_pending_max_setting(monkeypatch):
    from app.config import Settings

    assert Settings(_env_file=None).reminder_pending_max == 50
    monkeypatch.setenv("REMINDER_PENDING_MAX", "7")
    assert Settings(_env_file=None).reminder_pending_max == 7
    monkeypatch.setenv("REMINDER_PENDING_MAX", "0")
    with pytest.raises(ValueError):
        Settings(_env_file=None)
