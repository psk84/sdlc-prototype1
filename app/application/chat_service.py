"""메시지 전송 흐름 (spec 5.3, KAN-6/7/9).

한 UnitOfWork 안에서 사용량 확인, LLM 호출(도구 포함), 메시지 저장을 하고
중간에 실패하면 할 일 변경까지 모두 되돌린다.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from app.application import system_prompt
from app.application.assistant_tools import AssistantTools, AssistantToolsExecutor
from app.application.harness.loop import MAX_TOOL_ROUNDS, HarnessLoop, ToolContext
from app.application.ids import new_id
from app.application.ports import Clock, LlmMessage, LlmPort, UnitOfWorkFactory
from app.application.time_utils import kst_day_bounds_utc, kst_today
from app.domain.errors import (
    ConversationNotFoundError,
    DailyLimitExceededError,
    InvalidRequestError,
)
from app.domain.models import MESSAGE_MAX, Message, Role

CONTEXT_HISTORY = 19  # 이전 메시지 19개 + 새 메시지 1개 = 20개 (spec 6.1)
__all__ = ["MAX_TOOL_ROUNDS", "ChatResult", "ChatService"]


@dataclass
class ChatResult:
    user_message: Message
    assistant_message: Message
    llm_rounds: int


class ChatService:
    def __init__(
        self,
        uow_factory: UnitOfWorkFactory,
        llm: LlmPort,
        tools: AssistantTools,
        clock: Clock,
        daily_limit: int,
        timeout_s: float,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._uow = uow_factory
        self._clock = clock
        self._daily_limit = daily_limit
        self._loop = HarnessLoop(
            llm, AssistantToolsExecutor(tools), timeout_s, MAX_TOOL_ROUNDS, monotonic
        )

    def send(self, user_id: str, conversation_id: str, content: str) -> ChatResult:
        text = content.strip() if isinstance(content, str) else ""
        if not text:
            raise InvalidRequestError("메시지 내용이 비어 있어요.")
        if len(text) > MESSAGE_MAX:
            raise InvalidRequestError(f"메시지는 {MESSAGE_MAX}자까지 보낼 수 있어요.")

        with self._uow() as uow:
            if uow.conversations.get(conversation_id, user_id) is None:
                raise ConversationNotFoundError()

            now = self._clock.now()
            start, end = kst_day_bounds_utc(now)
            if uow.messages.count_user_messages(user_id, start, end) >= self._daily_limit:
                raise DailyLimitExceededError()

            history = uow.messages.list_recent(conversation_id, CONTEXT_HISTORY)
            llm_messages = [LlmMessage(role=m.role.value, content=m.content) for m in history]
            llm_messages.append(LlmMessage(role="user", content=text))

            today = kst_today(now)
            ctx = ToolContext(user_id, conversation_id, uow, today)
            outcome = self._loop.run(system_prompt.build(today), llm_messages, ctx)
            reply, rounds = outcome.reply, outcome.rounds

            seq = uow.messages.next_seq(conversation_id)
            saved_at = self._clock.now()
            user_message = Message(
                id=new_id(),
                conversation_id=conversation_id,
                user_id=user_id,
                role=Role.USER,
                content=text,
                seq=seq,
                created_at=now,
            )
            assistant_message = Message(
                id=new_id(),
                conversation_id=conversation_id,
                user_id=user_id,
                role=Role.ASSISTANT,
                content=reply,
                seq=seq + 1,
                created_at=saved_at,
            )
            uow.messages.add(user_message)
            uow.messages.add(assistant_message)
            uow.conversations.touch(conversation_id, saved_at)
            uow.commit()

        return ChatResult(user_message, assistant_message, rounds)
