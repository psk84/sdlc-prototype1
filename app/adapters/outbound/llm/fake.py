"""FakeLlm (spec 6장). 각본 큐로 응답을 돌려주고 받은 입력을 기록한다.

API 키 없이 로컬 실행과 테스트를 하기 위한 기본 LLM이다. 각본의 LlmResponse에 거절(refused),
사용량(usage), 응답 블록(provider_content)을 그대로 실을 수 있다 (KAN-46 spec 5.4).
`stream`은 같은 각본 한 줄을 쓰고 답 글자를 조각으로 먼저 알린다 (KAN-50 spec 5.4).
"""

from __future__ import annotations

import copy
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from app.adapters.outbound.clock import VirtualMonotonic
from app.application.ports import LlmDelta, LlmMessage, LlmResponse, SystemPrompt, ToolSpec
from app.domain.errors import LlmUnavailableError

DEFAULT_REPLY = "알겠어요."
WAIT_LIMIT_S = 10.0
FAKE_CHUNK_CHARS = 4  # stream: deltas가 없으면 답 글자를 이만큼씩 자른다


@dataclass
class FakeStep:
    """각본 한 줄. response, error, delay_s, wait 중 필요한 것만 채운다.

    wait: 이 Event가 놓일 때까지 실제로 막는다(동시성 테스트용, KAN-23 spec 8장).
    WAIT_LIMIT_S 안에 놓이지 않으면 LLM 오류로 끝나 테스트가 멈추지 않는다.
    deltas: stream이 보낼 조각(예: text, restart, text). 없으면 답 글자를 4자씩 자른다.
    """

    response: LlmResponse | None = None
    error: Exception | None = None
    delay_s: float = 0.0
    wait: threading.Event | None = None
    deltas: list[LlmDelta] | None = None


@dataclass
class FakeCall:
    system: str  # 지시문 한 덩어리 (SystemPrompt.text())
    messages: list[LlmMessage]
    tools: list[ToolSpec]
    timeout_s: float
    system_prompt: SystemPrompt | None = None  # 두 블록 원본 (KAN-46 spec 5.4)


@dataclass
class FakeLlm:
    script: deque[FakeStep] = field(default_factory=deque)
    calls: list[FakeCall] = field(default_factory=list)
    # 있으면 delay_s만큼 가상 시계를 움직이고 실제로 기다리지 않는다 (하네스, R-5).
    monotonic: VirtualMonotonic | None = None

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
        system: SystemPrompt | str,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
    ) -> LlmResponse:
        return self._take(system, messages, tools, timeout_s)[0]

    def stream(
        self,
        system: SystemPrompt | str,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
        on_delta: Callable[[LlmDelta], None],
    ) -> LlmResponse:
        response, deltas = self._take(system, messages, tools, timeout_s)
        if deltas is None:
            text = response.text or ""
            deltas = [
                LlmDelta("text", text[i : i + FAKE_CHUNK_CHARS])
                for i in range(0, len(text), FAKE_CHUNK_CHARS)
            ]
        for delta in deltas:
            on_delta(delta)
        return response

    def _take(
        self,
        system: SystemPrompt | str,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
    ) -> tuple[LlmResponse, list[LlmDelta] | None]:
        """각본 한 줄을 꺼낸다. wait·delay_s·error는 조각보다 먼저 처리한다."""
        prompt = system if isinstance(system, SystemPrompt) else None
        text = prompt.text() if prompt else str(system)
        self.calls.append(FakeCall(text, copy.deepcopy(messages), list(tools), timeout_s, prompt))
        if not self.script:
            return LlmResponse(text=DEFAULT_REPLY), None
        step = self.script.popleft()
        if step.wait is not None and not step.wait.wait(WAIT_LIMIT_S):
            raise LlmUnavailableError()
        if step.delay_s:
            if step.delay_s >= timeout_s:
                # 마감까지 답이 없는 경우: 실제로는 기다리지 않고, 가상 시계만 마감까지 움직인다.
                if self.monotonic is not None:
                    self.monotonic.advance(timeout_s)
                raise LlmUnavailableError()
            self._wait(step.delay_s)
        if step.error is not None:
            if isinstance(step.error, LlmUnavailableError):
                raise step.error
            raise LlmUnavailableError() from step.error
        return step.response or LlmResponse(text=DEFAULT_REPLY), step.deltas

    def _wait(self, seconds: float) -> None:
        if self.monotonic is not None:
            self.monotonic.advance(seconds)
        else:
            time.sleep(seconds)
