"""HarnessLoop 단위 테스트 (KAN-23 spec 4.3). 마감·왕복 제한은 test_chat_service.py가 본다."""

from __future__ import annotations

from datetime import date

import pytest

from app.adapters.outbound.llm.fake import FakeLlm
from app.application.harness.loop import HarnessLoop, ToolContext
from app.application.ports import LlmMessage, LlmResponse, ToolCall, ToolSpec
from app.domain.errors import LlmUnavailableError

SPEC = ToolSpec("echo", "돌려준다", {"type": "object"})


class RecordingExecutor:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ToolContext]] = []

    def specs(self) -> list[ToolSpec]:
        return [SPEC]

    def execute(self, call: ToolCall, ctx: ToolContext) -> str:
        self.calls.append((call.name, ctx))
        return '{"ok": true}'


def test_loop_runs_tools_with_context_and_returns_reply():
    llm = FakeLlm()
    llm.queue(LlmResponse(text=None, tool_calls=[ToolCall("c1", "echo", {})]), "끝")
    executor = RecordingExecutor()
    ctx = ToolContext("alice", "conv", uow=object(), today=date(2026, 12, 12))  # type: ignore[arg-type]
    result = HarnessLoop(llm, executor, 30.0, monotonic=lambda: 0.0).run(
        "sys", [LlmMessage(role="user", content="hi")], ctx
    )
    assert (result.reply, result.rounds) == ("끝", 2)
    assert executor.calls == [("echo", ctx)]
    assert llm.calls[0].tools == [SPEC]
    second = llm.calls[1].messages
    assert [m.role for m in second] == ["user", "assistant", "tool"]
    assert second[2].tool_call_id == "c1"


def test_loop_respects_custom_max_rounds():
    llm = FakeLlm()
    llm.queue(
        *[LlmResponse(text=None, tool_calls=[ToolCall(f"c{i}", "echo", {})]) for i in range(2)]
    )
    ctx = ToolContext("alice", "conv", uow=object(), today=date(2026, 12, 12))  # type: ignore[arg-type]
    loop = HarnessLoop(llm, RecordingExecutor(), 30.0, max_rounds=1, monotonic=lambda: 0.0)
    with pytest.raises(LlmUnavailableError):
        loop.run("sys", [], ctx)


def test_tool_time_counts_toward_the_deadline():
    """KAN-23 리뷰 R-2 확인: 도구 실행 시간도 마감(30초)에 들어간다. 도구가 마감을 넘기면
    다음 LLM 호출 없이 503이다(루프 맨 위에서 남은 시간을 다시 잰다)."""
    now = [0.0]

    class SlowExecutor(RecordingExecutor):
        def execute(self, call: ToolCall, ctx: ToolContext) -> str:
            now[0] += 31.0
            return super().execute(call, ctx)

    llm = FakeLlm()
    llm.queue(LlmResponse(text=None, tool_calls=[ToolCall("c1", "echo", {})]), "끝")
    ctx = ToolContext("alice", "conv", uow=object(), today=date(2026, 12, 12))  # type: ignore[arg-type]
    loop = HarnessLoop(llm, SlowExecutor(), 30.0, monotonic=lambda: now[0])
    with pytest.raises(LlmUnavailableError):
        loop.run("sys", [LlmMessage(role="user", content="hi")], ctx)
    assert len(llm.calls) == 1
