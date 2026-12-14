"""실제 어댑터를 키 없이 시험하는 도우미 (KAN-46 spec 11.1). Dev 단위·QA 인수 테스트가 같이 쓴다.

SDK 2.20은 HTTP에 httpx2를 쓰므로 `httpx2.MockTransport`로 가로챈다. 각본은 응답 목록이고,
받은 요청은 `wire.requests`(헤더와 JSON 본문)에 남는다. 모델 값과 키는 가짜 문자열이다.

    wire = Wire([stream(text("안녕")), error(529), stream(tool("tu1", "add_todo", {"title": "a"}))])
    llm = wire.llm()                 # AnthropicLlm(model="test-model", client=wire.client(), ...)
    wire.bodies[0]["system"]         # 첫 요청 본문
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

import anthropic
import httpx2

from app.adapters.outbound.llm.anthropic_llm import AnthropicLlm

TEST_MODEL = "test-model"
TEST_KEY = "test-key"


# ---- 내용 블록 (content_block_start의 모양과 조각) ----


def text(value: str) -> dict[str, Any]:
    return {
        "start": {"type": "text", "text": ""},
        "deltas": [{"type": "text_delta", "text": value}],
    }


def thinking(value: str, signature: str) -> dict[str, Any]:
    return {
        "start": {"type": "thinking", "thinking": "", "signature": ""},
        "deltas": [
            {"type": "thinking_delta", "thinking": value},
            {"type": "signature_delta", "signature": signature},
        ],
    }


def redacted_thinking(data: str) -> dict[str, Any]:
    """암호화된 생각 블록. 조각이 없다."""
    return {"start": {"type": "redacted_thinking", "data": data}, "deltas": []}


def tool(tool_id: str, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {
        "start": {"type": "tool_use", "id": tool_id, "name": name, "input": {}},
        "deltas": [{"type": "input_json_delta", "partial_json": json.dumps(arguments)}],
    }


def fallback(from_model: str = TEST_MODEL, to_model: str = "test-fallback") -> dict[str, Any]:
    """답 도중 대체 경계 (beta). 조각이 없다."""
    return {
        "start": {
            "type": "fallback",
            "from": {"model": from_model},
            "to": {"model": to_model},
            "trigger": {"type": "refusal", "category": None},
        },
        "deltas": [],
    }


# ---- 응답 ----


def usage(
    input_tokens: int = 10,
    output_tokens: int = 5,
    cache_read: int = 0,
    cache_write: int = 0,
    iterations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write,
    }
    if iterations is not None:
        out["iterations"] = iterations
    return out


def sse_events(
    blocks: Iterable[dict[str, Any]],
    stop_reason: str | None = None,
    use: dict[str, Any] | None = None,
    error_after: int | None = None,
    error_type: str = "overloaded_error",
) -> list[dict[str, Any]]:
    """message_start → 블록마다 start/delta/stop → message_delta → message_stop.

    error_after=n이면 n번째 블록까지 보낸 뒤 `event: error`로 끊는다(스트림 중간 오류).
    """
    blocks = list(blocks)
    if stop_reason is None:
        stop_reason = (
            "tool_use" if any(b["start"]["type"] == "tool_use" for b in blocks) else ("end_turn")
        )
    use = use or usage()
    start_usage = {k: v for k, v in use.items() if k != "iterations"}
    events: list[dict[str, Any]] = [
        {
            "type": "message_start",
            "message": {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": TEST_MODEL,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {**start_usage, "output_tokens": 1},
            },
        }
    ]
    for index, block in enumerate(blocks):
        if error_after is not None and index >= error_after:
            break
        events.append(
            {"type": "content_block_start", "index": index, "content_block": block["start"]}
        )
        for delta in block["deltas"]:
            events.append({"type": "content_block_delta", "index": index, "delta": delta})
        events.append({"type": "content_block_stop", "index": index})
    if error_after is not None:
        events.append({"type": "error", "error": {"type": error_type, "message": "test"}})
        return events
    events.append(
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": use,
        }
    )
    events.append({"type": "message_stop"})
    return events


def stream(*blocks: dict[str, Any], **kwargs: Any) -> httpx2.Response:
    body = "".join(
        f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"
        for e in sse_events(blocks, **kwargs)
    )
    return httpx2.Response(
        200, headers={"content-type": "text/event-stream"}, content=body.encode()
    )


def error(
    status: int,
    error_type: str | None = None,
    retry_after: float | None = None,
    request_id: str = "req_test",
) -> httpx2.Response:
    error_type = error_type or {
        429: "rate_limit_error",
        529: "overloaded_error",
        400: "invalid_request_error",
        401: "authentication_error",
    }.get(status, "api_error")
    headers = {"request-id": request_id}
    if retry_after is not None:
        headers["retry-after"] = str(retry_after)
    return httpx2.Response(
        status,
        headers=headers,
        json={"type": "error", "error": {"type": error_type, "message": "test body text"}},
    )


# ---- 각본 ----

Step = httpx2.Response | Callable[[httpx2.Request], httpx2.Response]


@dataclass
class Wire:
    """각본 응답을 차례로 돌려주는 MockTransport. 각본이 비면 테스트 실패로 본다."""

    script: list[Step] = field(default_factory=list)
    requests: list[httpx2.Request] = field(default_factory=list)

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        assert self.script, "Wire 각본이 비었다 (예상보다 HTTP 호출이 많음)"
        step = self.script.pop(0)
        return step(request) if callable(step) else step

    @property
    def bodies(self) -> list[dict[str, Any]]:
        return [json.loads(r.content) for r in self.requests]

    def client(self) -> anthropic.Anthropic:
        return anthropic.Anthropic(
            api_key=TEST_KEY,
            max_retries=0,
            http_client=httpx2.Client(transport=httpx2.MockTransport(self.handler)),
        )

    def llm(self, **kwargs: Any) -> AnthropicLlm:
        """기다리지 않는 실제 어댑터. sleep·monotonic·effort·refusal_fallback 등을 덮을 수 있다."""
        kwargs.setdefault("sleep", lambda _s: None)
        return AnthropicLlm(
            model=kwargs.pop("model", TEST_MODEL),
            api_key=TEST_KEY,
            max_tokens=kwargs.pop("max_tokens", 4096),
            client=self.client(),
            **kwargs,
        )
