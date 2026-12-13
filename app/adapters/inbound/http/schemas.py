"""HTTP 요청·응답 스키마 (spec 4장)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, field_serializer

from app.domain.models import Conversation, Message, Todo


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
    role: str
    content: str
    created_at: datetime

    @field_serializer("created_at")
    def _ser(self, v: datetime) -> str:
        return _iso_utc(v)

    @classmethod
    def of(cls, m: Message) -> MessageOut:
        return cls(id=m.id, role=m.role.value, content=m.content, created_at=m.created_at)


class MessageListOut(BaseModel):
    items: list[MessageOut]


class SendMessageOut(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut


class TodoOut(_Out):
    id: str
    title: str
    status: str
    due_date: date | None
    created_at: datetime
    completed_at: datetime | None

    @field_serializer("created_at")
    def _ser_created(self, v: datetime) -> str:
        return _iso_utc(v)

    @field_serializer("completed_at")
    def _ser_completed(self, v: datetime | None) -> str | None:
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
        )


class TodoListOut(BaseModel):
    items: list[TodoOut]


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorOut(BaseModel):
    error: ErrorBody
