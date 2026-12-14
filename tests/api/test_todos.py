from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers


def _add(container, user, title, done=False):
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    return todo


def test_list_and_filter(client, container, clock):
    _add(container, "alice", "a1")
    clock.advance(seconds=1)
    _add(container, "alice", "a2", done=True)
    clock.advance(seconds=1)
    _add(container, "alice", "a3")
    _add(container, "bob", "b1")

    all_items = client.get("/v1/todos", headers=headers()).json()["items"]
    assert [t["title"] for t in all_items] == ["a1", "a2", "a3"]
    open_items = client.get("/v1/todos?status=OPEN", headers=headers()).json()["items"]
    assert [t["title"] for t in open_items] == ["a1", "a3"]
    done_items = client.get("/v1/todos?status=DONE", headers=headers()).json()["items"]
    assert [t["title"] for t in done_items] == ["a2"]
    assert done_items[0]["completed_at"] == "2026-12-12T03:00:01Z"
    assert set(done_items[0]) == {
        "id",
        "title",
        "status",
        "due_date",
        "created_at",
        "completed_at",
        "repeat",
        # 기대 바뀜: 알림 칸 2개 (KAN-47 spec 5.1·14.1)
        "remind_at",
        "reminder_state",
    }


def test_invalid_status_is_400(client):
    r = client.get("/v1/todos?status=done", headers=headers())
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_REQUEST"


def test_empty_list(client):
    assert client.get("/v1/todos", headers=headers()).json() == {"items": []}


def test_complete_other_users_todo_via_chat(client, container, fake_llm):
    bob_todo = _add(container, "bob", "bob's")
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    fake_llm.queue(
        LlmResponse(
            text=None, tool_calls=[ToolCall("t1", "complete_todo", {"todo_id": bob_todo.id})]
        ),
        "그 할 일을 찾을 수 없어요.",
    )
    r = client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "완료해줘"}
    )
    assert r.status_code == 201
    assert '"error": "TODO_NOT_FOUND"' in fake_llm.calls[1].messages[-1].content
    bob_items = client.get("/v1/todos", headers=headers("bob")).json()["items"]
    assert bob_items[0]["status"] == "OPEN"
