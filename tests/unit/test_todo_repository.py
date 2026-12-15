import threading
from datetime import UTC, datetime

import pytest

from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.domain.models import Todo, TodoStatus
from tests.pg import database_name, memory_or_pg, wait_for_lock_wait

NOW = datetime(2026, 12, 13, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory(db):
    """sqlite는 메모리, pg는 새 데이터베이스 (KAN-55 spec 5.1.4)."""
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _add(uow_factory, todo_id, user):
    with uow_factory() as uow:
        uow.todos.add(Todo(todo_id, user, "t", TodoStatus.OPEN, None, NOW))
        uow.commit()


def test_delete_removes_only_owned_row(uow_factory):
    _add(uow_factory, "t1", "alice")
    _add(uow_factory, "t2", "bob")
    with uow_factory() as uow:
        assert uow.todos.delete("t2", "alice") is False
        assert uow.todos.delete("t1", "alice") is True
        uow.commit()
    with uow_factory() as uow:
        assert uow.todos.get("t1", "alice") is None
        assert uow.todos.get("t2", "bob") is not None
        assert uow.todos.delete("t1", "alice") is False


def test_delete_without_commit_rolls_back(uow_factory):
    _add(uow_factory, "t1", "alice")
    with uow_factory() as uow:
        assert uow.todos.delete("t1", "alice") is True
    with uow_factory() as uow:
        assert uow.todos.get("t1", "alice") is not None


# ---- 반복 규칙 저장 (KAN-28 spec 7장) ----


def _repeat_rule(uow_factory, todo_id):
    from sqlalchemy import text

    with uow_factory() as uow:
        return uow.session.execute(
            text("SELECT repeat_rule FROM todos WHERE id = :i"), {"i": todo_id}
        ).scalar_one()


def test_repeat_rule_is_stored_as_string_and_read_back(uow_factory):
    from app.domain.models import Repeat, RepeatKind, Weekday

    weekly = Repeat(RepeatKind.WEEKLY, (Weekday.MON, Weekday.THU))
    with uow_factory() as uow:
        uow.todos.add(Todo("w", "alice", "주간 보고", TodoStatus.OPEN, None, NOW, repeat=weekly))
        uow.todos.add(Todo("p", "alice", "보통", TodoStatus.OPEN, None, NOW))
        uow.commit()
    assert _repeat_rule(uow_factory, "w") == "WEEKLY:MON,THU"
    assert _repeat_rule(uow_factory, "p") is None
    with uow_factory() as uow:
        assert uow.todos.get("w", "alice").repeat == weekly
        assert uow.todos.get("p", "alice").repeat is None
        todo = uow.todos.get("w", "alice")
        todo.repeat = Repeat(RepeatKind.DAILY)
        uow.todos.save(todo)
        plain = uow.todos.get("p", "alice")
        plain.repeat = weekly
        uow.todos.save(plain)
        uow.commit()
    assert _repeat_rule(uow_factory, "w") == "DAILY"
    assert _repeat_rule(uow_factory, "p") == "WEEKLY:MON,THU"
    with uow_factory() as uow:
        todo = uow.todos.get("w", "alice")
        todo.repeat = None
        uow.todos.save(todo)
        uow.commit()
    assert _repeat_rule(uow_factory, "w") is None


def test_unknown_repeat_rule_is_a_data_error(uow_factory):
    from sqlalchemy import text

    _add(uow_factory, "t1", "alice")
    with uow_factory() as uow:
        uow.session.execute(text("UPDATE todos SET repeat_rule = 'MONTHLY' WHERE id = 't1'"))
        uow.commit()
    with uow_factory() as uow, pytest.raises(ValueError):
        uow.todos.get("t1", "alice")


# ---- 알림 칸 저장 (KAN-47 spec 9.1·9.2, SQ-1) ----


@pytest.fixture
def engine(db):
    engine = memory_or_pg(db)
    yield engine
    engine.dispose()


def _updates(engine, todo, change):
    """save가 낸 UPDATE todos 문."""
    from sqlalchemy import event

    uow_factory = SqlUnitOfWorkFactory(engine)
    statements: list[str] = []

    def _capture(_conn, _cursor, statement, *_args):
        if statement.startswith("UPDATE todos"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", _capture)
    try:
        with uow_factory() as uow:
            current = uow.todos.get(todo.id, todo.user_id)
            change(current)
            uow.todos.save(current)
            uow.commit()
    finally:
        event.remove(engine, "before_cursor_execute", _capture)
    return statements


def _reminded(uow_factory, **kwargs):
    from app.domain.models import ReminderState

    todo = Todo(
        "t1",
        "alice",
        "보고서",
        TodoStatus.OPEN,
        None,
        NOW,
        remind_at=datetime(2026, 12, 14, 0, 0, tzinfo=UTC),
        reminder_state=ReminderState.SCHEDULED,
        reminder_conversation_id="c1",
        **kwargs,
    )
    with uow_factory() as uow:
        uow.todos.add(todo)
        uow.commit()
    return todo


def test_reminder_fields_round_trip(uow_factory):
    from app.domain.models import ReminderState

    _reminded(uow_factory, reminder_fired_at=datetime(2026, 12, 14, 0, 1, tzinfo=UTC))
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert found.remind_at == datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    assert found.remind_at.tzinfo is not None
    assert found.reminder_state is ReminderState.SCHEDULED
    assert found.reminder_conversation_id == "c1"
    assert found.reminder_fired_at == datetime(2026, 12, 14, 0, 1, tzinfo=UTC)


def test_todo_without_reminder_reads_all_none(uow_factory):
    from app.domain.models import REMINDER_FIELDS

    _add(uow_factory, "t1", "alice")
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert all(getattr(found, name) is None for name in REMINDER_FIELDS)


def test_changing_only_remind_at_writes_all_four_reminder_columns(engine):
    """SQ-1: 시각만 바꿔도 넷 모두 UPDATE에 들어가 다른 쓰기의 SENT 위에 새 시각만 남지 않는다."""
    uow_factory = SqlUnitOfWorkFactory(engine)
    todo = _reminded(uow_factory)
    new_at = datetime(2026, 12, 15, 0, 0, tzinfo=UTC)
    (statement,) = _updates(engine, todo, lambda t: setattr(t, "remind_at", new_at))
    for name in ("remind_at", "reminder_state", "reminder_conversation_id", "reminder_fired_at"):
        assert f"{name}=" in statement
    with uow_factory() as uow:
        assert uow.todos.get("t1", "alice").remind_at == new_at


def test_clearing_reminder_writes_all_four_as_null(engine):
    uow_factory = SqlUnitOfWorkFactory(engine)
    from app.domain.models import REMINDER_FIELDS

    todo = _reminded(uow_factory)

    def clear(t):
        for name in REMINDER_FIELDS:
            setattr(t, name, None)

    (statement,) = _updates(engine, todo, clear)
    assert "reminder_fired_at=" in statement
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert all(getattr(found, name) is None for name in REMINDER_FIELDS)


def test_title_only_change_does_not_touch_reminder_columns(engine):
    uow_factory = SqlUnitOfWorkFactory(engine)
    todo = _reminded(uow_factory)
    (statement,) = _updates(engine, todo, lambda t: setattr(t, "title", "새 제목"))
    assert "title=" in statement
    assert "remind" not in statement


# ---- 완료의 취소는 아직 예정일 때만 (KAN-47 SQ-1 후속, G2 위임 결정 2026-12-15) ----

FIRED = datetime(2026, 12, 14, 0, 0, 5, tzinfo=UTC)


def _job_commits_in_between(uow, state: str) -> None:
    """운영 PostgreSQL(READ COMMITTED)의 끼어듦을 재현한다: 완료 쪽이 행을 읽은 뒤
    확인 작업이 SENT·MISSED를 커밋해 다음 문장부터 보인다. 세션의 읽은 값은 그대로(옛 값)."""
    from sqlalchemy import update

    from app.adapters.outbound.persistence.orm import TodoRow

    uow.session.execute(
        update(TodoRow)
        .where(TodoRow.id == "t1")
        .values(reminder_state=state, reminder_fired_at=FIRED)
        .execution_options(synchronize_session=False)
    )


def test_cancel_writes_only_state_while_scheduled(engine):
    from app.domain.models import ReminderState

    uow_factory = SqlUnitOfWorkFactory(engine)
    todo = _reminded(uow_factory)

    def complete(t):
        t.status = TodoStatus.DONE
        t.completed_at = NOW
        t.reminder_state = ReminderState.CANCELLED

    statements = _updates(engine, todo, complete)
    assert any(
        "reminder_state=" in s and "WHERE" in s and "reminder_state =" in s for s in statements
    )
    assert not any("remind_at=" in s or "reminder_fired_at=" in s for s in statements)
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert (found.status, found.reminder_state) == (TodoStatus.DONE, ReminderState.CANCELLED)
    assert found.remind_at == datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
    assert found.reminder_conversation_id == "c1"


@pytest.mark.parametrize("state", ["SENT", "MISSED"])
def test_cancel_does_not_overwrite_state_the_job_just_wrote(uow_factory, state):
    from app.domain.models import ReminderState

    _reminded(uow_factory)
    with uow_factory(write=True) as uow:
        current = uow.todos.get("t1", "alice")
        assert current.reminder_state is ReminderState.SCHEDULED  # 완료 쪽이 읽은 값
        _job_commits_in_between(uow, state)
        current.status = TodoStatus.DONE
        current.completed_at = NOW
        current.reminder_state = ReminderState.CANCELLED
        uow.todos.save(current)
        uow.commit()
    # 돌려준 할 일도 DB와 같다
    assert (current.reminder_state, current.reminder_fired_at) == (ReminderState(state), FIRED)
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert found.status is TodoStatus.DONE
    assert found.completed_at == NOW
    assert (found.reminder_state, found.reminder_fired_at) == (ReminderState(state), FIRED)


def test_service_complete_keeps_sent_written_in_between(uow_factory):
    """TodoService.complete(API·대화 적용·승인 실행 모두 이 저장을 지난다)."""
    from app.adapters.outbound.clock import FixedClock
    from app.application.todo_service import TodoService
    from app.domain.models import ReminderState

    _reminded(uow_factory)
    service = TodoService(FixedClock(NOW), 50)
    with uow_factory(write=True) as uow:
        uow.todos.get("t1", "alice")  # 완료 쪽이 먼저 읽음(세션에 SCHEDULED)
        _job_commits_in_between(uow, "SENT")
        result = service.complete(uow, "alice", "t1")
        uow.commit()
    assert result.todo.reminder_state is ReminderState.SENT
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert (found.status, found.reminder_state) == (TodoStatus.DONE, ReminderState.SENT)


def test_staged_apply_keeps_sent_written_in_between(uow_factory):
    """모아 둔 완료를 적용하는 길(KAN-47 spec 4.5 규칙 2)도 같은 저장을 지난다."""
    from app.application.harness.staging import OpGroup, UpdateOp, apply_groups
    from app.domain.models import ReminderState

    _reminded(uow_factory)
    op = UpdateOp(
        "t1",
        "alice",
        {"status": TodoStatus.DONE, "completed_at": NOW, "reminder_state": ReminderState.CANCELLED},
    )
    with uow_factory(write=True) as uow:
        uow.todos.get("t1", "alice")
        _job_commits_in_between(uow, "SENT")
        assert apply_groups(uow.todos, [OpGroup("c1", [op])]) == []
        uow.commit()
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert (found.status, found.reminder_state) == (TodoStatus.DONE, ReminderState.SENT)
    assert found.reminder_fired_at == FIRED


@pytest.mark.parametrize("change", ["title", "due_date"])
def test_save_compares_with_what_was_read_not_with_a_new_read(uow_factory, change):
    """save는 이 UnitOfWork에서 읽은 행과 비교한다(spec 9.2). 알림 칸을 건드리지 않은 저장이
    그사이 확인 작업이 쓴 SENT를 읽은 때의 SCHEDULED로 되돌리지 않는다(알림이 두 번 가지 않게)."""
    from datetime import date

    from app.domain.models import ReminderState

    _reminded(uow_factory)
    with uow_factory(write=True) as uow:
        current = uow.todos.get("t1", "alice")
        _job_commits_in_between(uow, "SENT")
        if change == "title":
            current.title = "새 제목"
        else:
            current.due_date = date(2026, 12, 20)
        uow.todos.save(current)
        uow.commit()
    with uow_factory() as uow:
        found = uow.todos.get("t1", "alice")
    assert (found.reminder_state, found.reminder_fired_at) == (ReminderState.SENT, FIRED)
    assert (found.title, found.due_date) == (
        ("새 제목", None) if change == "title" else ("보고서", date(2026, 12, 20))
    )


# ---- 알림 한도 잠금 (KAN-55 spec 5.3.2) ----


def test_ac26_4_lock_reminder_quota_can_be_taken_twice_in_one_transaction(uow_factory):
    """SQLite는 아무것도 안 하고, PostgreSQL 트랜잭션 잠금은 같은 트랜잭션에서 다시 잡아도 된다."""
    with uow_factory(write=True) as uow:
        uow.todos.lock_reminder_quota("alice")
        uow.todos.lock_reminder_quota("alice")
        uow.todos.add(Todo("t1", "alice", "t", TodoStatus.OPEN, None, NOW))
        uow.commit()
    with uow_factory() as uow:
        assert uow.todos.get("t1", "alice") is not None


@pytest.mark.pg
def test_ac26_4_lock_reminder_quota_serialises_only_the_same_user(pg_url, pg_admin):
    """같은 사용자의 두 번째 잠금은 첫 트랜잭션이 끝날 때까지 기다린다(롤백에도 풀림)."""
    engine = memory_or_pg(pg_url)
    factory = SqlUnitOfWorkFactory(engine)
    locked = threading.Event()

    def second() -> None:
        with factory(write=True) as uow:
            uow.todos.lock_reminder_quota("alice")
            locked.set()
            uow.commit()

    with factory(write=True) as first:
        first.todos.lock_reminder_quota("alice")
        with factory(write=True) as other:  # 다른 사용자는 기다리지 않는다
            other.todos.lock_reminder_quota("bob")
            other.commit()
        thread = threading.Thread(target=second)
        thread.start()
        wait_for_lock_wait(pg_admin, database_name(pg_url))
        assert not locked.is_set()
        first.rollback()
        thread.join(10)
    assert locked.is_set()
    engine.dispose()
