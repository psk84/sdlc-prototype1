"""통화 서비스 (KAN-56 spec 3.4·4.3·4.4, POL-55~65).

9b: 요청 검사(`check_request`)와 승인 카드·통화 행에 쓰는 정리된 요청(`CallCard`).
9c: 승인 응답의 통화 칸(`CallView`, spec 5.1), 승인 때 다시 검사(`recheck`, spec 6.1),
걸기(`place`, spec 6.2).
10a: 통화 작업 한 번(`run_due`·`advance`, spec 6.3), 서비스 가드(spec 7.3), 끝내기와 요약(`_end`,
spec 6.4).
10b: 끊기·내가 받기(`hang_up`·`take_over`, spec 5.5·5.6·6.5), 통화 기록 목록·한 건과 열람 기록
(`list_calls`·`detail`, spec 5.3·5.4), 30일 지우기(`purge`, spec 6.6, 통화 작업 안 10분마다).
KAN-58 D1: 걸기 중(표식 없음) 끊기·내가 받기의 늦은 알림(KAN-62 spec 3.2, review-10b R-1).

로그에는 까닭·예외 이름만 남긴다. 번호, 이름, 용건, 요약, 표식은 남기지 않는다 (spec 13장).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application import call_rules, notices
from app.application.activity_query import decode_cursor, encode_cursor
from app.application.harness.activity import RESULT_OK
from app.application.ids import new_id
from app.application.ports import (
    CallBrief,
    CallEvent,
    Clock,
    SeqConflictError,
    TelephonyError,
    TelephonyPort,
    UnitOfWork,
    UnitOfWorkFactory,
)
from app.domain.errors import (
    CallAlreadyEndedError,
    CallControlFailedError,
    CallNotFoundError,
    CallRejectedError,
    InvalidRequestError,
)
from app.domain.models import (
    Approval,
    Call,
    CallEndReason,
    CallLine,
    CallMode,
    CallPurpose,
    CallSpeaker,
    CallStatus,
    Message,
    Role,
    ShareItem,
)

logger = logging.getLogger("app.call")
END_ATTEMPTS = 2  # 알림 순번 충돌이면 한 번 다시 (spec 6.4의 3, KAN-55 5.2.3)
TICK_CALLS_MAX = 100  # 통화 작업 한 번이 보는 진행 중 통화 수 (사용자당 1통)
ADAPTER_FAILURES_MAX = 3  # 사건 읽기가 이어서 실패하면 ADAPTER_ERROR (W-18)
LINE_TEXT_MAX = 500
LINE_CHECK_MAX = 200
LIST_LIMIT_DEFAULT = 20  # 통화 기록 목록 (spec 5.3)
LIST_LIMIT_MAX = 50
PURGE_EVERY = timedelta(minutes=10)  # 30일 지우기 간격 (spec 6.3 끝, 파드마다)
PURGE_BATCH = 100


@dataclass(frozen=True)
class TickResult:
    """통화 작업 한 번의 개수 (로그·테스트용, 본문 없음)."""

    active: int = 0
    advanced: int = 0
    ended: int = 0


@dataclass(frozen=True)
class CallPage:
    """통화 기록 목록 한 쪽 (spec 5.3)."""

    items: Sequence[Call]
    next_cursor: str | None


@dataclass(frozen=True)
class CallDetail:
    """통화 한 건 (spec 5.4). `lines`는 `after_seq`보다 뒤의 줄만.

    `last_seq`는 마지막 줄 번호이고, 새 줄이 없으면 받은 `after_seq` 그대로다(폴링이 이어 읽음).
    """

    call: Call
    lines: Sequence[CallLine]
    last_seq: int
    opening: str
    estimated_cost_won: int


@dataclass(frozen=True)
class CallCard:
    """검사를 통과한 통화 요청 (spec 4.3). 승인 카드와 `calls` 행이 이 값을 쓴다.

    `number`는 정리된 번호(숫자만)다. 번호는 통화 행에만 저장한다 (POL-62).
    """

    call_id: str
    number: str
    callee_name: str
    purpose: CallPurpose
    task: str
    share: tuple[ShareItem, ...]
    caller_name: str | None
    expected_minutes: int

    def to_call(
        self, user_id: str, conversation_id: str, approval_id: str, created_at: datetime
    ) -> Call:
        """적용 트랜잭션이 저장할 `REQUESTED` 통화 (spec 4.4)."""
        return Call(
            id=self.call_id,
            user_id=user_id,
            conversation_id=conversation_id,
            approval_id=approval_id,
            mode=CallMode.PRACTICE,
            status=CallStatus.REQUESTED,
            purpose=self.purpose,
            callee_number=self.number,
            callee_name=self.callee_name,
            task=self.task,
            share=self.share,
            caller_name=self.caller_name,
            expected_minutes=self.expected_minutes,
            created_at=created_at,
        )


@dataclass(frozen=True)
class CallView:
    """승인 응답의 `call` 칸 (spec 5.1). 본인 승인 목록에만 실리고 저장하지 않는다."""

    id: str
    practice: bool
    phone_number: str  # 표시 형식 (spec 3.3)
    callee_name: str
    purpose: CallPurpose
    task: str
    share: tuple[ShareItem, ...]
    caller_name: str | None
    opening: str
    expected_minutes: int
    estimated_cost_won: int
    status: CallStatus


@dataclass(frozen=True)
class _Ended:
    """`_end` 결과 (KAN-62 spec 3.2). `provider_ref`는 끝낸 트랜잭션 안에서 다시 읽은 표식."""

    won: bool
    provider_ref: str | None = None


class _StatusMoved(Exception):
    """읽은 뒤 다른 쪽(내가 받기 등)이 통화 상태를 바꿨다 (리뷰 10a S-1). 새 상태로 다시 고른다."""

    def __init__(self, call: Call) -> None:
        super().__init__("call status moved")
        self.call = call


def call_id_of(approval: Approval) -> str | None:
    """통화 승인 요청이면 그 통화 id (`tool_input = {"call_id": ...}`, spec 4.3)."""
    if approval.tool_name != call_rules.CALL_TOOL:
        return None
    call_id = approval.tool_input.get("call_id")
    return call_id if isinstance(call_id, str) else None


class CallService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        clock: Clock,
        enabled: bool,
        telephony: TelephonyPort,
    ) -> None:
        self._uow = uow_factory
        self.clock = clock
        self._enabled = enabled  # CALLING_ENABLED (POL-64)
        self._port = telephony
        self._failures: dict[str, int] = {}  # 통화별 이어진 사건 읽기 실패 (파드 메모리)
        self._failures_lock = threading.Lock()
        self._last_purge: datetime | None = None  # 30일 지우기 마지막 실행 (파드 메모리)

    def recheck(self, uow: UnitOfWork, call: Call, now: datetime) -> str:
        """승인 때 다시 검사 (spec 6.1 3-2): 저장된 통화로 3.4의 1, 3~8. 통과면 `OK`, 아니면 코드.

        승인 결정의 적용 트랜잭션 안에서 부른다. 6~7은 지금 저장소 상태, 8은 지금 시각.
        """
        try:
            call_rules.check_saved(call, enabled=self._enabled)
            start, end = call_rules.call_day_bounds(now)
            call_rules.check_state(
                has_active=uow.calls.active(call.user_id) is not None,
                placed_today=uow.calls.count_placed(call.user_id, start, end),
                now=now,
            )
        except CallRejectedError as exc:
            return exc.tool_code
        return RESULT_OK

    # ---- 걸기 (spec 6.2) ----

    def place(self, user_id: str, call_id: str) -> None:
        """승인 커밋 뒤 같은 요청 안에서 한 번 부른다. 실패해도 HTTP 응답은 바뀌지 않는다.

        `DIALING`이 아니면 아무것도 하지 않는다. 포트는 트랜잭션 밖에서 부른다.
        """
        with self._uow() as uow:
            call = uow.calls.get(user_id, call_id)
        if call is None or call.status is not CallStatus.DIALING:
            return
        try:
            ref = self._port.place(self.brief(call), self.clock.now())
        except TelephonyError:
            logger.warning("call place failed type=TelephonyError")
            self._end(call, CallEndReason.PLACE_FAILED)
            return
        now = self.clock.now()
        with self._uow(write=True) as uow:
            uow.calls.set_placed(call.id, ref, now)
            current = uow.calls.get(user_id, call.id)
            uow.commit()
        # 걸기 중에 끊기·내가 받기가 먼저 됐으면 포트에도 알린다 (10.4 #6)
        if current is not None and current.status is CallStatus.ENDED:
            self._port.hang_up(ref, now)
        elif current is not None and current.status is CallStatus.TAKEN_OVER:
            self._port.take_over(ref, now)
        elif current is not None:
            self.advance(current)  # 첫 문장이 바로 보이게 한 번 (spec 6.2의 5)

    # ---- 통화 작업 (spec 6.3) ----

    def run_due(self) -> TickResult:
        """진행 중 통화마다 `advance`. 파드마다 돌아도 조건부 UPDATE로 한 번만 적용된다."""
        with self._uow() as uow:
            calls = list(uow.calls.in_progress_all(TICK_CALLS_MAX))
        advanced = ended = 0
        for call in calls:
            try:
                stored, done = self.advance(call)
            except Exception as exc:  # 한 통의 뜻밖의 오류가 다른 통화를 막지 않게
                logger.warning("call advance error type=%s", type(exc).__name__)
                continue
            advanced += stored > 0
            ended += done
        if calls:
            logger.debug("call tick active=%d advanced=%d ended=%d", len(calls), advanced, ended)
        now = self.clock.now()
        if self._last_purge is None or now - self._last_purge >= PURGE_EVERY:
            self._last_purge = now  # 지우기가 실패해도 매초 다시 하지 않는다 (예외는 작업이 남김)
            if len(calls) < TICK_CALLS_MAX:  # 진행 중 목록이 다 읽혔을 때만 (리뷰 10a S-2)
                self._forget_failures({c.id for c in calls})
            self.purge(now)
        return TickResult(len(calls), advanced, ended)

    def _forget_failures(self, active_ids: set[str]) -> None:
        """진행 중이 아닌 통화(다른 파드가 끝냄)의 읽기 실패 수를 지운다 (리뷰 10a S-2)."""
        with self._failures_lock:
            for call_id in [k for k in self._failures if k not in active_ids]:
                del self._failures[call_id]

    def purge(self, now: datetime) -> tuple[int, int]:
        """30일 지우기 (spec 6.6, POL-62). (내용을 지운 통화 수, 지운 걸지 않은 통화 행 수).

        끝난 지 30일 지난 통화의 받아쓰기·요약·정보 값을 지우고 요약 알림 본문을 고정 문장으로
        바꾼다. 번호·이름·용건·상태·시각은 목록을 위해 남긴다. 만든 지 30일 지난 걸지 않은 통화
        행은 지운다(W-15). 100개씩 트랜잭션 하나. 두 파드가 같이 돌아도 조건부라 결과가 같다.
        열람 기록은 그대로 둔다(20.2 제안 2).
        """
        before = now - call_rules.CALL_CONTENT_RETENTION
        content = rows = 0
        while True:
            with self._uow(write=True) as uow:
                done = uow.calls.purge_content(before, now, PURGE_BATCH)
                for call in done:
                    if call.summary_message_id is not None:
                        uow.messages.replace_content(
                            call.summary_message_id, notices.CALL_SUMMARY_DELETED
                        )
                uow.commit()
            content += len(done)
            if len(done) < PURGE_BATCH:
                break
        while True:
            with self._uow(write=True) as uow:
                deleted = uow.calls.delete_unplaced(before, PURGE_BATCH)
                uow.commit()
            rows += deleted
            if deleted < PURGE_BATCH:
                break
        if content or rows:
            logger.info("call purge content=%d rows=%d", content, rows)
        return content, rows

    def advance(self, call: Call) -> tuple[int, bool]:
        """진행 중 통화 하나를 한 번 처리한다. (저장한 줄 수, 이 호출이 끝냈는지).

        끝내기는 읽은 상태일 때만 한다. 그 사이 상태가 바뀌었으면(내가 받기) 새로 읽은 통화로
        한 번만 다시 고른다. 또 바뀌면 다음 작업 회차에 맡긴다 (리뷰 10a S-1).
        """
        try:
            return self._advance(call)
        except _StatusMoved as moved:
            try:
                return self._advance(moved.call)
            except _StatusMoved:
                return 0, False

    def _advance(self, call: Call) -> tuple[int, bool]:
        now = self.clock.now()
        if not self._enabled:  # 1. 스위치가 꺼짐 (POL-64)
            line = (CallSpeaker.AI, notices.CALL_LINE_DISABLED)
            return 0, self._stop(call, CallEndReason.DISABLED, line)
        if call.status is CallStatus.DIALING:  # 2. 연결 표식 없이 60초 (W-17)
            waited = call.placed_at is not None and now - call.placed_at >= call_rules.DIAL_TIMEOUT
            timed_out = call.provider_ref is None and waited
            return 0, timed_out and self._end(
                call, CallEndReason.DIAL_TIMEOUT, from_status=call.status
            ).won
        started = call.started_at or call.placed_at or now
        limit_at = started + timedelta(seconds=call_rules.CALL_MAX_SECONDS)
        stored = 0
        if call.status is CallStatus.IN_PROGRESS:  # 3. 내가 받았으면 사건을 읽지 않는다
            stored, done = self._apply(call, started, min(now, limit_at))
            if done:
                return stored, True
        if now < limit_at:
            return stored, False
        if call.status is CallStatus.IN_PROGRESS:  # 8. 5분 (POL-60)
            line = (CallSpeaker.AI, notices.CALL_LINE_TIME_LIMIT)
            return stored, self._stop(call, CallEndReason.TIME_LIMIT, line)
        line = (CallSpeaker.SYSTEM, notices.CALL_LINE_TIME_LIMIT_TAKEN_OVER)  # W-13
        return stored, self._end(call, CallEndReason.TIME_LIMIT, line, from_status=call.status).won

    def _apply(self, call: Call, started: datetime, until: datetime) -> tuple[int, bool]:
        """4~7: 새 사건을 읽고 가드를 거쳐 줄로 옮기고, 끝 사건이나 가드 위반이면 끝낸다."""
        if call.provider_ref is None:  # IN_PROGRESS는 늘 표식이 있다(set_placed). 5분만 본다
            return 0, False
        try:
            events = self._port.events(
                call.provider_ref, self.brief(call), started, call.event_seq, until
            )
        except Exception as exc:
            logger.warning("call adapter error type=%s", type(exc).__name__)
            if self._failed(call.id) < ADAPTER_FAILURES_MAX:
                return 0, False
            return 0, self._stop(call, CallEndReason.ADAPTER_ERROR)
        with self._failures_lock:
            self._failures.pop(call.id, None)
        accepted, violated = self._guard(call, events)
        stored = 0
        if accepted:
            stored = self._store(call, accepted)
            if stored < 0:  # 다른 작업이 먼저 옮겼다 (10.4 #5)
                return 0, False
        if violated:  # 7.3 가드: 그 사건부터 버리고 끊는다
            line = (CallSpeaker.SYSTEM, notices.CALL_LINE_POLICY_STOP)
            return stored, self._stop(call, CallEndReason.POLICY_STOP, line)
        last = accepted[-1] if accepted else None
        if last is not None and last.kind == "ended":
            reason = _end_reason(last.end_reason)
            ended = self._end(call, reason, outcome=last.outcome, from_status=call.status)
            return stored, ended.won
        return stored, False

    def _guard(self, call: Call, events: Sequence[CallEvent]) -> tuple[list[CallEvent], bool]:
        """서비스 가드 (spec 7.3). (받을 사건, 위반 여부). seq 빈틈 앞까지만 받는다."""
        labels = {item.label for item in call.share}
        opening = call_rules.opening(call.caller_name)
        first_line = call.event_seq == 0  # 줄이 하나라도 옮겨졌으면 첫 줄 검사는 끝났다
        accepted: list[CallEvent] = []
        for event in events:
            if event.seq != call.event_seq + len(accepted) + 1:
                break  # 빈틈: 다음 작업에서 다시 읽는다
            if event.kind == "line":
                if event.speaker not in CallSpeaker.__members__:
                    return accepted, True
                is_opening = event.speaker == "AI" and event.text == opening
                if first_line and not is_opening:  # 첫 줄은 AI의 밝힘 문장 (POL-57)
                    return accepted, True
                if event.speaker == "AI" and not set(event.disclosed) <= labels:  # POL-58
                    return accepted, True
                first_line = False
            accepted.append(event)
            if event.kind == "ended":
                break
        return accepted, False

    def _store(self, call: Call, events: Sequence[CallEvent]) -> int:
        """6: 조건부 `event_seq` 옮기기가 이길 때만 줄을 넣는다. 저장한 줄 수, 졌으면 -1."""
        with self._uow(write=True) as uow:
            if not uow.calls.advance_seq(call.id, call.event_seq, events[-1].seq):
                return -1
            first = uow.calls.next_line_seq(call.id)
            said = [e for e in events if e.kind == "line"]
            lines = [
                CallLine(
                    call.id,
                    first + i,
                    CallSpeaker(e.speaker),
                    (e.text or "")[:LINE_TEXT_MAX],
                    e.at,
                    (e.needs_user_check or "")[:LINE_CHECK_MAX] or None,
                )
                for i, e in enumerate(said)
            ]
            uow.calls.add_lines(lines)
            uow.commit()
        return len(lines)

    def _failed(self, call_id: str) -> int:
        with self._failures_lock:
            self._failures[call_id] = self._failures.get(call_id, 0) + 1
            return self._failures[call_id]

    def _stop(
        self, call: Call, reason: CallEndReason, line: tuple[CallSpeaker, str] | None = None
    ) -> bool:
        """서비스가 끊는다: 읽은 상태일 때만 끝내고, 이겼고 연결된 통화였으면 포트에 알린다.

        AI 줄은 AI가 말하고 있을 때(`IN_PROGRESS`)만 더한다. 내가 받은 뒤·연결 전에는 뺀다.
        포트 `hang_up`은 끝낸 커밋 뒤에 부른다: 그 사이 내가 받기가 먼저 커밋됐으면 끝내기가 0행이라
        받은 통화를 끊지 않고, 끝내기가 먼저면 내가 받기가 409가 된다(리뷰 10a S-1). 실패해도 끝냄.
        """
        speaking = call.status is CallStatus.IN_PROGRESS
        if line is not None and line[0] is CallSpeaker.AI and not speaking:
            line = None
        if not self._end(call, reason, line, from_status=call.status).won:
            return False
        if speaking and call.provider_ref is not None:
            try:
                self._port.hang_up(call.provider_ref, self.clock.now())
            except Exception as exc:
                logger.warning("call adapter error type=%s", type(exc).__name__)
        return True

    def brief(self, call: Call) -> CallBrief:
        """어댑터에 넘기는 통화 내용. 허용 정보(share)만 담는다 (POL-58)."""
        return CallBrief(
            call_id=call.id,
            number=call.callee_number,
            callee_name=call.callee_name,
            purpose=call.purpose.value,
            task=call.task,
            share=tuple((i.label, i.value) for i in call.share),
            opening=call_rules.opening(call.caller_name),
            max_seconds=call_rules.CALL_MAX_SECONDS,
        )

    def _end(
        self,
        call: Call,
        reason: CallEndReason,
        line: tuple[CallSpeaker, str] | None = None,
        outcome: str | None = None,
        from_status: CallStatus | None = None,
    ) -> _Ended:
        """끝내기 (spec 6.4). 진행 중일 때만 `ENDED`로 바꾸고, 이긴 쪽만 요약 알림을 한 번 남긴다.

        같은 트랜잭션에서 마무리 줄을 넣고 줄 전체로 요약을 만든다. 알림 순번 충돌이면 새
        트랜잭션으로 한 번만 다시 하고, 두 번째도 충돌이면 롤백하고 예외 이름만 남긴다(통화는
        진행 중 그대로라 다음 작업 회차가 다시 끝낸다). 이 호출이 끝냈으면 `won`, 그때 같은
        트랜잭션에서 다시 읽은 `provider_ref`도 돌려준다(늦은 알림, KAN-62 spec 3.2).

        `from_status`를 주면 그 상태일 때만 끝낸다. 아직 진행 중인데 상태가 달라졌으면
        `_StatusMoved`(새로 읽은 통화)를 올려 부른 쪽이 다시 고르게 한다 (리뷰 10a S-1).
        """
        with self._failures_lock:
            self._failures.pop(call.id, None)
        for attempt in range(1, END_ATTEMPTS + 1):
            try:
                with self._uow(write=True) as uow:
                    now = self.clock.now()
                    if not uow.calls.end(call.id, reason, now, from_status):
                        current = uow.calls.get(call.user_id, call.id)
                        if from_status is not None and current is not None and current.is_active:
                            raise _StatusMoved(current)
                        return _Ended(False)  # 다른 쪽이 이미 끝냈다
                    if line is not None:
                        seq = uow.calls.next_line_seq(call.id)
                        uow.calls.add_lines([CallLine(call.id, seq, line[0], line[1], now)])
                    summary = _summary(call, reason, uow.calls.lines(call.id, 0), outcome)
                    message = Message(
                        id=new_id(),
                        conversation_id=call.conversation_id,
                        user_id=call.user_id,
                        role=Role.NOTICE,
                        content=summary,
                        seq=uow.messages.next_seq(call.conversation_id),
                        created_at=now,
                    )
                    uow.messages.add(message)
                    uow.conversations.touch(call.conversation_id, now)
                    uow.calls.set_summary(call.id, summary, message.id)
                    current = uow.calls.get(call.user_id, call.id)
                    uow.commit()
            except SeqConflictError:
                if attempt == END_ATTEMPTS:
                    logger.warning("call end failed reason=SeqConflictError")
                    return _Ended(False)
                logger.info("call end retry reason=seq_conflict")
                continue
            logger.info("call ended reason=%s", reason.value)
            return _Ended(True, current.provider_ref if current is not None else None)
        return _Ended(False)  # pragma: no cover - 위 반복이 늘 돌려준다

    # ---- 끊기·내가 받기 (spec 5.5·5.6·6.5) ----

    def hang_up(self, user_id: str, call_id: str) -> Call:
        """끊기. 표식이 있으면 포트에 먼저 알리고(실패면 503, 상태 그대로) `HUNG_UP`으로 끝낸다.

        그 사이 다른 쪽이 끝냈으면 끝난 통화를 그대로 돌려준다(W-14). 걸기 중(표식 없음)에 끊으면
        `place`가 커밋 뒤 끝난 것을 보고 포트에 알린다(10.4 #6). 그 사이 `set_placed`가 먼저
        커밋됐으면 끝낸 트랜잭션에서 본 표식으로 커밋 뒤 한 번 알린다(KAN-62 spec 3.2).
        """
        call = self._placed(user_id, call_id)
        if not call.is_active:
            raise CallAlreadyEndedError()
        if call.provider_ref is not None:
            self._control(self._port.hang_up, call.provider_ref)
        ended = self._end(call, CallEndReason.HUNG_UP)
        current = self._placed(user_id, call_id)
        if (
            current.is_active
        ):  # 요약 알림 저장이 두 번 다 순번 충돌 (spec 6.4의 3): 다시 누를 수 있다
            raise CallControlFailedError()
        if call.provider_ref is None and ended.won:
            self._notify_late("hang_up", self._port.hang_up, ended.provider_ref)
        return current

    def take_over(self, user_id: str, call_id: str) -> Call:
        """내가 받기. 이미 받았으면 그대로(W-12), 끝났으면 409. 포트 실패면 503(상태 그대로).

        연습 어댑터의 `take_over`는 아무것도 하지 않는다(POL-61). 걸기 중(표식 없음)이면
        `place`가 커밋 뒤 받은 것을 보고 포트에 알린다(10.4 #6). 그 사이 `set_placed`가 먼저
        커밋됐으면 받은 트랜잭션에서 본 표식으로 커밋 뒤 한 번 알린다(KAN-62 spec 3.2).
        """
        call = self._placed(user_id, call_id)
        if call.status is CallStatus.TAKEN_OVER:
            return call
        if not call.is_active:
            raise CallAlreadyEndedError()
        if call.provider_ref is not None:
            self._control(self._port.take_over, call.provider_ref)
        late_ref: str | None = None
        with self._uow(write=True) as uow:
            now = self.clock.now()
            if uow.calls.take_over(call.id, now):
                seq = uow.calls.next_line_seq(call.id)
                line = CallLine(call.id, seq, CallSpeaker.SYSTEM, notices.CALL_LINE_TAKEN_OVER, now)
                uow.calls.add_lines([line])
                seen = uow.calls.get(user_id, call.id)
                late_ref = seen.provider_ref if seen is not None else None
                uow.commit()
        current = self._placed(user_id, call_id)
        if current.status is not CallStatus.TAKEN_OVER:  # 그 사이 끝났다
            raise CallAlreadyEndedError()
        if call.provider_ref is None:
            self._notify_late("take_over", self._port.take_over, late_ref)
        return current

    # ---- 통화 기록 (spec 5.3·5.4) ----

    def list_calls(
        self, user_id: str, limit: int = LIST_LIMIT_DEFAULT, cursor: str | None = None
    ) -> CallPage:
        """걸기 시작한 통화만, 최근 걸기부터. 번호·받아쓰기가 없어 열람 기록은 없다(W-10)."""
        if not 1 <= limit <= LIST_LIMIT_MAX:
            raise InvalidRequestError("limit은 1에서 50 사이여야 해요.")
        before = decode_cursor(cursor) if cursor is not None else None
        with self._uow() as uow:
            rows = list(uow.calls.list_placed(user_id, limit + 1, before))
        has_more = len(rows) > limit
        rows = rows[:limit]
        last = rows[-1] if has_more and rows else None
        next_cursor = encode_cursor(last.placed_at, last.id) if last and last.placed_at else None
        return CallPage(rows, next_cursor)

    def detail(self, user_id: str, call_id: str, after_seq: int = 0) -> CallDetail:
        """통화 한 건과 `after_seq`보다 뒤의 줄. 200을 줄 때마다 같은 트랜잭션에 열람 기록 한 줄.

        30일 지우기 뒤에는 줄·요약·정보 값이 이미 비어 있다(spec 6.6). 폴링도 한 번씩 남는다(W-11).
        """
        if after_seq < 0:
            raise InvalidRequestError("after_seq는 0 이상이어야 해요.")
        with self._uow(write=True) as uow:
            call = uow.calls.get(user_id, call_id)
            if call is None or call.placed_at is None:
                raise CallNotFoundError()
            lines = list(uow.calls.lines(call.id, after_seq))
            uow.calls.log_access(new_id(), user_id, call.id, self.clock.now())
            uow.commit()
        return CallDetail(
            call,
            lines,
            lines[-1].seq if lines else after_seq,
            call_rules.opening(call.caller_name),
            self._port.estimate_cost_won(call.expected_minutes),  # 볼 때 계산 (SQ-D2)
        )

    def _placed(self, user_id: str, call_id: str) -> Call:
        """본인의 걸기 시작한 통화. 없거나 남의 것이거나 걸지 않았으면 404 (spec 5.4)."""
        with self._uow() as uow:
            call = uow.calls.get(user_id, call_id)
        if call is None or call.placed_at is None:
            raise CallNotFoundError()
        return call

    def _control(self, action: Callable[[str, datetime], None], ref: str) -> None:
        try:
            action(ref, self.clock.now())
        except Exception as exc:
            logger.warning("call adapter error type=%s", type(exc).__name__)
            raise CallControlFailedError() from exc

    def _notify_late(
        self, name: str, action: Callable[[str, datetime], None], ref: str | None
    ) -> None:
        """첫 읽기에 표식이 없던 끊기·받기의 커밋 뒤 알림 (KAN-62 spec 3.2, SQ-D1).

        바꾼 트랜잭션에서 본 표식이 있을 때만 한 번 부른다. 실패해도 상태는 이미 커밋됐으므로
        되돌리지 않고 예외 이름만 남긴다(응답은 200).
        """
        if ref is None:
            return
        try:
            action(ref, self.clock.now())
        except Exception as exc:
            logger.warning("call port notify failed action=%s type=%s", name, type(exc).__name__)

    def view(self, call: Call) -> CallView:
        return CallView(
            id=call.id,
            practice=call.mode is CallMode.PRACTICE,
            phone_number=call_rules.format_number(call.callee_number),
            callee_name=call.callee_name,
            purpose=call.purpose,
            task=call.task,
            share=call.share,
            caller_name=call.caller_name,
            opening=call_rules.opening(call.caller_name),
            expected_minutes=call.expected_minutes,
            estimated_cost_won=self._port.estimate_cost_won(call.expected_minutes),
            status=call.status,
        )

    def views(self, user_id: str, approvals: Sequence[Approval]) -> dict[str, CallView]:
        """통화 승인 요청마다 통화 칸 (승인 id → 칸). 통화 승인이 없으면 읽지 않는다."""
        wanted = {a.id: cid for a in approvals if (cid := call_id_of(a)) is not None}
        if not wanted:
            return {}
        out: dict[str, CallView] = {}
        with self._uow() as uow:
            for approval_id, call_id in wanted.items():
                call = uow.calls.get(user_id, call_id)
                if call is not None:
                    out[approval_id] = self.view(call)
        return out

    def check_request(self, user_id: str, args: Mapping[str, object], now: datetime) -> CallCard:
        """spec 3.4 순서 1~8. 첫 실패에서 `CallRejectedError`. 통과하면 새 통화 id의 카드.

        상태 검사(6~8)는 짧은 읽기 전용 작업 단위를 따로 연다(모아 둔 작업 단위는 `calls`를
        모른다, spec 4.3의 2). 여기서 통과해도 승인 때 다시 검사한다(경합 #8).
        """
        request, number = call_rules.check_static(args, enabled=self._enabled)
        start, end = call_rules.call_day_bounds(now)
        with self._uow() as uow:
            has_active = uow.calls.active(user_id) is not None
            placed_today = uow.calls.count_placed(user_id, start, end)
        call_rules.check_state(has_active=has_active, placed_today=placed_today, now=now)
        return CallCard(
            call_id=new_id(),
            number=number,
            callee_name=request.callee_name,
            purpose=request.purpose,
            task=request.task,
            share=request.share,
            caller_name=request.caller_name,
            expected_minutes=request.expected_minutes,
        )


def _end_reason(value: str | None) -> CallEndReason:
    """포트 끝 사건의 까닭. 모르는 값은 어댑터 문제로 본다."""
    try:
        return CallEndReason(value or "")
    except ValueError:
        return CallEndReason.ADAPTER_ERROR


def _summary(
    call: Call, reason: CallEndReason, lines: Sequence[CallLine], outcome: str | None
) -> str:
    """요약 (spec 6.4 표): 상대 답은 끝 사건의 outcome, 없으면 마지막 상대 줄."""
    callee = [line.text for line in lines if line.speaker is CallSpeaker.CALLEE]
    checks = tuple(line.needs_user_check for line in lines if line.needs_user_check)
    answer = outcome or (callee[-1] if callee else None)
    return notices.call_summary(call.callee_name, call.purpose.value, reason.value, answer, checks)
