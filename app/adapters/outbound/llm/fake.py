"""FakeLlm (spec 6장). 각본 큐로 응답을 돌려주고 받은 입력을 기록한다.

API 키 없이 로컬 실행과 테스트를 하기 위한 기본 LLM이다.
"""

from __future__ import annotations

import copy
import time
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.application.ports import LlmMessage, LlmResponse, ToolSpec
from app.domain.errors import LlmUnavailableError

DEFAULT_REPLY = "알겠어요."


@dataclass
class FakeStep:
    """각본 한 줄. response, error, delay_s 중 필요한 것만 채운다."""

    response: LlmResponse | None = None
    error: Exception | None = None
    delay_s: float = 0.0


@dataclass
class FakeCall:
    system: str
    messages: list[LlmMessage]
    tools: list[ToolSpec]
    timeout_s: float


@dataclass
class FakeLlm:
    script: deque[FakeStep] = field(default_factory=deque)
    calls: list[FakeCall] = field(default_factory=list)

    def queue(self, *steps: FakeStep | LlmResponse | str) -> None:
        for step in steps:
            if isinstance(step, str):
                step = FakeStep(response=LlmResponse(text=step))
            elif isinstance(step, LlmResponse):
                step = FakeStep(response=step)
            self.script.append(step)

    def extend(self, steps: Iterable[FakeStep]) -> None:
        self.script.extend(steps)

    def complete(
        self,
        system: str,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
    ) -> LlmResponse:
        self.calls.append(FakeCall(system, copy.deepcopy(messages), list(tools), timeout_s))
        if not self.script:
            return LlmResponse(text=DEFAULT_REPLY)
        step = self.script.popleft()
        if step.delay_s:
            if step.delay_s >= timeout_s:
                raise LlmUnavailableError()
            time.sleep(step.delay_s)
        if step.error is not None:
            if isinstance(step.error, LlmUnavailableError):
                raise step.error
            raise LlmUnavailableError() from step.error
        return step.response or LlmResponse(text=DEFAULT_REPLY)
