"""인수 테스트 공용 도우미. 공개 HTTP API와 하네스(FakeLlm, FixedClock)만 쓴다.

기대값은 docs/specs/KAN-4/spec.md와 docs/planning/ 문서에서 가져온다.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from itertools import count
from typing import Any

from fastapi.testclient import TestClient

from app.adapters.outbound.llm.fake import FakeLlm
from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers

_call_ids = count(1)


def h(user: str = "alice") -> dict[str, str]:
    return headers(user)


def parse_utc(value: str) -> datetime:
    """spec 4장: 응답 시각은 ISO-8601 UTC."""
    dt = datetime.fromisoformat(value)
    assert dt.tzinfo is not None, f"시각에 시간대가 없다: {value}"
    assert dt.utcoffset().total_seconds() == 0, f"UTC가 아니다: {value}"
    return dt.astimezone(UTC)


def create_conversation(client: TestClient, user: str = "alice", title: str | None = None) -> str:
    body: dict[str, Any] = {} if title is None else {"title": title}
    resp = client.post("/v1/conversations", json=body, headers=h(user))
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


# FakeLlm 각본(fake_llm.queue)이 비면 기본 답변 "알겠어요."로 끝난다
# (app/adapters/outbound/llm/fake.py DEFAULT_REPLY). 한도 채우기처럼 반복 전송할 때
# 각본 없이 send()만 불러도 201이다.
def send(client: TestClient, conv_id: str, content: str, user: str = "alice"):
    return client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": content}, headers=h(user)
    )


def history(client: TestClient, conv_id: str, user: str = "alice") -> list[dict[str, Any]]:
    resp = client.get(f"/v1/conversations/{conv_id}/messages", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


# status를 생략하면(None) GET /v1/todos는 OPEN·DONE 전체를 돌려준다(KAN-4 spec 4장).
# OPEN만 보려면 status="OPEN"을 넘긴다.
def todos(client: TestClient, user: str = "alice", status: str | None = None) -> list[dict]:
    params = {} if status is None else {"status": status}
    resp = client.get("/v1/todos", params=params, headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def tool_call(name: str, **arguments: Any) -> ToolCall:
    return ToolCall(id=f"call_{next(_call_ids)}", name=name, arguments=arguments)


def tool_response(*calls: ToolCall) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=list(calls))


def tool_results(fake_llm: FakeLlm, call_index: int = -1) -> dict[str, Any]:
    """LLM 호출 하나가 받은 messages 중 role=tool 결과를 tool_call_id → JSON으로 모은다."""
    msgs = fake_llm.calls[call_index].messages
    out: dict[str, Any] = {}
    for m in msgs:
        if m.role == "tool":
            out[m.tool_call_id] = json.loads(m.content)
    return out


def chat_with_tool(
    client: TestClient,
    fake_llm: FakeLlm,
    conv_id: str,
    call: ToolCall,
    final_text: str = "처리했어요.",
    content: str = "도구를 써줘",
    user: str = "alice",
) -> tuple[Any, Any]:
    """LLM이 도구 하나를 부르고 텍스트로 끝나는 각본으로 메시지를 보낸다.

    (HTTP 응답, 그 도구 호출의 결과 JSON)을 돌려준다.
    """
    fake_llm.queue(tool_response(call), final_text)
    resp = send(client, conv_id, content, user=user)
    assert resp.status_code == 201, resp.text
    result = tool_results(fake_llm, -1)[call.id]
    return resp, result


def add_todo_via_chat(
    client: TestClient,
    fake_llm: FakeLlm,
    conv_id: str,
    title: str,
    due_date: str | None = None,
    user: str = "alice",
) -> dict[str, Any]:
    args: dict[str, Any] = {"title": title}
    if due_date is not None:
        args["due_date"] = due_date
    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("add_todo", **args), user=user)
    assert "todo" in result, result
    return result["todo"]


def complete_todo_via_chat(
    client: TestClient, fake_llm: FakeLlm, conv_id: str, todo_id: str, user: str = "alice"
) -> dict[str, Any]:
    _, result = chat_with_tool(
        client, fake_llm, conv_id, tool_call("complete_todo", todo_id=todo_id), user=user
    )
    return result


def assert_error(resp, status: int, code: str) -> None:
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert body["error"]["code"] == code, body
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
