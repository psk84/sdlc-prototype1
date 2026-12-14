"""AnthropicLlm (KAN-46 spec 4장). 공식 SDK의 스트리밍 도우미로 Messages API를 LlmPort로 감싼다.

모델 이름과 키는 환경 변수로만 받는다. 실패는 모두 LlmUnavailableError로 바꾼다.
동기 전송도 `messages.stream(...)` + `get_final_message()`로 받는다(4,096 토큰과 생각 시간).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from typing import Any, Literal

import anthropic

from app.application.ports import (
    LlmDelta,
    LlmMessage,
    LlmResponse,
    SystemPrompt,
    ToolCall,
    ToolSpec,
)
from app.domain.errors import LlmUnavailableError
from app.domain.models import TokenUsage

logger = logging.getLogger("app.llm")

CACHE_MARK = {"type": "ephemeral"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_ATTEMPTS = 3  # 처음 1번 + 다시 2번 (spec 4.6)
RETRY_WAITS_S = (0.5, 1.0)
SDK_TIMEOUT_CAP_S = 20.0  # 시도마다 SDK timeout = min(남은 시간, 20초) (G2 검토)
# 스트림 중간 error 이벤트는 HTTP 200의 APIStatusError로 온다. 본문 error.type으로 가린다
RETRYABLE_ERROR_TYPES = frozenset({"overloaded_error", "rate_limit_error", "api_error"})
RETRYABLE_ERRORS = (
    anthropic.RateLimitError,
    anthropic.InternalServerError,  # 5xx, OverloadedError(529) 포함
    anthropic.APIConnectionError,  # APITimeoutError 포함
)
_PARSED_STOPS = frozenset({"end_turn", "stop_sequence", "tool_use", "max_tokens"})
_DROPPED_BEFORE_FALLBACK = frozenset({"thinking", "redacted_thinking", "tool_use"})
_USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


class LlmConfigError(RuntimeError):
    pass


class UnusableResponseError(Exception):
    """응답을 답으로 쓸 수 없다(잘린 도구 입력, 처리하지 않는 stop_reason, 깨진 JSON)."""


class DeadlineExceededError(Exception):
    """스트림 도중 요청 마감을 넘었다 (spec 4.3)."""


def to_anthropic_messages(messages: list[LlmMessage]) -> list[dict[str, Any]]:
    """LlmMessage 목록을 Messages API 형식으로 바꾼다.

    tool 역할은 user 메시지의 tool_result 블록이 되고, 연속된 tool 결과는 한 메시지로 묶는다.
    맥락을 최근 20개로 자르면 맨 앞이 비서 답변일 수 있다. Messages API의 대화는 user 차례로
    시작해야 하므로 맨 앞의 비서 답변은 뺀다(POL-5는 "20개까지"라 줄어드는 것은 허용, R-7).
    어댑터가 준 응답 블록(provider_content)이 있으면 고치지 않고 그대로 넘긴다(AC18-6).
    """
    start = 0
    while start < len(messages) and messages[start].role == "assistant":
        start += 1
    out: list[dict[str, Any]] = []
    for m in messages[start:]:
        if m.role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
        elif m.role == "assistant" and m.provider_content:
            out.append({"role": "assistant", "content": list(m.provider_content)})
        elif m.role == "assistant" and m.tool_calls:
            blocks: list[dict[str, Any]] = []
            if m.content:
                blocks.append({"type": "text", "text": m.content})
            for call in m.tool_calls:
                blocks.append(
                    {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
                )
            out.append({"role": "assistant", "content": blocks})
        else:
            out.append({"role": m.role, "content": m.content or ""})
    return out


def to_anthropic_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    """레지스트리 순서 그대로. 마지막 도구에만 캐시 표시 (spec 4.1, 4.2)."""
    out: list[dict[str, Any]] = [
        {"name": t.name, "description": t.description, "input_schema": t.input_schema}
        for t in tools
    ]
    if out:
        out[-1]["cache_control"] = CACHE_MARK
    return out


def to_anthropic_system(system: SystemPrompt) -> list[dict[str, Any]]:
    return [
        {"type": "text", "text": system.stable, "cache_control": CACHE_MARK},
        {"type": "text", "text": system.context},
    ]


def usage_of(message: Any) -> TokenUsage:
    """성공 호출 하나의 사용량 (spec 4.7). 서버 쪽 대체면 usage.iterations 항목들의 합."""
    usage = getattr(message, "usage", None)
    items = [
        i
        for i in (getattr(usage, "iterations", None) or [])
        if all(hasattr(i, name) for name in _USAGE_FIELDS)
    ]
    total = TokenUsage()
    for item in items or ([usage] if usage is not None else []):
        values = (getattr(item, name, 0) or 0 for name in _USAGE_FIELDS)
        total = total + TokenUsage(*values)
    return total


def _after_fallback(blocks: list[Any]) -> list[Any]:
    """답 도중 대체면 마지막 fallback 앞의 생각·도구 호출 블록을 뺀다 (spec 4.5, W-9)."""
    marks = [i for i, b in enumerate(blocks) if getattr(b, "type", None) == "fallback"]
    if not marks:
        return blocks
    return [
        b
        for i, b in enumerate(blocks)
        if i >= marks[-1] or getattr(b, "type", None) not in _DROPPED_BEFORE_FALLBACK
    ]


def from_anthropic_message(message: Any) -> LlmResponse:
    """최종 메시지를 해석한다. stop_reason을 내용보다 먼저 본다 (spec 4.3 표)."""
    usage = usage_of(message)
    stop = getattr(message, "stop_reason", None)
    if stop == "refusal":
        return LlmResponse(text=None, refused=True, usage=usage)
    if stop not in _PARSED_STOPS:
        raise UnusableResponseError()
    blocks = _after_fallback(list(getattr(message, "content", None) or []))
    texts: list[str] = []
    calls: list[ToolCall] = []
    for block in blocks:
        kind = getattr(block, "type", None)
        if kind == "text":
            texts.append(block.text)
        elif kind == "tool_use":
            args = block.input
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError as exc:
                    raise UnusableResponseError() from exc
            calls.append(ToolCall(id=block.id, name=block.name, arguments=dict(args or {})))
    if stop == "max_tokens" and calls:
        raise UnusableResponseError()  # 잘린 도구 입력은 실행하지 않는다 (W-5)
    text = "".join(texts).strip() or None
    return LlmResponse(text=text, tool_calls=calls, usage=usage, provider_content=tuple(blocks))


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, RETRYABLE_ERRORS):
        return True
    return isinstance(exc, anthropic.APIStatusError) and exc.type in RETRYABLE_ERROR_TYPES


def _retry_after_s(exc: Exception) -> float:
    response = getattr(exc, "response", None)
    value = response.headers.get("retry-after") if response is not None else None
    try:
        return max(float(value), 0.0) if value is not None else 0.0
    except ValueError:
        return 0.0


def _used_fallback(message: Any) -> bool:
    if any(getattr(b, "type", None) == "fallback" for b in getattr(message, "content", []) or []):
        return True
    items = getattr(getattr(message, "usage", None), "iterations", None) or []
    return any(getattr(i, "type", None) == "fallback_message" for i in items)


class AnthropicLlm:
    def __init__(
        self,
        model: str,
        api_key: str,
        max_tokens: int,
        effort: str | None = None,
        refusal_fallback: Literal["default"] | None = None,
        client: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._model = model
        self._max_tokens = max_tokens
        self._effort = effort
        self._fallback = refusal_fallback
        if client is None:
            # SDK는 스스로 다시 하지 않는다. 다시 시도는 이 어댑터가 마감 안에서 한다 (spec 4.6)
            client = anthropic.Anthropic(api_key=api_key, max_retries=0)
        self._client = client
        self._sleep = sleep
        self._monotonic = monotonic

    def complete(
        self,
        system: SystemPrompt,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
    ) -> LlmResponse:
        return self._call(system, messages, tools, timeout_s, None)

    def stream(
        self,
        system: SystemPrompt,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
        on_delta: Callable[[LlmDelta], None],
    ) -> LlmResponse:
        """complete와 같고 text_delta만 on_delta로 알린다 (KAN-50, spec 4.3 2)."""
        return self._call(system, messages, tools, timeout_s, on_delta)

    def _call(
        self,
        system: SystemPrompt,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
        on_delta: Callable[[LlmDelta], None] | None,
    ) -> LlmResponse:
        deadline = self._monotonic() + timeout_s
        request = self._request(system, messages, tools)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            streamed: list[str] = []
            try:
                message = self._attempt(request, deadline, on_delta, streamed)
                response = from_anthropic_message(message)
            except Exception as exc:
                wait = self._retry_wait(exc, attempt, deadline)
                self._log_failure(exc, attempt, retry=wait is not None)
                if wait is None:
                    raise LlmUnavailableError() from exc
                if streamed and on_delta is not None:
                    on_delta(LlmDelta("restart"))  # 흘려 보낸 글자는 무효 (spec 4.6, W-8)
                self._sleep(wait)
                continue
            self._log_ok(message, response, attempt)
            return response
        raise AssertionError("unreachable")  # pragma: no cover

    def _request(
        self, system: SystemPrompt, messages: list[LlmMessage], tools: list[ToolSpec]
    ) -> dict[str, Any]:
        """호출 인자 (spec 4.1 표). thinking·temperature·tool_choice 등은 보내지 않는다."""
        request: dict[str, Any] = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": to_anthropic_system(system),
            "messages": to_anthropic_messages(messages),
        }
        if tools:
            request["tools"] = to_anthropic_tools(tools)
        if self._effort:
            request["output_config"] = {"effort": self._effort}
        if self._fallback:  # 서버 쪽 대체 (spec 4.5): beta 경로, 헤더, 본문 한 칸
            request["betas"] = [FALLBACK_BETA]
            request["fallbacks"] = self._fallback
        return request

    def _attempt(
        self,
        request: dict[str, Any],
        deadline: float,
        on_delta: Callable[[LlmDelta], None] | None,
        streamed: list[str],
    ) -> Any:
        remaining = deadline - self._monotonic()
        if remaining <= 0:
            raise DeadlineExceededError()
        api = self._client.beta.messages if self._fallback else self._client.messages
        with api.stream(**request, timeout=min(remaining, SDK_TIMEOUT_CAP_S)) as stream:
            for event in stream:
                if self._monotonic() > deadline:
                    raise DeadlineExceededError()
                delta = getattr(event, "delta", None)
                if (
                    on_delta
                    and event.type == "content_block_delta"
                    and delta.type == "text_delta"
                    and delta.text  # 빈 조각은 글자가 아니다: restart도 만들지 않는다 (R-1)
                ):
                    streamed.append(delta.text)  # 생각·서명·도구 입력 조각은 알리지 않는다
                    on_delta(LlmDelta("text", delta.text))
            return stream.get_final_message()

    def _retry_wait(self, exc: Exception, attempt: int, deadline: float) -> float | None:
        """다시 할 때 기다릴 초. 다시 하지 않으면 None (spec 4.6, SQ-6)."""
        if attempt >= MAX_ATTEMPTS or not _is_retryable(exc):
            return None
        wait = max(RETRY_WAITS_S[attempt - 1], _retry_after_s(exc))
        if self._monotonic() + wait >= deadline:
            return None  # 기다린 뒤 남은 시간이 없으면 기다리지 않고 실패
        return wait

    def _log_ok(self, message: Any, response: LlmResponse, attempt: int) -> None:
        u = response.usage
        logger.info(
            "llm call ok attempt=%d stop_reason=%s input_tokens=%d output_tokens=%d "
            "cache_read=%d cache_write=%d fallback=%s",
            attempt,
            getattr(message, "stop_reason", None),
            u.input_tokens,
            u.output_tokens,
            u.cache_read_tokens,
            u.cache_write_tokens,
            str(_used_fallback(message)).lower(),
        )

    def _log_failure(self, exc: Exception, attempt: int, retry: bool) -> None:
        # 예외 메시지·응답 본문은 남기지 않는다. SDK 오류 메시지는 본문 일부를 담는다 (R-6, POL-17)
        status = isinstance(exc, anthropic.APIStatusError)
        logger.warning(
            "llm call failed error_type=%s status=%s api_error_type=%s api_request_id=%s "
            "attempt=%d retry=%s",
            type(exc).__name__,
            exc.status_code if status else "-",
            (exc.type or "-") if status else "-",
            (exc.request_id or "-") if status else "-",
            attempt,
            str(retry).lower(),
        )
