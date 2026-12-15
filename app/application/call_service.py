"""통화 서비스 (KAN-56 spec 3.4·4.3·4.4, POL-55~65).

9b: 요청 검사(`check_request`)와 승인 카드·통화 행에 쓰는 정리된 요청(`CallCard`).
승인·걸기(9c), 진행·끝(10a), 제어·기록·지우기(10b)는 다음 PR에서 더한다.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from app.application import call_rules
from app.application.ids import new_id
from app.application.ports import Clock, UnitOfWorkFactory
from app.domain.models import Call, CallMode, CallPurpose, CallStatus, ShareItem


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


class CallService:
    def __init__(self, uow_factory: UnitOfWorkFactory, clock: Clock, enabled: bool) -> None:
        self._uow = uow_factory
        self.clock = clock
        self._enabled = enabled  # CALLING_ENABLED (POL-64)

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
