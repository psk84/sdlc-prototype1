"""읽기 도구가 같은 메시지 안의 모아 둔 변경을 본다 (KAN-28 spec 4.5, KAN-23 H-11)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from app.adapters.outbound.llm.fake import FakeLlm
from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers


@pytest.fixture(autouse=True)
def _today(clock):
    clock.set(datetime(2026, 12, 13, 1, 0, tzinfo=UTC))  # 2026-12-13 10:00 KST


def tool(name: str, call_id: str, **arguments) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(call_id, name, arguments)])


def tool_results(fake_llm: FakeLlm) -> list[dict]:
    """FakeLlm이 마지막 호출에서 받은 도구 결과들 (호출 순서대로)."""
    return [json.loads(m.content) for m in fake_llm.calls[-1].messages if m.role == "tool"]


def send(client, content: str = "오늘 뭐 해야 해?") -> None:
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    r = client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": content}
    )
    assert r.status_code == 201, r.text


def seed(container, title, due):
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, "alice", title, due)
        uow.commit()
    return todo


def test_briefing_sees_todo_added_earlier_in_same_message(client, fake_llm):
    fake_llm.queue(
        tool("add_todo", "c1", title="보고서 내기", due_date="2026-12-13"),
        tool("get_briefing", "c2"),
        "오늘 마감은 보고서 내기예요.",
    )
    send(client)
    added, briefing = tool_results(fake_llm)
    assert briefing["due_today"]["count"] == 1
    assert briefing["due_today"]["items"][0]["id"] == added["todo"]["id"]


def test_upcoming_sees_complete_and_add_in_same_message(client, container, fake_llm, clock):
    old = seed(container, "지난 일", "2026-12-10")
    clock.advance(seconds=1)
    fake_llm.queue(
        tool("complete_todo", "c1", todo_id=old.id),
        tool("add_todo", "c2", title="금요일 회의", due_date="2026-12-18"),
        tool("list_upcoming", "c3"),
        "이번 주에는 금요일 회의가 있어요.",
    )
    send(client, "이번 주에 마감인 거 뭐 있어?")
    upcoming = tool_results(fake_llm)[-1]
    assert [t["title"] for t in upcoming["items"]] == ["금요일 회의"]
    assert upcoming["total"] == 1 and upcoming["truncated"] is False


def test_briefing_tool_does_not_change_todos(client, container, fake_llm):
    seed(container, "지난 일", "2026-12-12")
    before = client.get("/v1/todos", headers=headers()).json()
    fake_llm.queue(tool("get_briefing", "c1"), "기한 지난 일이 하나 있어요.")
    send(client)
    assert client.get("/v1/todos", headers=headers()).json() == before
    assert tool_results(fake_llm)[0]["overdue"]["items"][0]["title"] == "지난 일"
