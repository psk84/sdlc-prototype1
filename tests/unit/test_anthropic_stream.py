"""AnthropicLlm 스트림 해석, 거절, 다시 시도, 사용량 (KAN-46 spec 4.3·4.6·4.7).

서버 쪽 대체(spec 4.5)는 PR 1b에서 더한다(spec 13장 분할).

SDK 요청은 `tests/llm_wire.py`의 MockTransport로 가로챈다. 기다림과 시계는 주입해 쉬지 않는다.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

import httpx2
import pytest

from app.adapters.outbound.clock import VirtualMonotonic
from app.adapters.outbound.llm.anthropic_llm import (
    UnusableResponseError,
    from_anthropic_message,
    usage_of,
)
from app.application.ports import LlmMessage, SystemPrompt, ToolCall
from app.domain.errors import LlmUnavailableError
from app.domain.models import TokenUsage
from tests import llm_wire as w
from tests.unit.tool_helpers import tool_specs

PROMPT = SystemPrompt("고정 지시문", "오늘은 2026-12-12 (토요일), 한국 시간 기준이야.")
USER = [LlmMessage(role="user", content="안녕")]


def run(wire: w.Wire, timeout_s: float = 60.0, **kwargs):
    sleeps: list[float] = []
    kwargs.setdefault("sleep", sleeps.append)
    out = wire.llm(**kwargs).complete(PROMPT, USER, tool_specs(), timeout_s)
    return out, sleeps


# ---- stop_reason 표 (spec 4.3) ----


@pytest.mark.parametrize("stop", ["end_turn", "stop_sequence"])
def test_text_answer_is_parsed(stop):
    out, _ = run(w.Wire([w.stream(w.text("  안녕 "), w.text("하세요 "), stop_reason=stop)]))
    assert out.text == "안녕 하세요"
    assert out.tool_calls == [] and out.refused is False


def test_tool_use_is_parsed_with_text():
    wire = w.Wire([w.stream(w.text("추가할게요"), w.tool("tu1", "add_todo", {"title": "a"}))])
    out, _ = run(wire)
    assert out.text == "추가할게요"
    assert out.tool_calls == [ToolCall("tu1", "add_todo", {"title": "a"})]
    assert [b.type for b in out.provider_content] == ["text", "tool_use"]


def test_refusal_is_checked_before_content():
    wire = w.Wire([w.stream(w.text("부분"), w.tool("tu1", "add_todo", {}), stop_reason="refusal")])
    out, _ = run(wire)
    assert out.refused is True
    assert (out.text, out.tool_calls, out.provider_content) == (None, [], None)
    assert out.usage == TokenUsage(10, 5, 0, 0)  # 거절도 사용량을 돌려준다


def test_max_tokens_with_text_only_keeps_cut_text():
    out, _ = run(w.Wire([w.stream(w.text("잘린 답"), stop_reason="max_tokens")]))
    assert out.text == "잘린 답"  # W-5


def test_max_tokens_with_tool_use_is_unavailable():
    wire = w.Wire([w.stream(w.tool("tu1", "add_todo", {"title": "a"}), stop_reason="max_tokens")])
    with pytest.raises(LlmUnavailableError):
        run(wire)
    assert len(wire.requests) == 1  # 응답 해석 실패는 다시 하지 않는다


@pytest.mark.parametrize("stop", ["pause_turn", "model_context_window_exceeded"])
def test_other_stop_reasons_are_unavailable(stop):
    wire = w.Wire([w.stream(w.text("x"), stop_reason=stop)])
    with pytest.raises(LlmUnavailableError):
        run(wire)
    assert len(wire.requests) == 1


def test_broken_tool_json_is_unusable():
    message = SimpleNamespace(
        stop_reason="tool_use",
        content=[SimpleNamespace(type="tool_use", id="u", name="add_todo", input="{깨짐")],
        usage=None,
    )
    with pytest.raises(UnusableResponseError):
        from_anthropic_message(message)


def test_string_tool_input_is_decoded():
    message = SimpleNamespace(
        stop_reason="tool_use",
        content=[SimpleNamespace(type="tool_use", id="u", name="list_todos", input='{"a": 1}')],
        usage=None,
    )
    assert from_anthropic_message(message).tool_calls == [ToolCall("u", "list_todos", {"a": 1})]


def test_empty_text_becomes_none():
    out, _ = run(w.Wire([w.stream(w.text("   "))]))
    assert out.text is None


# ---- 생각 블록 왕복 (spec 4.4, AC18-6) ----


def test_thinking_block_goes_back_unchanged_and_is_never_logged(caplog):
    caplog.set_level(logging.DEBUG, logger="app.llm")
    wire = w.Wire(
        [
            w.stream(w.thinking("생각-표시", "sig-1"), w.tool("tu1", "add_todo", {"title": "a"})),
            w.stream(w.text("추가했어요")),
        ]
    )
    llm = wire.llm()
    first = llm.complete(PROMPT, USER, tool_specs(), 60)
    assert first.text is None
    messages = [
        *USER,
        LlmMessage(
            role="assistant",
            content=first.text,
            tool_calls=first.tool_calls,
            provider_content=first.provider_content,
        ),
        LlmMessage(role="tool", content='{"todo": {}}', tool_call_id="tu1"),
    ]
    assert llm.complete(PROMPT, messages, tool_specs(), 60).text == "추가했어요"
    assistant = wire.bodies[1]["messages"][1]
    assert assistant["role"] == "assistant"
    assert assistant["content"] == [
        {"type": "thinking", "thinking": "생각-표시", "signature": "sig-1"},
        {"type": "tool_use", "id": "tu1", "name": "add_todo", "input": {"title": "a"}},
    ]
    assert "생각-표시" not in caplog.text


# ---- 다시 시도와 마감 (spec 4.6, AC18-4) ----


def test_overloaded_then_ok_retries_once():
    wire = w.Wire([w.error(529), w.stream(w.text("됐어요"))])
    out, sleeps = run(wire)
    assert out.text == "됐어요"
    assert (len(wire.requests), sleeps) == (2, [0.5])


def test_rate_limit_then_server_error_then_ok():
    wire = w.Wire([w.error(429), w.error(500), w.stream(w.text("됐어요"))])
    out, sleeps = run(wire)
    assert out.text == "됐어요"
    assert (len(wire.requests), sleeps) == (3, [0.5, 1.0])


def test_three_overloads_give_up():
    wire = w.Wire([w.error(529), w.error(529), w.error(529)])
    with pytest.raises(LlmUnavailableError):
        run(wire)
    assert len(wire.requests) == 3


def test_retry_after_longer_than_base_wait_wins():
    wire = w.Wire([w.error(429, retry_after=2), w.stream(w.text("ok"))])
    _, sleeps = run(wire)
    assert sleeps == [2.0]


def test_unreadable_retry_after_uses_base_wait():
    response = w.error(529)
    response.headers["retry-after"] = "Wed, 21 Oct 2026 07:28:00 GMT"
    _, sleeps = run(w.Wire([response, w.stream(w.text("ok"))]))
    assert sleeps == [0.5]


def test_no_wait_when_deadline_would_pass():
    # 첫 시도에 59.8초를 쓰고 529: 남은 0.2초가 0.5초 간격보다 짧아 기다리지 않는다 (SQ-6)
    clock = VirtualMonotonic()

    def slow_overload(_request):
        clock.advance(59.8)
        return w.error(529)

    wire = w.Wire([slow_overload])
    sleeps: list[float] = []
    with pytest.raises(LlmUnavailableError):
        wire.llm(monotonic=clock, sleep=sleeps.append).complete(PROMPT, USER, [], 60)
    assert (len(wire.requests), sleeps) == (1, [])


def test_connection_error_is_retried():
    def broken(request):
        raise httpx2.ConnectError("down", request=request)

    wire = w.Wire([broken, w.stream(w.text("ok"))])
    out, sleeps = run(wire)
    assert out.text == "ok" and sleeps == [0.5]


def test_mid_stream_overload_is_retried_and_answer_is_second_text():
    wire = w.Wire([w.stream(w.text("버릴 글자"), error_after=1), w.stream(w.text("다시 쓴 답"))])
    out, sleeps = run(wire)
    assert out.text == "다시 쓴 답"
    assert (len(wire.requests), sleeps) == (2, [0.5])


def test_mid_stream_invalid_request_is_not_retried():
    wire = w.Wire([w.stream(w.text("x"), error_after=1, error_type="invalid_request_error")])
    with pytest.raises(LlmUnavailableError):
        run(wire)
    assert len(wire.requests) == 1


def test_deadline_is_checked_on_every_event():
    ticks = iter(range(0, 1000, 10))  # 부를 때마다 10초씩 흐르는 시계

    wire = w.Wire([w.stream(w.text("가"), w.text("나"), w.text("다"))])
    with pytest.raises(LlmUnavailableError):
        wire.llm(monotonic=lambda: next(ticks)).complete(PROMPT, USER, [], 60)
    assert len(wire.requests) == 1


def test_retry_logs_attempts(caplog):
    caplog.set_level(logging.INFO, logger="app.llm")
    run(w.Wire([w.error(529, request_id="req_1"), w.stream(w.text("ok"))]))
    lines = [r.getMessage() for r in caplog.records if r.name == "app.llm"]
    assert lines == [
        "llm call failed error_type=OverloadedError status=529 api_error_type=overloaded_error "
        "api_request_id=req_1 attempt=1 retry=true",
        "llm call ok attempt=2 stop_reason=end_turn input_tokens=10 output_tokens=5 "
        "cache_read=0 cache_write=0 fallback=false",
    ]


# ---- 사용량 (spec 4.7, AC18-7) ----


def test_usage_has_four_fields_and_ok_log_has_numbers_only(caplog):
    caplog.set_level(logging.INFO, logger="app.llm")
    use = w.usage(100, 20, 30, 40)
    out, _ = run(w.Wire([w.stream(w.text("답 글자"), use=use)]))
    assert out.usage == TokenUsage(100, 20, 30, 40)
    (line,) = [r.getMessage() for r in caplog.records if r.name == "app.llm"]
    assert line == (
        "llm call ok attempt=1 stop_reason=end_turn input_tokens=100 output_tokens=20 "
        "cache_read=30 cache_write=40 fallback=false"
    )
    assert "답 글자" not in caplog.text and w.TEST_MODEL not in caplog.text


def test_usage_sums_iterations_when_present():
    # spec 4.7: usage.iterations가 있으면 네 칸이 있는 항목을 모두 더한다(최상위는 마지막 시도만)
    def item(kind, *values):
        names = (
            "input_tokens",
            "output_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        )
        return SimpleNamespace(type=kind, **dict(zip(names, values, strict=True)))

    usage = SimpleNamespace(
        input_tokens=110,
        output_tokens=20,
        cache_read_input_tokens=0,
        cache_creation_input_tokens=5,
        iterations=[item("message", 100, 3, 30, 40), item("fallback_message", 110, 20, 0, 5)],
    )
    assert usage_of(SimpleNamespace(usage=usage)) == TokenUsage(210, 23, 30, 45)


def test_usage_missing_cache_fields_count_as_zero():
    message = SimpleNamespace(usage=SimpleNamespace(input_tokens=7, output_tokens=2))
    assert usage_of(message) == TokenUsage(7, 2, 0, 0)
    assert usage_of(SimpleNamespace()) == TokenUsage()


def test_fallback_flag_reads_block_or_iteration():
    # spec 9장: 로그의 fallback=true는 fallback 블록이나 대체 사용량 항목이 있을 때
    from app.adapters.outbound.llm.anthropic_llm import _used_fallback

    plain = SimpleNamespace(content=[SimpleNamespace(type="text")], usage=SimpleNamespace())
    block = SimpleNamespace(content=[SimpleNamespace(type="fallback")], usage=None)
    iteration = SimpleNamespace(
        content=[], usage=SimpleNamespace(iterations=[SimpleNamespace(type="fallback_message")])
    )
    assert [_used_fallback(m) for m in (plain, block, iteration)] == [False, True, True]
