"""걸기 `CallService.place` (KAN-56 spec 6.2, 6.4 걸기 실패, 10.4 #6 순서 고정)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.call_service import CallService
from app.application.ports import SeqConflictError
from app.domain.models import CallEndReason, CallStatus, Conversation, Role, ShareItem
from tests.pg import memory_or_pg
from tests.unit.test_approval_service_retry import _FlakyFactory
from tests.unit.test_call_repository import make_call

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
SUMMARY_FAILED = (
    "[연습 통화] 정비소 · 문의\n"
    "결과: 연습 통화를 걸지 못했어요.\n"
    "상대 답: 없음\n"
    "사용자 확인 필요: 없음"
)


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


def _seed(uow_factory, *calls) -> None:
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        for call in calls:
            uow.calls.add(call)
        uow.commit()


def _get(uow_factory, call_id: str = "call-1"):
    with uow_factory() as uow:
        call = uow.calls.get("alice", call_id)
    assert call is not None
    return call


def _notices(uow_factory) -> list[str]:
    with uow_factory() as uow:
        return [m.content for m in uow.messages.list_all("conv-1") if m.role is Role.NOTICE]


def _dialing(**kw):
    return make_call(1, status=CallStatus.DIALING, placed_at=NOW, **kw)


def test_place_success_moves_to_in_progress_with_ref(uow_factory, clock):
    port = PracticeTelephony()
    _seed(uow_factory, _dialing())
    clock.advance(seconds=1)
    CallService(uow_factory, clock, True, port).place("alice", "call-1")
    call = _get(uow_factory)
    assert (call.status, call.provider_ref) == (CallStatus.IN_PROGRESS, "practice:answer:call-1")
    assert (call.started_at, call.placed_at) == (NOW + timedelta(seconds=1), NOW)
    assert port.calls == [("place", "call-1")]
    assert _notices(uow_factory) == []  # 걸었어요 알림은 승인 서비스가 남겼다


class _RecordingPort(PracticeTelephony):
    def __init__(self, during_place=None) -> None:
        super().__init__()
        self.briefs = []
        self._during = during_place

    def place(self, brief, now):
        self.briefs.append(brief)
        if self._during is not None:
            self._during()
        return super().place(brief, now)


def test_brief_carries_only_allowed_info_and_the_opening(uow_factory, clock):
    port = _RecordingPort()
    _seed(uow_factory, _dialing(share=(ShareItem("차량 번호", "12가3456"),), caller_name="민수"))
    CallService(uow_factory, clock, True, port).place("alice", "call-1")
    (brief,) = port.briefs
    assert (brief.call_id, brief.number, brief.callee_name, brief.purpose) == (
        "call-1",
        "01012345678",
        "정비소",
        "INQUIRY",
    )
    assert brief.share == (("차량 번호", "12가3456"),)
    assert brief.opening == "안녕하세요, 민수 님을 대신해 전화드린 AI 비서예요."
    assert brief.max_seconds == 300


@pytest.mark.parametrize(
    "status", [CallStatus.REQUESTED, CallStatus.BLOCKED, CallStatus.ENDED, CallStatus.DENIED]
)
def test_place_does_nothing_unless_dialing(uow_factory, clock, status):
    port = PracticeTelephony()
    _seed(uow_factory, make_call(1, status=status))
    CallService(uow_factory, clock, True, port).place("alice", "call-1")
    assert port.calls == [] and _get(uow_factory).status is status


def test_place_of_unknown_or_other_users_call_does_nothing(uow_factory, clock):
    port = PracticeTelephony()
    _seed(uow_factory, _dialing())
    CallService(uow_factory, clock, True, port).place("bob", "call-1")
    CallService(uow_factory, clock, True, port).place("alice", "nope")
    assert port.calls == []


def _change_status(uow_factory, to: CallStatus):
    def change() -> None:
        with uow_factory(write=True) as uow:
            uow.session.execute(
                text("UPDATE calls SET status = :s WHERE id = 'call-1'"),
                {"s": to.value},
            )
            uow.commit()

    return change


def test_hang_up_during_place_keeps_ended_and_tells_the_port(uow_factory, clock):
    """10.4 #6: 걸기(트랜잭션 밖) 중에 끊김 → ENDED 유지, 포트 hang_up."""
    port = _RecordingPort(_change_status(uow_factory, CallStatus.ENDED))
    _seed(uow_factory, _dialing())
    CallService(uow_factory, clock, True, port).place("alice", "call-1")
    call = _get(uow_factory)
    assert (call.status, call.provider_ref) == (CallStatus.ENDED, "practice:answer:call-1")
    assert port.calls == [("place", "call-1"), ("hang_up", "practice:answer:call-1")]


def test_take_over_during_place_keeps_taken_over_and_tells_the_port(uow_factory, clock):
    port = _RecordingPort(_change_status(uow_factory, CallStatus.TAKEN_OVER))
    _seed(uow_factory, _dialing())
    CallService(uow_factory, clock, True, port).place("alice", "call-1")
    call = _get(uow_factory)
    assert (call.status, call.started_at) == (CallStatus.TAKEN_OVER, NOW)
    assert port.calls == [("place", "call-1"), ("take_over", "practice:answer:call-1")]


def test_place_failure_ends_call_with_summary_notice(uow_factory, clock, caplog):
    caplog.set_level(logging.DEBUG)
    port = PracticeTelephony()
    port.place_should_fail(True)
    _seed(uow_factory, _dialing())
    CallService(uow_factory, clock, True, port).place("alice", "call-1")
    call = _get(uow_factory)
    assert (call.status, call.end_reason, call.ended_at) == (
        CallStatus.ENDED,
        CallEndReason.PLACE_FAILED,
        NOW,
    )
    assert call.placed_at == NOW  # 하루 5통에 센다 (W-4)
    assert _notices(uow_factory) == [SUMMARY_FAILED]
    assert call.summary == SUMMARY_FAILED and call.summary_message_id is not None
    assert "call ended reason=PLACE_FAILED" in caplog.text
    assert "call place failed type=TelephonyError" in caplog.text
    for secret in ("01012345678", "010-1234-5678", "정비소", "수리 끝났는지"):
        assert secret not in caplog.text


def test_end_is_written_once_when_someone_else_ended_first(uow_factory, clock):
    port = _RecordingPort(_change_status(uow_factory, CallStatus.ENDED))
    port.place_should_fail(True)
    _seed(uow_factory, _dialing())
    CallService(uow_factory, clock, True, port).place("alice", "call-1")
    call = _get(uow_factory)
    assert (call.status, call.end_reason) == (CallStatus.ENDED, None)  # 이긴 쪽 것 그대로
    assert _notices(uow_factory) == []


def test_end_notice_seq_conflict_is_retried_once(uow_factory, clock, caplog):
    caplog.set_level(logging.INFO, logger="app.call")
    port = PracticeTelephony()
    port.place_should_fail(True)
    _seed(uow_factory, _dialing())
    flaky = _FlakyFactory(uow_factory, [SeqConflictError()])
    CallService(flaky, clock, True, port).place("alice", "call-1")
    assert flaky.errors == []
    assert _get(uow_factory).status is CallStatus.ENDED
    assert _notices(uow_factory) == [SUMMARY_FAILED]
    assert caplog.text.count("call end retry reason=seq_conflict") == 1


def test_second_end_conflict_rolls_back_and_keeps_call_dialing(uow_factory, clock, caplog):
    caplog.set_level(logging.INFO, logger="app.call")
    port = PracticeTelephony()
    port.place_should_fail(True)
    _seed(uow_factory, _dialing())
    flaky = _FlakyFactory(uow_factory, [SeqConflictError(), SeqConflictError()])
    CallService(flaky, clock, True, port).place("alice", "call-1")
    call = _get(uow_factory)
    assert (call.status, call.end_reason, call.summary) == (CallStatus.DIALING, None, None)
    assert _notices(uow_factory) == []
    assert "call end failed reason=SeqConflictError" in caplog.text


def test_unexpected_port_error_is_not_swallowed_by_place(uow_factory, clock):
    class Broken(PracticeTelephony):
        def place(self, brief, now):
            raise RuntimeError("bug")

    _seed(uow_factory, _dialing())
    with pytest.raises(RuntimeError):
        CallService(uow_factory, clock, True, Broken()).place("alice", "call-1")
    assert _get(uow_factory).status is CallStatus.DIALING  # 승인 서비스가 로그만 남긴다
