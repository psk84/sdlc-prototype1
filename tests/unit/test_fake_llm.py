"""FakeLlm 기록과 새 응답 칸 (KAN-46 spec 5.4)."""

from __future__ import annotations

import pytest

from app.adapters.outbound.llm.fake import DEFAULT_REPLY, FakeLlm, FakeStep
from app.application.ports import LlmDelta, LlmMessage, LlmResponse, SystemPrompt, ToolCall
from app.domain.errors import LlmUnavailableError
from app.domain.models import TokenUsage

PROMPT = SystemPrompt("고정", "오늘은 2026-12-12 (토요일), 한국 시간 기준이야.")


def test_records_text_and_original_prompt():
    llm = FakeLlm()
    llm.complete(PROMPT, [LlmMessage(role="user", content="hi")], [], 5.0)
    (call,) = llm.calls
    assert call.system == PROMPT.text()
    assert call.system_prompt is PROMPT


def test_plain_string_prompt_still_works():
    llm = FakeLlm()
    assert llm.complete("sys", [], [], 5.0).text == DEFAULT_REPLY
    assert (llm.calls[0].system, llm.calls[0].system_prompt) == ("sys", None)


def test_scripted_response_keeps_refusal_usage_and_blocks():
    llm = FakeLlm()
    scripted = LlmResponse(
        text=None, refused=True, usage=TokenUsage(1, 2, 3, 4), provider_content=("THINK",)
    )
    llm.queue(scripted)
    out = llm.complete(PROMPT, [], [], 5.0)
    assert (out.refused, out.usage, out.provider_content) == (
        True,
        TokenUsage(1, 2, 3, 4),
        ("THINK",),
    )


def test_recorded_messages_are_copies_with_provider_content():
    llm = FakeLlm()
    messages = [LlmMessage(role="assistant", provider_content=("THINK",))]
    llm.complete(PROMPT, messages, [], 5.0)
    messages[0].provider_content = None
    assert llm.calls[0].messages[0].provider_content == ("THINK",)


# ---- stream (KAN-50 spec 5.4) ----


def _stream(llm: FakeLlm):
    got: list[LlmDelta] = []
    out = llm.stream(PROMPT, [], [], 5.0, got.append)
    return out, got


def test_stream_chunks_reply_text_by_four_chars_and_returns_same_response():
    llm = FakeLlm()
    llm.queue("안녕하세요 반가워요")
    out, got = _stream(llm)
    assert out.text == "안녕하세요 반가워요"
    assert [d.text for d in got] == ["안녕하세", "요 반가", "워요"]
    assert {d.kind for d in got} == {"text"}
    assert llm.calls[0].system == PROMPT.text()


def test_stream_tool_call_only_sends_no_delta():
    llm = FakeLlm()
    llm.queue(LlmResponse(text=None, tool_calls=[ToolCall("c1", "list_todos", {})]))
    out, got = _stream(llm)
    assert got == [] and out.tool_calls[0].name == "list_todos"


def test_stream_scripted_deltas_win_and_default_reply_is_chunked():
    llm = FakeLlm()
    deltas = [LlmDelta("text", "부분"), LlmDelta("restart"), LlmDelta("text", "다시")]
    llm.extend([FakeStep(response=LlmResponse(text="다시"), deltas=deltas)])
    assert _stream(llm)[1] == deltas
    out, got = _stream(llm)  # 각본이 비면 기본 답
    assert out.text == DEFAULT_REPLY and "".join(d.text for d in got) == DEFAULT_REPLY


def test_stream_error_comes_before_any_delta():
    llm = FakeLlm()
    llm.extend([FakeStep(error=TimeoutError(), deltas=[LlmDelta("text", "x")])])
    got: list[LlmDelta] = []
    with pytest.raises(LlmUnavailableError):
        llm.stream(PROMPT, [], [], 5.0, got.append)
    assert got == []
