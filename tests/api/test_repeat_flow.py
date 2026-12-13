"""반복 할 일이 비서 루프 안에서 도는 흐름 (KAN-28 spec 4.4, 4.5, KAN-23 H-11·H-15).

완료한 회차와 다음 회차는 같은 도구 호출의 변경 묶음으로 모였다가 함께 적용된다.
오늘 = 2026-12-12(토) KST.
"""

from __future__ import annotations

import json
import threading

import pytest

from app.adapters.outbound.llm.fake import FakeLlm, FakeStep
from app.application.ports import LlmResponse, ToolCall
from app.config import Settings
from tests.api.test_activity_records import records, summary
from tests.api.test_harness_flow import Background, new_conversation, send, tool, wait_until
from tests.conftest import headers

MON_THU = {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(_env_file=None, database_url=f"sqlite:///{tmp_path}/app.db")


def todos(client, status: str | None = None) -> list[dict]:
    q = f"?status={status}" if status else ""
    return client.get(f"/v1/todos{q}", headers=headers()).json()["items"]


def tool_results(fake_llm: FakeLlm) -> list[dict]:
    return [json.loads(m.content) for m in fake_llm.calls[-1].messages if m.role == "tool"]


def seed_repeat(container, title: str = "주간 보고") -> str:
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, "alice", title, None, MON_THU)
        uow.commit()
    return todo.id


def test_add_and_complete_repeat_in_one_message(client, container, fake_llm):
    cid = new_conversation(client)
    fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[ToolCall("c1", "add_todo", {"title": "주간 보고", "repeat": MON_THU})],
        ),
        "매주 월·목으로 추가했어요.",
    )
    r = send(client, cid, "매주 월목 주간 보고 추가해줘")
    assert r.status_code == 201
    (added,) = todos(client)
    assert added["repeat"] == MON_THU
    assert added["due_date"] == "2026-12-14"

    fake_llm.queue(tool("complete_todo", "c1", todo_id=added["id"]), "다음은 12-17이에요.")
    assert send(client, cid, "주간 보고 끝냈어").status_code == 201
    (result,) = tool_results(fake_llm)
    assert result["next"]["due_date"] == "2026-12-17"
    open_items = todos(client, "OPEN")
    assert [(t["id"], t["due_date"]) for t in open_items] == [(result["next"]["id"], "2026-12-17")]
    assert todos(client, "DONE")[0]["id"] == added["id"]
    assert [(r.tool_name, r.state) for r in records(container)][-1] == ("complete_todo", "APPLIED")


def test_complete_then_list_in_same_message_sees_next(client, container, fake_llm):
    cid = new_conversation(client)
    tid = seed_repeat(container)
    fake_llm.queue(
        tool("complete_todo", "c1", todo_id=tid),
        tool("list_todos", "c2", status="OPEN"),
        "다음 회차는 12-17이에요.",
    )
    assert send(client, cid).status_code == 201
    done, listed = tool_results(fake_llm)
    assert [t["id"] for t in listed["items"]] == [done["next"]["id"]]
    rows = records(container)
    assert summary(rows) == [
        (1, "complete_todo", "WRITE", "ALLOW", "OK", "APPLIED"),
        (2, "list_todos", "READ", "ALLOW", "OK", "NOT_APPLICABLE"),
    ]
    assert rows[0].target_todo_id == tid  # 대상은 완료한 회차


def test_repeat_error_in_loop_changes_nothing(client, container, fake_llm):
    cid = new_conversation(client)
    fake_llm.queue(
        tool("add_todo", "c1", title="월간 정산", repeat={"kind": "MONTHLY"}),
        "매월 반복은 아직 안 돼요.",
    )
    assert send(client, cid).status_code == 201
    (result,) = tool_results(fake_llm)
    assert result["error"] == "INVALID_REPEAT"
    assert todos(client) == []
    assert summary(records(container)) == [
        (1, "add_todo", "WRITE", "ALLOW", "INVALID_REPEAT", "NOT_APPLICABLE")
    ]


def test_next_occurrence_skipped_when_completed_todo_was_deleted(client, container, fake_llm):
    """적용 때 완료한 회차가 없으면 다음 회차 추가도 건너뛴다 (spec 4.5, DH-4)."""
    cid = new_conversation(client)
    tid = seed_repeat(container)
    gate = threading.Event()
    fake_llm.queue(tool("complete_todo", "c1", todo_id=tid))
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="완료했어요."))])
    req = Background(lambda: send(client, cid))
    wait_until(lambda: len(fake_llm.calls) == 2)
    assert client.delete(f"/v1/todos/{tid}", headers=headers()).status_code == 204
    gate.set()
    assert req.join().status_code == 201
    assert todos(client) == []
    assert [(r.tool_name, r.state) for r in records(container)] == [
        ("complete_todo", "TARGET_MISSING")
    ]
