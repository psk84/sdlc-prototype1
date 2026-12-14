"""모델 거절 처리 (KAN-46 spec 5.1, POL-47, Q-27). 가짜 LLM의 refused 응답으로 재현한다."""

from __future__ import annotations

import logging

from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.application.notices import REFUSAL_REPLY
from app.application.ports import LlmResponse, ToolCall
from app.domain.models import TokenUsage
from tests.conftest import headers


def _conv(client) -> str:
    return client.post("/v1/conversations", headers=headers(), json={}).json()["id"]


def _send(client, cid, text="추가해줘"):
    return client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": text}
    )


def _refusal(usage: TokenUsage | None = None) -> LlmResponse:
    return LlmResponse(text=None, refused=True, usage=usage or TokenUsage(5, 1))


def test_refusal_saves_fixed_reply_and_drops_staged_changes(client, container, fake_llm, caplog):
    caplog.set_level(logging.INFO, logger="app.chat")
    cid = _conv(client)
    fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[ToolCall("c1", "add_todo", {"title": "우유 사기"})],
            usage=TokenUsage(100, 20, 30, 40),
        ),
        _refusal(TokenUsage(100, 20, 30, 40)),
    )
    r = _send(client, cid)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["assistant_message"]["content"] == REFUSAL_REPLY
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["ai_generated"] is True  # W-7
    assert client.get("/v1/todos", headers=headers()).json()["items"] == []
    with container.uow_factory() as uow:
        rows = uow.session.query(ActivityRecordRow).all()
        states = [(row.tool_name, row.state) for row in rows]
        user, assistant = uow.messages.list_all(cid)
    assert states == [("add_todo", "CANCELLED")]  # W-6
    assert user.usage is None
    assert assistant.usage == TokenUsage(200, 40, 60, 80)
    assert "reply refused" in caplog.text


def test_refusal_discards_approval_drafts(client, container, fake_llm):
    cid = _conv(client)
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "delete_todo", {"todo_id": todo.id})]),
        _refusal(),
    )
    assert _send(client, cid, "지워줘").status_code == 201
    assert client.get("/v1/approvals", headers=headers()).json()["items"] == []
    assert [t["title"] for t in client.get("/v1/todos", headers=headers()).json()["items"]] == [
        "보고서"
    ]


def test_refusal_counts_toward_daily_limit(client, settings, fake_llm):
    # Q-27: 사용자 메시지가 저장되므로 하루 한도에 센다
    cid = _conv(client)
    for _ in range(settings.daily_message_limit):
        fake_llm.queue(_refusal())
        assert _send(client, cid, "x").status_code == 201
    r = _send(client, cid, "x")
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "DAILY_LIMIT_EXCEEDED"


def test_chat_result_carries_refused_and_usage(container, fake_llm):
    cid = container.conversations.create("alice", None).id
    fake_llm.queue(_refusal(TokenUsage(7, 3)))
    result = container.chat.send("alice", cid, "질문")
    assert (result.refused, result.usage) == (True, TokenUsage(7, 3))
    fake_llm.queue(LlmResponse(text="답", usage=TokenUsage(1, 2)))
    result = container.chat.send("alice", cid, "질문")
    assert (result.refused, result.usage) == (False, TokenUsage(1, 2))
