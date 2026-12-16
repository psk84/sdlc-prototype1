"""도메인 모델 (spec 3장). 프레임워크에 의존하지 않는다."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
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


# ---- 통화 (KAN-56 spec 3장, POL-55~65) ----


class CallMode(StrEnum):
    PRACTICE = "PRACTICE"  # 이번엔 늘 연습 통화 (POL-65)


class CallStatus(StrEnum):
    """통화 상태 (KAN-56 spec 3.2)."""

    REQUESTED = "REQUESTED"
    DENIED = "DENIED"
    BLOCKED = "BLOCKED"
    DIALING = "DIALING"
    IN_PROGRESS = "IN_PROGRESS"
    TAKEN_OVER = "TAKEN_OVER"
    ENDED = "ENDED"


# 한 통 규칙(POL-55)에 세는 진행 중 상태. 하루 5통은 placed_at으로 센다 (spec 3.2 표)
ACTIVE_CALL_STATUSES = frozenset(
    {CallStatus.DIALING, CallStatus.IN_PROGRESS, CallStatus.TAKEN_OVER}
)


class CallPurpose(StrEnum):
    """허용 용도 (POL-59): 문의, 예약·예약 변경, 확인."""

    INQUIRY = "INQUIRY"
    RESERVATION = "RESERVATION"
    CONFIRMATION = "CONFIRMATION"


class CallEndReason(StrEnum):
    COMPLETED = "COMPLETED"
    CALLEE_DECLINED_AI = "CALLEE_DECLINED_AI"
    TIME_LIMIT = "TIME_LIMIT"
    HUNG_UP = "HUNG_UP"
    PLACE_FAILED = "PLACE_FAILED"
    DIAL_TIMEOUT = "DIAL_TIMEOUT"
    POLICY_STOP = "POLICY_STOP"
    DISABLED = "DISABLED"
    ADAPTER_ERROR = "ADAPTER_ERROR"


class CallSpeaker(StrEnum):
    AI = "AI"
    CALLEE = "CALLEE"
    SYSTEM = "SYSTEM"


@dataclass(frozen=True)
class ShareItem:
    """상대에게 말해도 되는 정보 하나 (POL-58)."""

    label: str
    value: str


@dataclass
class Call:
    """통화 한 건 (spec 3.1). 상대 번호는 이 칸(callee_number)에만 둔다 (POL-62)."""

    id: str
    user_id: str
    conversation_id: str
    approval_id: str
    mode: CallMode
    status: CallStatus
    purpose: CallPurpose
    callee_number: str  # 정리된 번호, 숫자만 (spec 3.3)
    callee_name: str
    task: str
    share: tuple[ShareItem, ...]
    caller_name: str | None  # 없으면 "고객님" (Q-38)
    expected_minutes: int
    created_at: datetime
    provider_ref: str | None = None
    event_seq: int = 0
    placed_at: datetime | None = None  # 하루 5통은 이 칸으로 센다
    started_at: datetime | None = None
    taken_over_at: datetime | None = None
    ended_at: datetime | None = None
    end_reason: CallEndReason | None = None
    summary: str | None = None
    summary_message_id: str | None = None
    content_deleted_at: datetime | None = None

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_CALL_STATUSES


@dataclass(frozen=True)
class CallLine:
    """받아쓰기 한 줄 (spec 3.1)."""

    call_id: str
    seq: int  # 1부터
    speaker: CallSpeaker
    text: str  # 최대 500자
    at: datetime
    needs_user_check: str | None = None


# 사용자당 푸시 등록 상한 (POL-66, KAN-54 spec 3.1). 넘으면 가장 오래된 것부터 지운다
PUSH_MAX_PER_USER = 5


@dataclass(frozen=True)
class PushSubscription:
    """브라우저 푸시 등록 (KAN-54 spec 3.1). `endpoint`·키는 응답과 로그에 내보내지 않는다(W-23).

    `p256dh`·`auth`는 끝 `=` 없는 base64url이다. "가장 오래된"은 `created_at`, 같으면 `id` 순.
    """

    id: str
    user_id: str
    endpoint: str
    p256dh: str
    auth: str
    created_at: datetime


# 아침 브리핑 시각 (POL-67, Q-40, KAN-54 spec 3.3): 한국 시간 하루의 분.
# POL 값이라 환경 변수로 두지 않는다
BRIEF_MINUTE_MIN = 300  # 05:00
BRIEF_MINUTE_MAX = 660  # 11:00
BRIEF_MINUTE_STEP = 30
BRIEF_MINUTE_DEFAULT = 480  # 08:00
BRIEF_LATE_LIMIT = timedelta(hours=3)  # 정한 시각보다 이만큼 넘게 늦으면 그날은 건너뛴다 (AC25-6)


class BriefResult(StrEnum):
    """그날 아침 브리핑을 어떻게 처리했나 (KAN-54 spec 3.3)."""

    SENT = "SENT"
    EMPTY = "EMPTY"  # OPEN 할 일이 없어 건너뜀 (W-11)
    LATE = "LATE"  # 3시간 넘게 늦어 건너뜀 (AC25-6)
    SET_AFTER = "SET_AFTER"  # 켜거나 바꾼 때 이미 지난 시각이라 다음 날부터 (W-10)


@dataclass(frozen=True)
class MorningBrief:
    """사용자당 한 줄의 아침 브리핑 설정 (KAN-54 spec 3.3). 줄이 없으면 꺼짐·08:00.

    `last_date`는 그날(한국 날짜)을 처리했으면 그 날짜로, 하루 한 번의 기준이다.
    """

    user_id: str
    enabled: bool = False
    minute: int = BRIEF_MINUTE_DEFAULT
    last_date: date | None = None
    last_result: BriefResult | None = None
