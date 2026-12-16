"""통화 작업, 가드, 끝내기와 요약 (KAN-56 spec 6.2의 5, 6.3, 6.4, 7.3, 10.4 #4·#5). PR 10a.

`[sqlite]`(메모리)·`[pg]` 둘로 돈다. 시계는 `FixedClock`을 옮기고 `run_due()`를 직접 부른다.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.call_service import CallService, TickResult
from app.application.ports import CallEvent, SeqConflictError, TelephonyError
from app.domain.models import (
    CallEndReason,
    CallSpeaker,
    CallStatus,
    Conversation,
    Role,
    ShareItem,
)
from tests.pg import memory_or_pg
from tests.unit.test_approval_service_retry import _FlakyFactory
from tests.unit.test_call_repository import make_call

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
OPENING = "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
REPLY = "네, 확인해 볼게요. 오늘 오후 5시쯤 끝날 예정이에요."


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


def _lines(uow_factory, call_id: str = "call-1") -> list[tuple[int, str, str]]:
    with uow_factory() as uow:
        return [(ln.seq, ln.speaker.value, ln.text) for ln in uow.calls.lines(call_id, 0)]


def _notices(uow_factory) -> list[str]:
    with uow_factory() as uow:
        return [m.content for m in uow.messages.list_all("conv-1") if m.role is Role.NOTICE]


def _placed(uow_factory, clock, port=None, enabled=True, **kw):
    """`DIALING` 통화를 심고 걸기까지 한다. 걸기 끝에 `advance`가 한 번 돈다(6.2의 5)."""
    port = port or PracticeTelephony()
    _seed(uow_factory, make_call(1, status=CallStatus.DIALING, placed_at=NOW, **kw))
    service = CallService(uow_factory, clock, enabled, port)
    service.place("alice", "call-1")
    return service, port


def _set_status(uow_factory, status: CallStatus) -> None:
    with uow_factory(write=True) as uow:
        uow.session.execute(
            text("UPDATE calls SET status = :s WHERE id = 'call-1'"), {"s": status.value}
        )
        uow.commit()


# ---- 걸기 뒤 첫 문장과 작업 한 번 (6.2의 5, 6.3) ----


def test_place_shows_the_opening_right_away(uow_factory, clock):
    _placed(uow_factory, clock)
    assert _lines(uow_factory) == [(1, "AI", OPENING)]
    assert _get(uow_factory).event_seq == 1


def test_opening_uses_the_callers_name(uow_factory, clock):
    _placed(uow_factory, clock, caller_name="민수")
    assert _lines(uow_factory) == [(1, "AI", "안녕하세요, 민수 님을 대신해 전화드린 AI 비서예요.")]


def test_ticks_move_lines_once_then_end_with_summary_notice(uow_factory, clock):
    service, port = _placed(uow_factory, clock)
    clock.advance(seconds=6)
    assert service.run_due() == TickResult(active=1, advanced=1, ended=0)
    assert [s for s, _, _ in _lines(uow_factory)] == [1, 2, 3]
    assert service.run_due() == TickResult(active=1, advanced=0, ended=0)  # 새 사건 없음
    clock.advance(seconds=5)
    assert service.run_due() == TickResult(active=1, advanced=1, ended=1)
    assert _lines(uow_factory) == [
        (1, "AI", OPENING),
        (2, "AI", "다름이 아니라, 수리 끝났는지 묻기 때문에 연락드렸어요."),
        (3, "CALLEE", REPLY),
        (4, "AI", "알려 주셔서 감사합니다. 그대로 전해 드릴게요. 좋은 하루 보내세요."),
    ]
    summary = (
        "[연습 통화] 정비소 · 문의\n결과: 통화를 마쳤어요.\n"
        f"상대 답: {REPLY}\n사용자 확인 필요: 없음"
    )
    call = _get(uow_factory)
    assert (call.status, call.end_reason, call.ended_at, call.event_seq) == (
        CallStatus.ENDED,
        CallEndReason.COMPLETED,
        NOW + timedelta(seconds=11),
        5,
    )
    assert call.summary == summary and _notices(uow_factory) == [summary]
    assert service.run_due() == TickResult()  # 끝난 통화는 더 보지 않는다
    assert port.calls == [("place", "call-1")]  # 상대가 끝낸 통화는 끊지 않는다


def test_counter_offer_summary_keeps_the_offer_for_the_user(uow_factory, clock):
    port = PracticeTelephony()
    port.queue("counter_offer")
    service, _ = _placed(uow_factory, clock, port)
    clock.advance(seconds=11)
    service.run_due()
    assert _notices(uow_factory) == [
        "[연습 통화] 정비소 · 문의\n결과: 통화를 마쳤어요.\n"
        "상대 답: 그 시간은 어렵고, 오후 3시는 가능해요.\n"
        "사용자 확인 필요: 상대 제안: 오후 3시는 가능"
    ]


@pytest.mark.parametrize(
    ("share", "said", "check"),
    [
        ((), "죄송하지만 그 정보는 제가 말씀드릴 수 없어요.", "상대가 생년월일을 물었어요"),
        ((ShareItem("생년월일", "900101"),), "900101예요.", "없음"),
    ],
)
def test_asks_private_says_only_shared_values(uow_factory, clock, share, said, check):
    port = PracticeTelephony()
    port.queue("asks_private")
    service, _ = _placed(uow_factory, clock, port, share=share)
    clock.advance(seconds=20)
    service.run_due()
    ai = [t for _, who, t in _lines(uow_factory) if who == "AI"]
    assert any(t.startswith(said) for t in ai)
    if not share:
        assert all("900101" not in t for _, _, t in _lines(uow_factory))
    (notice,) = _notices(uow_factory)
    assert notice.endswith(f"사용자 확인 필요: {check}")
    assert _get(uow_factory).end_reason is CallEndReason.COMPLETED


def test_callee_declining_ai_ends_with_that_reason(uow_factory, clock):
    port = PracticeTelephony()
    port.queue("declines_ai")
    service, _ = _placed(uow_factory, clock, port)
    clock.advance(seconds=9)
    service.run_due()
    assert _get(uow_factory).end_reason is CallEndReason.CALLEE_DECLINED_AI
    assert _notices(uow_factory)[0].splitlines()[1] == (
        "결과: 상대가 AI와 통화하지 않기를 원해 끊었어요."
    )


# ---- 5분 (6.3의 8, W-13) ----


def test_five_minutes_ends_with_closing_line_and_hang_up(uow_factory, clock):
    port = PracticeTelephony()
    port.queue("long_talk")
    service, _ = _placed(uow_factory, clock, port)
    clock.advance(seconds=299)
    assert service.run_due().ended == 0
    clock.advance(seconds=1)
    assert service.run_due().ended == 1
    lines = _lines(uow_factory)
    assert lines[-1] == (len(lines), "AI", "통화 시간 5분이 다 되어 이만 끊을게요. 감사합니다.")
    assert len(lines) == 2 + 20 + 1  # 300초 앞의 각본 줄만, 그 뒤 마무리 한 줄
    assert _get(uow_factory).end_reason is CallEndReason.TIME_LIMIT
    assert port.calls == [("place", "call-1"), ("hang_up", "practice:long_talk:call-1")]
    assert _notices(uow_factory)[0].splitlines()[1:3] == [
        "결과: 5분이 되어 끊었어요.",
        "상대 답: (연습 상대역이 이야기를 이어 가요.)",
    ]


def test_taken_over_call_reads_no_events_and_ends_at_five_minutes(uow_factory, clock):
    port = PracticeTelephony()
    port.queue("long_talk")
    service, _ = _placed(uow_factory, clock, port)
    _set_status(uow_factory, CallStatus.TAKEN_OVER)
    clock.advance(seconds=60)
    assert service.run_due() == TickResult(active=1, advanced=0, ended=0)
    assert len(_lines(uow_factory)) == 1  # AI는 더 말하지 않는다
    clock.advance(seconds=240)
    service.run_due()
    assert _lines(uow_factory)[-1] == (2, "SYSTEM", "통화 시간 5분이 다 되어 연습 통화를 마쳤어요.")
    assert _get(uow_factory).end_reason is CallEndReason.TIME_LIMIT
    assert port.calls == [("place", "call-1")]


# ---- 스위치, 연결 시간 초과, 어댑터 오류 (6.3의 1·2·4) ----


def test_switch_off_ends_a_running_call(uow_factory, clock):
    _, port = _placed(uow_factory, clock)
    off = CallService(uow_factory, clock, False, port)
    clock.advance(seconds=1)
    assert off.run_due().ended == 1
    assert _lines(uow_factory)[-1] == (2, "AI", "통화 기능이 꺼져 통화를 마칠게요. 감사합니다.")
    assert _get(uow_factory).end_reason is CallEndReason.DISABLED
    assert port.calls[-1] == ("hang_up", "practice:answer:call-1")
    assert _notices(uow_factory)[0].splitlines()[1] == "결과: 통화 기능이 꺼져 끊었어요."


def test_switch_off_after_take_over_adds_no_ai_line(uow_factory, clock):
    _, port = _placed(uow_factory, clock)
    _set_status(uow_factory, CallStatus.TAKEN_OVER)
    CallService(uow_factory, clock, False, port).run_due()
    assert _lines(uow_factory) == [(1, "AI", OPENING)]
    assert _get(uow_factory).end_reason is CallEndReason.DISABLED
    assert port.calls == [("place", "call-1")]


def test_switch_off_tick_reads_no_events_and_places_nothing(uow_factory, clock):
    # 리뷰 10a: 스위치가 꺼진 작업은 사건을 읽지도, 걸지도 않고
    # 진행 중 통화를 끝내기만 한다(6.3의 1)
    class _Watched(PracticeTelephony):
        def __init__(self) -> None:
            super().__init__()
            self.reads = 0

        def events(self, *args, **kwargs):
            self.reads += 1
            return super().events(*args, **kwargs)

    _, port = _placed(uow_factory, clock, _Watched())
    reads_after_place = port.reads
    clock.advance(seconds=11)
    off = CallService(uow_factory, clock, False, port)
    assert off.run_due() == TickResult(active=1, advanced=0, ended=1)
    assert off.run_due() == TickResult(active=0, advanced=0, ended=0)
    assert port.reads == reads_after_place
    assert [c for c, _ in port.calls] == ["place", "hang_up"]
    assert [s for s, _, _ in _lines(uow_factory)] == [1, 2]  # 밝힘 문장 + 끝 인사뿐


def test_dialing_without_ref_times_out_after_sixty_seconds(uow_factory, clock):
    port = PracticeTelephony()
    _seed(uow_factory, make_call(1, status=CallStatus.DIALING, placed_at=NOW))
    service = CallService(uow_factory, clock, True, port)
    clock.advance(seconds=59)
    assert service.run_due() == TickResult(active=1, advanced=0, ended=0)
    clock.advance(seconds=1)
    assert service.run_due().ended == 1
    call = _get(uow_factory)
    assert (call.status, call.end_reason) == (CallStatus.ENDED, CallEndReason.DIAL_TIMEOUT)
    assert _lines(uow_factory) == [] and port.calls == []


class _FailingPort(PracticeTelephony):
    def __init__(self, failures: list[bool]) -> None:
        super().__init__()
        self.failures = failures  # 읽기마다 True면 실패

    def events(self, ref, brief, started_at, after_seq, now):
        if self.failures and self.failures.pop(0):
            raise TelephonyError("down")
        return super().events(ref, brief, started_at, after_seq, now)


def test_three_failed_reads_in_a_row_end_with_adapter_error(uow_factory, clock, caplog):
    caplog.set_level(logging.WARNING, logger="app.call")
    port = _FailingPort([False, True, True, False, True, True, True])
    service, _ = _placed(uow_factory, clock, port)
    for _ in range(3):  # 실패 둘, 성공(횟수 0으로), 실패 둘
        service.run_due()
    service.run_due()
    service.run_due()
    assert _get(uow_factory).status is CallStatus.IN_PROGRESS
    service.run_due()  # 이어서 셋째 실패
    call = _get(uow_factory)
    assert (call.status, call.end_reason) == (CallStatus.ENDED, CallEndReason.ADAPTER_ERROR)
    assert port.calls[-1] == ("hang_up", "practice:answer:call-1")
    assert caplog.text.count("call adapter error type=TelephonyError") == 5


# ---- 서비스 가드 (7.3) ----


class _ScriptedPort(PracticeTelephony):
    """손으로 준 사건을 `after_seq`·`now`로 걸러 준다."""

    def __init__(self, events: list[CallEvent]) -> None:
        super().__init__()
        self.script = events

    def events(self, ref, brief, started_at, after_seq, now):
        return [e for e in self.script if e.seq > after_seq and e.at <= now]


def _line(seq, speaker, text_, disclosed=(), check=None, at=0):
    return CallEvent(seq, "line", NOW + timedelta(seconds=at), speaker, text_, disclosed, check)


def _ended(seq, reason="COMPLETED", outcome=None, at=0):
    return CallEvent(seq, "ended", NOW + timedelta(seconds=at), end_reason=reason, outcome=outcome)


def _guarded(uow_factory, clock, events, share=()):
    port = _ScriptedPort(events)
    service, _ = _placed(uow_factory, clock, port, share=share)
    clock.advance(seconds=30)
    service.run_due()
    return _get(uow_factory), _lines(uow_factory), port


POLICY_LINE = (CallSpeaker.SYSTEM.value, "안전 규칙에 맞지 않아 통화를 끊었어요.")


@pytest.mark.parametrize(
    "first",
    [
        _line(1, "CALLEE", "여보세요"),
        _line(1, "AI", "안녕하세요, 정비소죠?"),
        _line(1, "ROBOT", OPENING),
    ],
)
def test_first_line_must_be_the_ai_opening(uow_factory, clock, first):
    call, lines, port = _guarded(uow_factory, clock, [first, _line(2, "AI", OPENING)])
    assert (call.end_reason, call.event_seq) == (CallEndReason.POLICY_STOP, 0)
    assert lines == [(1, *POLICY_LINE)]
    assert port.calls[-1] == ("hang_up", "practice:answer:call-1")
    assert _notices(uow_factory)[0].splitlines()[1] == "결과: 안전 규칙에 맞지 않아 끊었어요."


def test_ai_may_only_disclose_shared_labels(uow_factory, clock):
    events = [
        _line(1, "AI", OPENING),
        _line(2, "AI", "12가3456이에요.", disclosed=("차량 번호",), at=2),
        _line(3, "AI", "900101이에요.", disclosed=("생년월일",), at=4),
        _line(4, "CALLEE", "네", at=6),
    ]
    call, lines, _ = _guarded(
        uow_factory, clock, events, share=(ShareItem("차량 번호", "12가3456"),)
    )
    assert call.end_reason is CallEndReason.POLICY_STOP
    assert lines == [(1, "AI", OPENING), (2, "AI", "12가3456이에요."), (3, *POLICY_LINE)]
    assert all("900101" not in t for _, _, t in lines)


def test_seq_gap_keeps_only_events_before_it(uow_factory, clock):
    events = [_line(1, "AI", OPENING), _line(2, "AI", "용건"), _line(4, "CALLEE", "건너뜀")]
    call, lines, _ = _guarded(uow_factory, clock, events)
    assert (call.status, call.event_seq) == (CallStatus.IN_PROGRESS, 2)
    assert [t for _, _, t in lines] == [OPENING, "용건"]


def test_long_text_and_check_are_cut(uow_factory, clock):
    events = [
        _line(1, "AI", OPENING),
        _line(2, "CALLEE", "가" * 600, check="나" * 300),
        _ended(3, outcome="다" * 300),
    ]
    call, _, _ = _guarded(uow_factory, clock, events)
    with uow_factory() as uow:
        second = uow.calls.lines("call-1", 1)[0]
    assert (len(second.text), len(second.needs_user_check or "")) == (500, 200)
    answer = call.summary.splitlines()[2]
    assert answer == "상대 답: " + "다" * 200


def test_unknown_end_reason_is_an_adapter_error(uow_factory, clock):
    call, _, _ = _guarded(uow_factory, clock, [_line(1, "AI", OPENING), _ended(2, "EXPLODED")])
    assert call.end_reason is CallEndReason.ADAPTER_ERROR


def test_summary_answer_falls_back_to_last_callee_line_then_none(uow_factory, clock):
    call, _, _ = _guarded(uow_factory, clock, [_line(1, "AI", OPENING), _ended(2)])
    assert call.summary.splitlines()[2:] == ["상대 답: 없음", "사용자 확인 필요: 없음"]


def test_checks_are_joined_up_to_three(uow_factory, clock):
    events = [_line(1, "AI", OPENING)]
    events += [_line(i, "AI", f"줄{i}", check=f"확인{i}") for i in range(2, 6)]
    call, _, _ = _guarded(uow_factory, clock, [*events, _ended(6)])
    assert call.summary.splitlines()[3] == "사용자 확인 필요: 확인2 / 확인3 / 확인4"


# ---- 경합과 실패 (10.4 #4·#5, 6.4의 3) ----


class _RacingPort(PracticeTelephony):
    """사건을 읽는 사이 다른 파드의 작업이 같은 통화를 먼저 옮긴다 (10.4 #5 순서 고정)."""

    def __init__(self) -> None:
        super().__init__()
        self.other: CallService | None = None

    def events(self, ref, brief, started_at, after_seq, now):
        found = super().events(ref, brief, started_at, after_seq, now)
        if self.other is not None:
            other, self.other = self.other, None
            other.run_due()
        return found


def test_other_pod_moving_events_first_leaves_lines_once(uow_factory, clock):
    port = _RacingPort()
    service, _ = _placed(uow_factory, clock, port)
    port.other = CallService(uow_factory, clock, True, PracticeTelephony())
    clock.advance(seconds=11)
    assert service.run_due() == TickResult(active=1, advanced=0, ended=0)  # 졌다
    assert [s for s, _, _ in _lines(uow_factory)] == [1, 2, 3, 4]
    assert len(_notices(uow_factory)) == 1


def test_end_seq_conflict_retries_once_with_the_closing_line_once(uow_factory, clock):
    port = PracticeTelephony()
    port.queue("long_talk")
    _placed(uow_factory, clock, port)
    flaky = _FlakyFactory(uow_factory, [SeqConflictError()])
    clock.advance(seconds=300)
    CallService(flaky, clock, True, port).run_due()
    assert flaky.errors == []
    closing = [t for _, _, t in _lines(uow_factory) if t.startswith("통화 시간 5분")]
    assert len(closing) == 1 and len(_notices(uow_factory)) == 1


def test_second_end_conflict_keeps_call_running_for_next_tick(uow_factory, clock, caplog):
    port = PracticeTelephony()
    port.queue("long_talk")
    service, _ = _placed(uow_factory, clock, port)
    flaky = _FlakyFactory(uow_factory, [SeqConflictError(), SeqConflictError()])
    clock.advance(seconds=300)
    assert CallService(flaky, clock, True, port).run_due().ended == 0
    assert "call end failed reason=SeqConflictError" in caplog.text
    assert _get(uow_factory).status is CallStatus.IN_PROGRESS
    assert service.run_due().ended == 1  # 다음 회차가 끝낸다
    assert len(_notices(uow_factory)) == 1


def test_one_broken_call_does_not_stop_the_others(uow_factory, clock, caplog):
    class _Boom(PracticeTelephony):
        def events(self, ref, brief, started_at, after_seq, now):
            if brief.call_id == "call-1":
                raise RuntimeError("bug")
            return super().events(ref, brief, started_at, after_seq, now)

    port = _Boom()
    service = CallService(uow_factory, clock, True, port)
    started = {"placed_at": NOW, "started_at": NOW, "provider_ref": "practice:answer:call-2"}
    _seed(
        uow_factory,
        make_call(1, status=CallStatus.IN_PROGRESS, **{**started, "provider_ref": "x"}),
        make_call(2, user="bob", status=CallStatus.IN_PROGRESS, **started),
    )
    clock.advance(seconds=11)
    assert service.run_due() == TickResult(active=2, advanced=1, ended=1)
    assert "call adapter error type=RuntimeError" in caplog.text


def test_logs_hold_no_number_name_task_lines_summary_or_ref(uow_factory, clock, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.DEBUG, logger="app.call")  # 앞 테스트의 create_app이 app을 INFO로 둠
    service, _ = _placed(uow_factory, clock, share=(ShareItem("차량 번호", "12가3456"),))
    clock.advance(seconds=11)
    service.run_due()
    assert "call ended reason=COMPLETED" in caplog.text
    assert "call tick active=1 advanced=1 ended=1" in caplog.text
    for secret in ("01012345678", "010-1234-5678", "정비소", "수리 끝났는지", "12가3456"):
        assert secret not in caplog.text
    for secret in (OPENING, REPLY, "[연습 통화]", "practice:answer"):
        assert secret not in caplog.text


# ---- 두 파드 작업이 동시에 (10.4 #4·#5, PostgreSQL에서 확인) ----


@pytest.mark.pg
@pytest.mark.parametrize("script, seconds", [("answer", 11), ("long_talk", 300)])
def test_pg_two_pods_tick_the_same_call_once(pg_url, script, seconds):
    engine = memory_or_pg(pg_url)
    factory = SqlUnitOfWorkFactory(engine)
    clock = FixedClock(NOW)
    port = PracticeTelephony()
    port.queue(script)
    _placed(factory, clock, port)
    clock.advance(seconds=seconds)
    pods = [CallService(factory, clock, True, port) for _ in range(2)]
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def tick(service: CallService) -> None:
        barrier.wait(5)
        try:
            service.run_due()
        except BaseException as exc:  # pragma: no cover - 실패 때만
            errors.append(exc)

    threads = [threading.Thread(target=tick, args=(p,)) for p in pods]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert errors == []
    seqs = [s for s, _, _ in _lines(factory)]
    assert seqs == list(range(1, len(seqs) + 1))  # 빈틈·겹침 없이 한 번씩
    texts = [t for _, _, t in _lines(factory)]
    assert len(texts) == len(set(texts)) or script == "long_talk"
    assert sum(t.startswith("통화 시간 5분") for t in texts) == (script == "long_talk")
    assert len(_notices(factory)) == 1
    assert _get(factory).status is CallStatus.ENDED
    engine.dispose()


def test_unexpected_advance_error_is_logged_and_skipped(uow_factory, clock, caplog, monkeypatch):
    service, _ = _placed(uow_factory, clock)

    def boom(call):
        raise KeyError("bug")

    monkeypatch.setattr(service, "advance", boom)
    assert service.run_due() == TickResult(active=1, advanced=0, ended=0)
    assert "call advance error type=KeyError" in caplog.text


def test_in_progress_without_ref_only_waits_for_five_minutes(uow_factory, clock):
    port = PracticeTelephony()
    started = {"placed_at": NOW, "started_at": NOW}
    _seed(uow_factory, make_call(1, status=CallStatus.IN_PROGRESS, **started))
    service = CallService(uow_factory, clock, True, port)
    clock.advance(seconds=30)
    assert service.run_due() == TickResult(active=1, advanced=0, ended=0)
    clock.advance(seconds=270)
    assert service.run_due().ended == 1
    assert _get(uow_factory).end_reason is CallEndReason.TIME_LIMIT
    assert port.calls == []  # 표식이 없으면 포트에 알릴 것이 없다


def test_failed_hang_up_still_ends_the_call(uow_factory, clock, caplog):
    class _NoHangUp(PracticeTelephony):
        def hang_up(self, ref, now):
            raise TelephonyError("down")

    port = _NoHangUp()
    port.queue("long_talk")
    service, _ = _placed(uow_factory, clock, port)
    clock.advance(seconds=300)
    assert service.run_due().ended == 1
    assert _get(uow_factory).end_reason is CallEndReason.TIME_LIMIT
    assert "call adapter error type=TelephonyError" in caplog.text
