"""AnthropicLlm 변환과 요청 모양 (KAN-46 spec 4.1·4.2·4.4). 실제 API는 부르지 않는다.

키 없이 실제 SDK 요청을 보려고 `tests/llm_wire.py`의 MockTransport를 쓴다(spec 11.1).
다시 시도·거절·대체·사용량은 `test_anthropic_stream.py`.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

import pytest

from app.adapters.outbound.llm.anthropic_llm import (
    FALLBACK_BETA,
    AnthropicLlm,
    to_anthropic_messages,
    to_anthropic_tools,
)
from app.application import system_prompt
from app.application.ports import LlmMessage, SystemPrompt, ToolCall
from app.config import Settings
from app.container import build_llm
from app.domain.errors import LlmUnavailableError
from tests import llm_wire as w
from tests.unit.tool_helpers import tool_specs

PROMPT = SystemPrompt("고정 지시문", "오늘은 2026-12-12 (토요일), 한국 시간 기준이야.")
USER = [LlmMessage(role="user", content="안녕")]
NOT_SENT = (
    "thinking",
    "temperature",
    "top_p",
    "top_k",
    "tool_choice",
    "stop_sequences",
    "metadata",
    "cache_control",
)


def test_message_conversion_groups_tool_results():
    msgs = [
        LlmMessage(role="user", content="추가해줘"),
        LlmMessage(
            role="assistant",
            content="확인할게요",
            tool_calls=[
                ToolCall("u1", "add_todo", {"title": "a"}),
                ToolCall("u2", "list_todos", {}),
            ],
        ),
        LlmMessage(role="tool", content='{"todo": {}}', tool_call_id="u1"),
        LlmMessage(role="tool", content='{"items": []}', tool_call_id="u2"),
    ]
    out = to_anthropic_messages(msgs)
    assert out[0] == {"role": "user", "content": "추가해줘"}
    assert out[1]["role"] == "assistant"
    assert [b["type"] for b in out[1]["content"]] == ["text", "tool_use", "tool_use"]
    assert out[2]["role"] == "user"
    assert [b["tool_use_id"] for b in out[2]["content"]] == ["u1", "u2"]
    assert len(out) == 3


def test_leading_assistant_turns_are_dropped():
    # R-7: 최근 20개로 자른 맥락이 비서 답변으로 시작하면 user 차례부터 보낸다
    msgs = [
        LlmMessage(role="assistant", content="이전 답변"),
        LlmMessage(role="user", content="질문"),
        LlmMessage(role="assistant", content="답변"),
        LlmMessage(role="user", content="새 질문"),
    ]
    out = to_anthropic_messages(msgs)
    assert [(m["role"], m["content"]) for m in out] == [
        ("user", "질문"),
        ("assistant", "답변"),
        ("user", "새 질문"),
    ]


def test_provider_content_is_sent_back_as_the_same_objects():
    # spec 4.4: 응답 블록은 고치거나 복사하지 않고 넘긴다
    blocks = (object(), object())
    msgs = [
        LlmMessage(role="user", content="q"),
        LlmMessage(role="assistant", tool_calls=[ToolCall("u1", "x", {})], provider_content=blocks),
    ]
    (_, assistant) = to_anthropic_messages(msgs)
    assert assistant["role"] == "assistant"
    assert all(a is b for a, b in zip(assistant["content"], blocks, strict=True))


def test_only_last_tool_has_cache_mark_in_registry_order():
    tools = to_anthropic_tools(tool_specs())
    assert [t["name"] for t in tools] == [s.name for s in tool_specs()]
    assert [("cache_control" in t) for t in tools] == [False] * (len(tools) - 1) + [True]
    assert tools[-1]["cache_control"] == {"type": "ephemeral"}
    assert to_anthropic_tools([]) == []


def test_request_shape_matches_spec_table():
    # spec 4.1 표, AC18-8: 지시문 두 블록, 마지막 도구에만 캐시 표시, 보내지 않는 인자 없음
    wire = w.Wire([w.stream(w.text("안녕하세요"))])
    out = wire.llm(max_tokens=55).complete(PROMPT, USER, tool_specs(), 7.5)
    assert out.text == "안녕하세요"
    (body,) = wire.bodies
    assert body["model"] == w.TEST_MODEL
    assert body["max_tokens"] == 55
    assert body["stream"] is True
    assert body["system"] == [
        {"type": "text", "text": "고정 지시문", "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": PROMPT.context},
    ]
    assert body["tools"] == to_anthropic_tools(tool_specs())
    assert body["messages"] == [{"role": "user", "content": "안녕"}]
    for name in NOT_SENT:
        assert name not in body
    assert "output_config" not in body and "fallbacks" not in body
    assert "eager_input_streaming" not in str(body["tools"])
    assert "strict" not in str(body["tools"])
    assert wire.requests[0].url.path == "/v1/messages"
    assert "anthropic-beta" not in wire.requests[0].headers


def test_effort_goes_to_output_config():
    wire = w.Wire([w.stream(w.text("네"))])
    wire.llm(effort="low").complete(PROMPT, USER, [], 5)
    assert wire.bodies[0]["output_config"] == {"effort": "low"}
    assert "tools" not in wire.bodies[0]  # 도구가 없으면 tools를 보내지 않는다


def test_cache_prefix_is_byte_identical_across_days():
    # AC18-8: 날이 바뀌어도 tools와 system[0]은 같고, 날짜는 system[1]에만
    wire = w.Wire([w.stream(w.text("a")), w.stream(w.text("b"))])
    llm = wire.llm()
    llm.complete(system_prompt.build(date(2026, 12, 12)), USER, tool_specs(), 5)
    llm.complete(system_prompt.build(date(2026, 12, 13)), USER, tool_specs(), 5)
    first, second = wire.bodies
    assert first["tools"] == second["tools"]
    assert first["system"][0] == second["system"][0]
    assert first["system"][1] != second["system"][1]
    assert "2026-12-12" in first["system"][1]["text"]
    assert "2026-12" not in first["system"][0]["text"]


class CapturingMessages:
    """SDK 대신 stream 인자를 기록한다(timeout은 HTTP 본문에 없어서)."""

    def __init__(self) -> None:
        self.kwargs: list[dict] = []

    @contextmanager
    def stream(self, **kwargs):
        self.kwargs.append(kwargs)
        message = SimpleNamespace(
            stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text="ok")],
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )
        yield _Stream(message)


class _Stream:
    def __init__(self, message) -> None:
        self._message = message

    def __iter__(self):
        return iter(())

    def get_final_message(self):
        return self._message


@pytest.mark.parametrize(("timeout_s", "expected"), [(60.0, 20.0), (5.0, 5.0)])
def test_sdk_timeout_is_min_of_remaining_and_20s(timeout_s, expected):
    # spec 4.6 (G2 검토): 스트리밍에서 SDK timeout은 조각 사이 읽기 시간
    messages = CapturingMessages()
    client = SimpleNamespace(messages=messages)
    llm = AnthropicLlm("test-model", "k", 10, client=client, monotonic=lambda: 0.0)
    llm.complete(PROMPT, USER, [], timeout_s)
    assert messages.kwargs[0]["timeout"] == expected


def test_fallback_uses_beta_stream_with_header_and_body():
    messages = CapturingMessages()
    beta = CapturingMessages()
    client = SimpleNamespace(messages=messages, beta=SimpleNamespace(messages=beta))
    llm = AnthropicLlm("test-model", "k", 10, refusal_fallback="default", client=client)
    llm.complete(PROMPT, USER, [], 5)
    assert messages.kwargs == []
    (kwargs,) = beta.kwargs
    assert kwargs["betas"] == [FALLBACK_BETA]
    assert kwargs["fallbacks"] == "default"


def test_client_error_is_not_retried_and_becomes_unavailable():
    wire = w.Wire([w.error(400)])
    with pytest.raises(LlmUnavailableError):
        wire.llm().complete(PROMPT, USER, [], 5)
    assert len(wire.requests) == 1


def test_failure_log_has_status_type_and_request_id_but_no_body(caplog):
    # spec 4.9, W-16: 예외 메시지·응답 본문은 남기지 않는다 (R-6)
    caplog.set_level(logging.WARNING, logger="app.llm")
    wire = w.Wire([w.error(401, request_id="req_abc")])
    with pytest.raises(LlmUnavailableError):
        wire.llm().complete(PROMPT, [LlmMessage(role="user", content="비밀")], [], 5)
    lines = [r.getMessage() for r in caplog.records if r.name == "app.llm"]
    assert lines == [
        "llm call failed error_type=AuthenticationError status=401 "
        "api_error_type=authentication_error api_request_id=req_abc attempt=1 retry=false"
    ]
    assert "test body text" not in caplog.text and "비밀" not in caplog.text


def test_non_api_errors_log_dashes(caplog):
    caplog.set_level(logging.WARNING, logger="app.llm")

    class Boom:
        def stream(self, **kwargs):
            raise RuntimeError("비밀")

    llm = AnthropicLlm("test-model", "k", 10, client=SimpleNamespace(messages=Boom()))
    with pytest.raises(LlmUnavailableError):
        llm.complete(PROMPT, USER, [], 5)
    lines = [r.getMessage() for r in caplog.records if r.name == "app.llm"]
    assert lines == [
        "llm call failed error_type=RuntimeError status=- api_error_type=- "
        "api_request_id=- attempt=1 retry=false"
    ]


def test_builds_real_client_without_calling_api():
    llm = AnthropicLlm("m", "k", 10)
    assert llm._client is not None


def test_build_llm_passes_effort_and_fallback():
    settings = Settings(
        _env_file=None,
        llm_provider="anthropic",
        assistant_llm_model="test-model",
        anthropic_api_key="test-key",
        llm_effort="high",
        llm_refusal_fallback="default",
    )
    llm = build_llm(settings)
    assert isinstance(llm, AnthropicLlm)
    assert (llm._effort, llm._fallback, llm._max_tokens) == ("high", "default", 4096)


@pytest.mark.live
@pytest.mark.skipif(
    not (os.getenv("ANTHROPIC_API_KEY") and os.getenv("ASSISTANT_LLM_MODEL")),
    reason="실제 API 키와 모델이 있을 때만 돈다",
)
def test_live_round_trip():
    settings = Settings(llm_provider="anthropic")
    llm = build_llm(settings)
    out = llm.complete(
        SystemPrompt("짧게 답해.", "오늘은 2026-12-12 (토요일), 한국 시간 기준이야."),
        [LlmMessage(role="user", content="안녕이라고만 답해")],
        tool_specs(),
        30,
    )
    assert out.text or out.tool_calls
