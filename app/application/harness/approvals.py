"""승인 요청 초안과 만료 계산 (KAN-36 spec 4.3·4.4, POL-42·43).

루프에서 "묻기" 판단이 나면 도구를 실행하지 않고 초안을 모은다. 적용 트랜잭션이 초안을
`Approval`(PENDING)로 저장한다. 요청이 실패하면 초안은 버려진다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from app.domain.models import Approval, ApprovalStatus

if TYPE_CHECKING:
    from app.application.call_service import CallCard

TOOL_INPUT_MAX = 4000  # 저장할 도구 입력 JSON 최대 글자 수 (W-1)
DEFAULT_TTL_HOURS = 24  # POL-43, 설정 APPROVAL_TTL_HOURS
DEFAULT_PENDING_MAX = 20  # POL-43, 설정 APPROVAL_PENDING_MAX


@dataclass
class ApprovalDraft:
    id: str
    activity_id: str
    tool_name: str
    tool_input: dict[str, Any]
    target_todo_id: str | None = None
    target_title: str | None = None
    ttl: timedelta | None = None  # 종류별 만료. 통화는 30분, 그 밖은 설정 값 (KAN-56 spec 4.3)
    call: CallCard | None = None  # 통화 요청이면 적용 때 calls 행으로 저장 (spec 4.4)

    def to_approval(
        self, user_id: str, conversation_id: str, created_at: datetime, ttl: timedelta
    ) -> Approval:
        return Approval(
            id=self.id,
            user_id=user_id,
            conversation_id=conversation_id,
            activity_id=self.activity_id,
            tool_name=self.tool_name,
            tool_input=self.tool_input,
            target_todo_id=self.target_todo_id,
            target_title=self.target_title,
            status=ApprovalStatus.PENDING,
            scope=None,
            created_at=created_at,
            expires_at=created_at + (self.ttl or ttl),
        )


def input_too_long(tool_input: dict[str, Any]) -> bool:
    return len(json.dumps(tool_input, ensure_ascii=False)) > TOOL_INPUT_MAX


def is_expired(approval: Approval, now: datetime) -> bool:
    return now >= approval.expires_at
