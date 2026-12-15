"""다가오는 알림과 새 알림 `ReminderService.overview` (KAN-47 spec 5.3, W-13).

시계는 FixedClock(2026-12-12 12:00 KST). 알림은 그 뒤로 정하고 clock.set 뒤 `run_due()`로
`SENT`·`MISSED`를 만든다. 같은 시각 행의 순서는 시계로 만들거나, spec이 정한 `id` 순서를
기대값에서 직접 계산한다(I-15, I-31).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.application.reminder_service import (
    FIRED_MAX,
    LATE_AFTER,
    MISSED_AFTER,
    ReminderService,
    _parse_since,
    is_late,
)
from app.domain.errors import InvalidRequestError
from app.domain.models import ReminderState, Todo, TodoStatus

AT = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)  # 2026-12-13 09:00 KST


def _iso(at: datetime) -> str:
    return at.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _add(container, title="보고서", user="alice", at=AT) -> str:
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, user, title, None, remind_at=_iso(at))
        uow.commit()
    return todo.id


def _fire(container, clock: FixedClock, when: datetime) -> None:
    clock.set(when)
    container.reminders.run_due()


def _ids(todos: list[Todo]) -> list[str]:
    return [t.id for t in todos]


# ---- since 해석 (5.3 질의) ----


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-12T03:00:00Z", datetime(2026, 12, 12, 3, 0, tzinfo=UTC)),
        ("2026-12-12T12:00:00+09:00", datetime(2026, 12, 12, 3, 0, tzinfo=UTC)),
        ("2026-12-11T22:00-05:00", datetime(2026, 12, 12, 3, 0, tzinfo=UTC)),
        ("2026-12-12T03:00:10.5Z", datetime(2026, 12, 12, 3, 0, 10, 500000, tzinfo=UTC)),
        ("2026-12-12T03:00:10.123456Z", datetime(2026, 12, 12, 3, 0, 10, 123456, tzinfo=UTC)),
    ],
)
def test_parse_since_accepts_iso_with_time_zone(value, expected):
    parsed = _parse_since(value)
    assert parsed == expected
    assert parsed.tzinfo is UTC


@pytest.mark.parametrize(
    "value",
    [
        "",
        "2026-12-12T03:00:00",  # 시간대 없음
        "2026-12-12",
        "2026-12-12T12:00:00 09:00",  # 날것의 +가 질의에서 공백으로 풀린 값 (스펙: 형식 오류)
        "2026-12-12 03:00:00Z",
        "2026-12-12T03:00:00z",
        "2026-13-40T03:00:00Z",  # 형식은 맞고 날짜가 없음
        "2026-12-12T03:00:00+25:00",
        "2026-12-12T03:00:00.1234567Z",
        "２０２６-12-12T03:00:00Z",  # 다른 문자 체계의 숫자
        "1765508400",
        "2026-12-12T03:00:00Z" + " " * 30,  # 40자 넘음
    ],
)
def test_parse_since_rejects_bad_format(value):
    with pytest.raises(InvalidRequestError) as e:
        _parse_since(value)
    assert e.value.code == "INVALID_REQUEST"
    assert "since" in e.value.message


# ---- late (5.3 ReminderOut.late) ----


def _todo(state, at=AT, fired=None) -> Todo:
    return Todo(
        id="t1",
        user_id="alice",
        title="보고서",
        status=TodoStatus.OPEN,
        due_date=None,
        created_at=AT - timedelta(days=1),
        completed_at=None,
        remind_at=at,
        reminder_state=state,
        reminder_fired_at=fired,
    )


@pytest.mark.parametrize(
    ("state", "after", "late"),
    [
        (ReminderState.SENT, timedelta(0), False),
        (ReminderState.SENT, LATE_AFTER - timedelta(seconds=1), False),
        (ReminderState.SENT, LATE_AFTER, True),
        (ReminderState.SENT, MISSED_AFTER, True),
        (ReminderState.MISSED, MISSED_AFTER + timedelta(minutes=1), False),
        (ReminderState.SCHEDULED, None, False),
    ],
)
def test_is_late(state, after, late):
    fired = None if after is None else AT + after
    assert is_late(_todo(state, fired=fired)) is late


# ---- upcoming ----


def test_upcoming_is_all_scheduled_in_time_order(container, clock: FixedClock):
    later = _add(container, "나중", at=AT + timedelta(hours=1))
    clock.advance(seconds=1)
    first = _add(container, "먼저", at=AT)
    clock.advance(seconds=1)
    same_time_newer = _add(container, "같은 시각 뒤에 만듦", at=AT)
    clock.advance(seconds=1)
    _add(container, "bob 것", user="bob", at=AT)
    with container.uow_factory(write=True) as uow:
        container.todo_service.add(uow, "alice", "알림 없음", None)
        uow.commit()

    o = container.reminders.overview("alice", None)

    assert _ids(o.upcoming) == [first, same_time_newer, later]
    assert all(t.reminder_state is ReminderState.SCHEDULED for t in o.upcoming)
    assert o.fired == []
    assert o.now == clock.now()


def test_upcoming_same_time_and_created_at_goes_by_id(container):
    a = _add(container, "가", at=AT)
    b = _add(container, "나", at=AT)  # 시계를 움직이지 않아 created_at이 같다
    o = container.reminders.overview("alice", None)
    assert _ids(o.upcoming) == sorted([a, b])


def test_overdue_scheduled_stays_upcoming_because_reading_does_not_mark_missed(
    container, clock: FixedClock
):
    todo_id = _add(container)
    clock.set(AT + MISSED_AFTER + timedelta(hours=1))
    o = container.reminders.overview("alice", None)
    assert _ids(o.upcoming) == [todo_id]
    assert o.fired == []
    with container.uow_factory() as uow:
        assert uow.todos.get(todo_id, "alice").reminder_state is ReminderState.SCHEDULED


def test_completed_turned_off_and_deleted_reminders_disappear(container):
    done = _add(container, "완료")
    off = _add(container, "끔")
    gone = _add(container, "지움")
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", done)
        container.todo_service.update(uow, "alice", off, remind_at=None)
        container.todo_service.delete(uow, "alice", gone)
        uow.commit()
    o = container.reminders.overview("alice", None)
    assert (o.upcoming, o.fired) == ([], [])


# ---- fired ----


def test_fired_has_sent_and_missed_newest_first(container, clock: FixedClock):
    missed = _add(container, "놓침", at=AT)
    sent = _add(container, "보냄", at=AT + timedelta(hours=2))
    _fire(container, clock, AT + MISSED_AFTER + timedelta(minutes=1))  # 둘 다 확인
    o = container.reminders.overview("alice", None)
    by_id = {t.id: t for t in o.fired}
    assert by_id[missed].reminder_state is ReminderState.MISSED
    assert by_id[sent].reminder_state is ReminderState.SENT
    # 같은 확인에서 둘이 같은 fired_at → id 내림차순 (spec 5.3)
    assert _ids(o.fired) == sorted([missed, sent], reverse=True)
    assert o.upcoming == []


def test_fired_order_by_fired_at_desc(container, clock: FixedClock):
    ids = [_add(container, f"알림 {i}", at=AT + timedelta(minutes=i)) for i in range(3)]
    for i in range(3):
        _fire(container, clock, AT + timedelta(minutes=i))
    o = container.reminders.overview("alice", None)
    assert _ids(o.fired) == list(reversed(ids))


def test_fired_keeps_at_most_twenty_newest(container, clock: FixedClock):
    ids = [_add(container, f"알림 {i}", at=AT + timedelta(minutes=i)) for i in range(FIRED_MAX + 2)]
    for i in range(FIRED_MAX + 2):
        _fire(container, clock, AT + timedelta(minutes=i))
    o = container.reminders.overview("alice", None)
    assert FIRED_MAX == 20
    assert _ids(o.fired) == list(reversed(ids))[:FIRED_MAX]


def test_fired_window_is_last_24_hours_without_since(container, clock: FixedClock):
    todo_id = _add(container)
    _fire(container, clock, AT)
    clock.set(AT + MISSED_AFTER - timedelta(seconds=1))
    assert _ids(container.reminders.overview("alice", None).fired) == [todo_id]
    clock.set(AT + MISSED_AFTER)  # fired_at == now − 24시간: 엄격히 큰 것만
    assert container.reminders.overview("alice", None).fired == []


def test_since_raises_the_floor_but_never_below_24_hours(container, clock: FixedClock):
    todo_id = _add(container)
    _fire(container, clock, AT)  # fired_at == AT
    clock.set(AT + timedelta(minutes=10))
    service = container.reminders

    def fired(since):
        return _ids(service.overview("alice", since).fired)

    assert fired(_iso(AT - timedelta(seconds=1))) == [todo_id]
    assert fired(_iso(AT)) == []  # fired_at > since: 같으면 빠진다
    assert fired("2026-12-13T09:00:00+09:00") == []  # 같은 순간, 다른 시간대 표기
    assert fired(_iso(AT + timedelta(minutes=5))) == []
    # since가 24시간보다 이르면 now − 24시간이 바닥이다
    clock.set(AT + MISSED_AFTER + timedelta(seconds=1))
    assert fired(_iso(AT - timedelta(days=3))) == []
    # 미래의 since는 fired를 비운다(upcoming은 그대로)
    other = _add(container, "다음", at=AT + MISSED_AFTER + timedelta(hours=1))
    o = service.overview("alice", _iso(AT + timedelta(days=30)))
    assert (o.fired, _ids(o.upcoming)) == ([], [other])


def test_bad_since_is_rejected_before_reading(container):
    _add(container)
    with pytest.raises(InvalidRequestError):
        container.reminders.overview("alice", "2026-12-12T12:00:00 09:00")


def test_other_users_reminders_are_not_seen(container, clock: FixedClock):
    bob_sent = _add(container, "bob 보냄", user="bob", at=AT)
    _add(container, "bob 예정", user="bob", at=AT + timedelta(hours=2))
    _fire(container, clock, AT + timedelta(hours=1))
    o = container.reminders.overview("alice", None)
    assert (o.upcoming, o.fired) == ([], [])
    bob = container.reminders.overview("bob", None)
    assert (_ids(bob.fired), len(bob.upcoming)) == ([bob_sent], 1)


class _RecordingFactory:
    def __init__(self, inner) -> None:
        self.inner = inner
        self.calls: list[dict] = []

    def __call__(self, *args, **kwargs):
        self.calls.append(kwargs)
        return self.inner(*args, **kwargs)


def test_overview_opens_one_read_only_unit_of_work(container, clock: FixedClock):
    _add(container)
    factory = _RecordingFactory(container.uow_factory)
    service = ReminderService(factory, clock)
    service.overview("alice", None)
    assert factory.calls == [{}]  # write=True 없음: 읽기만 (spec 5.3)
