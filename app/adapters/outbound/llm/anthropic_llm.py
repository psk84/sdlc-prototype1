"""AnthropicLlm (spec 6장). Messages API의 tool use를 LlmPort로 감싼다.

모델 이름과 키는 환경 변수로만 받는다. 어떤 오류든 LlmUnavailableError로 바꾼다.
"""

from __future__ import annotations

import json
from typing import Any

from app.application.ports import LlmMessage, LlmResponse, ToolCall, ToolSpec
from app.domain.errors import LlmUnavailableError


class LlmConfigError(RuntimeError):
    pass


def to_anthropic_messages(messages: list[LlmMessage]) -> list[dict[str, Any]]:
    """LlmMessage 목록을 Messages API 형식으로 바꾼다.

    tool 역할은 user 메시지의 tool_result 블록이 되고, 연속된 tool 결과는 한 메시지로 묶는다.
    """
    out: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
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
    return [
        {"name": t.name, "description": t.description, "input_schema": t.input_schema}
        for t in tools
    ]


def from_anthropic_response(response: Any) -> LlmResponse:
    texts: list[str] = []
    calls: list[ToolCall] = []
    for block in getattr(response, "content", []) or []:
        kind = getattr(block, "type", None)
        if kind == "text":
            texts.append(block.text)
        elif kind == "tool_use":
            args = block.input
            if isinstance(args, str):
                args = json.loads(args)
            calls.append(ToolCall(id=block.id, name=block.name, arguments=dict(args or {})))
    text = "".join(texts).strip() or None
    return LlmResponse(text=text, tool_calls=calls)


class AnthropicLlm:
    def __init__(
        self,
        model: str | None,
        api_key: str | None,
        max_tokens: int,
        client: Any | None = None,
    ) -> None:
        if not model or not api_key:
            raise LlmConfigError(
                "LLM_PROVIDER=anthropic에는 ASSISTANT_LLM_MODEL과 ANTHROPIC_API_KEY가 필요해요."
            )
        self._model = model
        self._max_tokens = max_tokens
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key, max_retries=0)
        self._client = client

    def complete(
        self,
        system: str,
        messages: list[LlmMessage],
        tools: list[ToolSpec],
        timeout_s: float,
    ) -> LlmResponse:
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=to_anthropic_messages(messages),
                tools=to_anthropic_tools(tools),
                timeout=timeout_s,
            )
            return from_anthropic_response(response)
        except LlmUnavailableError:
            raise
        except Exception as exc:  # SDK 오류, 타임아웃, 파싱 오류 모두
            raise LlmUnavailableError() from exc
