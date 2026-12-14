"""FakeLlm 기록과 새 응답 칸 (KAN-46 spec 5.4)."""

from __future__ import annotations

from app.adapters.outbound.llm.fake import DEFAULT_REPLY, FakeLlm
from app.application.ports import LlmMessage, LlmResponse, SystemPrompt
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
