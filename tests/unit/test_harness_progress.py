"""진행 상태 콜백 (KAN-50 spec 3.3, 5.3)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.llm.fake import FakeLlm, FakeStep
from app.application.harness.activity import ActivityRecorder
from app.application.harness.loop import HarnessLoop, ToolContext
from app.application.harness.policy import PolicyGate
from app.application.harness.registry import (
    Decision,
    RegistryExecutor,
    Risk,
    ToolDefinition,
    ToolRegistry,
)
from app.application.harness.staging import OpGroup
from app.application.ports import LlmDelta, LlmMessage, LlmResponse, ProgressPhase, ToolCall

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def test_progress_phases_are_the_five_contract_values():
    # 스트림 이벤트 status.phase에 그대로 나간다 (spec 6.4)
    assert [p.value for p in ProgressPhase] == [
        "thinking",
        "reading",
        "writing",
        "approval",
        "answering",
    ]


def test_delta_defaults_to_empty_text():
    assert LlmDelta("restart") == LlmDelta("restart", "")
    assert LlmDelta("text", "가나").text == "가나"


# ---- 하네스 루프와 도구 실행기 (spec 5.3) ----


class Sink:
    """ProgressSink 기록용. ("status", phase) 또는 ("text", 조각)."""

    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def status(self, phase: ProgressPhase) -> None:
        self.events.append(("status", phase.value))

    def text(self, delta: str) -> None:
        self.events.append(("text", delta))

    def phases(self) -> list[str]:
        return [v for k, v in self.events if k == "status"]


class StubUow:
    def begin_group(self, call_id, tool_name):
        return OpGroup(call_id, tool_name=tool_name)

    def end_group(self) -> None:
        pass


def _definition(name: str, risk: Risk) -> ToolDefinition:
    return ToolDefinition(name, name, {"type": "object"}, risk, lambda ctx, args: {"ok": True})


def _executor(decisions: dict[str, Decision]) -> RegistryExecutor:
    registry = ToolRegistry(
        [
            _definition("look", Risk.READ),
            _definition("write", Risk.WRITE),
            _definition("erase", Risk.IRREVERSIBLE),
        ]
    )
    return RegistryExecutor(registry, PolicyGate(decisions), ActivityRecorder(), FixedClock(NOW))


def _ctx(sink: Sink | None) -> ToolContext:
    return ToolContext("alice", "conv", StubUow(), date(2026, 12, 12), progress=sink)  # type: ignore[arg-type]


def _call(name: str) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(f"c-{name}", name, {})])


def _run(llm: FakeLlm, executor, sink: Sink | None):
    loop = HarnessLoop(llm, executor, 60.0, monotonic=lambda: 0.0)
    return loop.run("sys", [LlmMessage(role="user", content="hi")], _ctx(sink), sink)


ALL_ALLOWED = {"look": Decision.ALLOW, "write": Decision.ALLOW, "erase": Decision.ASK}


def test_each_round_starts_with_thinking_and_tools_report_their_phase_in_order():
    llm = FakeLlm()
    llm.queue(
        LlmResponse(text="확인해 볼게요", tool_calls=[ToolCall("c1", "look", {})]),
        _call("write"),
        _call("erase"),
        "다 했어요",
    )
    sink = Sink()
    result = _run(llm, _executor(ALL_ALLOWED), sink)
    assert result.reply == "다 했어요"
    assert sink.events == [
        ("status", "thinking"),
        ("status", "answering"),
        ("text", "확인해 "),
        ("text", "볼게요"),
        ("status", "reading"),
        ("status", "thinking"),
        ("status", "writing"),
        ("status", "thinking"),
        ("status", "approval"),
        ("status", "thinking"),
        ("status", "answering"),
        ("text", "다 했어"),
        ("text", "요"),
    ]


def test_same_phase_is_sent_once_per_tool():
    llm = FakeLlm()
    two = LlmResponse(
        text=None, tool_calls=[ToolCall("c1", "look", {}), ToolCall("c2", "look", {})]
    )
    llm.queue(two, "끝")
    sink = Sink()
    _run(llm, _executor(ALL_ALLOWED), sink)
    assert sink.phases() == ["thinking", "reading", "reading", "thinking", "answering"]


def test_restart_sends_thinking_and_next_text_gets_answering_again():
    llm = FakeLlm()
    deltas = [LlmDelta("text", "버릴"), LlmDelta("restart"), LlmDelta("text", "새 답")]
    llm.extend([FakeStep(response=LlmResponse(text="새 답"), deltas=deltas)])
    sink = Sink()
    assert _run(llm, _executor(ALL_ALLOWED), sink).reply == "새 답"
    assert sink.events == [
        ("status", "thinking"),
        ("status", "answering"),
        ("text", "버릴"),
        ("status", "thinking"),
        ("status", "answering"),
        ("text", "새 답"),
    ]


def test_denied_and_unknown_tools_send_no_phase():
    llm = FakeLlm()
    llm.queue(_call("write"), _call("no_such_tool"), "끝")
    sink = Sink()
    _run(llm, _executor({"look": Decision.ALLOW, "write": Decision.DENY}), sink)
    assert sink.phases() == ["thinking", "thinking", "thinking", "answering"]


def test_refusal_runs_no_tool_and_sends_no_tool_phase():
    llm = FakeLlm()
    llm.queue(LlmResponse(text=None, tool_calls=[ToolCall("c1", "write", {})], refused=True))
    sink = Sink()
    result = _run(llm, _executor(ALL_ALLOWED), sink)
    assert result.refused is True
    assert sink.events == [("status", "thinking")]


def test_without_sink_loop_calls_complete_only():
    class CompleteOnly:
        def complete(self, system, messages, tools, timeout_s):
            return LlmResponse(text="동기 답")

    loop = HarnessLoop(CompleteOnly(), _executor(ALL_ALLOWED), 60.0, monotonic=lambda: 0.0)
    assert loop.run("sys", [], _ctx(None)).reply == "동기 답"
