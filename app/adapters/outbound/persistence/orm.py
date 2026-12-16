"""SQLAlchemy ORM 테이블 (spec 8장)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    false,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class UtcDateTime(TypeDecorator[datetime]):
    """SQLite는 tz를 버리므로 UTC로 저장하고 tz-aware로 되돌린다."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetime is not allowed")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: object) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    pass


class ConversationRow(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    last_message_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)

    __table_args__ = (Index("ix_conversations_user_last", "user_id", "last_message_at"),)


class MessageRow(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    # 비서 답변의 사용량 (KAN-46 spec 3.2, 0006). 나머지 행은 NULL
    usage_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usage_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usage_cache_read_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    usage_cache_write_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        Index("ux_messages_conversation_seq", "conversation_id", "seq", unique=True),
        Index("ix_messages_user_role_created", "user_id", "role", "created_at"),
    )


class TodoRow(Base):
    __tablename__ = "todos"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # 반복 규칙 (KAN-28 spec 7장, 0004_todo_repeat_rule): NULL, "DAILY", "WEEKLY:MON,THU"
    repeat_rule: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # 알림 칸 (KAN-47 spec 9.1, 0007_todo_reminder). 대화 FK 없음(KAN-23 W-7)
    remind_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    reminder_state: Mapped[str | None] = mapped_column(String(10), nullable=True)
    reminder_conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reminder_fired_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    __table_args__ = (
        Index("ix_todos_user_status_created", "user_id", "status", "created_at"),
        Index("ix_todos_reminder_due", "reminder_state", "remind_at"),
        # 사용자별 알림 목록 (KAN-55 spec 5.5·8.1, 0009_todo_user_reminder_index)
        Index("ix_todos_user_reminder", "user_id", "reminder_state"),
    )


class SendLeaseRow(Base):
    """사용자별 전송 표시 (KAN-23 spec 4.2, 0002_send_leases)."""

    __tablename__ = "send_leases"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    lease_id: Mapped[str] = mapped_column(String(36), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class ActivityRecordRow(Base):
    """도구 활동 기록 (KAN-23 spec 5.3, POL-38, 0003_activity_records).

    대화 FK는 없다(W-7): 대화가 지워지는 기능이 생겨도 기록은 남는다.
    """

    __tablename__ = "activity_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    risk: Mapped[str | None] = mapped_column(String(16), nullable=True)
    decision: Mapped[str] = mapped_column(String(8), nullable=False)
    target_todo_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    result_code: Mapped[str] = mapped_column(String(32), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    finalized_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)

    __table_args__ = (Index("ix_activity_user_attempted", "user_id", "attempted_at"),)


class ApprovalRequestRow(Base):
    """승인 요청 (KAN-36 spec 3.2, POL-42·43, 0005_approval_requests).

    대화 FK는 없다(활동 기록과 같은 이유, KAN-23 W-7). `tool_input`은 JSON 문자열이다.
    """

    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    activity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_input: Mapped[str] = mapped_column(Text, nullable=False)
    target_todo_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    target_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    scope: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    result_code: Mapped[str | None] = mapped_column(String(32), nullable=True)

    __table_args__ = (
        Index("ix_approvals_user_status_created", "user_id", "status", "created_at"),
        Index("ix_approvals_user_conv_tool", "user_id", "conversation_id", "tool_name"),
        Index("ux_approvals_activity", "activity_id", unique=True),
    )


# 진행 중 통화 상태 (KAN-56 spec 3.2). 한 사용자에 한 통만 (POL-55, ux_calls_user_active)
ACTIVE_CALL_WHERE = text("status IN ('DIALING', 'IN_PROGRESS', 'TAKEN_OVER')")


class CallRow(Base):
    """통화 (KAN-56 spec 10.1, POL-55·62, 0008_calls). 상대 번호는 이 테이블에만 둔다.

    대화 FK는 없다(승인 요청과 같은 이유). `share`는 `[{"label", "value"}]` JSON 문자열이다.
    """

    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    approval_id: Mapped[str] = mapped_column(String(36), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    callee_number: Mapped[str] = mapped_column(String(20), nullable=False)
    callee_name: Mapped[str] = mapped_column(String(50), nullable=False)
    task: Mapped[str] = mapped_column(String(200), nullable=False)
    share: Mapped[str] = mapped_column(Text, nullable=False, server_default="[]")
    caller_name: Mapped[str | None] = mapped_column(String(20), nullable=True)
    expected_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    event_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    placed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    taken_over_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    content_deleted_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    end_reason: Mapped[str | None] = mapped_column(String(24), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_message_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    __table_args__ = (
        Index("ux_calls_approval", "approval_id", unique=True),  # 승인 요청 하나에 통화 하나
        Index("ix_calls_user_placed", "user_id", "placed_at"),
        Index("ix_calls_status_ended", "status", "ended_at"),
        Index(
            "ux_calls_user_active",
            "user_id",
            unique=True,
            sqlite_where=ACTIVE_CALL_WHERE,
            postgresql_where=ACTIVE_CALL_WHERE,
        ),
    )


class CallLineRow(Base):
    """받아쓰기 한 줄 (KAN-56 spec 3.1·10.1, 0011_call_lines). 줄 번호는 통화 안에서 1부터."""

    __tablename__ = "call_lines"

    call_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("calls.id", ondelete="CASCADE"), primary_key=True
    )
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    speaker: Mapped[str] = mapped_column(String(8), nullable=False)
    text: Mapped[str] = mapped_column(String(500), nullable=False)
    at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    needs_user_check: Mapped[str | None] = mapped_column(String(200), nullable=True)


class CallAccessLogRow(Base):
    """통화 기록 열람 한 번 (KAN-56 spec 5.4·10.1, POL-62, 0013_call_access_logs).

    통화 FK는 없다: 통화 행이 지워져도 남는다. 이번 스프린트에는 지우지 않는다(20.2 제안 2).
    """

    __tablename__ = "call_access_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    call_id: Mapped[str] = mapped_column(String(36), nullable=False)
    viewed_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)

    __table_args__ = (Index("ix_call_access_logs_call_viewed", "call_id", "viewed_at"),)


class PushSubscriptionRow(Base):
    """브라우저 푸시 등록 (KAN-54 spec 9.1, POL-66, 0010_push_subscriptions).

    `endpoint`는 모든 사용자에서 하나다(W-2, `ux_push_endpoint`). 대화·사용자 FK는 없다.
    """

    __tablename__ = "push_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(2048), nullable=False)
    p256dh: Mapped[str] = mapped_column(String(100), nullable=False)
    auth: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)

    __table_args__ = (
        Index("ux_push_endpoint", "endpoint", unique=True),
        Index("ix_push_user_created", "user_id", "created_at"),
    )


class MorningBriefRow(Base):
    """아침 브리핑 설정, 사용자당 한 줄 (KAN-54 spec 9.1, POL-67, 0012_morning_brief_settings).

    `last_date`는 한국 날짜, `last_result`는 `BriefResult` 글자. 줄이 없으면 꺼짐·08:00이다.
    """

    __tablename__ = "morning_brief_settings"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    minute: Mapped[int] = mapped_column(Integer, nullable=False, server_default="480")
    last_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_result: Mapped[str | None] = mapped_column(String(10), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)

    __table_args__ = (Index("ix_morning_brief_due", "enabled", "minute"),)
