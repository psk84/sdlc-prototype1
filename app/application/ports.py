"""포트 정의 (spec 2장, 6장). 어댑터가 이 인터페이스를 구현한다."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Literal, Protocol

from app.domain.models import (
    Approval,
    BriefResult,
    Call,
    CallEndReason,
    CallLine,
    CallStatus,
    Conversation,
    Message,
    MorningBrief,
    PushSubscription,
    ReminderState,
    Role,
    Todo,
    TodoStatus,
    TokenUsage,
)

if TYPE_CHECKING:
    from app.application.harness.activity import ActivityRecord

# ---- LLM ----


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class SystemPrompt:
    """지시문 두 블록 (KAN-46 spec 3.3, 4.2). stable은 날마다 같아 캐시 표시를 붙인다."""

    stable: str
    context: str  # 오늘 날짜처럼 바뀌는 줄. 캐시 표시 뒤

    def text(self) -> str:
        """가짜 LLM 기록·검사용 한 덩어리."""
        return f"{self.stable}\n{self.context}"


@dataclass
class LlmMessage:
    role: str  # "user" | "assistant" | "tool"
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    # 어댑터가 준 응답 블록(생각 블록 포함). 내용을 모르는 값으로 그대로 되돌려 준다 (AC18-6)
    provider_content: tuple[Any, ...] | None = None


@dataclass
class LlmResponse:
    text: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    refused: bool = False  # 모델이 거절함 (stop_reason == "refusal", POL-47)
    usage: TokenUsage = field(default_factory=TokenUsage)
    provider_content: tuple[Any, ...] | None = None


@dataclass(frozen=True)
class LlmDelta:
    """답변 글자 조각 (KAN-50 spec 3.3). restart: 다시 시도로 이 호출의 앞 글자가 무효."""

    kind: Literal["text", "restart"]
    text: str = ""


class LlmPort(Protocol):
    def complete(
        self,
        system: SystemPrompt,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
    ) -> LlmResponse:
        """실패하면 LlmUnavailableError를 던진다."""
        ...

    def stream(
        self,
        system: SystemPrompt,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
        on_delta: Callable[[LlmDelta], None],
    ) -> LlmResponse:
        """complete와 같은 결과. 그동안 답변 답 글자 조각만 on_delta로 알린다."""
        ...


# ---- 진행 상태 (KAN-50 spec 5.3, DS-2) ----


class ProgressPhase(StrEnum):
    THINKING = "thinking"  # LLM 호출을 시작할 때, 다시 시도할 때
    READING = "reading"  # READ 도구 실행
    WRITING = "writing"  # WRITE·IRREVERSIBLE 도구를 ALLOW·GRANTED로 실행
    APPROVAL = "approval"  # 판단 ASK: 승인 요청 만들기
    ANSWERING = "answering"  # 한 LLM 호출의 첫 답변 글자 바로 앞


class ProgressSink(Protocol):
    """구현체는 예외를 내지 않는다(끊긴 뒤에도 조용히 버림). 도구 이름·입력·결과는 받지 않는다."""

    def status(self, phase: ProgressPhase) -> None: ...

    def text(self, delta: str) -> None: ...


# ---- 시계 ----


class Clock(Protocol):
    def now(self) -> datetime:
        """tz-aware UTC 현재 시각."""
        ...


# ---- 통화 (KAN-56 spec 7.1, DS-1) ----


class TelephonyError(Exception):
    """포트 호출 실패. 메시지에 번호·본문을 넣지 않는다."""


@dataclass(frozen=True)
class CallBrief:
    """어댑터에 넘기는 통화 내용. 허용 정보(share)만 담는다 (POL-58)."""

    call_id: str
    number: str
    callee_name: str
    purpose: str
    task: str
    share: tuple[tuple[str, str], ...]  # (label, value)
    opening: str
    max_seconds: int  # 300


@dataclass(frozen=True)
class CallEvent:
    seq: int  # 1부터, 통화 안에서 늘어남
    kind: Literal["line", "ended"]
    at: datetime
    speaker: Literal["AI", "CALLEE", "SYSTEM"] | None = None
    text: str | None = None
    disclosed: tuple[str, ...] = ()  # AI 줄이 말한 share label
    needs_user_check: str | None = None
    end_reason: str | None = None  # kind == "ended"
    outcome: str | None = None  # kind == "ended", 요약 "상대 답"


class TelephonyPort(Protocol):
    """통화 포트 하나 (DS-1). 응용 계층은 이것만 안다. 발신번호는 받지 않는다 (POL-63)."""

    mode: str  # "PRACTICE"

    def estimate_cost_won(self, minutes: int) -> int: ...

    def place(self, brief: CallBrief, now: datetime) -> str:
        """걸기 시작. provider_ref를 돌려준다. 실패는 TelephonyError."""
        ...

    def events(
        self, ref: str, brief: CallBrief, started_at: datetime, after_seq: int, now: datetime
    ) -> list[CallEvent]:
        """after_seq 뒤, at <= now인 사건만 seq 순으로. 같은 입력이면 같은 사건."""
        ...

    def hang_up(self, ref: str, now: datetime) -> None: ...

    def take_over(self, ref: str, now: datetime) -> None: ...


# ---- 웹 푸시 (KAN-54 spec 7.1, DS-4) ----


class PushOutcome(StrEnum):
    SENT = "SENT"  # 푸시 서비스가 받음 (2xx)
    GONE = "GONE"  # 등록 만료·없음 (404, 410) → 등록을 지운다
    FAILED = "FAILED"  # 그 밖 (4xx, 5xx, 시간 초과, 연결 오류) → 남긴다 (W-6)


@dataclass(frozen=True)
class PushTarget:
    """보낼 곳. `subscription_id`는 로그에만 쓴다(주소·키는 로그에 남기지 않음, spec 12장)."""

    subscription_id: str
    endpoint: str
    p256dh: str
    auth: str


@dataclass(frozen=True)
class PushMessage:
    """푸시 글 (spec 5.2·5.3). 이 다섯 칸과 판(`v`) 밖은 싣지 않는다."""

    kind: Literal["reminder", "brief"]
    title: str
    body: str
    conversation_id: str
    tag: str

    def payload(self) -> bytes:
        data = {"v": 1, "kind": self.kind, "title": self.title, "body": self.body}
        data |= {"conversation_id": self.conversation_id, "tag": self.tag}
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


class PushPort(Protocol):
    """푸시 포트 (spec 7.1). 어댑터: 실제 `WebPushSender`, 꺼짐 `DisabledPush`, 가짜 `FakePush`."""

    available: bool  # 보낼 수 있나 (서버에 키가 있고 맞음)
    public_key: str | None  # 화면의 applicationServerKey (base64url). available이 거짓이면 None

    def send(
        self, target: PushTarget, message: PushMessage, ttl_s: int, urgency: str
    ) -> PushOutcome:
        """한 등록으로 한 번 보낸다. 다시 보내지 않는다(W-6)."""
        ...


# ---- 저장소 ----


class ConversationRepository(Protocol):
    def add(self, conversation: Conversation) -> None: ...

    def get(self, conversation_id: str, user_id: str) -> Conversation | None: ...

    def list(self, user_id: str, limit: int, offset: int) -> Sequence[Conversation]: ...

    def touch(self, conversation_id: str, at: datetime) -> None: ...


class SeqConflictError(Exception):
    """메시지 seq 유일 인덱스 위반. 적용 단계가 한 번 다시 한다 (KAN-23 spec 4.4)."""


class MessageRepository(Protocol):
    def add(self, message: Message) -> None:
        """seq가 이미 쓰였으면 SeqConflictError."""
        ...

    def list_all(self, conversation_id: str) -> Sequence[Message]: ...

    def list_recent(
        self, conversation_id: str, limit: int, roles: Sequence[Role] | None = None
    ) -> Sequence[Message]:
        """최근 `limit`개를 seq 오름차순으로. `roles`를 주면 그 역할만 (KAN-36 spec 4.4, SQ-1)."""
        ...

    def next_seq(self, conversation_id: str) -> int: ...

    def replace_content(self, message_id: str, content: str) -> None:
        """메시지 본문만 바꾼다 (KAN-56 spec 6.6, 30일 지난 통화 요약 알림). 없으면 그대로."""
        ...

    def count_user_messages(self, user_id: str, start: datetime, end: datetime) -> int: ...


class TodoRepository(Protocol):
    def add(self, todo: Todo) -> None: ...

    def get(self, todo_id: str, user_id: str) -> Todo | None: ...

    def list(self, user_id: str, status: TodoStatus | None) -> Sequence[Todo]: ...

    def save(self, todo: Todo) -> None: ...

    def delete(self, todo_id: str, user_id: str) -> bool: ...

    def lock_reminder_quota(self, user_id: str) -> None:
        """알림 한도를 세기 전에 그 사용자의 한도 잠금을 잡는다 (KAN-55 spec 5.3.2).

        트랜잭션이 끝나면 풀린다. 할 일 행을 쓰기 전에 부른다.
        """
        ...


class SendLeaseRepository(Protocol):
    """사용자별 전송 표시 (KAN-23 spec 4.1, POL-39)."""

    def acquire(self, user_id: str, lease_id: str, now: datetime, expires_at: datetime) -> bool:
        """표시가 없거나 만료됐으면 잡고 True. 다른 요청이 잡고 있으면 False."""
        ...

    def release(self, user_id: str, lease_id: str) -> None: ...

    def holds(self, user_id: str, lease_id: str, now: datetime) -> bool:
        """이 요청의 표시가 아직 있고 만료 전이면 True (KAN-36 spec 6.2, R-6)."""
        ...

    def active(self, user_id: str, now: datetime) -> bool:
        """그 사용자의 표시가 있고 만료 전이면 True (KAN-47 spec 9.2, W-8)."""
        ...


@dataclass(frozen=True)
class DueReminder:
    """보낼 때가 된 알림 하나 (KAN-47 spec 6.1 ①)."""

    todo_id: str
    user_id: str
    remind_at: datetime
    conversation_id: str | None


class ReminderRepository(Protocol):
    """알림 보내기 (KAN-47 spec 9.2)와 사용자별 알림 목록 (KAN-55 spec 5.5)."""

    def due(self, now: datetime, limit: int) -> Sequence[DueReminder]:
        """`SCHEDULED`·`OPEN`이고 `remind_at <= now`인 알림을 remind_at, id 오름차순으로."""
        ...

    def claim(
        self, todo_id: str, remind_at: datetime, to_state: ReminderState, fired_at: datetime
    ) -> bool:
        """아직 `SCHEDULED`·같은 시각·`OPEN`일 때만 상태와 fired_at을 바꾼다. 바꿨으면 True."""
        ...

    def set_conversation(self, todo_id: str, conversation_id: str) -> None: ...

    def list_for_user(self, user_id: str) -> Sequence[Todo]:
        """알림이 `SCHEDULED`·`SENT`·`MISSED`인 그 사용자의 할 일. created_at, id 오름차순."""
        ...


class ActivityRepository(Protocol):
    """도구 활동 기록 (KAN-23 spec 5.3, POL-38)."""

    def add_many(self, records: Sequence[ActivityRecord]) -> None: ...

    def delete_older_than(self, user_id: str, cutoff: datetime) -> int:
        """그 사용자의 `attempted_at < cutoff` 기록을 지우고 지운 수를 돌려준다."""
        ...


@dataclass(frozen=True)
class ActivityView:
    """활동 기록 한 줄과 연결된 승인 요청 상태 (KAN-42 spec 3.2·4장, 조회 전용)."""

    id: str
    conversation_id: str
    tool_name: str
    risk: str | None
    decision: str
    target_title: str | None
    result_code: str
    state: str
    attempted_at: datetime
    approval_status: str | None = None
    approval_expires_at: datetime | None = None


class ActivityReadRepository(Protocol):
    """활동 기록 조회 (KAN-42 spec 4장, POL-41). 쓰지 않는다."""

    def page(
        self,
        user_id: str,
        since: datetime,
        before: tuple[datetime, str] | None,
        limit: int,
    ) -> Sequence[ActivityView]:
        """`attempted_at >= since`이고 `(attempted_at, id) < before`인 기록을 새것부터 limit개."""
        ...


class ApprovalRepository(Protocol):
    """승인 요청 (KAN-36 spec 3.2, POL-42·43)."""

    def add(self, approval: Approval) -> None: ...

    def get(self, approval_id: str, user_id: str) -> Approval | None: ...

    def save(self, approval: Approval) -> None:
        """상태·범위·결정 시각·결과 코드를 고친다."""
        ...

    def list_pending(self, user_id: str) -> Sequence[Approval]:
        """`PENDING`을 created_at 내림차순, 같으면 id 내림차순."""
        ...

    def expire_due(self, user_id: str, now: datetime) -> int:
        """`PENDING`이면서 `expires_at <= now`인 요청을 `EXPIRED`로 바꾸고 수를 돌려준다."""
        ...

    def count_pending(self, user_id: str, now: datetime) -> int:
        """`expires_at > now`인 `PENDING` 수."""
        ...

    def granted_tools(self, user_id: str, conversation_id: str) -> frozenset[str]:
        """그 대화에서 `ALLOWED` + `CONVERSATION`으로 허용된 도구 이름."""
        ...


class ActiveCallConflictError(Exception):
    """진행 중 통화 유일 색인 위반 (spec 10.1 `ux_calls_user_active`). 승인이 한 번 더 검사한다."""


class CallRepository(Protocol):
    """통화 (KAN-56 spec 10.3). 상대 번호는 이 저장소에만 있다 (POL-62)."""

    def add(self, call: Call) -> None: ...

    def get(self, user_id: str, call_id: str) -> Call | None: ...

    def get_by_approval(self, approval_id: str) -> Call | None: ...

    def active(self, user_id: str) -> Call | None:
        """진행 중(`DIALING`·`IN_PROGRESS`·`TAKEN_OVER`) 통화. 한 사용자에 하나뿐 (POL-55)."""
        ...

    def count_placed(self, user_id: str, start: datetime, end: datetime) -> int:
        """`start <= placed_at < end`인 통화 수 (하루 5통, spec 3.4 순서 7)."""
        ...

    def claim(self, call_id: str, now: datetime) -> bool:
        """`REQUESTED`일 때만 `DIALING`·`placed_at = now`로 (spec 6.1 3-3). 바꿨으면 True.

        다른 통화가 막 진행 중이 되어 한 통 색인에 걸리면 `ActiveCallConflictError`.
        """
        ...

    def block(self, call_id: str) -> bool:
        """`REQUESTED`일 때만 `BLOCKED`로 (승인 때 다시 검사 실패, spec 6.1 3-2)."""
        ...

    def deny(self, call_id: str) -> bool:
        """`REQUESTED`일 때만 `DENIED`로 (spec 6.1의 5)."""
        ...

    def set_placed(self, call_id: str, ref: str, now: datetime) -> None:
        """걸기 성공 (spec 6.2의 3): 표식, `started_at`(처음만), `DIALING`이면 `IN_PROGRESS`."""
        ...

    def end(
        self,
        call_id: str,
        reason: CallEndReason,
        now: datetime,
        from_status: CallStatus | None = None,
    ) -> bool:
        """진행 중(`DIALING`·`IN_PROGRESS`·`TAKEN_OVER`)일 때만 `ENDED`로 (spec 6.4의 1).

        `from_status`를 주면 그 상태일 때만 바꾼다(읽은 상태로 마무리 줄을 고른 끝, 리뷰 10a S-1).
        """
        ...

    def take_over(self, call_id: str, now: datetime) -> bool:
        """`DIALING`·`IN_PROGRESS`일 때만 `TAKEN_OVER`·`taken_over_at = now`로 (spec 6.5)."""
        ...

    def set_summary(self, call_id: str, summary: str, message_id: str) -> None: ...

    def in_progress_all(self, limit: int) -> Sequence[Call]:
        """통화 작업용 (spec 6.3): 사용자와 상관없이 진행 중 통화, 걸기 시작한 순."""
        ...

    def advance_seq(self, call_id: str, old: int, new: int) -> bool:
        """`event_seq = old`이고 `IN_PROGRESS`일 때만 `new`로 (spec 6.3의 6, 10.4 #5)."""
        ...

    def next_line_seq(self, call_id: str) -> int: ...

    def add_lines(self, lines: Sequence[CallLine]) -> None: ...

    def lines(self, call_id: str, after_seq: int) -> Sequence[CallLine]:
        """`seq > after_seq`인 줄을 seq 순으로."""
        ...

    def list_placed(
        self, user_id: str, limit: int, before: tuple[datetime, str] | None
    ) -> Sequence[Call]:
        """걸기 시작한 통화(`placed_at` 있음)를 `placed_at`·`id` 내림차순으로 (spec 5.3).

        `before`(`placed_at`, `id`)를 주면 그보다 뒤 순서만.
        """
        ...

    def log_access(self, log_id: str, user_id: str, call_id: str, now: datetime) -> None:
        """열람 기록 한 줄 (spec 5.4, POL-62). 통화 한 건 조회와 같은 트랜잭션에서 쓴다."""
        ...

    def purge_content(self, before: datetime, now: datetime, limit: int) -> Sequence[Call]:
        """`ended_at < before`인 끝난 통화 중 아직 안 지운 것을 `limit`개까지 지운다 (spec 6.6).

        받아쓰기 줄 삭제, `summary = NULL`, `share = []`, `content_deleted_at = now`. 조건부라 다른
        파드가 먼저 지운 통화는 빠진다. 이 호출이 지운 통화(지우기 전 `summary_message_id` 그대로)를
        돌려준다.
        """
        ...

    def delete_unplaced(self, before: datetime, limit: int) -> int:
        """`created_at < before`인 걸지 않은 통화(`REQUESTED`·`DENIED`·`BLOCKED`) 행 삭제 (W-15)."""
        ...


class PushEndpointTakenError(Exception):
    """같은 브라우저 주소를 다른 트랜잭션이 먼저 저장함 (KAN-54 spec 9.3). 롤백 뒤 한 번 다시."""


class PushSubscriptionRepository(Protocol):
    """푸시 등록 (KAN-54 spec 9.3). `endpoint`는 모든 사용자에서 하나다 (W-2)."""

    def by_endpoint(self, endpoint: str) -> PushSubscription | None:
        """모든 사용자에서 찾는다."""
        ...

    def list(self, user_id: str) -> Sequence[PushSubscription]:
        """`created_at`, `id` 오름차순."""
        ...

    def lock_user(self, user_id: str) -> None:
        """그 사용자의 등록 행을 잠근다(PostgreSQL). SQLite는 쓰기 트랜잭션이 이미 잠가 둔다."""
        ...

    def add(self, sub: PushSubscription) -> None:
        """같은 `endpoint`가 이미 있으면 `PushEndpointTakenError`."""
        ...

    def update_keys(self, subscription_id: str, p256dh: str, auth: str) -> None: ...

    def delete(self, subscription_id: str, user_id: str) -> bool:
        """지웠으면 True. 없거나 다른 사용자의 것이면 False."""
        ...

    def trim(self, user_id: str, keep: int, protect: str | None = None) -> int:
        """새것부터 `keep`개를 남기고 나머지를 지운다. 지운 수. `protect` id는 늘 남긴다."""
        ...

    def delete_ids(self, ids: Sequence[str]) -> int:
        """만료 등록 지우기 (spec 5.2). 사용자를 가리지 않는다. 지운 수."""
        ...


@dataclass(frozen=True)
class BriefCandidate:
    """아침 브리핑을 보낼 차례인 사용자 (KAN-54 spec 6.1 ①)."""

    user_id: str
    minute: int


class MorningBriefRepository(Protocol):
    """아침 브리핑 설정, 사용자당 한 줄 (KAN-54 spec 9.3)."""

    def get(self, user_id: str, lock: bool = False) -> MorningBrief | None:
        """`lock`이면 PostgreSQL에서 그 줄을 `FOR UPDATE`로 읽는다(설정 저장 둘이 차례로, 8a R-4).
        SQLite는 쓰기 트랜잭션이 이미 DB 전체를 잠가 두어 아무것도 더 하지 않는다."""
        ...

    def save_settings(self, user_id: str, enabled: bool, minute: int, at: datetime) -> None:
        """없으면 넣고 있으면 `enabled`·`minute`·`updated_at`만 바꾼다.

        `last_*`는 쓰지 않는다(확인 작업이 쓴 값을 덮지 않게, spec 9.4).
        """
        ...

    def candidates(self, today: date, now_minute: int, limit: int) -> Sequence[BriefCandidate]:
        """켜져 있고 시각이 됐고 오늘 아직 처리하지 않은 사용자. `minute`, `user_id` 오름차순."""
        ...

    def claim(self, user_id: str, today: date, minute: int, result: BriefResult) -> bool:
        """그날을 잡는 조건부 갱신 하나(spec 6.1). 켜져 있고 시각이 `minute`이고 오늘 아직 처리하지
        않았을 때만 `last_date`·`last_result`를 쓴다. 바뀐 행이 1이면 True."""
        ...


class UnitOfWork(Protocol):
    conversations: ConversationRepository
    messages: MessageRepository
    todos: TodoRepository
    send_leases: SendLeaseRepository
    activities: ActivityRepository
    approvals: ApprovalRepository
    activity_reads: ActivityReadRepository
    reminders: ReminderRepository
    calls: CallRepository
    push_subscriptions: PushSubscriptionRepository
    morning_briefs: MorningBriefRepository

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(self, *exc: object) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class UnitOfWorkFactory(Protocol):
    def __call__(self, write: bool = False) -> UnitOfWork:
        """write=True: 쓰기 트랜잭션. SQLite에서는 BEGIN IMMEDIATE (KAN-23 spec 4.6)."""
        ...
