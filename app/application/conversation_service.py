"""대화 생성, 목록, 메시지 조회 (KAN-5, KAN-6 조회 부분)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.application.ids import new_id
from app.application.ports import Clock, UnitOfWorkFactory
from app.domain.errors import ConversationNotFoundError, InvalidRequestError
from app.domain.models import DEFAULT_CONVERSATION_TITLE, TITLE_MAX, Conversation, Message


@dataclass
class ConversationPage:
    items: Sequence[Conversation]
    next_offset: int | None


class ConversationService:
    def __init__(self, uow_factory: UnitOfWorkFactory, clock: Clock) -> None:
        self._uow = uow_factory
        self._clock = clock

    def create(self, user_id: str, title: str | None) -> Conversation:
        if title is None:
            clean = DEFAULT_CONVERSATION_TITLE
        else:
            clean = title.strip()
            if not clean:
                raise InvalidRequestError("대화 제목이 비어 있어요.")
            if len(clean) > TITLE_MAX:
                raise InvalidRequestError(f"대화 제목은 {TITLE_MAX}자까지 쓸 수 있어요.")
        now = self._clock.now()
        conversation = Conversation(
            id=new_id(), user_id=user_id, title=clean, created_at=now, last_message_at=now
        )
        with self._uow(write=True) as uow:
            uow.conversations.add(conversation)
            uow.commit()
        return conversation

    def list(self, user_id: str, limit: int, offset: int) -> ConversationPage:
        if not 1 <= limit <= 100:
            raise InvalidRequestError("limit은 1에서 100 사이여야 해요.")
        if offset < 0:
            raise InvalidRequestError("offset은 0 이상이어야 해요.")
        with self._uow() as uow:
            # 다음 페이지가 있는지 알기 위해 하나 더 읽는다.
            rows = list(uow.conversations.list(user_id, limit + 1, offset))
        has_more = len(rows) > limit
        return ConversationPage(
            items=rows[:limit], next_offset=offset + limit if has_more else None
        )

    def messages(self, user_id: str, conversation_id: str) -> Sequence[Message]:
        with self._uow() as uow:
            if uow.conversations.get(conversation_id, user_id) is None:
                raise ConversationNotFoundError()
            return list(uow.messages.list_all(conversation_id))
