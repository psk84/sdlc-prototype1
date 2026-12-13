"""도메인 모델 (spec 3장). 프레임워크에 의존하지 않는다."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

DEFAULT_CONVERSATION_TITLE = "새 대화"
TITLE_MAX = 100
MESSAGE_MAX = 4000
TODO_TITLE_MAX = 200


class Role(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class TodoStatus(StrEnum):
    OPEN = "OPEN"
    DONE = "DONE"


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
