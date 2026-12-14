"""S21 리마인더 정하기 인수 테스트 (KAN-49 PR 3a): AC21-1(도구·목록 부분), AC21-3,
AC21-4(취소 상태), AC21-6, AC21-7, AC21-9(정하기·끄기·404).

기대값: docs/specs/KAN-47/spec.md 3장(알림 칸, 상태 바뀜, 입력 검사 순서·문장 표, 상한,
반복 이어받기, TodoService 검사 순서),
4장(도구 인자·결과·오류 코드·판단 등급·시스템 프롬프트 고정 문장),
5.1(TodoOut 칸), 5.2(PATCH 표), 9장, 14장 매핑, 16장 W-1~W-5·W-10·W-11,
변경 이력 2026-12-15(3.3 1행 `null`과 함께 줄 때, 4.5 규칙 2),
정책서 POL-25·POL-50·POL-52·8장 `INVALID_REQUEST`, 기획서 AC21-1·3·4·6·7·9.

하네스: 공개 HTTP API, FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터 사용법"의
"할 일 직접 넣기", "알림 있는 할 일 직접 넣기 (KAN-49)", "반복 할 일 직접 넣기",
"사용자 없는 턴", "승인 요청 읽기"만 쓴다. `SENT`·`MISSED` 상태는 PR #43 "QA에 넘길 것"대로
저장소로 만든다. 애플리케이션 코드는 읽지 않았다.

시계는 FixedClock 기본값 2026-12-12 12:00 KST(03:00Z). 알림 시각은 그 뒤로 정한다.
`upcoming` 목록, 알림 메시지, 가장 최근 대화는 PR 3b 몫이라 여기서 보지 않는다.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from app.application.harness.loop import TurnOrigin
from app.config import Settings
from app.domain.models import ReminderState
from tests.acceptance.helpers import (
    assert_error,
    chat_with_tool,
    create_conversation,
    h,
    todos,
    tool_call,
    tool_response,
)

UNKNOWN_ID = "00000000-0000-4000-8000-000000000000"
NOW_KST_TEXT = "2026-12-12 12:00"  # spec 3.3 순서 5 메시지의 {KST YYYY-MM-DD HH:MM}

# spec 3.3·3.4·3.6 표의 메시지 (고정)
MSG_BOTH = "알림 시각과 몇 분 뒤 중 하나만 정해 주세요."
MSG_FORMAT = "알림 시각은 2026-12-15T09:00:00+09:00처럼 시간대를 붙여 주세요."
MSG_MINUTE = "알림 시각은 분 단위로 정해 주세요."
MSG_IN = "몇 분 뒤는 1분부터 365일까지 정할 수 있어요."
MSG_PAST = "지금({})보다 늦은 시각으로 정해 주세요."
MSG_FAR = "알림은 365일 안으로만 정할 수 있어요."
MSG_LIMIT = "보내기 전 알림이 50개라 더 정할 수 없어요. 먼저 다른 알림을 꺼 주세요."
MSG_ON_DONE = "완료한 할 일에는 알림을 정할 수 없어요."

# spec 4.6 시스템 프롬프트 줄 (고정)
PROMPT_LINES = [
    "- 사용자가 정한 시각에 할 일을 알려 달라고 하면 add_todo나 update_todo의 remind_at에 "
    "한국 시간으로 +09:00을 붙여 넘겨. '30분 뒤'처럼 지금부터의 시간이면 remind_in_minutes를 써.",
    "- 알림을 그만 받겠다고 하면 update_todo의 remind_at에 null을 넣어.",
    "- 알림 시각을 정했으면 한국 시간 날짜와 시각을 답변에 알려.",
    "- 도구 결과가 REMIND_AT_IN_PAST면 결과에 있는 지금 시각을 보고 더 늦은 시각을 물어. "
    "REMINDER_LIMIT이면 보내기 전 알림이 꽉 찼다고 알려.",
    "- 알림은 정한 시각에 서비스가 대화에 남겨. 네가 나중에 먼저 말을 걸 수는 없어.",
]

# spec 4.1 인자 설명 (LLM에 넘기는 문장, 고정)
DESC_ADD_REMIND_AT = (
    "알림 시각. 한국 시간이면 2026-12-15T09:00:00+09:00처럼 +09:00을 붙인다. 없으면 생략"
)
DESC_UPDATE_REMIND_AT = "새 알림 시각(형식은 위와 같음). 알림을 끄려면 null"
DESC_REMIND_IN = (
    "지금부터 몇 분 뒤에 알릴지. '30분 뒤'처럼 말하면 이것을 쓴다. remind_at과 함께 쓰지 않는다"
)
TOOL_DESC_TAIL = "알림 시각을 정하거나 끌 수 있다."


# 도우미 ---------------------------------------------------------------------------


def seed(
    container,
    title: str,
    due: str | None = None,
    repeat: dict | None = None,
    *,
    user: str = "alice",
    **reminder: Any,
) -> str:
    """CLAUDE.md "알림 있는 할 일 직접 넣기 (KAN-49)"·"반복 할 일 직접 넣기"."""
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due, repeat, **reminder)
        uow.commit()
    return todo.id


def set_state(container, todo_id: str, state: ReminderState, fired_at: datetime, user="alice"):
    """PR #43 "QA에 넘길 것": 3b 전에는 SENT·MISSED를 저장소로 직접 만든다."""
    with container.uow_factory(write=True) as uow:
        todo = uow.todos.get(todo_id, user)
        todo.reminder_state = state
        todo.reminder_fired_at = fired_at
        uow.todos.save(todo)
        uow.commit()


def complete_directly(container, todo_id: str, user: str = "alice") -> None:
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, user, todo_id)
        uow.commit()


def todo_out(client, todo_id: str, user: str = "alice") -> dict[str, Any]:
    (item,) = [t for t in todos(client, user) if t["id"] == todo_id]
    return item


def reminder_of(client, todo_id: str, user: str = "alice") -> tuple[Any, Any]:
    item = todo_out(client, todo_id, user)
    return item["remind_at"], item["reminder_state"]


def tool(client, fake_llm, conv_id: str, name: str, **arguments: Any) -> dict[str, Any]:
    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call(name, **arguments))
    return result


def patch(client, todo_id: str, body: Any, user: str = "alice"):
    return client.patch(f"/v1/todos/{todo_id}", json=body, headers=h(user))


def assert_tool_error(result: dict, code: str, message: str) -> None:
    # 실패 결과는 {"error": 코드, "message": 문장} (spec 3.3, 4.3)
    assert result.get("error") == code, result
    assert result.get("message") == message, result
    assert "todo" not in result, result


def activities(client, user: str = "alice") -> list[dict[str, Any]]:
    resp = client.get("/v1/activities", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def tool_spec(fake_llm, name: str):
    (spec,) = [t for t in fake_llm.calls[-1].tools if t.name == name]
    return spec


# AC21-1 대화로 알림 정하기 (도구·할 일 목록 부분) ------------------------------------


def test_ac21_1_update_todo_sets_reminder_shown_in_tool_result_and_todo_list(
    client, fake_llm, container
):
    # Given 할 일 "보고서"
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)

    # When LLM이 update_todo{remind_at}을 부르고 "내일 오전 9시에 알려 드릴게요."라고 답함
    call = tool_call("update_todo", todo_id=todo_id, remind_at="2026-12-13T09:00:00+09:00")
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        call,
        final_text="내일 오전 9시에 알려 드릴게요.",
        content="보고서 내일 오전 9시에 알려줘",
    )

    # Then 도구 결과(4.2): 한국 시간 ISO, SCHEDULED
    assert result["todo"]["id"] == todo_id
    assert result["todo"]["remind_at"] == "2026-12-13T09:00:00+09:00"
    assert result["todo"]["reminder_state"] == "SCHEDULED"
    assert "reminder_conversation_id" not in result["todo"]
    assert "reminder_fired_at" not in result["todo"]
    # 비서가 시각을 알린다
    assert resp.json()["assistant_message"]["content"] == "내일 오전 9시에 알려 드릴게요."
    # 할 일 목록(5.1): UTC Z
    assert reminder_of(client, todo_id) == ("2026-12-13T00:00:00Z", "SCHEDULED")
    # 다른 칸은 그대로
    item = todo_out(client, todo_id)
    assert (item["title"], item["due_date"], item["status"]) == ("보고서", None, "OPEN")
    # 활동 기록: update_todo, 쓰기·허용 (4.4)
    rec = activities(client)[0]
    assert (rec["tool_name"], rec["risk"], rec["decision"]) == ("update_todo", "WRITE", "ALLOW")
    assert (rec["result_code"], rec["outcome"], rec["target_title"]) == ("OK", "DONE", "보고서")


def test_ac21_1_add_todo_with_remind_at_creates_scheduled_todo(client, fake_llm):
    conv_id = create_conversation(client)
    result = tool(
        client, fake_llm, conv_id, "add_todo", title="보고서", remind_at="2026-12-13T09:00:00+09:00"
    )
    assert result["todo"]["remind_at"] == "2026-12-13T09:00:00+09:00"
    assert result["todo"]["reminder_state"] == "SCHEDULED"
    assert reminder_of(client, result["todo"]["id"]) == ("2026-12-13T00:00:00Z", "SCHEDULED")


def test_ac21_1_remind_in_minutes_drops_seconds(client, fake_llm, container, clock):
    # spec 3.3: (now + n분)의 초·마이크로초를 버린다. 10장: 초 30으로 확인
    clock.set(datetime(2026, 12, 12, 3, 0, 30, tzinfo=UTC))
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    result = tool(client, fake_llm, conv_id, "update_todo", todo_id=todo_id, remind_in_minutes=30)
    assert result["todo"]["remind_at"] == "2026-12-12T12:30:00+09:00"
    assert result["todo"]["reminder_state"] == "SCHEDULED"
    assert reminder_of(client, todo_id) == ("2026-12-12T03:30:00Z", "SCHEDULED")


def test_ac21_1_remind_in_minutes_on_add_todo(client, fake_llm):
    conv_id = create_conversation(client)
    result = tool(client, fake_llm, conv_id, "add_todo", title="회의", remind_in_minutes=1)
    assert result["todo"]["remind_at"] == "2026-12-12T12:01:00+09:00"
    assert result["todo"]["reminder_state"] == "SCHEDULED"


def test_ac21_1_any_offset_is_converted_and_365_days_is_accepted(client, fake_llm, container):
    # spec 3.3: 어떤 오프셋이든 UTC로. now + 365일과 같으면 받는다 (W-2)
    a, b, c = (seed(container, t) for t in ("가", "나", "다"))
    conv_id = create_conversation(client)
    r1 = tool(client, fake_llm, conv_id, "update_todo", todo_id=a, remind_at="2026-12-13T00:00:00Z")
    r2 = tool(
        client, fake_llm, conv_id, "update_todo", todo_id=b, remind_at="2026-12-12T19:00:00-05:00"
    )
    r3 = tool(
        client, fake_llm, conv_id, "update_todo", todo_id=c, remind_at="2027-12-12T12:00:00+09:00"
    )
    assert r1["todo"]["remind_at"] == "2026-12-13T09:00:00+09:00"
    assert r2["todo"]["remind_at"] == "2026-12-13T09:00:00+09:00"
    assert r3["todo"]["remind_at"] == "2027-12-12T12:00:00+09:00"
    assert reminder_of(client, b) == ("2026-12-13T00:00:00Z", "SCHEDULED")
    assert reminder_of(client, c) == ("2027-12-12T03:00:00Z", "SCHEDULED")


def test_ac21_1_remind_at_with_null_minutes_counts_as_not_given(client, fake_llm, container):
    # 변경 이력 2026-12-15, spec 3.3 1행·4.1: remind_in_minutes: null만 주면 주지 않은 것
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    result = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        remind_at="2026-12-13T09:00:00+09:00",
        remind_in_minutes=None,
    )
    assert result["todo"]["reminder_state"] == "SCHEDULED"
    assert reminder_of(client, todo_id) == ("2026-12-13T00:00:00Z", "SCHEDULED")


def test_ac21_1_only_null_minutes_is_no_change(client, fake_llm, container):
    # spec 3.6: 알림(remind_at, remind_in_minutes)을 포함해 모두 UNSET이면 NO_CHANGES
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    result = tool(client, fake_llm, conv_id, "update_todo", todo_id=todo_id, remind_in_minutes=None)
    assert result.get("error") == "NO_CHANGES", result
    assert reminder_of(client, todo_id) == (None, None)


def test_ac21_1_update_todo_turns_reminder_off(client, fake_llm, container):
    # spec 3.2 2행, W-10: 끄면 상태 없음(null)
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    conv_id = create_conversation(client)
    result = tool(client, fake_llm, conv_id, "update_todo", todo_id=todo_id, remind_at=None)
    assert result["todo"]["remind_at"] is None
    assert result["todo"]["reminder_state"] is None
    assert reminder_of(client, todo_id) == (None, None)


def test_ac21_1_change_time_and_editing_other_fields_keeps_reminder(client, fake_llm, container):
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    conv_id = create_conversation(client)
    # 시각 바꾸기 → 새 값으로 SCHEDULED
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        remind_at="2026-12-14T18:30:00+09:00",
    )
    assert r["todo"]["remind_at"] == "2026-12-14T18:30:00+09:00"
    # spec 3.2: 제목·기한을 고쳐도 알림 칸은 바뀌지 않는다
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        title="보고서 제출",
        due_date="2026-12-20",
    )
    assert (r["todo"]["remind_at"], r["todo"]["reminder_state"]) == (
        "2026-12-14T18:30:00+09:00",
        "SCHEDULED",
    )
    item = todo_out(client, todo_id)
    assert (item["title"], item["due_date"]) == ("보고서 제출", "2026-12-20")
    assert (item["remind_at"], item["reminder_state"]) == ("2026-12-14T09:30:00Z", "SCHEDULED")


def test_ac21_1_resetting_time_on_sent_reminder_schedules_again(client, fake_llm, container, clock):
    # spec 3.2 1행: 어느 상태든 새 값을 정하면 SCHEDULED
    todo_id = seed(container, "보고서", remind_at="2026-12-12T12:30:00+09:00")
    set_state(container, todo_id, ReminderState.SENT, clock.now())
    assert reminder_of(client, todo_id) == ("2026-12-12T03:30:00Z", "SENT")
    conv_id = create_conversation(client)
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        remind_at="2026-12-13T09:00:00+09:00",
    )
    assert r["todo"]["reminder_state"] == "SCHEDULED"
    assert reminder_of(client, todo_id) == ("2026-12-13T00:00:00Z", "SCHEDULED")


def test_ac21_1_todo_out_has_reminder_fields_everywhere(client, container):
    # spec 5.1: GET /v1/todos, briefing, upcoming 모두 remind_at·reminder_state
    with_r = seed(container, "알림 있음", "2026-12-12", remind_at="2026-12-13T09:00:00+09:00")
    without = seed(container, "알림 없음", "2026-12-12")
    assert reminder_of(client, with_r) == ("2026-12-13T00:00:00Z", "SCHEDULED")
    assert reminder_of(client, without) == (None, None)
    for path in ("/v1/todos/briefing", "/v1/todos/upcoming"):
        resp = client.get(path, headers=h())
        assert resp.status_code == 200, resp.text
        found = _find_todo_items(resp.json())
        assert found, (path, resp.json())
        for item in found:
            assert {"remind_at", "reminder_state"} <= set(item), (path, item)
            if item["id"] == with_r:
                assert (item["remind_at"], item["reminder_state"]) == (
                    "2026-12-13T00:00:00Z",
                    "SCHEDULED",
                )
            if item["id"] == without:
                assert (item["remind_at"], item["reminder_state"]) == (None, None)


def _find_todo_items(body: Any) -> list[dict[str, Any]]:
    """응답 안의 할 일 항목(id·title·status가 있는 dict)을 모두 모은다."""
    out: list[dict[str, Any]] = []
    if isinstance(body, dict):
        if {"id", "title", "status"} <= set(body):
            out.append(body)
        else:
            for v in body.values():
                out.extend(_find_todo_items(v))
    elif isinstance(body, list):
        for v in body:
            out.extend(_find_todo_items(v))
    return out


def test_ac21_1_llm_gets_reminder_arguments_and_prompt_rules(client, fake_llm):
    conv_id = create_conversation(client)
    resp = client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": "안녕"}, headers=h()
    )
    assert resp.status_code == 201, resp.text

    # spec 4.1: 인자 스키마와 설명 문장
    add, upd = tool_spec(fake_llm, "add_todo"), tool_spec(fake_llm, "update_todo")
    add_props = add.input_schema["properties"]
    upd_props = upd.input_schema["properties"]
    assert add_props["remind_at"]["type"] == "string"
    assert add_props["remind_at"]["description"] == DESC_ADD_REMIND_AT
    assert upd_props["remind_at"]["type"] == ["string", "null"]
    assert upd_props["remind_at"]["description"] == DESC_UPDATE_REMIND_AT
    for props in (add_props, upd_props):
        minutes = props["remind_in_minutes"]
        assert (minutes["type"], minutes["minimum"], minutes["maximum"]) == ("integer", 1, 525600)
        assert minutes["description"] == DESC_REMIND_IN
    for spec in (add, upd):
        assert spec.description.endswith(TOOL_DESC_TAIL), spec.description
        assert "remind_at" not in spec.input_schema.get("required", [])

    # spec 4.6: 삭제 승인 줄 다음에 고정 문장 5줄
    lines = fake_llm.calls[-1].system.splitlines()
    (idx,) = [i for i, line in enumerate(lines) if "할 일 삭제는 사용자 승인이 필요해" in line]
    assert lines[idx + 1 : idx + 1 + len(PROMPT_LINES)] == PROMPT_LINES


def test_ac21_1_list_todos_result_has_reminder_fields(client, fake_llm, container):
    seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    conv_id = create_conversation(client)
    result = tool(client, fake_llm, conv_id, "list_todos")
    items = _find_todo_items(result)
    (item,) = [t for t in items if t["title"] == "보고서"]
    assert (item["remind_at"], item["reminder_state"]) == ("2026-12-13T09:00:00+09:00", "SCHEDULED")


def test_ac21_1_setting_on_done_todo_is_rejected_but_turning_off_works(client, fake_llm, container):
    # spec 3.6, W-4: DONE에 정하기는 REMINDER_ON_DONE, 끄기는 된다
    done_id = seed(container, "끝난 일", remind_at="2026-12-13T09:00:00+09:00")
    complete_directly(container, done_id)
    assert reminder_of(client, done_id) == ("2026-12-13T00:00:00Z", "CANCELLED")
    conv_id = create_conversation(client)
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=done_id,
        remind_at="2026-12-14T09:00:00+09:00",
    )
    assert_tool_error(r, "REMINDER_ON_DONE", MSG_ON_DONE)
    assert reminder_of(client, done_id) == ("2026-12-13T00:00:00Z", "CANCELLED")
    r = tool(client, fake_llm, conv_id, "update_todo", todo_id=done_id, remind_in_minutes=30)
    assert_tool_error(r, "REMINDER_ON_DONE", MSG_ON_DONE)

    r = tool(client, fake_llm, conv_id, "update_todo", todo_id=done_id, remind_at=None)
    assert (r["todo"]["remind_at"], r["todo"]["reminder_state"]) == (None, None)
    assert reminder_of(client, done_id) == (None, None)
    assert todo_out(client, done_id)["status"] == "DONE"


# AC21-3 지난 시각 / 입력 검사 ---------------------------------------------------


def test_ac21_3_past_time_via_chat_is_not_set_and_result_has_now(client, fake_llm, container):
    # Given 지금보다 1분 이른 시각
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    # When 대화로 정하려 함
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        remind_at="2026-12-12T11:59:00+09:00",
    )
    # Then 정해지지 않고, 결과에 지금 시각(KST 분까지)이 있어 비서가 다른 시각을 묻는다
    assert_tool_error(r, "REMIND_AT_IN_PAST", MSG_PAST.format(NOW_KST_TEXT))
    assert reminder_of(client, todo_id) == (None, None)
    rec = activities(client)[0]
    assert (rec["tool_name"], rec["result_code"], rec["outcome"]) == (
        "update_todo",
        "REMIND_AT_IN_PAST",
        "FAILED",
    )
    # 비서가 다시 물을 근거가 되는 프롬프트 줄 (4.6)
    assert PROMPT_LINES[3] in fake_llm.calls[-1].system


def test_ac21_3_time_equal_to_now_is_past(client, fake_llm, container):
    # spec 3.3 경계: remind_at == now 는 5번 오류
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        remind_at="2026-12-12T12:00:00+09:00",
    )
    assert_tool_error(r, "REMIND_AT_IN_PAST", MSG_PAST.format(NOW_KST_TEXT))
    assert reminder_of(client, todo_id) == (None, None)


def test_ac21_3_past_time_on_add_todo_creates_nothing(client, fake_llm):
    conv_id = create_conversation(client)
    r = tool(
        client, fake_llm, conv_id, "add_todo", title="보고서", remind_at="2026-12-12T02:00:00Z"
    )
    assert_tool_error(r, "REMIND_AT_IN_PAST", MSG_PAST.format(NOW_KST_TEXT))
    assert todos(client) == []


def test_ac21_3_past_time_does_not_touch_existing_reminder(client, fake_llm, container):
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    conv_id = create_conversation(client)
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        title="새 제목",
        remind_at="2026-12-11T09:00:00+09:00",
    )
    assert_tool_error(r, "REMIND_AT_IN_PAST", MSG_PAST.format(NOW_KST_TEXT))
    item = todo_out(client, todo_id)
    assert (item["title"], item["remind_at"], item["reminder_state"]) == (
        "보고서",
        "2026-12-13T00:00:00Z",
        "SCHEDULED",
    )


def test_ac21_3_past_time_via_api_is_400_and_unchanged(client, container):
    todo_id = seed(container, "보고서")
    resp = patch(client, todo_id, {"remind_at": "2026-12-12T11:59:00+09:00"})
    assert_error(resp, 400, "INVALID_REQUEST")
    assert reminder_of(client, todo_id) == (None, None)
    # 제목과 함께 줘도 아무것도 바뀌지 않는다
    resp = patch(client, todo_id, {"title": "새 제목", "remind_at": "2026-12-12T03:00:00Z"})
    assert_error(resp, 400, "INVALID_REQUEST")
    assert todo_out(client, todo_id)["title"] == "보고서"
    assert reminder_of(client, todo_id) == (None, None)


@pytest.mark.parametrize(
    ("arguments", "code", "message"),
    [
        # 순서 1: 둘 다 줌. remind_at: null과 함께여도 같은 코드 (변경 이력 2026-12-15)
        (
            {"remind_at": "2026-12-13T09:00:00+09:00", "remind_in_minutes": 30},
            "REMIND_BOTH_GIVEN",
            MSG_BOTH,
        ),
        ({"remind_at": None, "remind_in_minutes": 30}, "REMIND_BOTH_GIVEN", MSG_BOTH),
        # 순서 1이 순서 2보다 먼저
        ({"remind_at": "내일 아침", "remind_in_minutes": 30}, "REMIND_BOTH_GIVEN", MSG_BOTH),
        # 순서 2: 형식
        ({"remind_at": "2026-12-13T09:00:00"}, "INVALID_REMIND_AT", MSG_FORMAT),
        ({"remind_at": "2026-12-13"}, "INVALID_REMIND_AT", MSG_FORMAT),
        ({"remind_at": "내일 아침 9시"}, "INVALID_REMIND_AT", MSG_FORMAT),
        ({"remind_at": 1765584000}, "INVALID_REMIND_AT", MSG_FORMAT),
        (
            {"remind_at": "2026-12-13T09:00:00.000000+09:00" + "0" * 10},
            "INVALID_REMIND_AT",
            MSG_FORMAT,
        ),
        ({"remind_at": "2026-13-40T09:00:00+09:00"}, "INVALID_REMIND_AT", MSG_FORMAT),
        # 순서 3: 초·소수 초 (W-3)
        ({"remind_at": "2026-12-13T09:00:30+09:00"}, "INVALID_REMIND_AT", MSG_MINUTE),
        ({"remind_at": "2026-12-13T09:00:00.5+09:00"}, "INVALID_REMIND_AT", MSG_MINUTE),
        # 순서 4: 몇 분 뒤 범위 (W-1)
        ({"remind_in_minutes": 0}, "INVALID_REMIND_IN", MSG_IN),
        ({"remind_in_minutes": 525601}, "INVALID_REMIND_IN", MSG_IN),
        ({"remind_in_minutes": True}, "INVALID_REMIND_IN", MSG_IN),
        ({"remind_in_minutes": "30"}, "INVALID_REMIND_IN", MSG_IN),
        ({"remind_in_minutes": 1.5}, "INVALID_REMIND_IN", MSG_IN),
        # 순서 6: 365일 넘음 (W-2)
        ({"remind_at": "2027-12-12T12:01:00+09:00"}, "REMIND_AT_TOO_FAR", MSG_FAR),
    ],
)
def test_ac21_3_invalid_reminder_input_via_chat_changes_nothing(
    client, fake_llm, container, arguments, code, message
):
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "update_todo", todo_id=todo_id, **arguments)
    assert_tool_error(r, code, message)
    assert reminder_of(client, todo_id) == (None, None)


def test_ac21_3_format_check_comes_before_finding_the_todo(client, fake_llm):
    # spec 3.6: 형식 검사가 찾기보다 먼저
    conv_id = create_conversation(client)
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=UNKNOWN_ID,
        remind_at="2026-12-13T09:00:00",
    )
    assert_tool_error(r, "INVALID_REMIND_AT", MSG_FORMAT)


def test_ac21_3_525600_minutes_is_accepted(client, fake_llm, container):
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "update_todo", todo_id=todo_id, remind_in_minutes=525600)
    assert r["todo"]["remind_at"] == "2027-12-12T12:00:00+09:00"


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-13T09:00:00",  # 시간대 없음
        "2026-12-13T09:00:30+09:00",  # 초
        "2027-12-12T03:01:00Z",  # 365일 넘음
        "2026-12-12T03:00:00Z",  # 지금과 같음
        1765584000,  # 문자열 아님
        "",
    ],
)
def test_ac21_3_invalid_remind_at_via_api_is_400_and_unchanged(client, container, value):
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    resp = patch(client, todo_id, {"remind_at": value})
    assert_error(resp, 400, "INVALID_REQUEST")
    assert reminder_of(client, todo_id) == ("2026-12-13T00:00:00Z", "SCHEDULED")


def test_ac21_3_unattended_approval_checks_time_at_approval(client, fake_llm, container, clock):
    # spec 4.4: 사용자 없는 턴의 쓰기는 묻기.
    # 승인 실행 시각 기준으로 지난 시각이면 REMIND_AT_IN_PAST
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    fake_llm.queue(
        tool_response(
            tool_call("update_todo", todo_id=todo_id, remind_at="2026-12-12T12:30:00+09:00")
        ),
        "승인이 필요해요.",
    )
    container.chat.send("alice", conv_id, "알림 정하기", origin=TurnOrigin.UNATTENDED)
    resp = client.get("/v1/approvals", headers=h())
    assert resp.status_code == 200, resp.text
    (item,) = resp.json()["items"]
    assert reminder_of(client, todo_id) == (None, None)

    clock.advance(hours=1)
    resp = client.post(f"/v1/approvals/{item['id']}/decision", json={"choice": "ONCE"}, headers=h())
    assert resp.status_code == 200, resp.text
    with container.uow_factory() as uow:
        approval = uow.approvals.get(item["id"], "alice")
    assert approval.result_code == "REMIND_AT_IN_PAST"
    assert reminder_of(client, todo_id) == (None, None)


# AC21-4 완료하거나 지우면 취소 (취소 상태) -----------------------------------------


def test_ac21_4_completing_via_chat_cancels_reminder_keeping_time(client, fake_llm, container):
    # Given 예정 알림이 있는 할 일
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    conv_id = create_conversation(client)
    # When 알림 전에 완료
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    # Then 취소(CANCELLED), remind_at 그대로 (3.2)
    assert r["todo"]["status"] == "DONE"
    assert (r["todo"]["remind_at"], r["todo"]["reminder_state"]) == (
        "2026-12-13T09:00:00+09:00",
        "CANCELLED",
    )
    assert r.get("next") is None
    assert reminder_of(client, todo_id) == ("2026-12-13T00:00:00Z", "CANCELLED")


def test_ac21_4_deleting_removes_todo_with_reminder(client, container):
    # W-11: 할 일과 함께 없어진다
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    other = seed(container, "다른 일", remind_at="2026-12-13T10:00:00+09:00")
    assert client.delete(f"/v1/todos/{todo_id}", headers=h()).status_code == 204
    assert [t["id"] for t in todos(client)] == [other]
    assert reminder_of(client, other) == ("2026-12-13T01:00:00Z", "SCHEDULED")


@pytest.mark.parametrize("state", [ReminderState.SENT, ReminderState.MISSED])
def test_ac21_4_completing_after_sent_or_missed_keeps_that_state(
    client, fake_llm, container, clock, state
):
    # spec 3.2: 취소는 SCHEDULED일 때만. SENT·MISSED는 그대로
    todo_id = seed(container, "보고서", remind_at="2026-12-12T12:30:00+09:00")
    set_state(container, todo_id, state, clock.now())
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert r["todo"]["status"] == "DONE"
    assert r["todo"]["reminder_state"] == state.value
    assert reminder_of(client, todo_id) == ("2026-12-12T03:30:00Z", state.value)


def test_ac21_4_completing_without_reminder_leaves_no_reminder(client, fake_llm, container):
    todo_id = seed(container, "보고서")
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert (r["todo"]["remind_at"], r["todo"]["reminder_state"]) == (None, None)
    assert reminder_of(client, todo_id) == (None, None)


# AC21-6 반복 할 일 이어받기 ---------------------------------------------------------

SUNDAY_10 = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)  # 2026-12-13(일) 10:00 KST
WEEKLY_MON = {"kind": "WEEKLY", "weekdays": ["MON"]}


def test_ac21_6_next_occurrence_reminder_is_day_before_new_due_at_1800(
    client, fake_llm, container, clock
):
    # Given 알림이 기한 하루 전 18:00인 반복 할 일 (spec 14장 AC21-6 행)
    clock.set(SUNDAY_10)
    todo_id = seed(
        container, "주간 보고", "2026-12-14", WEEKLY_MON, remind_at="2026-12-13T18:00:00+09:00"
    )
    conv_id = create_conversation(client)
    # When 회차를 완료
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    # Then 새 회차 알림은 새 기한 하루 전 18:00
    nxt = r["next"]
    assert nxt["due_date"] == "2026-12-21"
    assert nxt["remind_at"] == "2026-12-20T18:00:00+09:00"
    assert nxt["reminder_state"] == "SCHEDULED"
    assert r["todo"]["reminder_state"] == "CANCELLED"
    assert reminder_of(client, nxt["id"]) == ("2026-12-20T09:00:00Z", "SCHEDULED")
    assert reminder_of(client, todo_id) == ("2026-12-13T09:00:00Z", "CANCELLED")


def test_ac21_6_positive_offset_is_kept(client, fake_llm, container, clock):
    # 기한 당일 09:30 알림 → 새 기한 당일 09:30
    clock.set(SUNDAY_10)
    todo_id = seed(
        container, "주간 보고", "2026-12-14", WEEKLY_MON, remind_at="2026-12-14T09:30:00+09:00"
    )
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert r["next"]["due_date"] == "2026-12-21"
    assert r["next"]["remind_at"] == "2026-12-21T09:30:00+09:00"
    assert r["next"]["reminder_state"] == "SCHEDULED"


@pytest.mark.parametrize("state", [ReminderState.SENT, ReminderState.MISSED])
def test_ac21_6_sent_or_missed_occurrence_still_passes_reminder_on(
    client, fake_llm, container, clock, state
):
    # spec 3.5 4: old가 SENT·MISSED여도 이어받는다
    clock.set(SUNDAY_10)
    todo_id = seed(
        container, "주간 보고", "2026-12-14", WEEKLY_MON, remind_at="2026-12-13T18:00:00+09:00"
    )
    clock.set(datetime(2026, 12, 13, 9, 1, tzinfo=UTC))  # 18:01 KST, 알림 시각 지남
    set_state(container, todo_id, state, clock.now())
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert r["todo"]["reminder_state"] == state.value
    assert r["next"]["remind_at"] == "2026-12-20T18:00:00+09:00"
    assert r["next"]["reminder_state"] == "SCHEDULED"


def test_ac21_6_occurrence_without_reminder_passes_nothing(client, fake_llm, container, clock):
    clock.set(SUNDAY_10)
    todo_id = seed(container, "주간 보고", "2026-12-14", WEEKLY_MON)
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert (r["next"]["remind_at"], r["next"]["reminder_state"]) == (None, None)


def test_ac21_6_inherited_time_already_past_gives_no_reminder(client, fake_llm, container, clock):
    # W-5: 새 시각이 이미 지났으면 다음 회차는 알림 없음.
    # DAILY 기한 12-13, 알림 12-12 13:00 KST(간격 −11시간). 시계를 12-14 12:00 KST로.
    # 다음 기한(KAN-28 3.3) = 12-14 → 새 시각 12-13 13:00 KST < 지금
    todo_id = seed(
        container,
        "매일 점검",
        "2026-12-13",
        {"kind": "DAILY"},
        remind_at="2026-12-12T13:00:00+09:00",
    )
    clock.set(datetime(2026, 12, 14, 3, 0, tzinfo=UTC))
    conv_id = create_conversation(client)
    r = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert r["next"]["due_date"] == "2026-12-14"
    assert (r["next"]["remind_at"], r["next"]["reminder_state"]) == (None, None)
    assert reminder_of(client, r["next"]["id"]) == (None, None)


# AC21-7 보내기 전 알림 50개 상한 ---------------------------------------------------


def seed_fifty(container) -> list[str]:
    ids = []
    for i in range(50):
        ids.append(
            seed(
                container, f"알림 {i}", remind_at=f"2026-12-13T{(i % 12) + 9:02d}:{i:02d}:00+09:00"
            )
        )
    return ids


def test_ac21_7_51st_reminder_via_chat_is_not_set(client, fake_llm, container):
    # Given 보내기 전 알림 50개 + 알림 없는 할 일 1개
    seed_fifty(container)
    extra = seed(container, "보고서")
    conv_id = create_conversation(client)
    # When 대화로 알림을 더 정하면
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=extra,
        remind_at="2026-12-14T09:00:00+09:00",
    )
    # Then 정해지지 않고 REMINDER_LIMIT (비서가 꽉 찼다고 답하는 프롬프트 줄, 4.6)
    assert_tool_error(r, "REMINDER_LIMIT", MSG_LIMIT)
    assert reminder_of(client, extra) == (None, None)
    assert PROMPT_LINES[3] in fake_llm.calls[-1].system
    r = tool(client, fake_llm, conv_id, "update_todo", todo_id=extra, remind_in_minutes=30)
    assert_tool_error(r, "REMINDER_LIMIT", MSG_LIMIT)
    assert sum(1 for t in todos(client) if t["reminder_state"] == "SCHEDULED") == 50


def test_ac21_7_51st_reminder_via_add_todo_creates_nothing(client, fake_llm, container):
    seed_fifty(container)
    conv_id = create_conversation(client)
    r = tool(
        client, fake_llm, conv_id, "add_todo", title="새 일", remind_at="2026-12-14T09:00:00+09:00"
    )
    assert_tool_error(r, "REMINDER_LIMIT", MSG_LIMIT)
    assert len(todos(client)) == 50
    assert "새 일" not in [t["title"] for t in todos(client)]


def test_ac21_7_51st_reminder_via_api_is_400(client, container):
    seed_fifty(container)
    extra = seed(container, "보고서")
    resp = patch(client, extra, {"remind_at": "2026-12-14T09:00:00+09:00"})
    assert_error(resp, 400, "INVALID_REQUEST")
    assert reminder_of(client, extra) == (None, None)


def test_ac21_7_changing_time_of_one_of_fifty_is_allowed(client, fake_llm, container):
    ids = seed_fifty(container)
    resp = patch(client, ids[0], {"remind_at": "2026-12-20T09:00:00+09:00"})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["remind_at"], resp.json()["reminder_state"]) == (
        "2026-12-20T00:00:00Z",
        "SCHEDULED",
    )
    conv_id = create_conversation(client)
    r = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=ids[1],
        remind_at="2026-12-21T09:00:00+09:00",
    )
    assert r["todo"]["remind_at"] == "2026-12-21T09:00:00+09:00"


def test_ac21_7_turning_off_or_completing_frees_a_slot(client, fake_llm, container):
    ids = seed_fifty(container)
    extra = seed(container, "보고서")
    # 끄면 49개 → 하나 더 정할 수 있다
    assert patch(client, ids[0], {"remind_at": None}).status_code == 200
    resp = patch(client, extra, {"remind_at": "2026-12-14T09:00:00+09:00"})
    assert resp.status_code == 200, resp.text
    # 다시 50개. 완료하면(CANCELLED) 세지 않는다
    another = seed(container, "또 다른 일")
    assert patch(client, another, {"remind_at": "2026-12-14T10:00:00+09:00"}).status_code == 400
    conv_id = create_conversation(client)
    tool(client, fake_llm, conv_id, "complete_todo", todo_id=ids[1])
    resp = patch(client, another, {"remind_at": "2026-12-14T10:00:00+09:00"})
    assert resp.status_code == 200, resp.text


def test_ac21_7_sent_reminders_do_not_count(client, container, clock):
    ids = seed_fifty(container)
    set_state(container, ids[0], ReminderState.SENT, clock.now())
    extra = seed(container, "보고서")
    resp = patch(client, extra, {"remind_at": "2026-12-14T09:00:00+09:00"})
    assert resp.status_code == 200, resp.text


def test_ac21_7_limit_follows_setting(fake_llm, clock, monotonic):
    # spec 3.4·11장: 상한은 REMINDER_PENDING_MAX(설정값). 메시지 숫자도 설정값
    from fastapi.testclient import TestClient

    from app.main import create_app

    custom = Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", reminder_pending_max=2
    )
    app = create_app(settings=custom, llm=fake_llm, clock=clock, monotonic=monotonic)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            cont = app.state.container
            seed(cont, "가", remind_at="2026-12-13T09:00:00+09:00")
            seed(cont, "나", remind_at="2026-12-13T10:00:00+09:00")
            third = seed(cont, "다")
            assert_error(
                patch(c, third, {"remind_at": "2026-12-13T11:00:00+09:00"}), 400, "INVALID_REQUEST"
            )
            conv_id = create_conversation(c)
            r = tool(c, fake_llm, conv_id, "update_todo", todo_id=third, remind_in_minutes=10)
            assert_tool_error(r, "REMINDER_LIMIT", MSG_LIMIT.replace("50", "2"))
    finally:
        app.state.container.engine.dispose()


# AC21-9 API로 정하기·끄기·404 -----------------------------------------------------


def test_ac21_9_patch_sets_reminder(client, container):
    todo_id = seed(container, "보고서")
    resp = patch(client, todo_id, {"remind_at": "2026-12-15T09:00:00+09:00"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["id"], body["remind_at"], body["reminder_state"]) == (
        todo_id,
        "2026-12-15T00:00:00Z",
        "SCHEDULED",
    )
    assert reminder_of(client, todo_id) == ("2026-12-15T00:00:00Z", "SCHEDULED")


@pytest.mark.parametrize(
    ("value", "stored"),
    [
        ("2026-12-15T00:00:00Z", "2026-12-15T00:00:00Z"),
        ("2026-12-14T19:00:00-05:00", "2026-12-15T00:00:00Z"),
        ("2026-12-15T09:00+09:00", "2026-12-15T00:00:00Z"),
    ],
)
def test_ac21_9_patch_accepts_any_offset(client, container, value, stored):
    todo_id = seed(container, "보고서")
    resp = patch(client, todo_id, {"remind_at": value})
    assert resp.status_code == 200, resp.text
    assert resp.json()["remind_at"] == stored


def test_ac21_9_patch_null_turns_reminder_off(client, container):
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    resp = patch(client, todo_id, {"remind_at": None})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["remind_at"], resp.json()["reminder_state"]) == (None, None)
    assert reminder_of(client, todo_id) == (None, None)
    # 원래 없어도 200
    resp = patch(client, todo_id, {"remind_at": None})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["remind_at"], resp.json()["reminder_state"]) == (None, None)


def test_ac21_9_patch_null_on_sent_reminder_clears_it(client, container, clock):
    todo_id = seed(container, "보고서", remind_at="2026-12-12T12:30:00+09:00")
    set_state(container, todo_id, ReminderState.SENT, clock.now())
    resp = patch(client, todo_id, {"remind_at": None})
    assert resp.status_code == 200, resp.text
    assert reminder_of(client, todo_id) == (None, None)


def test_ac21_9_patch_title_and_remind_at_together(client, container):
    todo_id = seed(container, "보고서")
    resp = patch(
        client, todo_id, {"title": "보고서 제출", "remind_at": "2026-12-15T09:00:00+09:00"}
    )
    assert resp.status_code == 200, resp.text
    item = todo_out(client, todo_id)
    assert (item["title"], item["remind_at"], item["reminder_state"]) == (
        "보고서 제출",
        "2026-12-15T00:00:00Z",
        "SCHEDULED",
    )


def test_ac21_9_patch_other_fields_keeps_reminder(client, container):
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    resp = patch(client, todo_id, {"title": "새 제목", "due_date": "2026-12-20"})
    assert resp.status_code == 200, resp.text
    assert reminder_of(client, todo_id) == ("2026-12-13T00:00:00Z", "SCHEDULED")


def test_ac21_9_other_users_todo_is_404_and_unchanged(client, container):
    bob_todo = seed(container, "밥의 일", user="bob")
    resp = patch(client, bob_todo, {"remind_at": "2026-12-15T09:00:00+09:00"})
    assert_error(resp, 404, "TODO_NOT_FOUND")
    assert reminder_of(client, bob_todo, user="bob") == (None, None)
    assert_error(patch(client, bob_todo, {"remind_at": None}), 404, "TODO_NOT_FOUND")
    assert_error(
        patch(client, UNKNOWN_ID, {"remind_at": "2026-12-15T09:00:00+09:00"}), 404, "TODO_NOT_FOUND"
    )


def test_ac21_9_format_error_comes_before_404(client, container):
    bob_todo = seed(container, "밥의 일", user="bob")
    assert_error(
        patch(client, bob_todo, {"remind_at": "2026-12-15T09:00:00"}), 400, "INVALID_REQUEST"
    )
    assert_error(patch(client, UNKNOWN_ID, {"remind_at": 3}), 400, "INVALID_REQUEST")


def test_ac21_9_patch_on_done_todo(client, container):
    # W-4: DONE에 정하기는 400, 끄기는 200
    todo_id = seed(container, "보고서", remind_at="2026-12-13T09:00:00+09:00")
    complete_directly(container, todo_id)
    assert_error(
        patch(client, todo_id, {"remind_at": "2026-12-15T09:00:00+09:00"}), 400, "INVALID_REQUEST"
    )
    assert reminder_of(client, todo_id) == ("2026-12-13T00:00:00Z", "CANCELLED")
    resp = patch(client, todo_id, {"remind_at": None})
    assert resp.status_code == 200, resp.text
    assert reminder_of(client, todo_id) == (None, None)
    assert todo_out(client, todo_id)["status"] == "DONE"


def test_ac21_9_remind_in_minutes_is_not_an_api_field(client, container):
    # spec 5.2: remind_in_minutes는 API에 없다(모르는 필드라 무시) → 바꿀 값이 없으면 400 (POL-25)
    todo_id = seed(container, "보고서")
    assert_error(patch(client, todo_id, {"remind_in_minutes": 30}), 400, "INVALID_REQUEST")
    assert reminder_of(client, todo_id) == (None, None)
    resp = patch(client, todo_id, {"title": "새 제목", "remind_in_minutes": 30})
    assert resp.status_code == 200, resp.text
    assert reminder_of(client, todo_id) == (None, None)


def test_ac21_9_api_rejects_without_user_id(client, container):
    todo_id = seed(container, "보고서")
    resp = client.patch(f"/v1/todos/{todo_id}", json={"remind_at": "2026-12-15T09:00:00+09:00"})
    assert_error(resp, 401, "UNAUTHORIZED")
    assert reminder_of(client, todo_id) == (None, None)
