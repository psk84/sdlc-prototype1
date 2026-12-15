"""승인 API와 메시지 전송의 묻기 흐름 (KAN-36 spec 4.4·5장, POL-42·43·44)."""

from __future__ import annotations

from app.adapters.outbound.llm.fake import FakeLlm
from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers


def new_conversation(client, user: str = "alice") -> str:
    return client.post("/v1/conversations", json={}, headers=headers(user)).json()["id"]


def add_todo(container, title: str, user: str = "alice") -> str:
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
    return todo.id


def ask_delete(client, fake_llm: FakeLlm, cid: str, todo_id: str, reply: str = "승인해 주세요."):
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "delete_todo", {"todo_id": todo_id})]),
        reply,
    )
    resp = client.post(
        f"/v1/conversations/{cid}/messages", json={"content": "지워줘"}, headers=headers()
    )
    assert resp.status_code == 201, resp.text
    return resp


def pending(client, user: str = "alice") -> list[dict]:
    resp = client.get("/v1/approvals", headers=headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def decide(client, approval_id: str, body, user: str = "alice"):
    return client.post(f"/v1/approvals/{approval_id}/decision", json=body, headers=headers(user))


def test_send_with_delete_creates_pending_approval(client, container, fake_llm, clock):
    cid = new_conversation(client)
    todo_id = add_todo(container, "보고서")
    ask_delete(client, fake_llm, cid, todo_id)

    (item,) = pending(client)
    assert set(item) == {
        "id",
        "conversation_id",
        "tool_name",
        "target_title",
        "status",
        "created_at",
        "expires_at",
        "kind",
        "choices",
        "call",
    }  # 도구 입력은 주지 않는다 (W-7). 종류 칸 셋은 KAN-56 spec 5.1 (기대 바뀜 16.1)
    assert (item["kind"], item["choices"], item["call"]) == (
        "TOOL",
        ["ONCE", "CONVERSATION", "DENY"],
        None,
    )
    assert (item["conversation_id"], item["tool_name"], item["target_title"], item["status"]) == (
        cid,
        "delete_todo",
        "보고서",
        "PENDING",
    )
    assert item["created_at"] == "2026-12-12T03:00:00Z"
    assert item["expires_at"] == "2026-12-13T03:00:00Z"
    assert [t["id"] for t in client.get("/v1/todos", headers=headers()).json()["items"]] == [
        todo_id
    ]
    assert pending(client, "bob") == []


def test_list_rejects_other_status(client):
    resp = client.get("/v1/approvals?status=ALLOWED", headers=headers())
    assert (resp.status_code, resp.json()["error"]["code"]) == (400, "INVALID_REQUEST")
    assert client.get("/v1/approvals").status_code == 401


def test_decision_once_response_and_history(client, container, fake_llm, clock):
    cid = new_conversation(client)
    todo_id = add_todo(container, "보고서")
    ask_delete(client, fake_llm, cid, todo_id)
    (item,) = pending(client)
    calls = len(fake_llm.calls)
    clock.advance(minutes=1)

    resp = decide(client, item["id"], {"choice": "ONCE", "extra": 1})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["approval"]["status"] == "ALLOWED"
    assert (body["approval"]["scope"], body["approval"]["result_code"]) == ("ONCE", "OK")
    assert body["approval"]["decided_at"] == "2026-12-12T03:01:00Z"
    notice = body["notice_message"]
    assert (notice["role"], notice["ai_generated"]) == ("notice", False)
    assert notice["content"] == '할 일 "보고서"을(를) 지웠어요.'
    assert len(fake_llm.calls) == calls  # LLM을 부르지 않는다
    assert client.get("/v1/todos", headers=headers()).json()["items"] == []
    assert pending(client) == []

    hist = client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]
    assert [(m["role"], m["ai_generated"]) for m in hist] == [
        ("user", False),
        ("assistant", True),
        ("notice", False),
    ]


def test_decision_errors(client, container, fake_llm, clock):
    cid = new_conversation(client)
    ask_delete(client, fake_llm, cid, add_todo(container, "보고서"))
    (item,) = pending(client)

    for body in ({}, {"choice": "ALWAYS"}, {"choice": None}):
        resp = decide(client, item["id"], body)
        assert (resp.status_code, resp.json()["error"]["code"]) == (400, "INVALID_REQUEST")
    resp = decide(client, item["id"], {"choice": "ONCE"}, user="bob")
    assert (resp.status_code, resp.json()["error"]["code"]) == (404, "APPROVAL_NOT_FOUND")
    resp = decide(client, "no-such-id", {"choice": "ONCE"})
    assert resp.status_code == 404
    assert decide(client, item["id"], {"choice": "DENY"}).status_code == 200
    resp = decide(client, item["id"], {"choice": "ONCE"})
    assert (resp.status_code, resp.json()["error"]["code"]) == (409, "APPROVAL_ALREADY_DECIDED")


def test_expired_approval_is_not_listed_and_cannot_be_decided(client, container, fake_llm, clock):
    cid = new_conversation(client)
    ask_delete(client, fake_llm, cid, add_todo(container, "보고서"))
    (item,) = pending(client)
    clock.advance(hours=24)
    assert pending(client) == []
    assert decide(client, item["id"], {"choice": "ONCE"}).status_code == 409


def test_conversation_grant_skips_asking_in_same_conversation_only(
    client, container, fake_llm, clock
):
    cid = new_conversation(client)
    ask_delete(client, fake_llm, cid, add_todo(container, "첫째"))
    (item,) = pending(client)
    assert decide(client, item["id"], {"choice": "CONVERSATION"}).status_code == 200

    second = add_todo(container, "둘째")
    ask_delete(client, fake_llm, cid, second)
    assert pending(client) == []
    assert client.get("/v1/todos", headers=headers()).json()["items"] == []

    other = new_conversation(client)
    ask_delete(client, fake_llm, other, add_todo(container, "셋째"))
    assert [a["conversation_id"] for a in pending(client)] == [other]


def test_notice_is_not_sent_to_llm(client, container, fake_llm):
    cid = new_conversation(client)
    ask_delete(client, fake_llm, cid, add_todo(container, "보고서"))
    (item,) = pending(client)
    decide(client, item["id"], {"choice": "DENY"})

    fake_llm.queue("네.")
    resp = client.post(
        f"/v1/conversations/{cid}/messages", json={"content": "다음"}, headers=headers()
    )
    assert resp.status_code == 201
    sent = fake_llm.calls[-1].messages
    assert [m.role for m in sent] == ["user", "assistant", "user"]  # 알림은 맥락에 없다 (SQ-1)
    assert all("거부했어요" not in m.content for m in sent)


def test_ask_result_tells_llm_not_to_claim_approval(client, container, fake_llm):
    cid = new_conversation(client)
    todo_id = add_todo(container, "보고서")
    ask_delete(client, fake_llm, cid, todo_id)
    tool_message = fake_llm.calls[-1].messages[-1]
    assert '"approval_required": true' in tool_message.content
    assert "승인했다고 말하지 마세요" in tool_message.content


def test_failed_send_does_not_save_drafts(client, container, fake_llm, clock):
    from app.adapters.outbound.llm.fake import FakeStep

    cid = new_conversation(client)
    todo_id = add_todo(container, "보고서")
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "delete_todo", {"todo_id": todo_id})])
    )
    fake_llm.extend([FakeStep(error=TimeoutError())])
    resp = client.post(
        f"/v1/conversations/{cid}/messages", json={"content": "지워줘"}, headers=headers()
    )
    assert resp.status_code == 503
    assert pending(client) == []


def test_pending_limit_refuses_new_approval(client, container, fake_llm, clock):
    container.chat._loop._executor.pending_max = 1  # type: ignore[attr-defined]
    cid = new_conversation(client)
    ask_delete(client, fake_llm, cid, add_todo(container, "첫째"))
    clock.advance(seconds=1)
    resp = ask_delete(client, fake_llm, cid, add_todo(container, "둘째"), reply="못 했어요.")
    assert resp.json()["assistant_message"]["content"] == "못 했어요."
    assert len(pending(client)) == 1
