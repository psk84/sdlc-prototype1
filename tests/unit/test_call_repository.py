"""통화 저장소 (KAN-56 spec 10.1·10.3, POL-55·62). sqlite·pg 둘로 돈다 (KAN-55 spec 5.1.4)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.domain.models import (
    Call,
    CallEndReason,
    CallMode,
    CallPurpose,
    CallStatus,
    ShareItem,
)
from tests.pg import memory_or_pg

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def make_call(n: int, user: str = "alice", status: CallStatus = CallStatus.REQUESTED, **kw) -> Call:
    base = Call(
        id=f"call-{n}",
        user_id=user,
        conversation_id="conv-1",
        approval_id=f"appr-{n}",
        mode=CallMode.PRACTICE,
        status=status,
        purpose=CallPurpose.INQUIRY,
        callee_number="01012345678",
        callee_name="정비소",
        task="수리 끝났는지 묻기",
        share=(),
        caller_name=None,
        expected_minutes=3,
        created_at=NOW,
    )
    return replace(base, **kw)


def _add(uow_factory, *calls: Call) -> None:
    with uow_factory(write=True) as uow:
        for call in calls:
            uow.calls.add(call)
        uow.commit()


def test_add_then_get_round_trips_every_field(uow_factory):
    call = make_call(
        1,
        status=CallStatus.ENDED,
        purpose=CallPurpose.RESERVATION,
        share=(ShareItem("차량 번호", "12가 3456"), ShareItem("예약자", "박")),
        caller_name="박서준",
        expected_minutes=5,
        provider_ref="practice-1",
        event_seq=4,
        placed_at=NOW + timedelta(minutes=1),
        started_at=NOW + timedelta(minutes=2),
        taken_over_at=NOW + timedelta(minutes=3),
        ended_at=NOW + timedelta(minutes=4),
        end_reason=CallEndReason.COMPLETED,
        summary="요약",
        summary_message_id="msg-1",
        content_deleted_at=NOW + timedelta(days=30),
    )
    _add(uow_factory, call)
    with uow_factory() as uow:
        assert uow.calls.get("alice", "call-1") == call
        assert uow.calls.get_by_approval("appr-1") == call


def test_new_call_defaults(uow_factory):
    _add(uow_factory, make_call(1))
    with uow_factory() as uow:
        got = uow.calls.get("alice", "call-1")
    assert got is not None
    assert got.share == () and got.event_seq == 0 and got.placed_at is None
    assert got.end_reason is None and got.caller_name is None


def test_get_is_scoped_to_user(uow_factory):
    _add(uow_factory, make_call(1))
    with uow_factory() as uow:
        assert uow.calls.get("bob", "call-1") is None
        assert uow.calls.get("alice", "nope") is None
        assert uow.calls.get_by_approval("nope") is None


@pytest.mark.parametrize(
    ("status", "active"),
    [
        (CallStatus.REQUESTED, False),
        (CallStatus.DENIED, False),
        (CallStatus.BLOCKED, False),
        (CallStatus.ENDED, False),
        (CallStatus.DIALING, True),
        (CallStatus.IN_PROGRESS, True),
        (CallStatus.TAKEN_OVER, True),
    ],
)
def test_active_counts_only_in_progress_statuses(uow_factory, status, active):
    _add(uow_factory, make_call(1, status=status), make_call(2, user="bob", status=status))
    with uow_factory() as uow:
        found = uow.calls.active("alice")
    assert (found is not None) is active
    if active:
        assert found.id == "call-1"


def test_one_active_call_per_user_is_enforced_by_the_database(uow_factory):
    """`ux_calls_user_active` 유일 부분 색인 (spec 10.1, POL-55)."""
    _add(
        uow_factory,
        make_call(1, status=CallStatus.DIALING),
        make_call(2, status=CallStatus.ENDED),
        make_call(3, status=CallStatus.REQUESTED),
        make_call(4, user="bob", status=CallStatus.IN_PROGRESS),
    )
    with pytest.raises(IntegrityError), uow_factory(write=True) as uow:
        uow.calls.add(make_call(5, status=CallStatus.TAKEN_OVER))
    with uow_factory() as uow:
        assert uow.calls.get("alice", "call-5") is None


def test_approval_id_is_unique(uow_factory):
    _add(uow_factory, make_call(1))
    with pytest.raises(IntegrityError), uow_factory(write=True) as uow:
        uow.calls.add(replace(make_call(2), approval_id="appr-1"))


def test_count_placed_uses_half_open_range(uow_factory):
    start, end = NOW, NOW + timedelta(days=1)
    _add(
        uow_factory,
        make_call(1, status=CallStatus.ENDED, placed_at=start),  # 시작 포함
        make_call(2, status=CallStatus.ENDED, placed_at=end - timedelta(microseconds=1)),
        make_call(3, status=CallStatus.ENDED, placed_at=end),  # 끝 제외
        make_call(4, status=CallStatus.ENDED, placed_at=start - timedelta(seconds=1)),
        make_call(5, status=CallStatus.REQUESTED),  # placed_at 없음
        make_call(6, user="bob", status=CallStatus.ENDED, placed_at=start),
    )
    with uow_factory() as uow:
        assert uow.calls.count_placed("alice", start, end) == 2
        assert uow.calls.count_placed("bob", start, end) == 1
        assert uow.calls.count_placed("carol", start, end) == 0


# ---- 9c: 승인 때 상태 바꾸기 (spec 6.1, 10.3) ----


def _status(uow_factory, call_id: str, user: str = "alice") -> CallStatus:
    with uow_factory() as uow:
        call = uow.calls.get(user, call_id)
    assert call is not None
    return call.status


def test_claim_moves_requested_to_dialing_once(uow_factory):
    _add(uow_factory, make_call(1))
    with uow_factory(write=True) as uow:
        assert uow.calls.claim("call-1", NOW) is True
        assert uow.calls.claim("call-1", NOW) is False  # 이미 DIALING
        uow.commit()
    with uow_factory() as uow:
        call = uow.calls.get("alice", "call-1")
    assert call is not None
    assert (call.status, call.placed_at) == (CallStatus.DIALING, NOW)


@pytest.mark.parametrize("move", ["claim", "block", "deny"])
@pytest.mark.parametrize(
    "status",
    [CallStatus.DENIED, CallStatus.BLOCKED, CallStatus.DIALING, CallStatus.ENDED],
)
def test_moves_only_from_requested(uow_factory, move, status):
    _add(uow_factory, make_call(1, status=status, placed_at=NOW))
    with uow_factory(write=True) as uow:
        args = (NOW,) if move == "claim" else ()
        assert getattr(uow.calls, move)("call-1", *args) is False
        uow.commit()
    assert _status(uow_factory, "call-1") is status


@pytest.mark.parametrize(
    ("move", "to"), [("block", CallStatus.BLOCKED), ("deny", CallStatus.DENIED)]
)
def test_block_and_deny_leave_placed_at_empty(uow_factory, move, to):
    _add(uow_factory, make_call(1))
    with uow_factory(write=True) as uow:
        assert getattr(uow.calls, move)("call-1") is True
        uow.commit()
    with uow_factory() as uow:
        call = uow.calls.get("alice", "call-1")
    assert call is not None and (call.status, call.placed_at) == (to, None)


def test_claim_while_another_call_is_active_raises_conflict(uow_factory):
    from app.application.ports import ActiveCallConflictError

    _add(uow_factory, make_call(1, status=CallStatus.IN_PROGRESS), make_call(2))
    with pytest.raises(ActiveCallConflictError), uow_factory(write=True) as uow:
        uow.calls.claim("call-2", NOW)
    assert _status(uow_factory, "call-2") is CallStatus.REQUESTED


# ---- 받아쓰기 줄과 통화 작업 (PR 10a, spec 6.3·10.3) ----


def _line(call_id: str, seq: int, speaker=None, text: str = "줄", check=None):
    from app.domain.models import CallLine, CallSpeaker

    return CallLine(
        call_id, seq, speaker or CallSpeaker.AI, text, NOW + timedelta(seconds=seq), check
    )


def test_lines_round_trip_in_seq_order_and_after_seq_filters(uow_factory):
    from app.domain.models import CallSpeaker

    _add(uow_factory, make_call(1, status=CallStatus.IN_PROGRESS))
    lines = [
        _line("call-1", 2, CallSpeaker.CALLEE, "상대 줄", "확인 필요"),
        _line("call-1", 1, CallSpeaker.AI, "첫 줄"),
        _line("call-1", 3, CallSpeaker.SYSTEM, "안내"),
    ]
    with uow_factory(write=True) as uow:
        assert uow.calls.next_line_seq("call-1") == 1
        uow.calls.add_lines(lines)
        uow.commit()
    with uow_factory() as uow:
        assert list(uow.calls.lines("call-1", 0)) == sorted(lines, key=lambda line: line.seq)
        assert [line.seq for line in uow.calls.lines("call-1", 2)] == [3]
        assert uow.calls.next_line_seq("call-1") == 4
        assert uow.calls.lines("call-2", 0) == []


def test_same_line_seq_twice_is_refused_by_the_primary_key(uow_factory):
    _add(uow_factory, make_call(1, status=CallStatus.IN_PROGRESS))
    with uow_factory(write=True) as uow:
        uow.calls.add_lines([_line("call-1", 1)])
        uow.commit()
    with pytest.raises(IntegrityError), uow_factory(write=True) as uow:
        uow.calls.add_lines([_line("call-1", 1)])


def test_advance_seq_moves_only_from_the_old_value_while_in_progress(uow_factory):
    _add(
        uow_factory,
        make_call(1, status=CallStatus.IN_PROGRESS, event_seq=2),
        make_call(2, user="bob", status=CallStatus.TAKEN_OVER, event_seq=2),
    )
    with uow_factory(write=True) as uow:
        assert uow.calls.advance_seq("call-1", 2, 5) is True
        assert uow.calls.advance_seq("call-1", 2, 6) is False  # 다른 작업이 먼저 옮김
        assert uow.calls.advance_seq("call-2", 2, 3) is False  # 진행(IN_PROGRESS)이 아님
        uow.commit()
    with uow_factory() as uow:
        assert uow.calls.get("alice", "call-1").event_seq == 5
        assert uow.calls.get("bob", "call-2").event_seq == 2


def test_in_progress_all_crosses_users_in_placed_order_and_limits(uow_factory):
    _add(
        uow_factory,
        make_call(1, status=CallStatus.IN_PROGRESS, placed_at=NOW + timedelta(seconds=2)),
        make_call(2, user="bob", status=CallStatus.DIALING, placed_at=NOW),
        make_call(3, user="carol", status=CallStatus.TAKEN_OVER, placed_at=NOW + timedelta(1)),
        make_call(4, user="dave", status=CallStatus.ENDED, placed_at=NOW),
        make_call(5, user="erin"),
    )
    with uow_factory() as uow:
        assert [c.id for c in uow.calls.in_progress_all(10)] == ["call-2", "call-1", "call-3"]
        assert [c.id for c in uow.calls.in_progress_all(1)] == ["call-2"]
