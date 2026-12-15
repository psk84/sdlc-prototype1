"""KAN-36 PR 1 인수 테스트: `AC16-9` 답하는 중의 승인 결정.

기대값: docs/planning/01-requirements.md S16 `AC16-9`,
정책서 POL-44·POL-39·8장 `SEND_IN_PROGRESS` 행,
docs/specs/KAN-36/spec.md 4.5-1(결정은 전송 표시를 잡는다), 11장 W-2(거부도 409), 8장 매핑.

하네스: CLAUDE.md 7장 "LLM에서 막아 두기"(`FakeStep(wait=threading.Event())`)와
"파일 SQLite"(동시성). test_h_harness_concurrency.py와 같은 방식.
QA는 애플리케이션 코드를 읽지 않았다.
"""

from __future__ import annotations

import threading

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from app.config import Settings
from tests.acceptance.approval_helpers import (
    activity_rows,
    approval_row,
    decide,
    pending,
    seed_todo,
)
from tests.acceptance.helpers import (
    assert_error,
    chat_with_tool,
    create_conversation,
    history,
    send,
    todos,
    tool_call,
)
from tests.acceptance.test_h_harness_concurrency import Background, wait_llm_calls

SEND_IN_PROGRESS_TEXT = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."


@pytest.fixture
def settings(db) -> Settings:
    # KAN-55 spec 5.1.4: 같은 테스트를 [sqlite](파일 SQLite, 이전과 같음)·[pg]로 돈다
    return Settings(_env_file=None, database_url=db, llm_provider="fake")


def _pending_delete(client, fake_llm, container, clock) -> tuple[str, dict, str]:
    todo = seed_todo(client, container, clock, "보고서")
    conv_id = create_conversation(client)
    _, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("delete_todo", todo_id=todo["id"]),
        final_text="승인이 필요해요.",
        content="보고서 지워줘",
    )
    assert result["approval_required"] is True, result
    return conv_id, todo, result["approval_id"]


def _notices(client, conv_id: str) -> list[dict]:
    return [m for m in history(client, conv_id) if m["role"] == "notice"]


@pytest.mark.parametrize("choice", ["ONCE", "CONVERSATION", "DENY"])
def test_ac16_9_decision_while_answering_same_user_is_409_and_runs_nothing(
    client, fake_llm, container, clock, choice
):
    # Given 결정 전 승인 요청, 같은 사용자의 메시지에 답하는 중 (LLM에서 막아 둠)
    conv_id, todo, approval_id = _pending_delete(client, fake_llm, container, clock)
    other_conv = create_conversation(client)
    gate = threading.Event()
    calls_before = len(fake_llm.calls)
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="답이에요."))])
    bg = Background(lambda: send(client, other_conv, "안녕"))
    try:
        wait_llm_calls(fake_llm, calls_before + 1)

        # When 승인을 결정하면
        resp = decide(client, approval_id, choice)

        # Then SEND_IN_PROGRESS(409)이고 아무것도 실행되지 않는다
        assert_error(resp, 409, "SEND_IN_PROGRESS")
        assert resp.json()["error"]["message"] == SEND_IN_PROGRESS_TEXT
        assert [t["id"] for t in todos(client)] == [todo["id"]]
        assert [a["id"] for a in pending(client)] == [approval_id]
        assert approval_row(container, approval_id)["status"] == "PENDING"
        assert _notices(client, conv_id) == []
    finally:
        gate.set()

    # 답하던 메시지는 정상으로 끝난다
    assert bg.join().status_code == 201
    assert [r["decision"] for r in activity_rows(container)] == ["ASK"]

    # 답이 끝난 뒤에는 같은 요청을 결정할 수 있다 (409가 요청을 소모하지 않았다)
    after = decide(client, approval_id, choice)
    assert after.status_code == 200, after.text
    assert len(_notices(client, conv_id)) == 1


def test_ac16_9_other_users_answer_does_not_block_decision(client, fake_llm, container, clock):
    """POL-39·44의 "같은 사용자": bob이 답을 기다려도 alice의 결정은 된다."""
    conv_id, todo, approval_id = _pending_delete(client, fake_llm, container, clock)
    bob_conv = create_conversation(client, user="bob")
    gate = threading.Event()
    calls_before = len(fake_llm.calls)
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="답이에요."))])
    bg = Background(lambda: send(client, bob_conv, "안녕", user="bob"))
    try:
        wait_llm_calls(fake_llm, calls_before + 1)
        resp = decide(client, approval_id, "ONCE")
        assert resp.status_code == 200, resp.text
        assert todos(client) == []
    finally:
        gate.set()
    assert bg.join().status_code == 201
