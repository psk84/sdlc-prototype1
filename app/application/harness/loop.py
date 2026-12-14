"""비서 루프 (KAN-23 spec 4.3, H-11).

LLM ↔ 도구 왕복을 돈다. 트랜잭션을 열지 않는다. 도구는 `ctx.uow`로 실행한다.
마감(LLM_TIMEOUT_SECONDS)·왕복 제한(5번)·빈 답변 처리는 KAN-4 spec 5장 그대로다.
거절이면 도구를 실행하지 않고 정해진 문장으로 끝낸다. 사용량은 왕복마다 더한다 (KAN-46 spec 5.1).
진행 상태 sink를 주면 `llm.stream`으로 부르고 단계와 답 글자를 알린다 (KAN-50 spec 5.3).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from app.application.notices import REFUSAL_REPLY
from app.application.ports import (
    LlmDelta,
    LlmMessage,
    LlmPort,
    ProgressPhase,
    ProgressSink,
    SystemPrompt,
    ToolCall,
    ToolSpec,
    UnitOfWork,
)
from app.domain.errors import LlmUnavailableError
from app.domain.models import TokenUsage

if TYPE_CHECKING:
    from app.application.harness.activity import ActivityLog
    from app.application.harness.approvals import ApprovalDraft

MAX_TOOL_ROUNDS = 5


class TurnOrigin(StrEnum):
    """누가 이 턴을 시작했나 (KAN-36 spec 4.1, POL-45). HTTP 전송은 항상 USER."""

    USER = "USER"
    UNATTENDED = "UNATTENDED"


@dataclass
class ToolContext:
    user_id: str
    conversation_id: str
    uow: UnitOfWork  # 루프에서는 StagedUnitOfWork
    today: date
    # 요청 하나의 활동 기록 (KAN-23 spec 5.3). 없으면 기록하지 않는다(도구 단위 테스트).
    activity: ActivityLog | None = None
    origin: TurnOrigin = TurnOrigin.USER
    tainted: bool = False  # 이 요청에서 외부 자료 결과를 읽었나 (POL-45)
    grants: frozenset[str] = frozenset()  # 이 대화에서 "이 대화 동안 허용"된 도구 이름
    pending_count: int = 0  # 준비 때 센 결정 전(만료 안 된) 승인 요청 수
    approvals: list[ApprovalDraft] = field(default_factory=list)  # 이 요청의 승인 요청 초안
    progress: ProgressSink | None = None  # 스트림 전송의 진행 상태 (KAN-50 spec 5.3)


@dataclass
class LoopResult:
    reply: str
    rounds: int
    refused: bool = False  # 모델이 거절함 (POL-47)
    usage: TokenUsage = field(default_factory=TokenUsage)  # 성공한 모든 LLM 호출의 합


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

    def run(
        self,
        system: SystemPrompt,
        messages: list[LlmMessage],
        ctx: ToolContext,
        progress: ProgressSink | None = None,
    ) -> LoopResult:
        specs = self._executor.specs()
        deadline = self._monotonic() + self._timeout_s
        rounds = 0
        usage = TokenUsage()
        while True:
            remaining = deadline - self._monotonic()
            if remaining <= 0:
                raise LlmUnavailableError()
            rounds += 1
            if progress is None:  # 동기 전송: complete만 있는 LLM도 그대로 돈다
                response = self._llm.complete(system, messages, specs, remaining)
            else:
                progress.status(ProgressPhase.THINKING)
                relay = _relay(progress)
                response = self._llm.stream(system, messages, specs, remaining, relay)
            if self._monotonic() > deadline:
                raise LlmUnavailableError()
            usage = usage + response.usage
            if response.refused:  # 응답에 도구 호출이 있어도 실행하지 않는다
                return LoopResult(REFUSAL_REPLY, rounds, refused=True, usage=usage)
            if not response.tool_calls:
                reply = (response.text or "").strip()
                if not reply:
                    raise LlmUnavailableError()
                return LoopResult(reply, rounds, usage=usage)
            if rounds > self._max_rounds:
                raise LlmUnavailableError()
            messages.append(
                LlmMessage(
                    role="assistant",
                    content=response.text,
                    tool_calls=response.tool_calls,
                    provider_content=response.provider_content,  # 생각 블록 왕복 (AC18-6)
                )
            )
            for call in response.tool_calls:
                result = self._executor.execute(call, ctx)
                messages.append(LlmMessage(role="tool", content=result, tool_call_id=call.id))


def _relay(progress: ProgressSink) -> Callable[[LlmDelta], None]:
    """한 LLM 호출의 조각: 첫 글자 앞에 answering 한 번, restart면 thinking (spec 5.3)."""
    answering = False

    def on_delta(delta: LlmDelta) -> None:
        nonlocal answering
        if delta.kind == "restart":
            answering = False
            progress.status(ProgressPhase.THINKING)
        elif delta.text:
            if not answering:
                answering = True
                progress.status(ProgressPhase.ANSWERING)
            progress.text(delta.text)

    return on_delta
