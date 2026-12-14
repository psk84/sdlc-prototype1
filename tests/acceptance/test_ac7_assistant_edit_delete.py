"""S7 대화로 할 일 고치고 지우기 (KAN-18): AC7-1 ~ AC7-4.

AC7-3은 KAN-36 G2에서 "삭제 도구 호출 → 승인 요청이 생기고, 승인하면 사라짐(S16)"으로 바뀌었다
(Q-15, KAN-36 spec 12장).

AC7-5(시스템 프롬프트 규칙)는 spec 8장 매핑대로 unit 테스트
`tests/unit/test_time_and_prompt.py::test_system_prompt_has_delete_rules`가 맡는다.

기대값: docs/specs/KAN-13/spec.md 4.3(도구), 8장, 정책서 POL-12·13·25·26·27.
"""

from __future__ import annotations

from tests.acceptance.helpers import (
    add_todo_via_chat,
    chat_with_tool,
    create_conversation,
    history,
    parse_utc,
    todos,
    tool_call,
)

# conftest의 DEFAULT_NOW는 2026-12-12 12:00 KST → 내일 12-13, 모레 12-14
TOMORROW = "2026-12-13"
DAY_AFTER = "2026-12-14"
UNKNOWN_ID = "00000000-0000-4000-8000-000000000000"


def assert_tool_error(result: dict, code: str) -> None:
    # spec 4.3: 실패 결과는 {"error": 코드, "message": 문장}. 할 일 데이터가 실리지 않는다
    assert result.get("error") == code, result
    assert isinstance(result.get("message"), str) and result["message"], result
    assert "todo" not in result and "deleted" not in result, result


def test_ac7_1_update_todo_tool_changes_only_due_date(client, fake_llm, clock):
    # Given 내 OPEN 할 일 "견적서 보내기"(기한 내일)
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기", due_date=TOMORROW)
    clock.advance(minutes=5)

    # When "견적서 기한 모레로 바꿔줘"에 LLM이 수정 도구로 기한만 바꾸면
    reply = "견적서 보내기의 기한을 12월 14일로 바꿨어요."
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo["id"], due_date=DAY_AFTER),
        final_text=reply,
        content="견적서 기한 모레로 바꿔줘",
    )

    # Then 도구 결과 {"todo": 바뀐 할 일}
    assert "error" not in result, result
    assert result["todo"]["id"] == todo["id"]
    assert result["todo"]["due_date"] == DAY_AFTER

    # 기한만 모레가 되고 제목·상태·만든 시각은 그대로
    stored = todos(client)
    assert len(stored) == 1
    assert stored[0]["id"] == todo["id"]
    assert stored[0]["due_date"] == DAY_AFTER
    assert stored[0]["title"] == "견적서 보내기"
    assert stored[0]["status"] == "OPEN"
    assert stored[0]["completed_at"] is None
    assert parse_utc(stored[0]["created_at"]) == parse_utc(todo["created_at"])

    # 비서 답변이 바뀐 내용을 알리고 이력에 저장된다
    assert resp.json()["assistant_message"]["content"] == reply
    assert history(client, conv_id)[-1]["content"] == reply


def test_ac7_1_update_todo_tool_null_due_date_clears_it(client, fake_llm):
    # spec 4.3·SQ-2: arguments에 due_date 키가 null로 있으면 기한 지우기
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기", due_date=TOMORROW)

    _, result = chat_with_tool(
        client, fake_llm, conv_id, tool_call("update_todo", todo_id=todo["id"], due_date=None)
    )

    assert "error" not in result, result
    assert result["todo"]["due_date"] is None
    stored = todos(client)[0]
    assert stored["due_date"] is None
    assert stored["title"] == "견적서 보내기"


def test_ac7_2_update_todo_tool_rejects_201_char_title(client, fake_llm):
    # Given 내 할 일
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기", due_date=TOMORROW)

    # When LLM이 수정 도구로 제목을 201자로 바꾸면
    reply = "제목은 200자까지만 쓸 수 있어서 바꾸지 못했어요."
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo["id"], title="가" * 201),
        final_text=reply,
        content="제목 아주 길게 바꿔줘",
    )

    # Then 결과 TITLE_TOO_LONG, 할 일은 바뀌지 않고 비서는 무엇이 잘못됐는지 답한다
    assert_tool_error(result, "TITLE_TOO_LONG")
    stored = todos(client)
    assert len(stored) == 1
    assert stored[0]["title"] == "견적서 보내기"
    assert stored[0]["due_date"] == TOMORROW
    assert resp.json()["assistant_message"]["content"] == reply


def test_ac7_2_update_todo_tool_without_changes_is_no_changes(client, fake_llm):
    # Given 내 할 일
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기", due_date=TOMORROW)

    # When LLM이 바꿀 값 없이 수정 도구를 호출하면
    reply = "무엇을 바꿀지 알려 주세요."
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo["id"]),
        final_text=reply,
        content="견적서 고쳐줘",
    )

    # Then 결과 NO_CHANGES, 할 일은 그대로
    assert_tool_error(result, "NO_CHANGES")
    stored = todos(client)
    assert [(t["id"], t["title"], t["due_date"], t["status"]) for t in stored] == [
        (todo["id"], "견적서 보내기", TOMORROW, "OPEN")
    ]
    assert resp.json()["assistant_message"]["content"] == reply


def test_ac7_2_update_todo_tool_invalid_title_and_due_date(client, fake_llm):
    # spec 4.3 실패 코드: INVALID_TITLE(공백뿐), INVALID_DUE_DATE(형식)
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기", due_date=TOMORROW)

    _, blank = chat_with_tool(
        client, fake_llm, conv_id, tool_call("update_todo", todo_id=todo["id"], title="   ")
    )
    assert_tool_error(blank, "INVALID_TITLE")

    _, bad_due = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo["id"], due_date="2026/12/14"),
    )
    assert_tool_error(bad_due, "INVALID_DUE_DATE")

    stored = todos(client)[0]
    assert (stored["title"], stored["due_date"]) == ("견적서 보내기", TOMORROW)


def test_ac7_3_delete_todo_tool_asks_approval_then_removes_todo(client, fake_llm):
    # Given 내 할 일 "견적서 보내기"(와 남아야 할 다른 할 일)
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기", due_date=TOMORROW)
    keep = add_todo_via_chat(client, fake_llm, conv_id, "우유 사기")

    # When "견적서 할 일 지워줘"에 LLM이 삭제 도구를 호출하면
    reply = "견적서 보내기를 지우려면 승인 영역에서 결정해 주세요."
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("delete_todo", todo_id=todo["id"]),
        final_text=reply,
        content="견적서 할 일 지워줘",
    )

    # Then 지우지 않고 승인 요청이 생긴다. 도구 결과에 대상 제목이 담긴다
    assert "error" not in result and "deleted" not in result, result
    assert result["approval_required"] is True
    assert result["title"] == "견적서 보내기"
    assert {t["id"] for t in todos(client)} == {todo["id"], keep["id"]}
    pending = client.get("/v1/approvals", headers={"X-User-Id": "alice"}).json()["items"]
    assert [(a["id"], a["target_title"]) for a in pending] == [
        (result["approval_id"], "견적서 보내기")
    ]
    assert resp.json()["assistant_message"]["content"] == reply
    assert history(client, conv_id)[-1]["content"] == reply

    # When 승인하면, Then 그 할 일이 목록에서 사라진다 (모든 상태에서, POL-26)
    decided = client.post(
        f"/v1/approvals/{result['approval_id']}/decision",
        json={"choice": "ONCE"},
        headers={"X-User-Id": "alice"},
    )
    assert decided.status_code == 200, decided.text
    assert [t["id"] for t in todos(client)] == [keep["id"]]
    assert todos(client, status="DONE") == []
    # 대화에 지운 할 일의 제목이 담긴 알림이 남는다 (POL-44)
    notice = decided.json()["notice_message"]
    assert notice["role"] == "notice" and "견적서 보내기" in notice["content"]
    assert history(client, conv_id)[-1]["content"] == notice["content"]


def test_ac7_4_tools_on_other_users_todo_are_not_found_and_unchanged(client, fake_llm):
    # Given 다른 사용자(B)의 할 일 ID
    b_conv = create_conversation(client, "bob")
    b_todo = add_todo_via_chat(client, fake_llm, b_conv, "B의 할 일", due_date=TOMORROW, user="bob")
    a_conv = create_conversation(client, "alice")

    # When A의 대화에서 LLM이 수정 도구를 호출하면
    reply = "그 할 일을 찾을 수 없어요."
    resp, updated = chat_with_tool(
        client,
        fake_llm,
        a_conv,
        tool_call("update_todo", todo_id=b_todo["id"], title="A가 바꾼 제목"),
        final_text=reply,
        content="그거 제목 바꿔줘",
    )
    # Then TODO_NOT_FOUND, 비서는 찾을 수 없다고 답한다
    assert_tool_error(updated, "TODO_NOT_FOUND")
    assert resp.json()["assistant_message"]["content"] == reply

    # When 삭제 도구를 호출해도
    resp, deleted = chat_with_tool(
        client,
        fake_llm,
        a_conv,
        tool_call("delete_todo", todo_id=b_todo["id"]),
        final_text=reply,
        content="그거 지워줘",
    )
    assert_tool_error(deleted, "TODO_NOT_FOUND")
    assert resp.json()["assistant_message"]["content"] == reply

    # 아무것도 바뀌지 않았다
    b_items = todos(client, "bob")
    assert [(t["id"], t["title"], t["due_date"], t["status"]) for t in b_items] == [
        (b_todo["id"], "B의 할 일", TOMORROW, "OPEN")
    ]
    assert todos(client, "alice") == []


def test_ac7_4_tools_on_deleted_todo_are_not_found(client, fake_llm):
    # Given 이미 지운 할 일 ID
    conv_id = create_conversation(client)
    gone = add_todo_via_chat(client, fake_llm, conv_id, "지울 할 일")
    keep = add_todo_via_chat(client, fake_llm, conv_id, "남을 할 일")
    # 삭제 도구는 승인이 필요해서(KAN-36) 화면 삭제 API로 지운다
    removed = client.delete(f"/v1/todos/{gone['id']}", headers={"X-User-Id": "alice"})
    assert removed.status_code == 204

    # When 수정·삭제 도구를 다시 호출하면, Then TODO_NOT_FOUND
    reply = "그 할 일을 찾을 수 없어요."
    resp, updated = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=gone["id"], title="되살리기"),
        final_text=reply,
    )
    assert_tool_error(updated, "TODO_NOT_FOUND")
    assert resp.json()["assistant_message"]["content"] == reply

    resp, deleted = chat_with_tool(
        client, fake_llm, conv_id, tool_call("delete_todo", todo_id=gone["id"]), final_text=reply
    )
    assert_tool_error(deleted, "TODO_NOT_FOUND")
    assert resp.json()["assistant_message"]["content"] == reply

    # 지운 할 일은 되살아나지 않고 다른 할 일은 그대로
    assert [(t["id"], t["title"]) for t in todos(client)] == [(keep["id"], "남을 할 일")]


def test_ac7_4_tools_on_unknown_todo_id_are_not_found(client, fake_llm):
    conv_id = create_conversation(client)
    _, updated = chat_with_tool(
        client, fake_llm, conv_id, tool_call("update_todo", todo_id=UNKNOWN_ID, title="x")
    )
    assert_tool_error(updated, "TODO_NOT_FOUND")
    _, deleted = chat_with_tool(
        client, fake_llm, conv_id, tool_call("delete_todo", todo_id=UNKNOWN_ID)
    )
    assert_tool_error(deleted, "TODO_NOT_FOUND")
    assert todos(client) == []
