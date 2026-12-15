"""통화 서비스 (KAN-56 spec 3.4·4.3·4.4, POL-55~65).

9b: 요청 검사(`check_request`)와 승인 카드·통화 행에 쓰는 정리된 요청(`CallCard`).
9c: 승인 응답의 통화 칸(`CallView`, spec 5.1), 승인 때 다시 검사(`recheck`, spec 6.1).
진행·끝(10a), 제어·기록·지우기(10b)는 다음 PR에서 더한다.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from app.application import call_rules
from app.application.harness.activity import RESULT_OK
from app.application.ids import new_id
from app.application.ports import Clock, TelephonyPort, UnitOfWork, UnitOfWorkFactory
from app.domain.errors import CallRejectedError
from app.domain.models import Approval, Call, CallMode, CallPurpose, CallStatus, ShareItem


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
