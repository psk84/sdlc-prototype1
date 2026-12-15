"""메시지 전송 흐름 (KAN-4 spec 5.3, KAN-23 spec 4장 H-11).

① 준비(짧은 쓰기 트랜잭션): 대화 확인, 하루 한도, 전송 표시, 최근 메시지 읽기
② 루프(트랜잭션 없음): LLM ↔ 도구. 도구 효과는 StagedUnitOfWork에 모아 둔다
③ 적용(짧은 쓰기 트랜잭션): 한도 다시 세기, 변경 적용, 메시지 저장, 전송 표시 풀기

②·③에서 실패하면 모아 둔 변경은 버리고 전송 표시만 별도 트랜잭션으로 푼다(POL-8).
활동 기록(spec 5.3)은 ③에서 확정해 저장하고, 실패하면 "취소됨"으로 그다음 트랜잭션에 저장한다
(표시 풀기가 활동 기록 저장 실패에 묶이지 않게, KAN-36 spec 6.1 R-5).
③은 처음에 전송 표시가 아직 이 요청의 것인지 확인하고, 아니면 아무것도 저장하지 않는다
(spec 6.2 R-6).

"묻기" 판단(KAN-36 spec 4.4)은 루프에서 승인 요청 초안만 만들고, ③에서 `PENDING`으로 저장한다.
실패하면 초안은 저장되지 않는다.

모델이 거절하면(KAN-46 spec 5.1) ③에서 모아 둔 변경과 승인 요청 초안을 버리고 활동 기록은
"취소됨"으로, 사용자 메시지와 정해진 거절 문장을 저장한다(하루 한도에 셈, Q-27).

스트림 전송(KAN-50 spec 5.2)은 `prepare`(입력 검사 + ①)와 `run`(② + ③)을 따로 부른다.
`send`는 둘을 이어 부른다.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.application import system_prompt
from app.application.harness.activity import ActivityLog, ActivityRecord
from app.application.harness.approvals import DEFAULT_TTL_HOURS, ApprovalDraft
from app.application.harness.loop import (
    MAX_TOOL_ROUNDS,
    HarnessLoop,
    LoopResult,
    ToolContext,
    TurnOrigin,
)
from app.application.harness.registry import RegistryExecutor
from app.application.harness.staging import (
    OpGroup,
    Skipped,
    StagedUnitOfWork,
    apply_groups,
    sets_scheduled,
)
from app.application.ids import new_id
from app.application.ports import (
    Clock,
    LlmMessage,
    LlmPort,
    ProgressSink,
    SeqConflictError,
    UnitOfWork,
    UnitOfWorkFactory,
)
from app.application.time_utils import kst_day_bounds_utc, kst_today
from app.domain.errors import (
    ConversationNotFoundError,
    DailyLimitExceededError,
    InvalidRequestError,
    LlmUnavailableError,
    SendInProgressError,
)
from app.domain.models import MESSAGE_MAX, Message, Role, TokenUsage

CONTEXT_HISTORY = 19  # 이전 메시지 19개 + 새 메시지 1개 = 20개 (spec 6.1)
APPLY_ATTEMPTS = 2  # seq 충돌이면 적용을 한 번만 다시 한다 (KAN-23 spec 4.4, W-3)
# LLM 맥락에 넣는 역할. 알림(notice)은 넣지 않는다 (KAN-36 SQ-1)
CONTEXT_ROLES = (Role.USER, Role.ASSISTANT)
__all__ = ["MAX_TOOL_ROUNDS", "ChatResult", "ChatService", "PreparedSend", "TurnOrigin"]

logger = logging.getLogger("app.chat")


@dataclass
class ChatResult:
    user_message: Message
    assistant_message: Message
    llm_rounds: int
    refused: bool = False
    usage: TokenUsage = field(default_factory=TokenUsage)
    todos_changed: bool = False  # 건너뛰지 않고 적용한 할 일 변경이 있음 (KAN-50 spec 5.2)
    approvals_created: int = 0  # ③에서 저장한 승인 요청 수


@dataclass
class PreparedSend:
    user_id: str
    conversation_id: str
    text: str
    now: datetime
    today: date
    lease_id: str
    messages: list[LlmMessage]
    grants: frozenset[str] = frozenset()
    pending_count: int = 0


class ChatService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        llm: LlmPort,
        tools: RegistryExecutor,
        clock: Clock,
        daily_limit: int,
        timeout_s: float,
        monotonic: Callable[[], float] = time.monotonic,
        lease_seconds: float = 60.0,
        approval_ttl: timedelta = timedelta(hours=DEFAULT_TTL_HOURS),
        reminder_max: int | None = None,
    ) -> None:
        self._uow = uow_factory
        self._reminder_max = reminder_max  # 적용 단계 알림 한도 다시 세기 (KAN-55 spec 5.3.3)
        self._clock = clock
        self._daily_limit = daily_limit
        self._lease = timedelta(seconds=lease_seconds)
        self._approval_ttl = approval_ttl
        self._recorder = tools.recorder
        self._loop = HarnessLoop(llm, tools, timeout_s, MAX_TOOL_ROUNDS, monotonic)

    def send(
        self,
        user_id: str,
        conversation_id: str,
        content: str,
        *,
        origin: TurnOrigin = TurnOrigin.USER,
    ) -> ChatResult:
        """HTTP 라우터는 origin을 넘기지 않는다. 사용자 없는 턴은 테스트·평가 세트만 (spec 4.6)."""
        return self.run(self.prepare(user_id, conversation_id, content), None, origin)

    def prepare(self, user_id: str, conversation_id: str, content: str) -> PreparedSend:
        """입력 검사 + ① 준비. 실패는 도메인 오류(400·404·409·429)."""
        text = content.strip() if isinstance(content, str) else ""
        if not text:
            raise InvalidRequestError("메시지 내용이 비어 있어요.")
        if len(text) > MESSAGE_MAX:
            raise InvalidRequestError(f"메시지는 {MESSAGE_MAX}자까지 보낼 수 있어요.")
        return self._prepare(user_id, conversation_id, text)

    def run(
        self,
        prep: PreparedSend,
        progress: ProgressSink | None = None,
        origin: TurnOrigin = TurnOrigin.USER,
    ) -> ChatResult:
        """② 루프 + ③ 적용. 실패하면 전송 표시를 풀고 예외를 다시 올린다."""
        user_id, conversation_id = prep.user_id, prep.conversation_id
        log = ActivityLog(request_id=prep.lease_id)
        try:
            staged = StagedUnitOfWork(self._uow)
            ctx = ToolContext(
                user_id,
                conversation_id,
                staged,  # type: ignore[arg-type]
                prep.today,
                log,
                origin=origin,
                grants=prep.grants,
                pending_count=prep.pending_count,
                progress=progress,
            )
            prompt = system_prompt.build(prep.today)
            outcome = self._loop.run(prompt, prep.messages, ctx, progress)
            if outcome.refused:
                logger.info("reply refused")  # 범주(stop_details)는 남기지 않는다
            return self._apply_with_retry(prep, outcome, staged.groups, log.records, ctx.approvals)
        except Exception:
            self._release_after_failure(prep, log.records)
            raise

    # ---- ① 준비 ----

    def _prepare(self, user_id: str, conversation_id: str, text: str) -> PreparedSend:
        with self._uow(write=True) as uow:
            if uow.conversations.get(conversation_id, user_id) is None:
                raise ConversationNotFoundError()
            now = self._clock.now()
            self._check_daily_limit(uow, user_id, now)
            lease_id = new_id()
            if not uow.send_leases.acquire(user_id, lease_id, now, now + self._lease):
                raise SendInProgressError()
            history = uow.messages.list_recent(conversation_id, CONTEXT_HISTORY, CONTEXT_ROLES)
            grants = uow.approvals.granted_tools(user_id, conversation_id)
            pending_count = uow.approvals.count_pending(user_id, now)
            uow.commit()  # LLM을 부르기 전에 닫는다
        messages = [LlmMessage(role=m.role.value, content=m.content) for m in history]
        messages.append(LlmMessage(role="user", content=text))
        return PreparedSend(
            user_id,
            conversation_id,
            text,
            now,
            kst_today(now),
            lease_id,
            messages,
            grants,
            pending_count,
        )

    def _check_daily_limit(self, uow: UnitOfWork, user_id: str, now: datetime) -> None:
        start, end = kst_day_bounds_utc(now)
        if uow.messages.count_user_messages(user_id, start, end) >= self._daily_limit:
            raise DailyLimitExceededError()

    # ---- ③ 적용 ----

    def _apply_with_retry(
        self,
        prep: PreparedSend,
        outcome: LoopResult,
        groups: list[OpGroup],
        records: list[ActivityRecord],
        drafts: list[ApprovalDraft],
    ) -> ChatResult:
        for attempt in range(1, APPLY_ATTEMPTS + 1):
            try:
                return self._apply(prep, outcome, groups, records, drafts)
            except SeqConflictError:
                if attempt == APPLY_ATTEMPTS:
                    raise
                logger.warning("apply retry reason=seq_conflict")
        raise AssertionError("unreachable")  # pragma: no cover

    def _apply(
        self,
        prep: PreparedSend,
        outcome: LoopResult,
        groups: list[OpGroup],
        records: list[ActivityRecord],
        drafts: list[ApprovalDraft],
    ) -> ChatResult:
        with self._uow(write=True) as uow:
            saved_at = self._clock.now()
            if not uow.send_leases.holds(prep.user_id, prep.lease_id, saved_at):
                # 표시가 만료돼 다른 요청이 잡았다. 그 요청과 겹쳐 저장하지 않는다 (R-6)
                logger.warning("apply aborted reason=lease_lost")
                raise LlmUnavailableError()
            self._check_daily_limit(uow, prep.user_id, saved_at)  # 준비 뒤 다른 전송 (P-2)
            # 거절이면 모아 둔 할 일 변경을 적용하지 않는다 (KAN-46 spec 5.1)
            skipped = [] if outcome.refused else self._apply_groups(uow, prep.user_id, groups)
            for item in skipped:
                logger.info(
                    "tool group skipped reason=%s tool=%s",
                    item.reason.lower(),
                    item.group.tool_name,
                )
            seq = uow.messages.next_seq(prep.conversation_id)
            user_message = Message(
                id=new_id(),
                conversation_id=prep.conversation_id,
                user_id=prep.user_id,
                role=Role.USER,
                content=prep.text,
                seq=seq,
                created_at=prep.now,
            )
            assistant_message = Message(
                id=new_id(),
                conversation_id=prep.conversation_id,
                user_id=prep.user_id,
                role=Role.ASSISTANT,
                content=outcome.reply,
                seq=seq + 1,
                created_at=saved_at,
                usage=outcome.usage,  # 답변별 사용량 (POL-48). 연습 모드는 0
            )
            uow.messages.add(user_message)
            uow.messages.add(assistant_message)
            uow.conversations.touch(prep.conversation_id, saved_at)
            if outcome.refused:  # 거절: 활동 기록은 취소됨, 승인 요청 초안은 버린다 (W-6)
                self._recorder.cancel(records, saved_at)
                drafts = []
            else:
                self._recorder.finalize(records, skipped, saved_at)
            self._recorder.save(uow, prep.user_id, records, saved_at)
            for draft in drafts:  # 활동 기록(activity_id) 다음에 저장한다 (KAN-36 spec 4.4)
                if draft.call is not None:  # 통화 행을 승인 요청보다 먼저 (KAN-56 spec 4.4)
                    card = draft.call
                    uow.calls.add(
                        card.to_call(prep.user_id, prep.conversation_id, draft.id, saved_at)
                    )
                uow.approvals.add(
                    draft.to_approval(
                        prep.user_id, prep.conversation_id, saved_at, self._approval_ttl
                    )
                )
            uow.send_leases.release(prep.user_id, prep.lease_id)
            uow.commit()
        applied = not outcome.refused and any(  # 거절이면 적용한 변경이 없다
            g.ops and all(g is not s.group for s in skipped) for g in groups
        )
        return ChatResult(
            user_message,
            assistant_message,
            outcome.rounds,
            outcome.refused,
            outcome.usage,
            todos_changed=applied,
            approvals_created=len(drafts),
        )

    def _apply_groups(self, uow: UnitOfWork, user_id: str, groups: list[OpGroup]) -> list[Skipped]:
        """알림을 새로 만들 수 있는 묶음이 있으면 할 일을 쓰기 전에 한도 잠금을 잡는다 (5.3.2)."""
        if self._reminder_max is not None and any(
            sets_scheduled(op) for group in groups for op in group.ops
        ):
            uow.todos.lock_reminder_quota(user_id)
        return apply_groups(uow.todos, groups, self._reminder_max)

    def abandon(self, prep: PreparedSend) -> None:
        """전송 표시만 푼다. `prepare` 뒤 `run`을 부르지 못하고 끝날 때도 쓴다(작업자 시작 실패).

        실패하면 만료에 맡긴다. 표시가 이미 다른 요청 것이면 lease_id가 달라 아무것도 지우지 않는다.
        """
        try:
            with self._uow(write=True) as uow:
                uow.send_leases.release(prep.user_id, prep.lease_id)
                uow.commit()
        except Exception:
            logger.warning("send lease release failed")

    def _release_after_failure(self, prep: PreparedSend, records: list[ActivityRecord]) -> None:
        """실패한 요청의 전송 표시를 먼저 풀고, 활동 기록은 그다음 트랜잭션에 "취소됨"으로 남긴다.

        어느 쪽이 실패해도 원래 예외를 그대로 올린다. 표시 풀기가 실패하면 만료에 맡긴다.
        표시가 이미 다른 요청 것이면 lease_id가 달라 아무것도 지우지 않는다.
        """
        self.abandon(prep)
        try:
            with self._uow(write=True) as uow:
                now = self._clock.now()
                self._recorder.cancel(records, now)
                self._recorder.save(uow, prep.user_id, records, now)
                uow.commit()
        except Exception:
            logger.warning("activity save failed")
