"""AnthropicLlm 변환과 오류 처리. 실제 API는 부르지 않는다."""

import logging
import os
from types import SimpleNamespace

import pytest

from app.adapters.outbound.llm.anthropic_llm import (
    AnthropicLlm,
    LlmConfigError,
    to_anthropic_messages,
)
from app.application.assistant_tools import TOOL_SPECS
from app.application.ports import LlmMessage, ToolCall
from app.config import Settings
from app.container import build_llm
from app.domain.errors import LlmUnavailableError


class FakeMessages:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


def client_with(messages: FakeMessages):
    return SimpleNamespace(messages=messages)


def test_requires_model_and_key():
    with pytest.raises(LlmConfigError):
        AnthropicLlm(model=None, api_key="k", max_tokens=10, client=object())
    with pytest.raises(LlmConfigError):
        AnthropicLlm(model="m", api_key=None, max_tokens=10, client=object())
    with pytest.raises(LlmConfigError):
        build_llm(Settings(_env_file=None, llm_provider="anthropic"))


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


def test_failure_logs_error_type_only(caplog):
    # R-6: 원인 구분용 예외 종류만 남기고, 예외 메시지(요청 내용이 섞일 수 있음)는 남기지 않는다
    caplog.set_level(logging.WARNING, logger="app.llm")
    llm = AnthropicLlm("m", "k", 10, client=client_with(FakeMessages(error=RuntimeError("비밀"))))
    with pytest.raises(LlmUnavailableError):
        llm.complete("s", [LlmMessage(role="user", content="비밀")], [], 1.0)
    lines = [r.getMessage() for r in caplog.records if r.name == "app.llm"]
    assert lines == ["llm call failed error_type=RuntimeError"]


def test_complete_parses_text_and_tool_use():
    response = SimpleNamespace(
        content=[
            SimpleNamespace(type="text", text="추가할게요"),
            SimpleNamespace(type="tool_use", id="u1", name="add_todo", input={"title": "a"}),
            SimpleNamespace(
                type="tool_use", id="u2", name="list_todos", input='{"status": "OPEN"}'
            ),
        ]
    )
    fm = FakeMessages(response=response)
    llm = AnthropicLlm(model="m", api_key="k", max_tokens=55, client=client_with(fm))
    out = llm.complete("sys", [LlmMessage(role="user", content="hi")], TOOL_SPECS, 7.5)
    assert out.text == "추가할게요"
    assert [(c.id, c.name, c.arguments) for c in out.tool_calls] == [
        ("u1", "add_todo", {"title": "a"}),
        ("u2", "list_todos", {"status": "OPEN"}),
    ]
    assert fm.kwargs["model"] == "m"
    assert fm.kwargs["max_tokens"] == 55
    assert fm.kwargs["timeout"] == 7.5
    assert fm.kwargs["system"] == "sys"
    assert {t["name"] for t in fm.kwargs["tools"]} == {
        "add_todo",
        "list_todos",
        "complete_todo",
        "update_todo",
        "delete_todo",
        "get_briefing",
        "list_upcoming",
    }


def test_errors_become_llm_unavailable():
    for err in (TimeoutError(), RuntimeError("x"), LlmUnavailableError()):
        llm = AnthropicLlm("m", "k", 10, client=client_with(FakeMessages(error=err)))
        with pytest.raises(LlmUnavailableError):
            llm.complete("s", [], [], 1.0)


def test_builds_real_client_without_calling_api():
    llm = AnthropicLlm("m", "k", 10)
    assert llm._client is not None


@pytest.mark.live
@pytest.mark.skipif(
    not (os.getenv("ANTHROPIC_API_KEY") and os.getenv("ASSISTANT_LLM_MODEL")),
    reason="실제 API 키와 모델이 있을 때만 돈다",
)
def test_live_round_trip():
    settings = Settings(llm_provider="anthropic")
    llm = build_llm(settings)
    out = llm.complete(
        "짧게 답해.", [LlmMessage(role="user", content="안녕이라고만 답해")], TOOL_SPECS, 30
    )
    assert out.text or out.tool_calls
