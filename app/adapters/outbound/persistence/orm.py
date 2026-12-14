"""SQLAlchemy ORM 테이블 (spec 8장)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text, TypeDecorator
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
