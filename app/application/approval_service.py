"""승인 대기열 (KAN-36 spec 4.5·5.1, POL-42·43·44).

승인 상태를 바꾸는 코드는 여기뿐이다(`AC16-7`). LLM 문장, 메시지 본문, 도구 결과는 승인 상태를
바꾸지 않는다. 허용하면 저장된 도구 이름과 입력을 레지스트리로 실행한다. LLM은 부르지 않는다.

결정 흐름은 메시지 전송과 같은 세 단계다.
1. 잡기(짧은 쓰기 트랜잭션): 요청 확인·만료 처리, 사용자 전송 표시 잡기
2. 실행(트랜잭션 없음, 허용만): `StagedUnitOfWork`에 모아 둔다
3. 적용(짧은 쓰기 트랜잭션): 표시 소유·요청 상태 다시 확인, 변경 적용, 기록·알림 저장, 표시 풀기
   알림 순번이 충돌하면(`SeqConflictError`) 새 트랜잭션으로 3단계만 한 번 다시 한다(KAN-55 5.2.3).
2·3에서 실패하면 표시만 풀고 요청은 `PENDING`으로 남긴다(W-4).

통화 승인(종류 `CALL`, KAN-56 spec 6.1)은 2단계를 건너뛰고 3단계에서 통화 행을 다시 검사해
`DIALING`(걸기) 또는 `BLOCKED`(걸지 않음)로 바꾼다. 걸기는 커밋 뒤 같은 요청 안에서 한다.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.application import call_rules, notices
from app.application.call_service import CallService, call_id_of
from app.application.harness.activity import (
    RESULT_OK,
    RESULT_TARGET_MISSING,
    TITLE_MAX,
    ActivityRecord,
    ActivityState,
)
from app.application.harness.approvals import is_expired
from app.application.harness.loop import ToolContext, TurnOrigin
from app.application.harness.registry import Decision, RegistryExecutor, ToolResult
from app.application.harness.staging import OpGroup, Skipped, StagedUnitOfWork, apply_groups
from app.application.ids import new_id
from app.application.ports import (
    ActiveCallConflictError,
    Clock,
    SeqConflictError,
    UnitOfWork,
    UnitOfWorkFactory,
)
from app.application.time_utils import kst_today
from app.domain.errors import (
    ApprovalAlreadyDecidedError,
    ApprovalNotFoundError,
    InvalidRequestError,
    LlmUnavailableError,
    SendInProgressError,
)
from app.domain.models import Approval, ApprovalScope, ApprovalStatus, Call, Message, Role

logger = logging.getLogger("app.approval")

CHOICES = ("ONCE", "CONVERSATION", "DENY")  # 도구 승인 (화면 순서)
CALL_CHOICES = ("ONCE", "DENY")  # 통화 승인: "이 대화 동안 허용" 없음 (POL-56, spec 5.1)
CHOICE_MESSAGE = "choice는 ONCE, CONVERSATION, DENY 중 하나여야 해요."  # 통화도 같은 문구 (5.2)
APPLY_ATTEMPTS = 2  # chat_service와 같은 값 (KAN-23 spec 4.4 W-3, KAN-55 spec 5.2.3)
_NOT_FOUND = "TODO_NOT_FOUND"


def kind_of(approval: Approval) -> str:
    """승인 요청 종류 (spec 5.1): `request_call`이면 `CALL`, 그 밖은 `TOOL`."""
    return "CALL" if approval.tool_name == call_rules.CALL_TOOL else "TOOL"


def choices_for(approval: Approval) -> tuple[str, ...]:
    return CALL_CHOICES if kind_of(approval) == "CALL" else CHOICES


@dataclass
class DecisionResult:
    approval: Approval
    notice_message: Message


@dataclass
class _Held:
    approval: Approval
    lease_id: str


class ApprovalService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        tools: RegistryExecutor,
        clock: Clock,
        lease_seconds: float = 60.0,
        *,
        calls: CallService,
    ) -> None:
        self._uow = uow_factory
        self._tools = tools
        self._clock = clock
        self._lease = timedelta(seconds=lease_seconds)
        self._calls = calls

    # ---- 목록 (spec 5.1) ----

    def list_pending(self, user_id: str) -> Sequence[Approval]:
        """시간이 지난 요청을 먼저 `EXPIRED`로 바꾸고(W-3) 결정 전 요청을 최근 순으로."""
        with self._uow(write=True) as uow:
            uow.approvals.expire_due(user_id, self._clock.now())
            items = uow.approvals.list_pending(user_id)
            uow.commit()
        return items

    # ---- 결정 (spec 4.5) ----

    def decide(self, user_id: str, approval_id: str, choice: object) -> DecisionResult:
        if not isinstance(choice, str) or choice not in CHOICES:
            raise InvalidRequestError(CHOICE_MESSAGE)
        held = self._hold(user_id, approval_id, choice)
        try:
            if choice == "DENY":
                result = self._apply_deny(held)
            elif kind_of(held.approval) == "CALL":
                result = self._apply_call(held)
            else:
                result = self._apply_allow(held, ApprovalScope(choice))
        except Exception:
            self._release(user_id, held.lease_id)
            raise
        logger.info(
            "approval decided approval=%s choice=%s result=%s",
            result.approval.id,
            choice,
            result.approval.result_code or result.approval.status.value,
        )
        if kind_of(result.approval) == "CALL" and result.approval.result_code == RESULT_OK:
            self._place(result.approval)
        return result

    def _place(self, approval: Approval) -> None:
        """통화 승인이 커밋된 뒤 같은 요청 안에서 한 번 건다 (spec 6.1의 4, SQ-4).

        걸기 실패는 통화를 `PLACE_FAILED`로 끝내고 알림을 남길 뿐 응답을 바꾸지 않는다.
        """
        call_id = call_id_of(approval)
        if call_id is None:  # pragma: no cover - 통화 승인은 늘 call_id가 있다
            return
        try:
            self._calls.place(approval.user_id, call_id)
        except Exception as exc:
            logger.warning("call place error type=%s", type(exc).__name__)

    def _hold(self, user_id: str, approval_id: str, choice: str) -> _Held:
        """1단계: 요청 확인과 전송 표시 잡기. 만료면 `EXPIRED`로 바꾸고 409.

        통화 승인에 없는 선택지(`CONVERSATION`)는 400 (KAN-56 spec 5.2).
        """
        expired = False
        lease_id = ""
        with self._uow(write=True) as uow:
            approval = uow.approvals.get(approval_id, user_id)
            if approval is None:
                raise ApprovalNotFoundError()
            if choice not in choices_for(approval):
                raise InvalidRequestError(CHOICE_MESSAGE)
            if approval.status is not ApprovalStatus.PENDING:
                raise ApprovalAlreadyDecidedError()
            now = self._clock.now()
            if is_expired(approval, now):
                approval.status = ApprovalStatus.EXPIRED
                uow.approvals.save(approval)
                expired = True
            else:
                lease_id = new_id()
                if not uow.send_leases.acquire(user_id, lease_id, now, now + self._lease):
                    raise SendInProgressError()
            uow.commit()
        if expired:
            raise ApprovalAlreadyDecidedError()
        return _Held(approval, lease_id)

    def _apply_with_retry(self, apply: Callable[[], DecisionResult]) -> DecisionResult:
        """3단계를 부른다. 알림 순번 충돌이면 새 트랜잭션으로 한 번만 다시 한다(5.2.3).

        롤백됐으므로 다시 할 때도 `_check_still_held`부터 다시 하고, 모아 둔 변경을 다시 적용한다.
        두 번째 충돌과 그 밖의 예외는 그대로 올린다(`decide`가 표시를 푼다).
        """
        for attempt in range(1, APPLY_ATTEMPTS + 1):
            try:
                return apply()
            except SeqConflictError:
                if attempt == APPLY_ATTEMPTS:
                    raise
                logger.info("apply retry reason=seq_conflict")
        raise AssertionError("unreachable")  # pragma: no cover

    def _apply_deny(self, held: _Held) -> DecisionResult:
        return self._apply_with_retry(lambda: self._commit_deny(held))

    def _commit_deny(self, held: _Held) -> DecisionResult:
        approval = held.approval
        with self._uow(write=True) as uow:
            now = self._check_still_held(uow, held)
            approval.status = ApprovalStatus.DENIED
            approval.decided_at = now
            uow.approvals.save(approval)
            if (call_id := call_id_of(approval)) is not None:  # 통화 REQUESTED → DENIED
                uow.calls.deny(call_id)
                text = notices.call_denied(approval.target_title or notices.NO_TITLE)
            else:
                text = notices.denied(approval.tool_name, approval.target_title)
            notice = self._save_notice(uow, approval, text, now)
            uow.send_leases.release(approval.user_id, held.lease_id)
            uow.commit()
        return DecisionResult(approval, notice)

    def _apply_allow(self, held: _Held, scope: ApprovalScope) -> DecisionResult:
        approval = held.approval
        # 2단계: 판단 없이 실행(사람이 판단했다). 변경은 모아 두기만 한다.
        started = self._clock.now()
        staged = StagedUnitOfWork(self._uow)
        ctx = ToolContext(
            approval.user_id,
            approval.conversation_id,
            staged,  # type: ignore[arg-type]
            kst_today(started),
            origin=TurnOrigin.USER,
        )
        result, group, _target = self._tools.execute_approved(
            approval.tool_name, approval.tool_input, ctx
        )
        return self._apply_with_retry(
            lambda: self._commit_allow(held, scope, result, group, staged, started)
        )

    def _commit_allow(
        self,
        held: _Held,
        scope: ApprovalScope,
        result: ToolResult,
        group: OpGroup | None,
        staged: StagedUnitOfWork,
        started: datetime,
    ) -> DecisionResult:
        """3단계(허용). 2단계 실행 결과를 받아 적용만 한다. 다시 불러도 2단계는 다시 하지 않는다."""
        approval = held.approval
        with self._uow(write=True) as uow:
            now = self._check_still_held(uow, held)
            skipped = apply_groups(uow.todos, staged.groups)
            code = _result_code(result, group, skipped)
            approval.status = ApprovalStatus.ALLOWED
            approval.scope = scope
            approval.decided_at = now
            approval.result_code = code
            uow.approvals.save(approval)
            uow.activities.add_many([self._approved_record(approval, code, started, now)])
            text = notices.allowed(approval.tool_name, approval.target_title, code)
            notice = self._save_notice(uow, approval, text, now)
            uow.send_leases.release(approval.user_id, held.lease_id)
            uow.commit()
        return DecisionResult(approval, notice)

    def _apply_call(self, held: _Held) -> DecisionResult:
        """통화 승인 허용 (KAN-56 spec 6.1). 2단계(모아 둔 실행)는 없다. `run`은 부르지 않는다."""
        started = self._clock.now()
        return self._apply_with_retry(lambda: self._commit_call_once_more(held, started))

    def _commit_call_once_more(self, held: _Held, started: datetime) -> DecisionResult:
        """한 통 색인에 걸리면(다른 통화가 막 `DIALING`) 새 트랜잭션으로 한 번 더 (6.1 3-4).

        다시 할 때는 다시 검사가 진행 중 통화를 보고 `BLOCKED` + `CALL_IN_PROGRESS`가 된다.
        """
        try:
            return self._commit_call(held, started)
        except ActiveCallConflictError:
            logger.info("call claim retry reason=active_call")
            return self._commit_call(held, started)

    def _commit_call(self, held: _Held, started: datetime) -> DecisionResult:
        """3단계(통화 허용): 다시 검사 → `DIALING` 또는 `BLOCKED`, 승인 `ALLOWED`, 기록·알림."""
        approval = held.approval
        with self._uow(write=True) as uow:
            now = self._check_still_held(uow, held)
            call = self._requested_call(uow, approval)
            code = self._calls.recheck(uow, call, now)
            moved = uow.calls.claim(call.id, now) if code == RESULT_OK else uow.calls.block(call.id)
            if not moved:  # 경합: 다른 결정이 먼저 바꿨다
                raise ApprovalAlreadyDecidedError()
            approval.status = ApprovalStatus.ALLOWED
            approval.scope = ApprovalScope.ONCE
            approval.decided_at = now
            approval.result_code = code
            uow.approvals.save(approval)
            uow.activities.add_many([self._approved_record(approval, code, started, now)])
            if code == RESULT_OK:
                text = notices.call_placed(call.callee_name)
            else:
                text = notices.call_blocked(code, call.callee_name)
            notice = self._save_notice(uow, approval, text, now)
            uow.send_leases.release(approval.user_id, held.lease_id)
            uow.commit()
        return DecisionResult(approval, notice)

    def _requested_call(self, uow: UnitOfWork, approval: Approval) -> Call:
        """걸기를 여는 유일한 문: 통화가 이 승인 요청의 것인지도 맞춰 본다 (리뷰 9c S-1)."""
        call_id = call_id_of(approval)
        call = uow.calls.get(approval.user_id, call_id) if call_id is not None else None
        if call is None or call.approval_id != approval.id:
            raise ApprovalAlreadyDecidedError()
        return call

    def _check_still_held(self, uow: UnitOfWork, held: _Held) -> datetime:
        """3단계 처음: 표시가 아직 이 결정의 것이고(R-6 규칙) 요청이 아직 PENDING인가."""
        now = self._clock.now()
        if not uow.send_leases.holds(held.approval.user_id, held.lease_id, now):
            logger.warning("apply aborted reason=lease_lost")
            raise LlmUnavailableError()
        current = uow.approvals.get(held.approval.id, held.approval.user_id)
        if current is None or current.status is not ApprovalStatus.PENDING:
            raise ApprovalAlreadyDecidedError()
        return now

    def _approved_record(
        self, approval: Approval, code: str, started: datetime, now: datetime
    ) -> ActivityRecord:
        definition = self._tools.registry.get(approval.tool_name)
        if code == RESULT_OK:
            state = ActivityState.APPLIED
        elif code == RESULT_TARGET_MISSING:
            state = ActivityState.TARGET_MISSING
        else:
            state = ActivityState.NOT_APPLICABLE
        return ActivityRecord(
            id=new_id(),
            user_id=approval.user_id,
            conversation_id=approval.conversation_id,
            request_id=approval.id,
            seq=1,
            tool_name=approval.tool_name,
            risk=definition.risk.value if definition is not None else None,
            decision=Decision.APPROVED.value,
            attempted_at=started,
            result_code=code,
            state=state,
            target_todo_id=approval.target_todo_id,
            target_title=approval.target_title[:TITLE_MAX] if approval.target_title else None,
            finalized_at=now,
        )

    def _save_notice(
        self, uow: UnitOfWork, approval: Approval, text: str, now: datetime
    ) -> Message:
        message = Message(
            id=new_id(),
            conversation_id=approval.conversation_id,
            user_id=approval.user_id,
            role=Role.NOTICE,
            content=text,
            seq=uow.messages.next_seq(approval.conversation_id),
            created_at=now,
        )
        uow.messages.add(message)
        uow.conversations.touch(approval.conversation_id, now)
        return message

    def _release(self, user_id: str, lease_id: str) -> None:
        """실패한 결정의 표시만 푼다. 실패하면 만료에 맡긴다 (R-5와 같은 방식)."""
        try:
            with self._uow(write=True) as uow:
                uow.send_leases.release(user_id, lease_id)
                uow.commit()
        except Exception:
            logger.warning("send lease release failed")


def _result_code(result: ToolResult, group: OpGroup | None, skipped: list[Skipped]) -> str:
    error = result.get("error")
    if error == _NOT_FOUND:
        return RESULT_TARGET_MISSING
    if error:
        return str(error)[:32]
    if group is not None and any(s.group is group for s in skipped):
        return RESULT_TARGET_MISSING
    return RESULT_OK
