"""끊기·내가 받기 (KAN-56 spec 5.5·5.6·6.5, 10.4 #4 끊기·받기 쪽·#6, 리뷰 10a S-1). PR 10b.

`[sqlite]`(메모리)·`[pg]` 둘로 돈다. 경합은 `[sqlite]` 파일 DB와 `[pg]`에서 스레드로 돈다.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application import call_service
from app.application.call_service import CallService
from app.application.ports import TelephonyError
from app.domain.errors import CallAlreadyEndedError, CallControlFailedError, CallNotFoundError
from app.domain.models import CallEndReason, CallStatus, Conversation, Role
from tests.pg import memory_or_pg
from tests.unit.test_call_repository import make_call

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
TAKEN = "사용자가 통화를 받았어요(연습 통화라 실제로 연결되지는 않아요)."
AI_LIMIT = "통화 시간 5분이 다 되어 이만 끊을게요. 감사합니다."
SYSTEM_LIMIT = "통화 시간 5분이 다 되어 연습 통화를 마쳤어요."
AI_DISABLED = "통화 기능이 꺼져 통화를 마칠게요. 감사합니다."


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


def _lines(uow_factory, call_id: str = "call-1") -> list[tuple[str, str]]:
    with uow_factory() as uow:
        return [(ln.speaker.value, ln.text) for ln in uow.calls.lines(call_id, 0)]


def _notices(uow_factory) -> list[str]:
    with uow_factory() as uow:
        return [m.content for m in uow.messages.list_all("conv-1") if m.role is Role.NOTICE]


def _placed(uow_factory, clock, port=None, enabled=True, script=None):
    """`DIALING` 통화를 심고 걸기까지 한다(첫 줄이 저장됨)."""
    port = port or PracticeTelephony()
    if script:
        port.queue(script)
    _seed(uow_factory, make_call(1, status=CallStatus.DIALING, placed_at=NOW))
    service = CallService(uow_factory, clock, enabled, port)
    service.place("alice", "call-1")
    return service, port


# ---- 끊기 (spec 5.5·6.5) ----


def test_hang_up_tells_the_port_first_then_ends_with_one_summary(uow_factory, clock):
    service, port = _placed(uow_factory, clock)
    ref = _get(uow_factory).provider_ref
    clock.advance(seconds=4)
    ended = service.hang_up("alice", "call-1")
    assert (ended.status, ended.end_reason) == (CallStatus.ENDED, CallEndReason.HUNG_UP)
    assert ended.ended_at == clock.now()
    assert port.calls == [("place", "call-1"), ("hang_up", ref)]
    (summary,) = _notices(uow_factory)
    assert "결과: 사용자가 끊었어요." in summary
    with pytest.raises(CallAlreadyEndedError):
        service.hang_up("alice", "call-1")  # 다시 끊기 409
    assert len(_notices(uow_factory)) == 1


def test_hung_up_call_takes_no_more_lines(uow_factory, clock):
    service, _ = _placed(uow_factory, clock)
    service.hang_up("alice", "call-1")
    before = _lines(uow_factory)
    clock.advance(seconds=20)
    assert service.run_due().active == 0
    assert _lines(uow_factory) == before


@pytest.mark.parametrize("who, call_kw", [("bob", {}), ("alice", {"placed_at": None})])
def test_hang_up_of_someone_elses_or_unplaced_call_is_not_found(uow_factory, clock, who, call_kw):
    status = CallStatus.IN_PROGRESS if call_kw == {} else CallStatus.REQUESTED
    _seed(uow_factory, make_call(1, status=status, **({"placed_at": NOW} | call_kw)))
    service = CallService(uow_factory, clock, True, PracticeTelephony())
    for action in (service.hang_up, service.take_over):
        with pytest.raises(CallNotFoundError):
            action(who, "call-1")
        with pytest.raises(CallNotFoundError):
            action("alice", "no-such-call")


class _FlakyControl(PracticeTelephony):
    def __init__(self) -> None:
        super().__init__()
        self.fail = True

    def hang_up(self, ref, now):
        if self.fail:
            raise TelephonyError("down")
        super().hang_up(ref, now)

    def take_over(self, ref, now):
        if self.fail:
            raise TelephonyError("down")
        super().take_over(ref, now)


def test_port_failure_on_hang_up_keeps_the_call_and_can_be_retried(uow_factory, clock, caplog):
    port = _FlakyControl()
    service, _ = _placed(uow_factory, clock, port)
    with pytest.raises(CallControlFailedError):
        service.hang_up("alice", "call-1")
    assert _get(uow_factory).status is CallStatus.IN_PROGRESS
    assert _notices(uow_factory) == []
    assert "call adapter error type=TelephonyError" in caplog.text
    port.fail = False
    assert service.hang_up("alice", "call-1").end_reason is CallEndReason.HUNG_UP


def test_port_failure_on_take_over_keeps_the_call(uow_factory, clock):
    port = _FlakyControl()
    service, _ = _placed(uow_factory, clock, port)
    with pytest.raises(CallControlFailedError):
        service.take_over("alice", "call-1")
    call = _get(uow_factory)
    assert (call.status, call.taken_over_at) == (CallStatus.IN_PROGRESS, None)
    assert TAKEN not in [t for _, t in _lines(uow_factory)]


def test_hang_up_that_meets_an_already_ended_call_returns_it(uow_factory, clock):
    # W-14: 읽은 뒤 다른 쪽이 끝냈으면(같은 순간) 끝난 통화를 그대로 준다
    service, port = _placed(uow_factory, clock)

    class _EndsFirst(PracticeTelephony):
        def hang_up(self, ref, now):
            other = CallService(uow_factory, clock, True, PracticeTelephony())
            other._end(_get(uow_factory), CallEndReason.COMPLETED)

    service._port = _EndsFirst()
    ended = service.hang_up("alice", "call-1")
    assert (ended.status, ended.end_reason) == (CallStatus.ENDED, CallEndReason.COMPLETED)
    assert len(_notices(uow_factory)) == 1


def test_hang_up_whose_summary_cannot_be_saved_is_503(uow_factory, clock, monkeypatch):
    service, _ = _placed(uow_factory, clock)
    monkeypatch.setattr(service, "_end", lambda *a, **k: False)  # 순번 충돌 두 번 (spec 6.4의 3)
    with pytest.raises(CallControlFailedError):
        service.hang_up("alice", "call-1")
    assert _get(uow_factory).status is CallStatus.IN_PROGRESS


# ---- 내가 받기 (spec 5.6·6.5) ----


def test_take_over_adds_a_system_line_and_a_second_press_changes_nothing(uow_factory, clock):
    service, port = _placed(uow_factory, clock)
    ref = _get(uow_factory).provider_ref
    clock.advance(seconds=4)
    taken = service.take_over("alice", "call-1")
    assert (taken.status, taken.taken_over_at) == (CallStatus.TAKEN_OVER, clock.now())
    assert _lines(uow_factory)[-1] == ("SYSTEM", TAKEN)
    clock.advance(seconds=1)
    again = service.take_over("alice", "call-1")  # W-12
    assert (again.status, again.taken_over_at) == (CallStatus.TAKEN_OVER, NOW.replace(second=4))
    assert [t for _, t in _lines(uow_factory)].count(TAKEN) == 1
    assert port.calls.count(("take_over", ref)) == 1


def test_after_take_over_the_ai_says_nothing_and_five_minutes_end_it(uow_factory, clock):
    service, port = _placed(uow_factory, clock, script="long_talk")
    service.take_over("alice", "call-1")
    lines = _lines(uow_factory)
    clock.advance(seconds=299)
    service.run_due()
    assert _lines(uow_factory) == lines  # 사건을 읽지 않는다
    clock.advance(seconds=1)
    assert service.run_due().ended == 1
    call = _get(uow_factory)
    assert (call.status, call.end_reason) == (CallStatus.ENDED, CallEndReason.TIME_LIMIT)
    assert _lines(uow_factory)[-1] == ("SYSTEM", SYSTEM_LIMIT)
    assert not any(c[0] == "hang_up" for c in port.calls)  # 받은 통화는 끊지 않는다
    with pytest.raises(CallAlreadyEndedError):
        service.take_over("alice", "call-1")
    with pytest.raises(CallAlreadyEndedError):
        service.hang_up("alice", "call-1")


def test_taken_over_call_can_still_be_hung_up(uow_factory, clock):
    service, port = _placed(uow_factory, clock)
    service.take_over("alice", "call-1")
    ended = service.hang_up("alice", "call-1")
    assert (ended.status, ended.end_reason) == (CallStatus.ENDED, CallEndReason.HUNG_UP)
    assert port.calls[-1][0] == "hang_up"


def test_take_over_that_meets_an_ended_call_is_409(uow_factory, clock):
    service, _ = _placed(uow_factory, clock)

    class _EndsFirst(PracticeTelephony):
        def take_over(self, ref, now):
            CallService(uow_factory, clock, True, PracticeTelephony()).hang_up("alice", "call-1")

    service._port = _EndsFirst()
    with pytest.raises(CallAlreadyEndedError):
        service.take_over("alice", "call-1")
    assert _get(uow_factory).end_reason is CallEndReason.HUNG_UP
    assert TAKEN not in [t for _, t in _lines(uow_factory)]


# ---- 걸기 중 끊기·받기 (10.4 #6, 순서 고정) ----


@pytest.mark.parametrize(
    "action, status, port_call",
    [("hang_up", CallStatus.ENDED, "hang_up"), ("take_over", CallStatus.TAKEN_OVER, "take_over")],
)
def test_control_while_placing_is_passed_to_the_port_after_placing(
    uow_factory, clock, action, status, port_call
):
    _seed(uow_factory, make_call(1, status=CallStatus.DIALING, placed_at=NOW))
    service: CallService

    class _SlowPlace(PracticeTelephony):
        def place(self, brief, now):
            ref = super().place(brief, now)
            getattr(service, action)("alice", "call-1")  # 걸기(트랜잭션 밖) 중에 누름
            return ref

    port = _SlowPlace()
    service = CallService(uow_factory, clock, True, port)
    service.place("alice", "call-1")
    call = _get(uow_factory)
    assert call.status is status
    assert port.calls == [("place", "call-1"), (port_call, call.provider_ref)]
    assert len(_notices(uow_factory)) == (status is CallStatus.ENDED)


# ---- 첫 읽기 뒤 걸기가 먼저 커밋: 늦은 알림 (KAN-62 spec 3.2·3.4 #9·#10, KAN-58) ----


def _placed_after_first_read(uow_factory, clock, port, monkeypatch) -> CallService:
    """`DIALING`을 심고, 끊기·받기의 첫 읽기 직후 다른 파드의 `place`가 끝까지 커밋되게 한다."""
    _seed(uow_factory, make_call(1, status=CallStatus.DIALING, placed_at=NOW))
    service = CallService(uow_factory, clock, True, port)
    other = CallService(uow_factory, clock, True, port)
    original = service._placed
    first = [True]

    def read_then_place(user_id, call_id):
        call = original(user_id, call_id)
        if first[0]:
            first[0] = False
            assert call.provider_ref is None
            other.place(user_id, call_id)
        return call

    monkeypatch.setattr(service, "_placed", read_then_place)
    return service


@pytest.mark.parametrize(
    "action, status, port_call",
    [("hang_up", CallStatus.ENDED, "hang_up"), ("take_over", CallStatus.TAKEN_OVER, "take_over")],
)
def test_control_after_placed_commit_notifies_the_port_once(
    uow_factory, clock, monkeypatch, action, status, port_call
):
    port = PracticeTelephony()
    service = _placed_after_first_read(uow_factory, clock, port, monkeypatch)
    result = getattr(service, action)("alice", "call-1")
    call = _get(uow_factory)
    assert result.status is call.status is status
    assert call.provider_ref is not None
    assert port.calls.count((port_call, call.provider_ref)) == 1
    assert [c[0] for c in port.calls].count(port_call) == 1  # place 쪽은 알리지 않았다
    assert len(_notices(uow_factory)) == (status is CallStatus.ENDED)
    if status is CallStatus.TAKEN_OVER:
        assert [t for _, t in _lines(uow_factory)].count(TAKEN) == 1


@pytest.mark.parametrize(
    "action, status", [("hang_up", CallStatus.ENDED), ("take_over", CallStatus.TAKEN_OVER)]
)
def test_late_port_notify_failure_keeps_state_and_logs_type(
    uow_factory, clock, monkeypatch, caplog, action, status
):
    # SQ-D1: 늦은 알림 실패 → 상태 유지(되돌리지 않음), 바뀐 통화를 돌려줌(200), WARNING 한 줄
    port = _FlakyControl()
    service = _placed_after_first_read(uow_factory, clock, port, monkeypatch)
    with caplog.at_level(logging.WARNING, logger="app.call"):
        result = getattr(service, action)("alice", "call-1")
    assert result.status is _get(uow_factory).status is status
    warned = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert [r.getMessage() for r in warned] == [
        f"call port notify failed action={action} type=TelephonyError"
    ]
    assert "01012345678" not in caplog.text  # 번호를 남기지 않는다 (spec 13장)
    assert _get(uow_factory).provider_ref not in caplog.text


def test_control_with_no_ref_after_the_write_does_not_notify(uow_factory, clock):
    # 걸기가 아직 커밋되지 않았으면(표식 없음) 늦은 알림은 없다. 알림은 place 쪽 몫 (10.4 #6)
    _seed(uow_factory, make_call(1, status=CallStatus.DIALING, placed_at=NOW))
    port = PracticeTelephony()
    service = CallService(uow_factory, clock, True, port)
    assert service.take_over("alice", "call-1").status is CallStatus.TAKEN_OVER
    assert service.hang_up("alice", "call-1").status is CallStatus.ENDED
    assert port.calls == []


# ---- 읽은 상태로 마무리 줄 고르기 (리뷰 10a S-1) ----


def _taken_over_after_read(uow_factory, clock, service):
    """작업이 통화를 읽은 뒤 내가 받기가 먼저 커밋된 상태를 만든다. 읽은(낡은) 통화를 돌려준다."""
    stale = _get(uow_factory)
    assert stale.status is CallStatus.IN_PROGRESS
    CallService(uow_factory, clock, True, PracticeTelephony()).take_over("alice", "call-1")
    return stale


def test_time_limit_after_a_take_over_uses_the_system_line_and_keeps_the_call(uow_factory, clock):
    service, port = _placed(uow_factory, clock, script="long_talk")
    clock.advance(seconds=299)
    service.run_due()  # 300초 전 사건을 모두 옮겨 둔다
    clock.advance(seconds=1)
    stale = _taken_over_after_read(uow_factory, clock, service)
    assert service.advance(stale) == (0, True)
    call = _get(uow_factory)
    assert (call.status, call.end_reason) == (CallStatus.ENDED, CallEndReason.TIME_LIMIT)
    texts = [t for _, t in _lines(uow_factory)]
    assert AI_LIMIT not in texts
    assert _lines(uow_factory)[-1] == ("SYSTEM", SYSTEM_LIMIT)
    assert not any(c[0] == "hang_up" for c in port.calls)
    assert len(_notices(uow_factory)) == 1


def test_switch_off_after_a_take_over_adds_no_ai_line_and_does_not_hang_up(uow_factory, clock):
    on, port = _placed(uow_factory, clock)
    off = CallService(uow_factory, clock, False, port)
    stale = _taken_over_after_read(uow_factory, clock, on)
    assert off.advance(stale) == (0, True)
    call = _get(uow_factory)
    assert (call.status, call.end_reason) == (CallStatus.ENDED, CallEndReason.DISABLED)
    assert AI_DISABLED not in [t for _, t in _lines(uow_factory)]
    assert not any(c[0] == "hang_up" for c in port.calls)


def test_service_end_hangs_up_only_after_winning(uow_factory, clock):
    # 끝내기가 이긴 뒤에만 포트를 끊는다: 끝내기에 진 회차(이미 끝남)는 hang_up을 부르지 않는다
    service, port = _placed(uow_factory, clock, script="long_talk")
    clock.advance(seconds=299)
    service.run_due()
    clock.advance(seconds=1)
    stale = _get(uow_factory)
    service.hang_up("alice", "call-1")
    hang_ups = [c for c in port.calls if c[0] == "hang_up"]
    assert service.advance(stale) == (0, False)
    assert [c for c in port.calls if c[0] == "hang_up"] == hang_ups
    assert AI_LIMIT not in [t for _, t in _lines(uow_factory)]
    assert _get(uow_factory).end_reason is CallEndReason.HUNG_UP


def test_status_moving_twice_is_left_to_the_next_tick(uow_factory, clock, monkeypatch):
    service, _ = _placed(uow_factory, clock)
    stale = _get(uow_factory)

    def moved(call):
        raise call_service._StatusMoved(call)

    monkeypatch.setattr(service, "_advance", moved)
    assert service.advance(stale) == (0, False)
    assert _get(uow_factory).status is CallStatus.IN_PROGRESS


# ---- 끊기 · 5분 끝 · 내가 받기가 동시 (10.4 #4, PostgreSQL에서 확인) ----


def test_hang_up_take_over_and_time_limit_at_once_end_with_one_summary(db):
    engine = build_engine(db)
    run_migrations(engine)
    factory = SqlUnitOfWorkFactory(engine)
    clock = FixedClock(NOW)
    port = PracticeTelephony()
    port.queue("long_talk")
    _placed(factory, clock, port)
    clock.advance(seconds=299)
    CallService(factory, clock, True, port).run_due()
    clock.advance(seconds=1)
    pods = [CallService(factory, clock, True, port) for _ in range(3)]
    barrier = threading.Barrier(3)
    errors: list[BaseException] = []

    def run(i: int) -> None:
        barrier.wait(5)
        try:
            if i == 0:
                pods[0].hang_up("alice", "call-1")
            elif i == 1:
                pods[1].take_over("alice", "call-1")
            else:
                pods[2].run_due()
        except CallAlreadyEndedError:
            pass
        except BaseException as exc:  # pragma: no cover - 실패 때만
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert errors == []
    call = _get(factory)
    assert call.status is CallStatus.ENDED
    assert call.end_reason in (CallEndReason.HUNG_UP, CallEndReason.TIME_LIMIT)
    assert len(_notices(factory)) == 1
    with factory() as uow:
        seqs = [ln.seq for ln in uow.calls.lines("call-1", 0)]
    assert seqs == list(range(1, len(seqs) + 1))
    texts = [t for _, t in _lines(factory)]
    if TAKEN in texts:  # 받은 뒤에는 AI가 말하지 않는다
        assert AI_LIMIT not in texts[texts.index(TAKEN) :]
    engine.dispose()
