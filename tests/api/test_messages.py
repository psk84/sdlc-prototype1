from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers


def _conv(client, user="alice"):
    return client.post("/v1/conversations", headers=headers(user), json={}).json()["id"]


def test_send_and_read_history(client, fake_llm):
    cid = _conv(client)
    fake_llm.queue("안녕하세요! 무엇을 도와드릴까요?")
    r = client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": " 안녕 "}
    )
    assert r.status_code == 201
    body = r.json()
    assert body["user_message"]["role"] == "user"
    assert body["user_message"]["content"] == "안녕"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["content"] == "안녕하세요! 무엇을 도와드릴까요?"

    hist = client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]
    assert [m["role"] for m in hist] == ["user", "assistant"]
    assert set(hist[0]) == {"id", "role", "content", "created_at", "ai_generated"}
    assert [m["ai_generated"] for m in hist] == [m["role"] == "assistant" for m in hist]


def test_history_has_no_system_prompt(client, fake_llm):
    cid = _conv(client)
    client.post(f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "hi"})
    raw = client.get(f"/v1/conversations/{cid}/messages", headers=headers()).text
    assert "system" not in raw
    assert fake_llm.calls[0].system not in raw
    assert "한국어 AI 비서" not in raw


def test_content_validation(client):
    cid = _conv(client)
    for content in ["   ", "가" * 4001]:
        r = client.post(
            f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": content}
        )
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "INVALID_REQUEST"
    missing = client.post(f"/v1/conversations/{cid}/messages", headers=headers(), json={})
    assert missing.status_code == 400
    hist = client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]
    assert hist == []


def test_4000_chars_ok(client):
    cid = _conv(client)
    r = client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "가" * 4000}
    )
    assert r.status_code == 201


def test_other_users_conversation_is_404(client):
    cid = _conv(client, "bob")
    send = client.post(
        f"/v1/conversations/{cid}/messages", headers=headers("alice"), json={"content": "hi"}
    )
    read = client.get(f"/v1/conversations/{cid}/messages", headers=headers("alice"))
    for r in (send, read):
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "CONVERSATION_NOT_FOUND"


def test_context_window_is_20(client, fake_llm):
    cid = _conv(client)
    for i in range(15):  # 30개 메시지
        client.post(
            f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": f"m{i}"}
        )
    client.post(f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "new"})
    sent = fake_llm.calls[-1].messages
    assert len(sent) == 20
    assert sent[-1].role == "user" and sent[-1].content == "new"
    assert sent[0].role == "assistant"  # 30개 중 뒤에서 19개는 assistant로 시작한다


def test_llm_receives_tools_and_timeout(client, fake_llm, settings):
    cid = _conv(client)
    client.post(f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "hi"})
    call = fake_llm.calls[0]
    assert {t.name for t in call.tools} == {
        "add_todo",
        "list_todos",
        "complete_todo",
        "update_todo",
        "delete_todo",
        "get_briefing",
        "list_upcoming",
        "request_call",  # 기대 바뀜: 통화 도구 (KAN-56 PR 9b)
    }
    assert 0 < call.timeout_s <= settings.llm_timeout_seconds
    assert "2026-12-12" in call.system


def test_tool_round_trip_via_api(client, fake_llm):
    cid = _conv(client)
    fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[
                ToolCall("t1", "add_todo", {"title": "우유 사기", "due_date": "2026-12-13"})
            ],
        ),
        "우유 사기를 내일 할 일로 추가했어요.",
    )
    r = client.post(
        f"/v1/conversations/{cid}/messages",
        headers=headers(),
        json={"content": "내일 우유 사기 추가해줘"},
    )
    assert r.status_code == 201
    assert r.json()["assistant_message"]["content"] == "우유 사기를 내일 할 일로 추가했어요."
    todos = client.get("/v1/todos", headers=headers()).json()["items"]
    assert len(todos) == 1
    assert todos[0]["title"] == "우유 사기"
    assert todos[0]["due_date"] == "2026-12-13"
    assert todos[0]["status"] == "OPEN"
    # 두 번째 호출에 도구 결과가 붙어 간다
    second = fake_llm.calls[1].messages
    assert second[-1].role == "tool" and second[-1].tool_call_id == "t1"


def test_llm_failure_is_503_and_nothing_saved(client, fake_llm):
    cid = _conv(client)
    fake_llm.extend([FakeStep(error=TimeoutError("slow"))])
    r = client.post(f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "hi"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "LLM_UNAVAILABLE"
    hist = client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]
    assert hist == []
