"""AnthropicLlm 스트림 해석, 거절, 대체, 다시 시도, 사용량 (KAN-46 spec 4.3·4.5·4.6·4.7).

SDK 요청은 `tests/llm_wire.py`의 MockTransport로 가로챈다. 기다림과 시계는 주입해 쉬지 않는다.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

import httpx2
import pytest

from app.adapters.outbound.clock import VirtualMonotonic
from app.adapters.outbound.llm.anthropic_llm import (
    FALLBACK_BETA,
    UnusableResponseError,
    from_anthropic_message,
    usage_of,
)
from app.application.ports import LlmDelta, LlmMessage, SystemPrompt, ToolCall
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


# ---- 서버 쪽 대체 (spec 4.5, AC18-5 대체 켬) ----


def test_fallback_switch_changes_only_path_header_and_body():
    # 켬: beta 메서드, anthropic-beta 헤더, 본문 fallbacks. 나머지 칸은 꺼짐과 같다.
    # SDK 2.20.0의 beta 메서드는 같은 /v1/messages로 보내고 쿼리를 붙이지 않는다(실측)
    off, on = w.Wire([w.stream(w.text("a"))]), w.Wire([w.stream(w.text("a"))])
    run(off, effort="low")
    run(on, effort="low", refusal_fallback="default")
    assert "anthropic-beta" not in off.requests[0].headers
    assert "fallbacks" not in off.bodies[0]
    assert on.requests[0].headers["anthropic-beta"] == FALLBACK_BETA
    assert FALLBACK_BETA == "server-side-fallback-2026-07-01"
    assert on.requests[0].url.path == off.requests[0].url.path == "/v1/messages"
    assert on.requests[0].url.params == off.requests[0].url.params
    body = dict(on.bodies[0])
    assert body.pop("fallbacks") == "default"
    assert body == off.bodies[0]


def test_fallback_answer_without_boundary_is_plain_answer():
    # 서버가 대체 모델로 다시 돌린 응답: stop_reason이 refusal이 아니면 보통 답
    out, _ = run(
        w.Wire([w.stream(w.text("대체 답"), w.tool("tu1", "add_todo", {"title": "a"}))]),
        refusal_fallback="default",
    )
    assert out.refused is False
    assert out.text == "대체 답"
    assert out.tool_calls == [ToolCall("tu1", "add_todo", {"title": "a"})]


def test_mid_answer_fallback_keeps_blocks_after_last_boundary():
    # W-9: 도구 호출은 경계 뒤 것만, 글자는 앞뒤를 이어 붙인다. 경계 앞 생각·도구 블록은 뺀다
    wire = w.Wire(
        [
            w.stream(
                w.text("앞 "),
                w.thinking("앞생각", "sig-a"),
                w.tool("tu-old", "delete_todo", {"todo_id": "x"}),
                w.fallback(),
                w.text("뒤"),
                w.tool("tu-new", "add_todo", {"title": "b"}),
            ),
            w.stream(w.text("끝")),
        ]
    )
    llm = wire.llm(refusal_fallback="default")
    out = llm.complete(PROMPT, USER, tool_specs(), 60)
    assert out.text == "앞 뒤"
    assert out.tool_calls == [ToolCall("tu-new", "add_todo", {"title": "b"})]
    assert [b.type for b in out.provider_content] == ["text", "fallback", "text", "tool_use"]
    messages = [
        *USER,
        LlmMessage(
            role="assistant", tool_calls=out.tool_calls, provider_content=out.provider_content
        ),
        LlmMessage(role="tool", content="{}", tool_call_id="tu-new"),
    ]
    llm.complete(PROMPT, messages, tool_specs(), 60)
    sent = wire.bodies[1]["messages"][1]["content"]
    assert [b["type"] for b in sent] == ["text", "fallback", "text", "tool_use"]
    assert sent[1]["from"] == {"model": w.TEST_MODEL}
    assert "tu-old" not in str(sent) and "앞생각" not in str(sent) and "sig-a" not in str(sent)


def test_only_last_boundary_counts_and_redacted_thinking_is_dropped():
    # 경계가 둘이면 마지막 경계 앞의 thinking·redacted_thinking·tool_use를 모두 뺀다
    wire = w.Wire(
        [
            w.stream(
                w.redacted_thinking("숨은-1"),
                w.text("하나 "),
                w.fallback(),
                w.tool("tu-mid", "add_todo", {"title": "m"}),
                w.text("둘 "),
                w.fallback(from_model="test-fallback", to_model="test-fallback-2"),
                w.thinking("뒤생각", "sig-b"),
                w.text("셋"),
            )
        ]
    )
    out = wire.llm(refusal_fallback="default").complete(PROMPT, USER, tool_specs(), 60)
    assert out.text == "하나 둘 셋"
    assert out.tool_calls == []
    kinds = [b.type for b in out.provider_content]
    assert kinds == ["text", "fallback", "text", "fallback", "thinking", "text"]


def test_fallback_model_refusal_is_still_refusal():
    out, _ = run(
        w.Wire([w.stream(w.fallback(), w.text("일부"), stop_reason="refusal")]),
        refusal_fallback="default",
    )
    assert out.refused is True
    assert out.text is None and out.tool_calls == []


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


def test_fallback_usage_sums_iterations_on_the_wire_and_logs_fallback(caplog):
    caplog.set_level(logging.INFO, logger="app.llm")
    iterations = [
        {"type": "message", **w.usage(100, 3, 30, 40)},
        {"type": "fallback_message", "model": "test-fallback", **w.usage(110, 20, 0, 5)},
    ]
    use = w.usage(110, 20, 0, 5, iterations=iterations)
    out, _ = run(w.Wire([w.stream(w.text("대체 답"), use=use)]), refusal_fallback="default")
    assert out.usage == TokenUsage(210, 23, 30, 45)
    assert "fallback=true" in caplog.text
    assert "test-fallback" not in caplog.text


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


# ---- stream: 글자 조각 (KAN-50 spec 3.3, 4.3 2, 4.6) ----


def stream_run(wire: w.Wire, **kwargs):
    got: list[LlmDelta] = []
    kwargs.setdefault("sleep", lambda _s: None)
    out = wire.llm(**kwargs).stream(PROMPT, USER, tool_specs(), 60.0, got.append)
    return out, got


def test_stream_sends_only_text_deltas_and_returns_same_result_as_complete():
    blocks = (
        w.thinking("생각-표시", "sig-1"),
        w.text("확인해 볼게요"),
        w.tool("tu1", "list_todos", {}),
    )
    out, got = stream_run(w.Wire([w.stream(*blocks)]))
    assert got == [LlmDelta("text", "확인해 볼게요")]  # 생각·서명·도구 입력 조각은 없음
    same, _ = run(w.Wire([w.stream(*blocks)]))
    assert (out.text, out.tool_calls) == (same.text, same.tool_calls)
    assert [b.type for b in out.provider_content] == ["thinking", "text", "tool_use"]


def test_stream_retry_after_sent_text_sends_restart_then_new_text():
    wire = w.Wire([w.stream(w.text("버릴 글자"), error_after=1), w.stream(w.text("다시 쓴 답"))])
    out, got = stream_run(wire)
    assert got == [
        LlmDelta("text", "버릴 글자"),
        LlmDelta("restart"),
        LlmDelta("text", "다시 쓴 답"),
    ]
    assert out.text == "다시 쓴 답"


def test_stream_retry_before_any_text_sends_no_restart():
    out, got = stream_run(w.Wire([w.error(529), w.stream(w.text("답"))]))
    assert got == [LlmDelta("text", "답")] and out.text == "답"


def test_stream_failure_without_retry_raises_after_partial_text():
    wire = w.Wire([w.stream(w.text("x"), error_after=1, error_type="invalid_request_error")])
    got: list[LlmDelta] = []
    with pytest.raises(LlmUnavailableError):
        wire.llm(sleep=lambda _s: None).stream(PROMPT, USER, tool_specs(), 60.0, got.append)
    assert got == [LlmDelta("text", "x")]  # 다시 하지 않으므로 restart 없음


def test_stream_with_fallback_switch_uses_beta_and_still_sends_text():
    wire = w.Wire([w.stream(w.text("대체 답"))])
    out, got = stream_run(wire, refusal_fallback="default")
    assert got == [LlmDelta("text", "대체 답")] and out.text == "대체 답"
    assert wire.requests[0].headers["anthropic-beta"] == FALLBACK_BETA


def test_stream_empty_text_delta_is_not_sent_and_causes_no_restart():
    """빈 text_delta는 글자가 아니다: 알리지 않고, 다시 시도 때 restart도 없다 (spec 4.6, R-1)."""
    wire = w.Wire([w.stream(w.text(""), error_after=1), w.stream(w.text("답"))])
    out, got = stream_run(wire)
    assert got == [LlmDelta("text", "답")]
    assert out.text == "답" and len(wire.requests) == 2
