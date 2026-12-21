"""HTTP 요청·응답 스키마 (spec 4장)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr, field_serializer

from app.application import call_rules
from app.application.activity_query import ActivityItem
from app.application.approval_service import DecisionResult, choices_for, kind_of
from app.application.briefing_service import Briefing, BriefingGroup, Upcoming
from app.application.call_service import CallDetail, CallPage, CallView
from app.application.ideas import Idea
from app.application.morning_brief_service import format_brief_time
from app.application.push_service import PushStatus
from app.application.reminder_service import ReminderOverview, is_late
from app.domain.models import (
    Approval,
    Call,
    CallLine,
    CallMode,
    Conversation,
    Message,
    MorningBrief,
    PushSubscription,
    Repeat,
    Role,
    Todo,
)


def _iso_utc(value: datetime) -> str:
    # 어떤 시간대로 들어와도 UTC로 바꿔 Z로 준다 (POL-18, R-9).
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CreateConversationIn(BaseModel):
    title: str | None = None


class SendMessageIn(BaseModel):
    content: str


class UpdateTodoIn(BaseModel):
    # 보낸 키는 model_fields_set으로 구분한다 (KAN-13 spec 5장).
    title: str | None = None
    due_date: str | None = None
    # 알림 시각 (KAN-47 spec 5.2). null이면 끄기. remind_in_minutes는 API에 없다(무시)
    remind_at: str | None = None


class ConversationOut(_Out):
    id: str
    title: str
    created_at: datetime
    last_message_at: datetime

    @field_serializer("created_at", "last_message_at")
    def _ser(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, c: Conversation) -> ConversationOut:
        return cls.model_validate(c)


class ConversationPageOut(BaseModel):
    items: list[ConversationOut]
    next_offset: int | None


class MessageOut(_Out):
    id: str
    role: str  # user, assistant, notice (KAN-36 spec 5.3)
    content: str
    created_at: datetime
    ai_generated: bool  # 비서(LLM)가 쓴 메시지만 true (POL-46, KAN-42 spec 4.1)

    @field_serializer("created_at")
    def _ser(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, m: Message) -> MessageOut:
        return cls(
            id=m.id,
            role=m.role.value,
            content=m.content,
            created_at=m.created_at,
            ai_generated=m.role is Role.ASSISTANT,
        )


class MessageListOut(BaseModel):
    items: list[MessageOut]


class SendMessageOut(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut


class ShareOut(BaseModel):
    label: str
    value: str


class CallCardOut(BaseModel):
    """통화 승인의 `call` 칸 (KAN-56 spec 5.1). 본인 목록에만 실린다 (POL-62)."""

    id: str
    practice: bool
    phone_number: str
    callee_name: str
    purpose: str
    task: str
    share: list[ShareOut]
    caller_name: str | None
    opening: str
    expected_minutes: int
    estimated_cost_won: int
    status: str

    @classmethod
    def of(cls, v: CallView) -> CallCardOut:
        return cls(
            id=v.id,
            practice=v.practice,
            phone_number=v.phone_number,
            callee_name=v.callee_name,
            purpose=v.purpose.value,
            task=v.task,
            share=[ShareOut(label=i.label, value=i.value) for i in v.share],
            caller_name=v.caller_name,
            opening=v.opening,
            expected_minutes=v.expected_minutes,
            estimated_cost_won=v.estimated_cost_won,
            status=v.status.value,
        )


class ApprovalOut(BaseModel):
    """승인 요청 (KAN-36 spec 5.1, KAN-56 spec 5.1). 도구 입력은 넣지 않는다 (W-7).

    `kind`가 `CALL`이면 `choices`는 `ONCE`·`DENY`이고 `call`에 통화 칸이 있다.
    """

    id: str
    conversation_id: str
    tool_name: str
    target_title: str | None
    status: str
    created_at: datetime
    expires_at: datetime
    kind: str
    choices: list[str]
    call: CallCardOut | None

    @field_serializer("created_at", "expires_at")
    def _ser(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, a: Approval, call: CallView | None = None) -> ApprovalOut:
        kind = kind_of(a)
        return cls(
            id=a.id,
            conversation_id=a.conversation_id,
            tool_name=a.tool_name,
            target_title=a.target_title,
            status=a.status.value,
            created_at=a.created_at,
            expires_at=a.expires_at,
            kind=kind,
            choices=list(choices_for(a)),
            call=CallCardOut.of(call) if kind == "CALL" and call is not None else None,
        )


class CallItemOut(BaseModel):
    """통화 기록 목록 한 줄 (KAN-56 spec 5.3). 번호·용건·받아쓰기·요약은 넣지 않는다 (W-10)."""

    id: str
    practice: bool
    status: str
    end_reason: str | None
    callee_name: str
    purpose: str
    placed_at: datetime | None
    ended_at: datetime | None
    conversation_id: str
    content_deleted: bool

    @field_serializer("placed_at", "ended_at")
    def _ser(self, v: datetime | None) -> str | None:
        return None if v is None else _iso_utc(v)

    @classmethod
    def of(cls, c: Call) -> CallItemOut:
        return cls(
            id=c.id,
            practice=c.mode is CallMode.PRACTICE,
            status=c.status.value,
            end_reason=c.end_reason.value if c.end_reason else None,
            callee_name=c.callee_name,
            purpose=c.purpose.value,
            placed_at=c.placed_at,
            ended_at=c.ended_at,
            conversation_id=c.conversation_id,
            content_deleted=c.content_deleted_at is not None,
        )


class CallPageOut(BaseModel):
    items: list[CallItemOut]
    next_cursor: str | None

    @classmethod
    def of(cls, page: CallPage) -> CallPageOut:
        return cls(items=[CallItemOut.of(c) for c in page.items], next_cursor=page.next_cursor)


class CallLineOut(BaseModel):
    seq: int
    speaker: str
    text: str
    at: datetime

    @field_serializer("at")
    def _ser(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, line: CallLine) -> CallLineOut:
        return cls(seq=line.seq, speaker=line.speaker.value, text=line.text, at=line.at)


class CallDetailOut(BaseModel):
    """통화 한 건 (KAN-56 spec 5.4). 본인 것만, 볼 때마다 열람 기록이 남는다 (POL-62)."""

    id: str
    practice: bool
    status: str
    end_reason: str | None
    phone_number: str
    callee_name: str
    purpose: str
    task: str
    share: list[ShareOut]
    caller_name: str | None
    expected_minutes: int
    placed_at: datetime | None
    started_at: datetime | None
    taken_over_at: datetime | None
    ended_at: datetime | None
    lines: list[CallLineOut]
    last_seq: int
    summary: str | None
    content_deleted: bool
    conversation_id: str
    opening: str
    estimated_cost_won: int

    @field_serializer("placed_at", "started_at", "taken_over_at", "ended_at")
    def _ser(self, v: datetime | None) -> str | None:
        return None if v is None else _iso_utc(v)

    @classmethod
    def of(cls, d: CallDetail) -> CallDetailOut:
        c = d.call
        deleted = c.content_deleted_at is not None
        return cls(
            id=c.id,
            practice=c.mode is CallMode.PRACTICE,
            status=c.status.value,
            end_reason=c.end_reason.value if c.end_reason else None,
            phone_number=call_rules.format_number(c.callee_number),
            callee_name=c.callee_name,
            purpose=c.purpose.value,
            task=c.task,
            share=[] if deleted else [ShareOut(label=i.label, value=i.value) for i in c.share],
            caller_name=c.caller_name,
            expected_minutes=c.expected_minutes,
            placed_at=c.placed_at,
            started_at=c.started_at,
            taken_over_at=c.taken_over_at,
            ended_at=c.ended_at,
            lines=[] if deleted else [CallLineOut.of(x) for x in d.lines],
            last_seq=d.last_seq,
            summary=None if deleted else c.summary,
            content_deleted=deleted,
            conversation_id=c.conversation_id,
            opening=d.opening,
            estimated_cost_won=d.estimated_cost_won,
        )


class ActivityOut(BaseModel):
    """활동 기록 한 줄 (KAN-42 spec 3.2). 내부 칸(state, request_id, seq, 대상 id)은 넣지 않는다."""

    id: str
    conversation_id: str
    tool_name: str
    risk: str | None
    decision: str
    target_title: str | None
    result_code: str
    outcome: str
    attempted_at: datetime

    @field_serializer("attempted_at")
    def _ser(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, item: ActivityItem) -> ActivityOut:
        v = item.view
        return cls(
            id=v.id,
            conversation_id=v.conversation_id,
            tool_name=v.tool_name,
            risk=v.risk,
            decision=v.decision,
            target_title=v.target_title,
            result_code=v.result_code,
            outcome=item.outcome,
            attempted_at=v.attempted_at,
        )


class ActivityPageOut(BaseModel):
    items: list[ActivityOut]
    next_cursor: str | None


class ApprovalListOut(BaseModel):
    items: list[ApprovalOut]


class DecidedApprovalOut(ApprovalOut):
    scope: str | None
    decided_at: datetime | None
    result_code: str | None

    @field_serializer("decided_at")
    def _ser_decided(self, v: datetime | None) -> str | None:
        return None if v is None else _iso_utc(v)

    @classmethod
    def of(cls, a: Approval, call: CallView | None = None) -> DecidedApprovalOut:
        return cls(
            **dict(ApprovalOut.of(a, call)),
            scope=a.scope.value if a.scope else None,
            decided_at=a.decided_at,
            result_code=a.result_code,
        )


class DecisionIn(BaseModel):
    # 값 검사는 서비스가 한다(없음·다른 값 모두 INVALID_REQUEST). 모르는 필드는 무시한다.
    choice: str | None = None


class DecisionOut(BaseModel):
    approval: DecidedApprovalOut
    notice_message: MessageOut

    @classmethod
    def of(cls, r: DecisionResult, call: CallView | None = None) -> DecisionOut:
        return cls(
            approval=DecidedApprovalOut.of(r.approval, call),
            notice_message=MessageOut.of(r.notice_message),
        )


class RepeatOut(BaseModel):
    kind: str
    weekdays: list[str]  # DAILY는 빈 배열 (KAN-28 spec 5장)

    @classmethod
    def of(cls, r: Repeat | None) -> RepeatOut | None:
        if r is None:
            return None
        return cls(kind=r.kind.value, weekdays=[d.value for d in r.weekdays])


class TodoOut(_Out):
    id: str
    title: str
    status: str
    due_date: date | None
    created_at: datetime
    completed_at: datetime | None
    repeat: RepeatOut | None = None  # 반복 규칙 (KAN-28 spec 5장), 없으면 null
    remind_at: datetime | None = None  # 알림 시각 UTC Z (KAN-47 spec 5.1)
    reminder_state: str | None = None  # SCHEDULED, SENT, MISSED, CANCELLED

    @field_serializer("created_at")
    def _ser_created(self, v: datetime) -> str:
        return _iso_utc(v)

    @field_serializer("completed_at", "remind_at")
    def _ser_optional(self, v: datetime | None) -> str | None:
        return _iso_utc(v) if v else None

    @classmethod
    def of(cls, t: Todo) -> TodoOut:
        return cls(
            id=t.id,
            title=t.title,
            status=t.status.value,
            due_date=t.due_date,
            created_at=t.created_at,
            completed_at=t.completed_at,
            repeat=RepeatOut.of(t.repeat),
            remind_at=t.remind_at,
            reminder_state=t.reminder_state.value if t.reminder_state else None,
        )


class TodoListOut(BaseModel):
    items: list[TodoOut]


class BriefingGroupOut(BaseModel):
    count: int
    items: list[TodoOut]
    more: int

    @classmethod
    def of(cls, g: BriefingGroup) -> BriefingGroupOut:
        return cls(count=g.count, items=[TodoOut.of(t) for t in g.items], more=g.more)


class BriefingRestOut(BaseModel):
    count: int


class BriefingOut(BaseModel):
    """get_briefing 도구 결과와 같은 형식 (KAN-28 spec 4.3, 5장)."""

    today: date
    overdue: BriefingGroupOut
    due_today: BriefingGroupOut
    rest: BriefingRestOut

    @classmethod
    def of(cls, b: Briefing) -> BriefingOut:
        return cls(
            today=b.today,
            overdue=BriefingGroupOut.of(b.overdue),
            due_today=BriefingGroupOut.of(b.due_today),
            rest=BriefingRestOut(count=b.rest_count),
        )


class UpcomingOut(BaseModel):
    """대화 없는 API라 결과 상한·truncated·total이 없다 (KAN-28 spec 5장, W-7)."""

    today: date
    until: date
    items: list[TodoOut]

    @classmethod
    def of(cls, u: Upcoming) -> UpcomingOut:
        return cls(today=u.today, until=u.until, items=[TodoOut.of(t) for t in u.items])


class IdeaOut(BaseModel):
    """해볼 만한 일 하나 (KAN-47 spec 5.4). 7.4 표의 고정 문장."""

    id: str
    title: str
    prompt: str

    @classmethod
    def of(cls, i: Idea) -> IdeaOut:
        return cls(id=i.id, title=i.title, prompt=i.prompt)


class IdeaListOut(BaseModel):
    items: list[IdeaOut]  # 언제나 정확히 3개, 7장의 순서


class ReminderOut(_Out):
    """다가오는 알림·보낸 알림 한 줄 (KAN-47 spec 5.3)."""

    todo_id: str
    title: str
    remind_at: datetime
    state: str
    conversation_id: str | None
    fired_at: datetime | None
    late: bool

    @field_serializer("remind_at", "fired_at")
    def _ser_time(self, v: datetime | None) -> str | None:
        return _iso_utc(v) if v else None

    @classmethod
    def of(cls, t: Todo) -> ReminderOut:
        assert t.remind_at is not None and t.reminder_state is not None
        return cls(
            todo_id=t.id,
            title=t.title,
            remind_at=t.remind_at,
            state=t.reminder_state.value,
            conversation_id=t.reminder_conversation_id,
            fired_at=t.reminder_fired_at,
            late=is_late(t),
        )


class RemindersOut(BaseModel):
    now: datetime
    upcoming: list[ReminderOut]
    fired: list[ReminderOut]

    @field_serializer("now")
    def _ser_now(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, o: ReminderOverview) -> RemindersOut:
        return cls(
            now=o.now,
            upcoming=[ReminderOut.of(t) for t in o.upcoming],
            fired=[ReminderOut.of(t) for t in o.fired],
        )


class PushKeysIn(BaseModel):
    p256dh: str
    auth: str


class PushSubscriptionIn(BaseModel):
    """브라우저 `PushSubscription.toJSON()` 그대로 (KAN-54 spec 4.2).

    모르는 칸(`expirationTime` 등)은 무시한다.
    """

    endpoint: str
    keys: PushKeysIn


class PushSubscriptionOut(BaseModel):
    """등록 id와 처음 등록한 시각만. 브라우저 주소와 키는 내보내지 않는다 (W-23)."""

    id: str
    created_at: datetime

    @field_serializer("created_at")
    def _ser(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, s: PushSubscription) -> PushSubscriptionOut:
        return cls(id=s.id, created_at=s.created_at)


class PushStatusOut(BaseModel):
    available: bool
    public_key: str | None
    subscriptions: list[PushSubscriptionOut]

    @classmethod
    def of(cls, s: PushStatus) -> PushStatusOut:
        return cls(
            available=s.available,
            public_key=s.public_key,
            subscriptions=[PushSubscriptionOut.of(x) for x in s.subscriptions],
        )


class MorningBriefIn(BaseModel):
    """`PUT /v1/morning-brief` (KAN-54 spec 4.4). `time`은 생략·null이면 지금 값 그대로(W-18)."""

    enabled: StrictBool
    time: StrictStr | None = None


class MorningBriefOut(BaseModel):
    enabled: bool
    time: str  # "HH:MM", 한국 시간

    @classmethod
    def of(cls, b: MorningBrief) -> MorningBriefOut:
        return cls(enabled=b.enabled, time=format_brief_time(b.minute))


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorOut(BaseModel):
    error: ErrorBody
