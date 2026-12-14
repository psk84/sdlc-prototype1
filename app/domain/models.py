"""도메인 모델 (spec 3장). 프레임워크에 의존하지 않는다."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Any

DEFAULT_CONVERSATION_TITLE = "새 대화"
TITLE_MAX = 100
MESSAGE_MAX = 4000
TODO_TITLE_MAX = 200


class Role(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    NOTICE = "notice"  # 서비스가 만든 알림 (POL-44, KAN-36 spec 3.1). LLM이 만들지 않는다


class TodoStatus(StrEnum):
    OPEN = "OPEN"
    DONE = "DONE"


class RepeatKind(StrEnum):
    DAILY = "DAILY"
    WEEKLY = "WEEKLY"


class Weekday(StrEnum):
    """date.isoweekday() 1~7과 같은 순서 (KAN-28 spec 3.2)."""

    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"
    SUN = "SUN"


@dataclass(frozen=True)
class Repeat:
    """반복 규칙 (POL-33). WEEKLY일 때만 weekdays가 있고, 월→일 순서로 정렬, 중복 없음."""

    kind: RepeatKind
    weekdays: tuple[Weekday, ...] = ()


@dataclass
class Conversation:
    id: str
    user_id: str
    title: str
    created_at: datetime
    last_message_at: datetime


@dataclass
class Message:
    id: str
    conversation_id: str
    user_id: str
    role: Role
    content: str
    seq: int
    created_at: datetime


@dataclass
class Todo:
    id: str
    user_id: str
    title: str
    status: TodoStatus
    due_date: date | None
    created_at: datetime
    completed_at: datetime | None = None
    repeat: Repeat | None = None


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    ALLOWED = "ALLOWED"
    DENIED = "DENIED"
    EXPIRED = "EXPIRED"


class ApprovalScope(StrEnum):
    ONCE = "ONCE"
    CONVERSATION = "CONVERSATION"


@dataclass
class Approval:
    """승인 요청 (POL-42·43, KAN-36 spec 3.1). 상태를 바꾸는 코드는 ApprovalService뿐이다."""

    id: str
    user_id: str
    conversation_id: str
    activity_id: str  # 요청을 만든 활동 기록 (판단 ASK)
    tool_name: str
    tool_input: dict[str, Any]  # 검증한 도구 입력. 메시지 본문은 넣지 않는다
    target_todo_id: str | None
    target_title: str | None
    status: ApprovalStatus
    scope: ApprovalScope | None  # 허용했을 때만
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None = None
    result_code: str | None = None  # 허용 실행 결과: OK, TARGET_MISSING, 도구 오류 코드
