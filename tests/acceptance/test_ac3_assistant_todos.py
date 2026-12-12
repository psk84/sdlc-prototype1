"""S3 대화로 할 일 관리 (KAN-7): AC3-1 ~ AC3-5.

LLM의 도구 호출은 FakeLlm 각본으로 정하고, 도구 결과는 FakeLlm이 다음 호출에서 받은
role=tool 메시지(JSON, spec 6장)로 확인한다.
"""

from __future__ import annotations

from datetime import UTC, datetime

from tests.acceptance.helpers import (
    add_todo_via_chat,
    chat_with_tool,
    complete_todo_via_chat,
    create_conversation,
    history,
    parse_utc,
    send,
    todos,
    tool_call,
    tool_response,
    tool_results,
)
from tests.conftest import DEFAULT_NOW


def assert_tool_error(result: dict, code: str) -> None:
    # spec 6장: 실패 결과의 error 코드. 결과에 할 일 데이터가 실리지 않는다
    assert result.get("error") == code, result
    assert "todo" not in result and "items" not in result, result


# conftest의 DEFAULT_NOW는 2026-12-12 12:00 KST → 내일은 2026-12-13
TOMORROW_KST = "2026-12-13"


def test_ac3_1_add_todo_tool_creates_open_todo_with_due_date(client, fake_llm):
    conv_id = create_conversation(client)
    call = tool_call("add_todo", title="견적서 보내기", due_date=TOMORROW_KST)
    fake_llm.queue(tool_response(call), "견적서 보내기를 할 일에 추가했어요.")

    # When "내일까지 견적서 보내기 추가해줘"를 보내고 LLM이 할 일 추가 도구를 호출하면
    resp = send(client, conv_id, "내일까지 견적서 보내기 추가해줘")
    assert resp.status_code == 201, resp.text

    # Then 제목 "견적서 보내기", 기한 내일, 상태 OPEN인 할 일이 생긴다
    items = todos(client)
    assert len(items) == 1
    todo = items[0]
    assert todo["title"] == "견적서 보내기"
    assert todo["due_date"] == TOMORROW_KST
    assert todo["status"] == "OPEN"
    assert todo["completed_at"] is None
    assert parse_utc(todo["created_at"]) == DEFAULT_NOW

    # 도구 결과 {"todo": Todo}가 LLM에 돌아갔다 (spec 6장)
    second = fake_llm.calls[1].messages
    tool_msgs = [m for m in second if m.role == "tool"]
    assert len(tool_msgs) == 1 and tool_msgs[0].tool_call_id == call.id
    result = tool_results(fake_llm, 1)[call.id]
    assert result["todo"]["id"] == todo["id"]
    assert result["todo"]["status"] == "OPEN"

    # 비서 답변이 추가됐다고 알리고, 이력에 저장된다
    assert resp.json()["assistant_message"]["content"] == "견적서 보내기를 할 일에 추가했어요."
    assert [(m["role"], m["content"]) for m in history(client, conv_id)] == [
        ("user", "내일까지 견적서 보내기 추가해줘"),
        ("assistant", "견적서 보내기를 할 일에 추가했어요."),
    ]


def test_ac3_1_system_prompt_carries_today_in_kst(client, fake_llm, clock):
    # spec 5장: system에 오늘 날짜(한국 시간)를 넣어 "내일"을 YYYY-MM-DD로 바꾸게 한다.
    # UTC로는 12일이지만 한국 시간으로는 13일인 시각
    clock.set(datetime(2026, 12, 12, 20, 0, tzinfo=UTC))  # 2026-12-13 05:00 KST
    conv_id = create_conversation(client)
    assert send(client, conv_id, "내일 뭐 있지?").status_code == 201
    system = fake_llm.calls[0].system
    assert "2026-12-13" in system
    assert "2026-12-12" not in system


def test_ac3_2_list_todos_tool_returns_open_items_and_reply_is_saved(client, fake_llm, clock):
    # Given OPEN 할 일 2개와 DONE 1개
    conv_id = create_conversation(client)
    add_todo_via_chat(client, fake_llm, conv_id, "우유 사기")
    clock.advance(minutes=1)
    add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기")
    clock.advance(minutes=1)
    done = add_todo_via_chat(client, fake_llm, conv_id, "운동하기")
    complete_todo_via_chat(client, fake_llm, conv_id, done["id"])
    clock.advance(minutes=1)

    # When "남은 할 일 뭐야?"에 LLM이 목록 도구를 호출하면
    reply = "남은 할 일은 우유 사기, 견적서 보내기 두 개예요."
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("list_todos", status="OPEN"),
        final_text=reply,
        content="남은 할 일 뭐야?",
    )

    # Then 도구는 OPEN 2개를 돌려준다
    items = result["items"]
    assert sorted(t["title"] for t in items) == ["견적서 보내기", "우유 사기"]
    assert {t["status"] for t in items} == {"OPEN"}

    # 비서 답변에 그 2개가 담기고 저장된다
    assert resp.json()["assistant_message"]["content"] == reply
    last = history(client, conv_id)[-2:]
    assert [(m["role"], m["content"]) for m in last] == [
        ("user", "남은 할 일 뭐야?"),
        ("assistant", reply),
    ]


def test_ac3_2_list_todos_tool_invalid_status(client, fake_llm):
    # spec 6장: list_todos 실패 결과 {"error":"INVALID_STATUS"}
    conv_id = create_conversation(client)
    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("list_todos", status="LATER"))
    assert_tool_error(result, "INVALID_STATUS")


def test_ac3_3_complete_todo_twice_stays_done_without_error(client, fake_llm, clock):
    # Given OPEN 할 일
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기")
    clock.advance(minutes=5)
    completed_at_expected = clock.now()

    # When LLM이 완료 도구를 호출하면, Then 상태가 DONE
    first = complete_todo_via_chat(client, fake_llm, conv_id, todo["id"])
    assert "error" not in first, first
    assert first["todo"]["id"] == todo["id"]
    assert first["todo"]["status"] == "DONE"
    assert parse_utc(first["todo"]["completed_at"]) == completed_at_expected

    # 이미 DONE이면 그대로 DONE이고 오류가 없다 (POL-14, completed_at 불변)
    clock.advance(minutes=5)
    second = complete_todo_via_chat(client, fake_llm, conv_id, todo["id"])
    assert "error" not in second, second
    assert second["todo"]["status"] == "DONE"
    assert parse_utc(second["todo"]["completed_at"]) == completed_at_expected

    stored = todos(client)
    assert len(stored) == 1
    assert stored[0]["status"] == "DONE"
    assert parse_utc(stored[0]["completed_at"]) == completed_at_expected


def test_ac3_4_complete_other_users_todo_is_not_found_and_unchanged(client, fake_llm):
    # Given 다른 사용자(B)의 할 일 ID
    b_conv = create_conversation(client, "bob")
    b_todo = add_todo_via_chat(client, fake_llm, b_conv, "B의 할 일", user="bob")

    # When A의 대화에서 LLM이 완료 도구를 호출하면
    a_conv = create_conversation(client, "alice")
    reply = "그 할 일을 찾을 수 없어요."
    resp, result = chat_with_tool(
        client,
        fake_llm,
        a_conv,
        tool_call("complete_todo", todo_id=b_todo["id"]),
        final_text=reply,
        content="그거 끝냈어",
    )

    # Then 도구 결과는 TODO_NOT_FOUND, 할 일은 바뀌지 않고, 비서는 찾을 수 없다고 답한다
    assert_tool_error(result, "TODO_NOT_FOUND")
    b_items = todos(client, "bob")
    assert len(b_items) == 1
    assert b_items[0]["status"] == "OPEN"
    assert b_items[0]["completed_at"] is None
    assert todos(client, "alice") == []
    assert resp.json()["assistant_message"]["content"] == reply
    assert history(client, a_conv)[-1]["content"] == reply


def test_ac3_4_complete_unknown_todo_is_not_found(client, fake_llm):
    conv_id = create_conversation(client)
    _, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("complete_todo", todo_id="00000000-0000-4000-8000-000000000000"),
    )
    assert_tool_error(result, "TODO_NOT_FOUND")


def test_ac3_5_add_todo_with_201_char_title_is_rejected(client, fake_llm):
    conv_id = create_conversation(client)
    reply = "제목이 너무 길어서 추가하지 못했어요."

    # Given 201자 제목, When LLM이 추가 도구를 호출하면
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("add_todo", title="가" * 201),
        final_text=reply,
        content="아주 긴 할 일 추가해줘",
    )

    # Then 할 일은 만들어지지 않고 비서는 제목이 너무 길다고 답한다
    assert_tool_error(result, "TITLE_TOO_LONG")
    assert todos(client) == []
    assert resp.json()["assistant_message"]["content"] == reply


def test_ac3_5_add_todo_title_boundaries(client, fake_llm):
    # POL-11: 제목 1~200자. spec 6장: 빈 제목 INVALID_TITLE, 잘못된 기한 INVALID_DUE_DATE
    conv_id = create_conversation(client)
    ok = add_todo_via_chat(client, fake_llm, conv_id, "가" * 200)
    assert ok["title"] == "가" * 200

    _, blank = chat_with_tool(client, fake_llm, conv_id, tool_call("add_todo", title="   "))
    assert_tool_error(blank, "INVALID_TITLE")

    _, bad_due = chat_with_tool(
        client, fake_llm, conv_id, tool_call("add_todo", title="기한 이상", due_date="12/13")
    )
    assert_tool_error(bad_due, "INVALID_DUE_DATE")

    assert [t["title"] for t in todos(client)] == ["가" * 200]
