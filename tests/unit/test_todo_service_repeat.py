"""TodoService 반복 규칙 (KAN-28 spec 3.2·3.3, POL-33~35). 오늘은 2026-12-13(일) KST."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.todo_service import TodoService, TodoValidationError
from app.domain.errors import TodoNotFoundError
from app.domain.models import Repeat, RepeatKind, TodoStatus, Weekday

MON_THU = {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}
MON_THU_RULE = Repeat(RepeatKind.WEEKLY, (Weekday.MON, Weekday.THU))
DAILY = {"kind": "DAILY"}


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    # 2026-12-13 10:00 KST (일요일)
    clock = FixedClock(datetime(2026, 12, 13, 1, 0, tzinfo=UTC))
    yield SqlUnitOfWorkFactory(engine), TodoService(clock), clock
    engine.dispose()


def _add(env, title="주간 보고", due=None, repeat=None, user="alice"):
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        todo = svc.add(uow, user, title, due, repeat)
        uow.commit()
    return todo


def _all(env, user="alice", status=None):
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        return list(svc.list(uow, user, status))


def _update(env, todo_id, **kwargs):
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        out = svc.update(uow, "alice", todo_id, **kwargs)
        uow.commit()
    return out


def _complete(env, todo_id):
    uow_factory, svc, _ = env
    with uow_factory() as uow:
        out = svc.complete(uow, "alice", todo_id)
        uow.commit()
    return out


def _code(exc_info) -> str:
    return exc_info.value.tool_code


# ---- add ----


def test_add_weekly_without_due(env):
    todo = _add(env, repeat=MON_THU)
    assert todo.due_date == date(2026, 12, 14)  # AC12-1
    assert todo.repeat == MON_THU_RULE and todo.status is TodoStatus.OPEN
    (saved,) = _all(env)
    assert saved.repeat == MON_THU_RULE and saved.due_date == date(2026, 12, 14)


def test_add_daily_without_due_is_today(env):
    assert _add(env, repeat=DAILY).due_date == date(2026, 12, 13)


def test_add_with_matching_past_due_is_accepted(env):
    assert _add(env, due="2026-12-10", repeat=DAILY).due_date == date(2026, 12, 10)
    assert _add(env, due="2026-12-07", repeat=MON_THU).due_date == date(2026, 12, 7)  # 지난 월


def test_add_without_repeat_keeps_due_none(env):
    todo = _add(env, title="보통")
    assert todo.due_date is None and todo.repeat is None


@pytest.mark.parametrize(
    ("due", "repeat", "code"),
    [
        (None, {"kind": "WEEKLY"}, "INVALID_REPEAT"),
        (None, {"kind": "WEEKLY", "weekdays": []}, "INVALID_REPEAT"),
        (None, {"kind": "MONTHLY"}, "INVALID_REPEAT"),
        (None, {"kind": "DAILY", "weekdays": ["MON"]}, "INVALID_REPEAT"),
        ("2026-12-15", {"kind": "WEEKLY", "weekdays": ["MON"]}, "DUE_DATE_NOT_IN_REPEAT"),
    ],
)
def test_add_rejects_wrong_rule_or_due_and_adds_nothing(env, due, repeat, code):
    with pytest.raises(TodoValidationError) as exc_info:
        _add(env, due=due, repeat=repeat)
    assert _code(exc_info) == code
    assert _all(env) == []


def test_add_validation_order_title_then_due_then_repeat(env):
    with pytest.raises(TodoValidationError) as exc_info:
        _add(env, title=" ", due="x", repeat={"kind": "X"})
    assert _code(exc_info) == "INVALID_TITLE"
    with pytest.raises(TodoValidationError) as exc_info:
        _add(env, due="x", repeat={"kind": "X"})
    assert _code(exc_info) == "INVALID_DUE_DATE"


# ---- complete ----


def test_complete_weekly_creates_next_and_second_complete_does_not(env):
    todo = _add(env, repeat=MON_THU)
    result = _complete(env, todo.id)
    assert result.todo.status is TodoStatus.DONE
    nxt = result.next
    assert nxt is not None and nxt.id != todo.id
    assert (nxt.title, nxt.repeat, nxt.status) == ("주간 보고", MON_THU_RULE, TodoStatus.OPEN)
    assert nxt.due_date == date(2026, 12, 17)  # AC12-2
    assert nxt.completed_at is None and nxt.created_at == result.todo.completed_at
    again = _complete(env, todo.id)
    assert again.next is None and again.todo.completed_at == result.todo.completed_at
    open_items = _all(env, status=TodoStatus.OPEN)
    assert [t.id for t in open_items] == [nxt.id]  # OPEN 회차는 하나 (POL-34)
    done = _all(env, status=TodoStatus.DONE)
    assert done[0].repeat == MON_THU_RULE  # 지난 회차의 규칙은 남는다 (POL-35)


def test_complete_weekly_wraps_to_next_week(env):
    todo = _add(env, due="2026-12-17", repeat=MON_THU)
    assert _complete(env, todo.id).next.due_date == date(2026, 12, 21)


def test_complete_daily_with_past_due_skips_to_today(env):
    todo = _add(env, due="2026-12-10", repeat=DAILY)
    assert _complete(env, todo.id).next.due_date == date(2026, 12, 13)  # AC12-3


def test_complete_plain_todo_has_no_next(env):
    todo = _add(env, title="보통", due="2026-12-14")
    assert _complete(env, todo.id).next is None
    assert _all(env, status=TodoStatus.OPEN) == []


def test_complete_missing_todo_is_not_found(env):
    with pytest.raises(TodoNotFoundError):
        _complete(env, "nope")
    with pytest.raises(TodoNotFoundError):
        _complete(env, 1)


def test_complete_repeat_without_due_defends_with_first_day(env):
    """반복 할 일은 기한이 있어야 하지만, 저장소에 기한 없는 행이 있어도 다음 회차를 만든다."""
    todo = _add(env, repeat=DAILY)
    uow_factory, _, _ = env
    with uow_factory() as uow:
        row = uow.todos.get(todo.id, "alice")
        row.due_date = None
        uow.todos.save(row)
        uow.commit()
    assert _complete(env, todo.id).next.due_date == date(2026, 12, 13)


def test_complete_uses_title_and_rule_at_completion(env):
    todo = _add(env, repeat=MON_THU)
    _update(env, todo.id, title="주간 보고서")
    assert _complete(env, todo.id).next.title == "주간 보고서"  # AC12-6


# ---- update ----


def test_update_no_changes_checks_repeat_too(env):
    todo = _add(env, repeat=MON_THU)
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id)
    assert _code(exc_info) == "NO_CHANGES"


def test_update_validation_before_find(env):
    """형식 검사(2)가 찾기(3)보다 먼저다: 없는 id라도 틀린 규칙이면 INVALID_REPEAT."""
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, "nope", repeat={"kind": "MONTHLY"})
    assert _code(exc_info) == "INVALID_REPEAT"
    with pytest.raises(TodoNotFoundError):
        _update(env, "nope", repeat=DAILY)


def test_update_repeat_off_keeps_title_and_due(env):
    todo = _add(env, repeat=MON_THU)
    out = _update(env, todo.id, repeat=None)
    assert out.repeat is None and out.due_date == date(2026, 12, 14) and out.title == "주간 보고"
    assert _complete(env, todo.id).next is None  # AC12-5


def test_update_repeat_off_and_clear_due_together(env):
    todo = _add(env, repeat=MON_THU)
    out = _update(env, todo.id, repeat=None, due_date=None)
    assert out.repeat is None and out.due_date is None


def test_update_clear_due_on_repeat_todo_is_rejected(env):
    todo = _add(env, repeat=MON_THU)
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id, due_date=None)
    assert _code(exc_info) == "REPEAT_NEEDS_DUE_DATE"
    assert _all(env)[0].due_date == date(2026, 12, 14)


def test_update_due_not_in_rule_is_rejected(env):
    todo = _add(env, repeat=MON_THU)
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id, due_date="2026-12-15", title="바뀌면 안 됨")
    assert _code(exc_info) == "DUE_DATE_NOT_IN_REPEAT"
    saved = _all(env)[0]
    assert saved.due_date == date(2026, 12, 14) and saved.title == "주간 보고"


def test_update_due_on_matching_day(env):
    todo = _add(env, repeat=MON_THU)
    assert _update(env, todo.id, due_date="2026-12-17").due_date == date(2026, 12, 17)


def test_update_rule_only_moves_due_when_it_no_longer_matches(env):
    todo = _add(env, repeat=MON_THU)  # 12-14(월)
    out = _update(env, todo.id, repeat={"kind": "WEEKLY", "weekdays": ["WED"]})
    assert out.due_date == date(2026, 12, 16)  # W-3: 오늘 이후 첫 수요일
    out = _update(env, todo.id, repeat={"kind": "WEEKLY", "weekdays": ["WED", "FRI"]})
    assert out.due_date == date(2026, 12, 16)  # 여전히 맞으면 그대로


def test_update_rule_and_due_together_must_match(env):
    todo = _add(env, repeat=MON_THU)
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id, repeat={"kind": "WEEKLY", "weekdays": ["FRI"]}, due_date="2026-12-17")
    assert _code(exc_info) == "DUE_DATE_NOT_IN_REPEAT"
    out = _update(
        env, todo.id, repeat={"kind": "WEEKLY", "weekdays": ["FRI"]}, due_date="2026-12-18"
    )
    assert out.due_date == date(2026, 12, 18)
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id, repeat=DAILY, due_date=None)
    assert _code(exc_info) == "REPEAT_NEEDS_DUE_DATE"


def test_turn_on_repeat_for_plain_todo(env):
    no_due = _add(env, title="물 주기")
    out = _update(env, no_due.id, repeat={"kind": "WEEKLY", "weekdays": ["TUE"]})
    assert out.repeat is not None and out.due_date == date(2026, 12, 15)  # W-2
    with_due = _add(env, title="운동", due="2026-12-20")
    assert _update(env, with_due.id, repeat=DAILY).due_date == date(2026, 12, 20)


def test_update_wrong_rule_changes_nothing(env):
    todo = _add(env, repeat=MON_THU)
    for bad in ({"kind": "WEEKLY"}, {"kind": "MONTHLY"}, {"kind": "DAILY", "weekdays": ["MON"]}):
        with pytest.raises(TodoValidationError) as exc_info:
            _update(env, todo.id, repeat=bad)
        assert _code(exc_info) == "INVALID_REPEAT"
    assert _all(env)[0].repeat == MON_THU_RULE


@pytest.mark.parametrize("repeat", [None, {"kind": "DAILY"}])
def test_repeat_on_done_is_rejected(env, repeat):
    todo = _add(env, repeat=MON_THU)
    _complete(env, todo.id)
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id, repeat=repeat)
    assert _code(exc_info) == "REPEAT_ON_DONE"


def test_repeat_on_done_plain_todo_is_rejected_too(env):
    todo = _add(env, title="보통")
    _complete(env, todo.id)
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id, repeat=DAILY)
    assert _code(exc_info) == "REPEAT_ON_DONE"


def test_done_occurrence_title_and_matching_due_can_change(env):
    todo = _add(env, repeat=MON_THU)
    done = _complete(env, todo.id).todo
    out = _update(env, todo.id, title="지난 보고", due_date="2026-12-17")
    assert out.title == "지난 보고" and out.status is TodoStatus.DONE
    assert out.completed_at == done.completed_at and out.repeat == MON_THU_RULE


@pytest.mark.parametrize(
    ("due", "code"),
    [("2026-12-15", "DUE_DATE_NOT_IN_REPEAT"), (None, "REPEAT_NEEDS_DUE_DATE")],
)
def test_done_occurrence_due_still_follows_its_rule(env, due, code):
    """DONE 회차도 규칙을 그대로 가지므로 기한은 3.3 (5)를 따른다(SQ-1은 REPEAT_ON_DONE이
    아니라는 뜻, POL-33). QA PR 2 참고 3, Review 결정 (R-6)."""
    todo = _add(env, repeat=MON_THU)
    done = _complete(env, todo.id).todo
    with pytest.raises(TodoValidationError) as exc_info:
        _update(env, todo.id, due_date=due)
    assert _code(exc_info) == code
    (kept,) = _all(env, status=TodoStatus.DONE)
    assert kept.due_date == done.due_date and kept.repeat == MON_THU_RULE
    assert len(_all(env, status=TodoStatus.OPEN)) == 1  # 새 회차가 더 생기지 않는다


def test_delete_current_occurrence_ends_repeat(env):
    uow_factory, svc, _ = env
    todo = _add(env, repeat=MON_THU)
    with uow_factory() as uow:
        svc.delete(uow, "alice", todo.id)
        uow.commit()
    assert _all(env) == []  # AC12-6: 다음 회차 없음
