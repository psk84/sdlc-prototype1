import logging
from datetime import UTC, datetime

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse, ToolCall
from app.config import Settings
from tests.conftest import headers


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", daily_message_limit=3)


def _send(client, cid, text="hi", user="alice"):
    return client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(user), json={"content": text}
    )


def test_daily_limit_across_conversations(client):
    c1 = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    c2 = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    assert _send(client, c1).status_code == 201
    assert _send(client, c2).status_code == 201
    assert _send(client, c1).status_code == 201
    r = _send(client, c2)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "DAILY_LIMIT_EXCEEDED"
    assert (
        len(client.get(f"/v1/conversations/{c2}/messages", headers=headers()).json()["items"]) == 2
    )
    # 다른 사용자는 영향 없음
    other = client.post("/v1/conversations", headers=headers("bob"), json={}).json()["id"]
    assert _send(client, other, user="bob").status_code == 201


def test_limit_resets_at_kst_midnight(client, clock):
    clock.set(datetime(2026, 12, 12, 14, 59, 59, tzinfo=UTC))  # 23:59:59 KST
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    for _ in range(3):
        assert _send(client, cid).status_code == 201
    assert _send(client, cid).status_code == 429
    clock.set(datetime(2026, 12, 12, 15, 0, 0, tzinfo=UTC))  # 다음 날 00:00 KST
    assert _send(client, cid).status_code == 201


def test_failed_request_does_not_count(client, fake_llm):
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    fake_llm.extend([FakeStep(error=RuntimeError("down"))] * 5)
    for _ in range(5):
        assert _send(client, cid).status_code == 503
    assert _send(client, cid).status_code == 201


def test_tool_change_rolls_back_when_llm_fails_later(client, fake_llm):
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("t1", "add_todo", {"title": "롤백될 일"})])
    )
    fake_llm.extend([FakeStep(error=TimeoutError())])
    assert _send(client, cid).status_code == 503
    assert client.get("/v1/todos", headers=headers()).json()["items"] == []


def test_request_log_has_no_content(client, fake_llm, caplog):
    caplog.set_level(logging.INFO, logger="app")
    cid = client.post("/v1/conversations", headers=headers(), json={"title": "비밀 제목"}).json()[
        "id"
    ]
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("t1", "add_todo", {"title": "비밀 할 일"})]),
        "비밀 답변",
    )
    _send(client, cid, "비밀 메시지")
    client.get("/v1/todos", headers=headers())
    _send(client, "missing", "비밀 메시지")

    lines = [r.getMessage() for r in caplog.records if r.name == "app.request"]
    assert len(lines) == 4
    joined = "\n".join(lines)
    for secret in ["비밀 제목", "비밀 할 일", "비밀 답변", "비밀 메시지", "한국어 AI 비서"]:
        assert secret not in joined
    send_line = lines[1]
    assert "path=/v1/conversations/{conversation_id}/messages" in send_line
    assert "status=201" in send_line
    assert "user_id=alice" in send_line
    assert "content_length=6" in send_line
    assert "llm_rounds=2" in send_line
    assert "error_code=CONVERSATION_NOT_FOUND" in lines[3]


def test_unhandled_error_is_500_fixed_message(client, container, monkeypatch, caplog):
    def boom(*a, **k):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(container.conversations, "create", boom)
    r = client.post("/v1/conversations", headers=headers(), json={})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret internals" not in r.text


@pytest.mark.parametrize(
    ("tool", "args"),
    [("update_todo", {"title": "바뀔 뻔한 제목", "due_date": None}), ("delete_todo", {})],
)
def test_update_delete_tool_rolls_back_when_llm_fails_later(
    client, container, fake_llm, tool, args
):
    """KAN-13 spec 4.2: 커밋은 호출한 쪽. LLM이 나중에 실패하면 수정·삭제도 없던 일이 된다."""
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, "alice", "원래 제목", "2026-12-14")
        uow.commit()
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("t1", tool, {"todo_id": todo.id, **args})])
    )
    fake_llm.extend([FakeStep(error=TimeoutError())])
    assert _send(client, cid).status_code == 503
    items = client.get("/v1/todos", headers=headers()).json()["items"]
    assert [(i["title"], i["due_date"]) for i in items] == [("원래 제목", "2026-12-14")]


def test_patch_delete_log_has_no_title_or_due(client, container, caplog):
    """KAN-13 spec 7장: 새 경로 로그에 할 일 제목·기한을 남기지 않는다."""
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, "alice", "비밀 할 일", "2026-12-14")
        uow.commit()
    caplog.set_level(logging.INFO, logger="app")
    client.patch(
        f"/v1/todos/{todo.id}",
        headers=headers(),
        json={"title": "비밀 새 제목", "due_date": "2031-01-02"},
    )
    client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"title": "x" * 201})
    client.delete(f"/v1/todos/{todo.id}", headers=headers())
    client.delete(f"/v1/todos/{todo.id}", headers=headers())

    lines = [r.getMessage() for r in caplog.records if r.name == "app.request"]
    assert len(lines) == 4
    joined = "\n".join(lines)
    for secret in ["비밀 할 일", "비밀 새 제목", "2026-12-14", "2031-01-02", "x" * 50]:
        assert secret not in joined
    assert "method=PATCH" in lines[0] and "status=200" in lines[0]
    assert "path=/v1/todos/{todo_id}" in lines[0]
    assert "error_code=INVALID_REQUEST" in lines[1]
    assert "method=DELETE" in lines[2] and "status=204" in lines[2]
    assert "error_code=TODO_NOT_FOUND" in lines[3]
