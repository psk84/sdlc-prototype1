"""통화 기록 목록·한 건·열람 기록 (KAN-56 spec 5.3·5.4, 10.3, POL-62). PR 10b.

`[sqlite]`(메모리)·`[pg]` 둘로 돈다.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.orm import CallAccessLogRow
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.call_service import CallService
from app.domain.errors import CallNotFoundError, InvalidRequestError
from app.domain.models import CallLine, CallSpeaker, CallStatus, Conversation
from tests.pg import memory_or_pg
from tests.unit.test_call_repository import make_call

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


@pytest.fixture
def service(uow_factory) -> CallService:
    return CallService(uow_factory, FixedClock(NOW), True, PracticeTelephony())


def _seed(uow_factory, *calls, lines=()) -> None:
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        for call in calls:
            uow.calls.add(call)
        uow.calls.add_lines(list(lines))
        uow.commit()


def _logs(uow_factory) -> list[tuple[str, str, datetime]]:
    with uow_factory() as uow:
        rows = uow.session.scalars(select(CallAccessLogRow).order_by(CallAccessLogRow.viewed_at))
        return [(r.user_id, r.call_id, r.viewed_at) for r in rows]


def _ended(n: int, minutes: int, user: str = "alice", **kw):
    at = NOW - timedelta(minutes=minutes)
    return make_call(n, user=user, status=CallStatus.ENDED, placed_at=at, ended_at=at, **kw)


# ---- 목록 (spec 5.3) ----


def test_list_has_only_placed_calls_of_the_user_newest_first(uow_factory, service):
    _seed(
        uow_factory,
        _ended(1, 30),
        _ended(2, 10),
        _ended(3, 20, user="bob"),
        make_call(4, status=CallStatus.REQUESTED),
        make_call(5, status=CallStatus.BLOCKED),
        make_call(6, status=CallStatus.IN_PROGRESS, placed_at=NOW),
    )
    page = service.list_calls("alice")
    assert [c.id for c in page.items] == ["call-6", "call-2", "call-1"]
    assert page.next_cursor is None


def test_list_pages_by_cursor_and_breaks_same_time_ties_by_id(uow_factory, service):
    # 같은 placed_at은 id 내림차순 (spec 5.3). 페이지를 넘겨도 겹치거나 빠지지 않는다
    _seed(uow_factory, *[_ended(n, 5) for n in range(1, 6)], _ended(9, 1))
    seen: list[str] = []
    cursor = None
    for _ in range(4):
        page = service.list_calls("alice", 2, cursor)
        seen += [c.id for c in page.items]
        cursor = page.next_cursor
        if cursor is None:
            break
    assert seen == ["call-9", "call-5", "call-4", "call-3", "call-2", "call-1"]


def test_list_with_exactly_limit_items_has_no_next_cursor(uow_factory, service):
    _seed(uow_factory, _ended(1, 3), _ended(2, 2))
    assert service.list_calls("alice", 2).next_cursor is None


@pytest.mark.parametrize("limit", [0, 51, -1])
def test_list_limit_outside_1_to_50_is_invalid(service, limit):
    with pytest.raises(InvalidRequestError):
        service.list_calls("alice", limit)


@pytest.mark.parametrize("cursor", ["!!", "bm90LWEtY3Vyc29y", ""])
def test_bad_cursor_is_invalid(service, cursor):
    with pytest.raises(InvalidRequestError):
        service.list_calls("alice", 20, cursor)


def test_list_writes_no_access_log(uow_factory, service):
    _seed(uow_factory, _ended(1, 3))
    service.list_calls("alice")
    assert _logs(uow_factory) == []


# ---- 한 건과 열람 기록 (spec 5.4) ----


def _with_lines(uow_factory, count: int):
    call = _ended(1, 3, summary="요약")
    lines = [
        CallLine(call.id, i, CallSpeaker.AI, f"줄 {i}", NOW + timedelta(seconds=i))
        for i in range(1, count + 1)
    ]
    _seed(uow_factory, call, lines=lines)


def test_detail_gives_lines_after_seq_and_the_last_seq(uow_factory, service):
    _with_lines(uow_factory, 3)
    full = service.detail("alice", "call-1")
    assert [ln.seq for ln in full.lines] == [1, 2, 3]
    assert full.last_seq == 3
    assert full.call.summary == "요약"
    tail = service.detail("alice", "call-1", 2)
    assert [ln.text for ln in tail.lines] == ["줄 3"]
    assert tail.last_seq == 3
    nothing_new = service.detail("alice", "call-1", 3)
    assert (nothing_new.lines, nothing_new.last_seq) == ([], 3)  # 폴링은 그대로 이어 읽는다


def test_every_detail_writes_one_access_log(uow_factory, service):
    _with_lines(uow_factory, 1)
    service.detail("alice", "call-1")
    service.clock.advance(seconds=2)
    service.detail("alice", "call-1", 1)
    logs = _logs(uow_factory)
    assert [(u, c) for u, c, _ in logs] == [("alice", "call-1"), ("alice", "call-1")]
    assert [at for _, _, at in logs] == [NOW, NOW + timedelta(seconds=2)]


@pytest.mark.parametrize(
    "user, call_id",
    [("bob", "call-1"), ("alice", "no-such-call"), ("alice", "call-2")],
)
def test_detail_of_someone_elses_unknown_or_unplaced_call_is_not_found(
    uow_factory, service, user, call_id
):
    _seed(uow_factory, _ended(1, 3), make_call(2, status=CallStatus.DENIED))
    with pytest.raises(CallNotFoundError):
        service.detail(user, call_id)
    assert _logs(uow_factory) == []  # 404에는 열람 기록이 없다


def test_negative_after_seq_is_invalid(uow_factory, service):
    _seed(uow_factory, _ended(1, 3))
    with pytest.raises(InvalidRequestError):
        service.detail("alice", "call-1", -1)
    with uow_factory() as uow:
        assert uow.session.scalar(select(func.count()).select_from(CallAccessLogRow)) == 0
