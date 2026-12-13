"""비서 루프 (KAN-23 spec 4.3, H-11).

LLM ↔ 도구 왕복을 돈다. 트랜잭션을 열지 않는다. 도구는 `ctx.uow`로 실행한다.
마감(LLM_TIMEOUT_SECONDS)·왕복 제한(5번)·빈 답변 처리는 KAN-4 spec 5장 그대로다.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Protocol

from app.application.ports import LlmMessage, LlmPort, ToolCall, ToolSpec, UnitOfWork
from app.domain.errors import LlmUnavailableError

if TYPE_CHECKING:
    from app.application.harness.activity import ActivityLog

MAX_TOOL_ROUNDS = 5


@dataclass
class ToolContext:
    user_id: str
    conversation_id: str
    uow: UnitOfWork  # 루프에서는 StagedUnitOfWork
    today: date
    # 요청 하나의 활동 기록 (KAN-23 spec 5.3). 없으면 기록하지 않는다(도구 단위 테스트).
    activity: ActivityLog | None = None


@dataclass
class LoopResult:
    reply: str
    rounds: int


class ToolExecutor(Protocol):
    def specs(self) -> list[ToolSpec]:
        """LLM에 넘길 도구 목록."""
        ...

    def execute(self, call: ToolCall, ctx: ToolContext) -> str:
        """도구 결과를 JSON 문자열로 돌려준다."""
        ...


class HarnessLoop:
    def __init__(
        self,
        llm: LlmPort,
        executor: ToolExecutor,
        timeout_s: float,
        max_rounds: int = MAX_TOOL_ROUNDS,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._llm = llm
        self._executor = executor
        self._timeout_s = timeout_s
        self._max_rounds = max_rounds
        self._monotonic = monotonic

    def run(self, system: str, messages: list[LlmMessage], ctx: ToolContext) -> LoopResult:
        specs = self._executor.specs()
        deadline = self._monotonic() + self._timeout_s
        rounds = 0
        while True:
            remaining = deadline - self._monotonic()
            if remaining <= 0:
                raise LlmUnavailableError()
            rounds += 1
            response = self._llm.complete(system, messages, specs, remaining)
            if self._monotonic() > deadline:
                raise LlmUnavailableError()
            if not response.tool_calls:
                reply = (response.text or "").strip()
                if not reply:
                    raise LlmUnavailableError()
                return LoopResult(reply, rounds)
            if rounds > self._max_rounds:
                raise LlmUnavailableError()
            messages.append(
                LlmMessage(role="assistant", content=response.text, tool_calls=response.tool_calls)
            )
            for call in response.tool_calls:
                result = self._executor.execute(call, ctx)
                messages.append(LlmMessage(role="tool", content=result, tool_call_id=call.id))
