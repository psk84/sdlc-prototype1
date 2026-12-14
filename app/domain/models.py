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
# 할 일 알림 칸. 넷 중 하나가 바뀌면 넷을 함께 쓴다 (KAN-47 spec 4.5, SQ-1)
REMINDER_FIELDS = ("remind_at", "reminder_state", "reminder_conversation_id", "reminder_fired_at")


class Role(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    NOTICE = "notice"  # 서비스가 만든 알림 (POL-44, KAN-36 spec 3.1). LLM이 만들지 않는다


class TodoStatus(StrEnum):
    OPEN = "OPEN"
    DONE = "DONE"


class ReminderState(StrEnum):
    """할 일 알림 상태 (POL-52, KAN-47 spec 3.1). 알림이 없으면 None."""

    SCHEDULED = "SCHEDULED"
    SENT = "SENT"
    MISSED = "MISSED"
    CANCELLED = "CANCELLED"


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


@dataclass(frozen=True)
class TokenUsage:
    """답변 하나의 토큰 사용량 (POL-48, KAN-46 spec 3.1). 연습 모드는 모두 0."""

    input_tokens: int = 0  # 캐시 밖 입력
    output_tokens: int = 0  # 생각 포함 출력
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_tokens + other.cache_read_tokens,
            self.cache_write_tokens + other.cache_write_tokens,
        )


@dataclass
class Message:
    id: str
    conversation_id: str
    user_id: str
    role: Role
    content: str
    seq: int
    created_at: datetime
    usage: TokenUsage | None = None  # 비서 답변만 값, user·notice는 None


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
    # 알림 칸 4개 (POL-50·52, KAN-47 spec 3.1). remind_at이 None ⇔ reminder_state가 None.
    # 넷은 한 덩어리로 바뀌고 저장된다(spec 4.5, SQ-1).
    remind_at: datetime | None = None  # UTC, 초·마이크로초 0
    reminder_state: ReminderState | None = None
    reminder_conversation_id: str | None = None  # 메시지를 남길 대화. API로 정하면 None
    reminder_fired_at: datetime | None = None  # SENT·MISSED가 된 시각 (UTC)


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
