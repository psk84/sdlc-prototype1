"""S12 대화로 반복 할 일 만들고 관리하기 (KAN-31): AC12-1 ~ AC12-6, KAN-28 PR 2.

기대값: docs/specs/KAN-28/spec.md 3.2(반복 규칙), 3.3(TodoService 검증 순서, 에러 코드·문구 표),
4.1·4.4(도구 결과의 repeat, next), 4.5(모아 둔 변경), 4.6(프롬프트 반복 줄), 5장(TodoOut.repeat,
PATCH 기한 검사, PATCH는 repeat 무시), 10장(매핑), 12장 W-2·W-3·W-5·W-6, 13장 SQ-1,
정책서 POL-12·POL-25·POL-33~POL-35, 기획서 AC12-1 ~ AC12-6.

공개 HTTP API, FakeLlm 각본, FixedClock, 할 일 직접 넣기 픽스처(PR #23 "QA에 넘길 것":
`container.todo_service.add(uow, user, title, due, repeat)`)만 쓴다.
애플리케이션 코드는 읽지 않았다.
오늘은 spec 10장 기본값 2026-12-13(일) 10:00 KST.
"""

from __future__ import annotations

from typing import Any

from tests.acceptance.briefing_seed import TODAY, TODAY_NOW, set_today
from tests.acceptance.helpers import (
    assert_error,
    chat_with_tool,
    create_conversation,
    h,
    parse_utc,
    send,
    todos,
    tool_call,
    tool_response,
    tool_results,
)

# 2026-12-13은 일요일. 12-14 월, 12-15 화, 12-16 수, 12-17 목, 12-21 월
MON_THU = {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}
DAILY = {"kind": "DAILY"}
UNKNOWN_ID = "00000000-0000-4000-8000-000000000000"

# spec 3.3 표의 message 칸
MSG_INVALID_REPEAT = "반복은 매일, 또는 매주 요일(1~7개)로만 정할 수 있어요."
MSG_DUE_NOT_IN_REPEAT = "마감일이 반복 요일과 맞지 않아요."
MSG_NEEDS_DUE = "반복 할 일은 마감일이 있어야 해요. 반복을 먼저 꺼 주세요."
MSG_REPEAT_ON_DONE = "완료한 할 일의 반복은 바꿀 수 없어요."

# 5장 RepeatOut: {"kind", "weekdays"}, DAILY면 weekdays []
OUT_MON_THU = {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}
OUT_DAILY = {"kind": "DAILY", "weekdays": []}


# 도우미 ---------------------------------------------------------------------------


def seed(
    container,
    clock,
    title: str,
    due: str | None,
    repeat: dict | None = None,
    *,
    user: str = "alice",
    done: bool = False,
) -> str:
    """PR #23 "QA에 넘길 것"대로 할 일을 직접 넣는다. 넣을 때마다 시계 1초(QA HR-5)."""
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due, repeat)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    clock.advance(seconds=1)
    return todo.id


def tool(client, fake_llm, conv_id: str, name: str, **arguments: Any) -> dict[str, Any]:
    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call(name, **arguments))
    return result


def assert_tool_error(result: dict, code: str, message: str) -> None:
    # 실패 결과는 {"error": 코드, "message": 문장} (KAN-13 spec 4.3), message는 spec 3.3 표
    assert result.get("error") == code, result
    assert result.get("message") == message, result
    assert "todo" not in result and "next" not in result, result


def by_id(client, todo_id: str, user: str = "alice") -> dict[str, Any]:
    found = [t for t in todos(client, user) if t["id"] == todo_id]
    assert len(found) == 1, found
    return found[0]


def repeat_kind_weekdays(repeat: dict | None) -> tuple[str, list[str]] | None:
    """도구 결과의 repeat 비교용.

    4.1은 DAILY의 weekdays 표기를 정하지 않아 없음 = 빈 배열로 본다.
    """
    if repeat is None:
        return None
    return repeat["kind"], list(repeat.get("weekdays") or [])


def open_todos(client, user: str = "alice") -> list[dict[str, Any]]:
    return todos(client, user, status="OPEN")


# AC12-1 -------------------------------------------------------------------------


def test_ac12_1_add_todo_weekly_mon_thu_without_due_gets_next_monday(
    client, container, clock, fake_llm
):
    # Given 오늘 2026-12-13(일)
    set_today(clock)
    conv_id = create_conversation(client)

    # When "매주 월·목 주간 보고 추가해줘"에 LLM이 반복 규칙으로 add_todo를 부르면
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("add_todo", title="주간 보고", repeat=MON_THU),
        final_text="매주 월·목 주간 보고를 추가했어요. 첫 마감은 12월 14일이에요.",
        content="매주 월·목 주간 보고 추가해줘",
    )

    # Then 제목 "주간 보고", 기한 12-14(월), 규칙 매주 월·목인 OPEN 할 일 (POL-33)
    assert "error" not in result, result
    todo = result["todo"]
    assert todo["title"] == "주간 보고"
    assert todo["due_date"] == "2026-12-14"
    assert todo["status"] == "OPEN"
    assert todo["repeat"] == {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}

    # 저장 결과: GET /v1/todos에도 같은 값 (5장 TodoOut.repeat)
    stored = todos(client)
    assert len(stored) == 1
    assert stored[0]["id"] == todo["id"]
    assert stored[0]["title"] == "주간 보고"
    assert stored[0]["due_date"] == "2026-12-14"
    assert stored[0]["status"] == "OPEN"
    assert stored[0]["repeat"] == OUT_MON_THU


def test_spec3_2_first_due_includes_today_when_today_matches(client, clock, fake_llm):
    # 3.2 "기한 없이 만들 때: 첫 기한 = today 이후(포함) 첫 맞는 날"
    set_today(clock)
    conv_id = create_conversation(client)

    daily = tool(client, fake_llm, conv_id, "add_todo", title="물 마시기", repeat=DAILY)
    sunday = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="일요일 정리",
        repeat={"kind": "WEEKLY", "weekdays": ["SUN"]},
    )
    wed = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="수요일 회의",
        repeat={"kind": "WEEKLY", "weekdays": ["WED"]},
    )

    assert daily["todo"]["due_date"] == TODAY
    assert repeat_kind_weekdays(daily["todo"]["repeat"]) == ("DAILY", [])
    assert sunday["todo"]["due_date"] == TODAY
    assert wed["todo"]["due_date"] == "2026-12-16"

    stored = {t["title"]: t for t in todos(client)}
    assert stored["물 마시기"]["repeat"] == OUT_DAILY
    assert stored["일요일 정리"]["repeat"] == {"kind": "WEEKLY", "weekdays": ["SUN"]}


def test_spec3_2_weekdays_are_sorted_mon_to_sun_and_unknown_keys_ignored(client, clock, fake_llm):
    # 3.2 "저장할 때 월→일 순서로 정렬", "모르는 키는 무시"
    set_today(clock)
    conv_id = create_conversation(client)

    result = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="운동",
        repeat={"kind": "WEEKLY", "weekdays": ["SUN", "THU", "MON"], "every": 2},
    )

    assert "error" not in result, result
    assert result["todo"]["repeat"] == {"kind": "WEEKLY", "weekdays": ["MON", "THU", "SUN"]}
    assert result["todo"]["due_date"] == TODAY  # 일요일이 맞는 날
    assert todos(client)[0]["repeat"] == {"kind": "WEEKLY", "weekdays": ["MON", "THU", "SUN"]}


def test_spec3_2_given_due_must_match_and_past_matching_date_is_accepted(client, clock, fake_llm):
    # 3.2 "기한을 줄 때: 그 날이 맞는 날이어야 한다. 과거 날짜도 맞는 날이면 받는다"
    set_today(clock)
    conv_id = create_conversation(client)

    future = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="목요일 보고",
        due_date="2026-12-17",
        repeat=MON_THU,
    )
    past = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="지난 월요일",
        due_date="2026-12-07",
        repeat=MON_THU,
    )

    assert future["todo"]["due_date"] == "2026-12-17"
    assert past["todo"]["due_date"] == "2026-12-07"
    assert len(todos(client)) == 2


def test_spec12_w5_weekly_with_all_seven_weekdays_is_accepted_as_weekly(client, clock, fake_llm):
    # W-5: WEEKLY에 7개 요일을 모두 주면 받는다(WEEKLY로 저장)
    set_today(clock)
    conv_id = create_conversation(client)
    all_days = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]

    result = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="매일 같은 주간",
        repeat={"kind": "WEEKLY", "weekdays": list(reversed(all_days))},
    )

    assert "error" not in result, result
    assert result["todo"]["repeat"] == {"kind": "WEEKLY", "weekdays": all_days}
    assert result["todo"]["due_date"] == TODAY
    assert todos(client)[0]["repeat"] == {"kind": "WEEKLY", "weekdays": all_days}


def test_spec3_2_add_todo_with_repeat_null_is_a_plain_todo(client, clock, fake_llm):
    # 3.2 parse_repeat: None → None (보통 할 일)
    set_today(clock)
    conv_id = create_conversation(client)

    result = tool(client, fake_llm, conv_id, "add_todo", title="우유 사기", repeat=None)

    assert "error" not in result, result
    assert result["todo"]["repeat"] is None
    assert result["todo"]["due_date"] is None
    assert todos(client)[0]["repeat"] is None


# AC12-2 -------------------------------------------------------------------------


def test_ac12_2_complete_weekly_creates_next_on_thursday_once(client, container, clock, fake_llm):
    # Given 매주 월·목 할 일(기한 12-14)
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)

    # When 그 회차를 완료하면
    first = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)

    # Then 그 회차는 DONE
    assert "error" not in first, first
    assert first["todo"]["id"] == todo_id
    assert first["todo"]["status"] == "DONE"

    # 같은 제목·규칙의 새 OPEN 회차가 기한 12-17(목)로 생긴다 (POL-34, 4.4 next)
    nxt = first["next"]
    assert nxt is not None
    assert nxt["id"] != todo_id
    assert nxt["title"] == "주간 보고"
    assert nxt["due_date"] == "2026-12-17"
    assert nxt["status"] == "OPEN"
    assert nxt["repeat"] == {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}
    assert nxt.get("completed_at") is None

    # 같은 회차를 다시 완료하면 새 회차는 더 생기지 않는다 (POL-14, POL-34)
    again = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert "error" not in again, again
    assert again["todo"]["status"] == "DONE"
    assert "next" in again and again["next"] is None

    opens = open_todos(client)
    assert [t["id"] for t in opens] == [nxt["id"]]
    assert opens[0]["due_date"] == "2026-12-17"
    assert opens[0]["repeat"] == OUT_MON_THU
    assert len(todos(client)) == 2


def test_spec3_2_next_occurrence_fields_and_done_occurrence_keeps_rule(
    client, container, clock, fake_llm
):
    # 3.2 "다음 회차 내용: 새 id, 같은 user_id, ... created_at=now, completed_at=None"
    # 3.2 "완료한 회차의 규칙: 그대로 남긴다"
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)
    before = clock.now()

    result = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    nxt = result["next"]

    stored_next = by_id(client, nxt["id"])
    assert parse_utc(stored_next["created_at"]) >= before
    assert parse_utc(stored_next["created_at"]) == parse_utc(nxt["created_at"])
    assert stored_next["completed_at"] is None
    assert stored_next["repeat"] == OUT_MON_THU

    done = by_id(client, todo_id)
    assert done["status"] == "DONE"
    assert done["repeat"] == OUT_MON_THU
    assert done["due_date"] == "2026-12-14"

    # 다른 사용자에게는 보이지 않는다 (같은 user_id)
    assert todos(client, "bob") == []


def test_spec3_2_next_due_wraps_week_and_year(client, container, clock, fake_llm):
    # 3.2 "다음 회차 기한 = 완료한 회차 기한보다 뒤인 첫 맞는 날" (주 넘김, 연 넘김)
    set_today(clock)
    thu = seed(container, clock, "목요일 회차", "2026-12-17", MON_THU)
    year_end = seed(container, clock, "연말 일일", "2026-12-31", DAILY)
    conv_id = create_conversation(client)

    r1 = tool(client, fake_llm, conv_id, "complete_todo", todo_id=thu)
    r2 = tool(client, fake_llm, conv_id, "complete_todo", todo_id=year_end)

    assert r1["next"]["due_date"] == "2026-12-21"
    assert r2["next"]["due_date"] == "2027-01-01"
    assert repeat_kind_weekdays(r2["next"]["repeat"]) == ("DAILY", [])


def test_spec4_4_complete_plain_todo_has_next_null(client, container, clock, fake_llm):
    # 4.4 complete_todo 결과에 "next": null (반복이 아니면 새 회차 없음)
    set_today(clock)
    todo_id = seed(container, clock, "우유 사기", "2026-12-14")
    conv_id = create_conversation(client)

    result = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)

    assert result["todo"]["status"] == "DONE"
    assert result["todo"]["repeat"] is None
    assert "next" in result and result["next"] is None
    assert len(todos(client)) == 1
    assert open_todos(client) == []


# AC12-3 -------------------------------------------------------------------------


def test_ac12_3_daily_overdue_next_due_skips_past_days_to_today(client, container, clock, fake_llm):
    # Given 매일 할 일(기한 12-10)을 오늘(12-13) 완료함
    set_today(clock)
    todo_id = seed(container, clock, "물 마시기", "2026-12-10", DAILY)
    conv_id = create_conversation(client)

    # When 다음 회차가 생기면
    result = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)

    # Then 기한은 12-13이다 (지난 날짜는 건너뜀, POL-34)
    assert result["todo"]["status"] == "DONE"
    assert result["next"]["due_date"] == TODAY
    assert result["next"]["title"] == "물 마시기"
    assert repeat_kind_weekdays(result["next"]["repeat"]) == ("DAILY", [])
    opens = open_todos(client)
    assert [t["due_date"] for t in opens] == [TODAY]
    assert opens[0]["repeat"] == OUT_DAILY


def test_ac12_3_weekly_overdue_next_due_is_first_matching_day_from_today(
    client, container, clock, fake_llm
):
    # POL-34: 뒤인 첫 맞는 날(12-07 월)이 오늘보다 이르면 오늘 이후(포함) 첫 맞는 날(12-14 월)
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-03", MON_THU)
    conv_id = create_conversation(client)

    result = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)

    assert result["next"]["due_date"] == "2026-12-14"
    assert [t["due_date"] for t in open_todos(client)] == ["2026-12-14"]


def test_ac12_3_weekly_next_due_equal_to_today_is_kept(client, container, clock, fake_llm):
    # 뒤인 첫 맞는 날이 오늘과 같으면(12-06 일 → 12-13 일) 그대로 오늘
    set_today(clock)
    todo_id = seed(
        container, clock, "일요일 정리", "2026-12-06", {"kind": "WEEKLY", "weekdays": ["SUN"]}
    )
    conv_id = create_conversation(client)

    result = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)

    assert result["next"]["due_date"] == TODAY


# AC12-4 -------------------------------------------------------------------------

AC12_4_ADD_CASES = [
    ({"kind": "WEEKLY"}, None, "INVALID_REPEAT", MSG_INVALID_REPEAT),
    ({"kind": "WEEKLY", "weekdays": []}, None, "INVALID_REPEAT", MSG_INVALID_REPEAT),
    ({"kind": "MONTHLY"}, None, "INVALID_REPEAT", MSG_INVALID_REPEAT),
    ({"kind": "DAILY", "weekdays": ["MON"]}, None, "INVALID_REPEAT", MSG_INVALID_REPEAT),
    (
        {"kind": "WEEKLY", "weekdays": ["MON"]},
        "2026-12-15",
        "DUE_DATE_NOT_IN_REPEAT",
        MSG_DUE_NOT_IN_REPEAT,
    ),
]


def test_ac12_4_add_todo_with_bad_rule_or_mismatched_due_creates_nothing(
    client, container, clock, fake_llm
):
    # Given 요일 없는 매주, 알 수 없는 규칙, 요일 준 매일, 규칙에 안 맞는 기한(월요일 규칙 + 화요일)
    set_today(clock)
    existing = seed(container, clock, "기존 할 일", None)
    conv_id = create_conversation(client)
    before = todos(client)

    for repeat, due, code, message in AC12_4_ADD_CASES:
        args: dict[str, Any] = {"title": "주간 보고", "repeat": repeat}
        if due is not None:
            args["due_date"] = due

        # When LLM이 추가 도구를 부르면
        resp, result = chat_with_tool(
            client,
            fake_llm,
            conv_id,
            tool_call("add_todo", **args),
            final_text="반복 규칙이 잘못돼서 추가하지 못했어요.",
            content="주간 보고 반복으로 추가해줘",
        )

        # Then 할 일은 만들어지지 않고, 비서가 받는 결과에 무엇이 잘못됐는지(3.3 문구)가 있다
        assert_tool_error(result, code, message)
        assert todos(client) == before, (repeat, due)

    assert [t["id"] for t in todos(client)] == [existing]


def test_ac12_4_update_todo_with_bad_rule_or_mismatched_due_changes_nothing(
    client, container, clock, fake_llm
):
    # Given 반복 할 일(매주 월·목, 기한 12-14)과 보통 할 일
    set_today(clock)
    rep = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    plain = seed(container, clock, "우유 사기", None)
    conv_id = create_conversation(client)
    before = todos(client)

    for target in (rep, plain):
        for repeat, due, code, message in AC12_4_ADD_CASES:
            args: dict[str, Any] = {"todo_id": target, "repeat": repeat}
            if due is not None:
                args["due_date"] = due

            # When LLM이 수정 도구를 같은 값으로 부르면
            result = tool(client, fake_llm, conv_id, "update_todo", **args)

            # Then 할 일은 바뀌지 않는다
            assert_tool_error(result, code, message)
            assert todos(client) == before, (target, repeat, due)


def test_ac12_4_update_due_only_on_repeat_todo_must_match_rule(client, container, clock, fake_llm):
    # 3.3 "반복 할 일에서 기한만 바꾸는 경우(규칙 그대로)도 (5)를 적용한다"
    set_today(clock)
    rep = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)
    before = todos(client)

    bad = tool(client, fake_llm, conv_id, "update_todo", todo_id=rep, due_date="2026-12-15")
    assert_tool_error(bad, "DUE_DATE_NOT_IN_REPEAT", MSG_DUE_NOT_IN_REPEAT)
    assert todos(client) == before

    ok = tool(client, fake_llm, conv_id, "update_todo", todo_id=rep, due_date="2026-12-17")
    assert "error" not in ok, ok
    assert ok["todo"]["due_date"] == "2026-12-17"
    assert ok["todo"]["repeat"] == OUT_MON_THU
    assert by_id(client, rep)["due_date"] == "2026-12-17"


def test_spec3_2_more_invalid_rule_shapes_are_invalid_repeat(client, container, clock, fake_llm):
    # 3.2 "WEEKLY 요일 1~7개, 중복이면 틀린 규칙", "대소문자는 그대로 비교(소문자는 틀린 규칙)",
    # "kind가 없거나 문자열이 아니면 틀린 규칙"
    set_today(clock)
    conv_id = create_conversation(client)
    cases: list[Any] = [
        {"kind": "weekly", "weekdays": ["MON"]},
        {"kind": "daily"},
        {"kind": "WEEKLY", "weekdays": ["mon"]},
        {"kind": "WEEKLY", "weekdays": ["MON", "MON"]},
        {"kind": "WEEKLY", "weekdays": ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN", "MON"]},
        {"kind": "WEEKLY", "weekdays": ["XYZ"]},
        {"weekdays": ["MON"]},
        {"kind": 1},
        {},
        "DAILY",
    ]

    for repeat in cases:
        result = tool(client, fake_llm, conv_id, "add_todo", title="반복", repeat=repeat)
        assert_tool_error(result, "INVALID_REPEAT", MSG_INVALID_REPEAT)

    assert todos(client) == []


def test_spec3_3_add_validation_order_title_then_due_format_then_repeat(client, clock, fake_llm):
    # 3.3 add 검증 순서: 제목 → 기한 형식 → 반복 규칙 → 기한·규칙 맞춤
    set_today(clock)
    conv_id = create_conversation(client)

    r1 = tool(client, fake_llm, conv_id, "add_todo", title="  ", repeat={"kind": "MONTHLY"})
    assert r1.get("error") == "INVALID_TITLE", r1
    r2 = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="보고",
        due_date="2026/12/15",
        repeat={"kind": "MONTHLY"},
    )
    assert r2.get("error") == "INVALID_DUE_DATE", r2
    r3 = tool(
        client,
        fake_llm,
        conv_id,
        "add_todo",
        title="보고",
        due_date="2026-12-15",
        repeat={"kind": "MONTHLY"},
    )
    assert r3.get("error") == "INVALID_REPEAT", r3
    assert todos(client) == []


def test_spec3_3_update_validates_repeat_before_finding_todo(client, container, clock, fake_llm):
    # 3.3 update 순서: (2) 형식 검사 → (3) 찾기(TODO_NOT_FOUND)
    set_today(clock)
    seed(container, clock, "bob의 반복", "2026-12-14", MON_THU, user="bob")
    conv_id = create_conversation(client)

    bad = tool(
        client, fake_llm, conv_id, "update_todo", todo_id=UNKNOWN_ID, repeat={"kind": "MONTHLY"}
    )
    assert_tool_error(bad, "INVALID_REPEAT", MSG_INVALID_REPEAT)

    missing = tool(client, fake_llm, conv_id, "update_todo", todo_id=UNKNOWN_ID, repeat=DAILY)
    assert missing.get("error") == "TODO_NOT_FOUND", missing


# AC12-5 -------------------------------------------------------------------------


def test_ac12_5_turning_repeat_off_keeps_todo_and_stops_next(client, container, clock, fake_llm):
    # Given 반복 할 일
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)
    original = by_id(client, todo_id)

    # When "주간 보고 반복 그만해줘"에 LLM이 수정 도구로 반복을 끄면
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("update_todo", todo_id=todo_id, repeat=None),
        final_text="주간 보고의 반복을 껐어요.",
        content="주간 보고 반복 그만해줘",
    )

    # Then 규칙만 없어지고 할 일은 남는다 (POL-35)
    assert "error" not in result, result
    assert result["todo"]["repeat"] is None
    assert result["todo"]["title"] == "주간 보고"
    assert result["todo"]["due_date"] == "2026-12-14"
    assert result["todo"]["status"] == "OPEN"
    stored = by_id(client, todo_id)
    assert stored["repeat"] is None
    assert {k: v for k, v in stored.items() if k != "repeat"} == {
        k: v for k, v in original.items() if k != "repeat"
    }

    # 완료해도 다음 회차가 생기지 않는다
    done = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)
    assert done["todo"]["status"] == "DONE"
    assert "next" in done and done["next"] is None
    assert open_todos(client) == []
    assert len(todos(client)) == 1


# AC12-6 -------------------------------------------------------------------------


def test_ac12_6_next_occurrence_takes_edited_title(client, container, clock, fake_llm):
    # Given 반복 할 일의 지금 회차
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)

    # When 제목을 고친 뒤 완료하면
    edited = tool(client, fake_llm, conv_id, "update_todo", todo_id=todo_id, title="주간 보고서")
    assert "error" not in edited, edited
    assert edited["todo"]["repeat"] == OUT_MON_THU  # 제목만 고치면 규칙은 그대로
    result = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)

    # Then 다음 회차는 고친 제목이다 (POL-35)
    assert result["next"]["title"] == "주간 보고서"
    assert result["next"]["due_date"] == "2026-12-17"
    assert result["next"]["repeat"] == OUT_MON_THU
    opens = open_todos(client)
    assert [t["title"] for t in opens] == ["주간 보고서"]
    # 지난 회차도 고친 제목으로 DONE (지금 회차에 적용)
    assert by_id(client, todo_id)["title"] == "주간 보고서"


def test_ac12_6_deleting_current_occurrence_ends_repeat(client, container, clock, fake_llm):
    # Given 반복 할 일의 지금 회차
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)

    # When 지금 회차를 지우고 승인하면 (KAN-36: 삭제는 승인 뒤 실행, Q-15)
    result = tool(client, fake_llm, conv_id, "delete_todo", todo_id=todo_id)
    assert result.get("approval_required") is True, result
    decided = client.post(
        f"/v1/approvals/{result['approval_id']}/decision",
        json={"choice": "ONCE"},
        headers={"X-User-Id": "alice"},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["approval"]["result_code"] == "OK"

    # Then 다음 회차는 생기지 않는다 (POL-35, POL-26)
    assert open_todos(client) == []
    assert todos(client) == []


def test_spec3_2_next_occurrence_takes_edited_rule(client, container, clock, fake_llm):
    # POL-35 "다음 회차는 고친 제목·규칙을 이어받는다", 3.2 "고치기"
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)

    edited = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        repeat={"kind": "WEEKLY", "weekdays": ["MON", "FRI"]},
    )
    assert "error" not in edited, edited
    assert edited["todo"]["due_date"] == "2026-12-14"  # 지금 기한이 새 규칙에도 맞으면 그대로
    result = tool(client, fake_llm, conv_id, "complete_todo", todo_id=todo_id)

    assert result["next"]["due_date"] == "2026-12-18"
    assert result["next"]["repeat"] == {"kind": "WEEKLY", "weekdays": ["MON", "FRI"]}


# 12장 W-2, W-3 / 3.2·3.3 결과 상태 ----------------------------------------------


def test_spec12_w3_rule_only_change_moves_due_to_first_matching_day(
    client, container, clock, fake_llm
):
    # W-3: 규칙만 바꾸고 지금 기한이 새 규칙에 안 맞으면 today 이후(포함) 첫 맞는 날로 옮긴다
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)

    result = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        repeat={"kind": "WEEKLY", "weekdays": ["WED"]},
    )

    assert "error" not in result, result
    assert result["todo"]["due_date"] == "2026-12-16"
    assert result["todo"]["repeat"] == {"kind": "WEEKLY", "weekdays": ["WED"]}
    stored = by_id(client, todo_id)
    assert stored["due_date"] == "2026-12-16"
    assert stored["repeat"] == {"kind": "WEEKLY", "weekdays": ["WED"]}
    assert stored["title"] == "주간 보고"


def test_spec3_2_rule_and_due_together_must_match(client, container, clock, fake_llm):
    # 3.2 "규칙과 기한을 함께 바꿈: 새 기한이 새 규칙에 맞아야 한다"
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)
    before = todos(client)
    wed = {"kind": "WEEKLY", "weekdays": ["WED"]}

    bad = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        repeat=wed,
        due_date="2026-12-17",
    )
    assert_tool_error(bad, "DUE_DATE_NOT_IN_REPEAT", MSG_DUE_NOT_IN_REPEAT)
    assert todos(client) == before

    ok = tool(
        client,
        fake_llm,
        conv_id,
        "update_todo",
        todo_id=todo_id,
        repeat=wed,
        due_date="2026-12-23",
    )
    assert "error" not in ok, ok
    assert ok["todo"]["due_date"] == "2026-12-23"
    assert by_id(client, todo_id)["repeat"] == {"kind": "WEEKLY", "weekdays": ["WED"]}


def test_spec12_w2_turn_on_repeat_for_plain_todo(client, container, clock, fake_llm):
    # W-2: 보통 할 일에 update_todo로 반복을 켤 수 있다. 기한이 없거나 안 맞으면 W-3대로,
    # 맞으면 그대로
    set_today(clock)
    no_due = seed(container, clock, "기한 없음", None)
    mismatch = seed(container, clock, "화요일 기한", "2026-12-15")
    match = seed(container, clock, "목요일 기한", "2026-12-17")
    conv_id = create_conversation(client)

    r1 = tool(client, fake_llm, conv_id, "update_todo", todo_id=no_due, repeat=MON_THU)
    r2 = tool(client, fake_llm, conv_id, "update_todo", todo_id=mismatch, repeat=MON_THU)
    r3 = tool(client, fake_llm, conv_id, "update_todo", todo_id=match, repeat=MON_THU)

    for r in (r1, r2, r3):
        assert "error" not in r, r
        assert r["todo"]["repeat"] == OUT_MON_THU
    assert r1["todo"]["due_date"] == "2026-12-14"
    assert r2["todo"]["due_date"] == "2026-12-14"
    assert r3["todo"]["due_date"] == "2026-12-17"

    stored = {t["id"]: t for t in todos(client)}
    assert stored[no_due]["due_date"] == "2026-12-14"
    assert stored[mismatch]["due_date"] == "2026-12-14"
    assert stored[match]["due_date"] == "2026-12-17"
    assert all(t["repeat"] == OUT_MON_THU for t in stored.values())

    # 켠 반복은 완료하면 다음 회차를 만든다
    done = tool(client, fake_llm, conv_id, "complete_todo", todo_id=match)
    assert done["next"]["due_date"] == "2026-12-21"


def test_spec3_3_clearing_due_of_repeat_todo_is_rejected(client, container, clock, fake_llm):
    # 3.2·3.3 REPEAT_NEEDS_DUE_DATE: 반복 할 일의 due_date: null
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)
    before = todos(client)

    result = tool(client, fake_llm, conv_id, "update_todo", todo_id=todo_id, due_date=None)

    assert_tool_error(result, "REPEAT_NEEDS_DUE_DATE", MSG_NEEDS_DUE)
    assert todos(client) == before


def test_spec3_3_turn_off_repeat_and_clear_due_in_one_call(client, container, clock, fake_llm):
    # 3.3 (5) "최종 규칙이 있으면 최종 기한이 있어야" → 반복을 함께 끄면 기한을 지울 수 있다
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)

    result = tool(
        client, fake_llm, conv_id, "update_todo", todo_id=todo_id, repeat=None, due_date=None
    )

    assert "error" not in result, result
    assert result["todo"]["repeat"] is None
    assert result["todo"]["due_date"] is None
    stored = by_id(client, todo_id)
    assert stored["repeat"] is None
    assert stored["due_date"] is None


# 13장 SQ-1 ----------------------------------------------------------------------


def test_spec13_sq1_changing_repeat_of_done_occurrence_is_rejected(
    client, container, clock, fake_llm
):
    # SQ-1: DONE 회차의 반복을 바꾸거나 켜거나 끄는 요청은 REPEAT_ON_DONE. 아무것도 바뀌지 않는다
    set_today(clock)
    done_rep = seed(container, clock, "지난 회차", "2026-12-10", DAILY, done=True)
    done_plain = seed(container, clock, "끝낸 일", "2026-12-14", done=True)
    conv_id = create_conversation(client)
    before = todos(client)
    assert len(before) == 3  # 지난 회차 완료로 다음 회차 하나가 생김

    for target, repeat in (
        (done_rep, MON_THU),
        (done_rep, None),
        (done_plain, MON_THU),
    ):
        result = tool(client, fake_llm, conv_id, "update_todo", todo_id=target, repeat=repeat)
        assert_tool_error(result, "REPEAT_ON_DONE", MSG_REPEAT_ON_DONE)
        assert todos(client) == before, (target, repeat)


def test_spec13_sq1_title_edit_of_done_repeat_occurrence_is_allowed(
    client, container, clock, fake_llm
):
    # SQ-1 "제목·기한 고치기는 기존대로 허용". 지난 회차를 고쳐도 새 회차는 생기지 않는다
    set_today(clock)
    done_rep = seed(container, clock, "지난 회차", "2026-12-10", DAILY, done=True)
    conv_id = create_conversation(client)
    count_before = len(todos(client))

    result = tool(
        client, fake_llm, conv_id, "update_todo", todo_id=done_rep, title="지난 회차 메모"
    )

    assert "error" not in result, result
    assert result["todo"]["title"] == "지난 회차 메모"
    assert result["todo"]["status"] == "DONE"
    assert result["todo"]["repeat"] == OUT_DAILY
    assert len(todos(client)) == count_before


# 4.1, 4.5, 4.6 ------------------------------------------------------------------


def test_spec4_1_list_todos_and_list_upcoming_tools_include_repeat(
    client, container, clock, fake_llm
):
    # 4.1 "도구 결과의 할 일 형식에 repeat를 더한다(모든 도구 공통)"
    set_today(clock)
    rep = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    plain = seed(container, clock, "우유 사기", "2026-12-14")
    conv_id = create_conversation(client)

    listed = tool(client, fake_llm, conv_id, "list_todos")
    upcoming = tool(client, fake_llm, conv_id, "list_upcoming")

    def repeats(items: list[dict]) -> dict[str, Any]:
        return {t["id"]: t["repeat"] for t in items}

    expected = {rep: OUT_MON_THU, plain: None}
    assert repeats(listed["items"]) == expected  # KAN-4 spec: {"items": [Todo]}
    assert repeats(upcoming["items"]) == expected


def test_spec4_5_next_occurrence_is_visible_to_later_tools_in_same_message(
    client, container, clock, fake_llm
):
    # 4.5: 같은 메시지 안에서 complete_todo가 만든 다음 회차가 뒤의 도구(list_upcoming)에 보인다
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    conv_id = create_conversation(client)
    complete = tool_call("complete_todo", todo_id=todo_id)
    upcoming = tool_call("list_upcoming")

    fake_llm.queue(tool_response(complete), tool_response(upcoming), "다음은 목요일이에요.")
    resp = send(client, conv_id, "주간 보고 끝냈어. 이번 주 남은 일은?")
    assert resp.status_code == 201, resp.text

    results = tool_results(fake_llm, -1)
    next_id = results[complete.id]["next"]["id"]
    items = results[upcoming.id]["items"]
    assert [t["id"] for t in items] == [next_id]
    assert items[0]["due_date"] == "2026-12-17"
    assert results[upcoming.id]["total"] == 1

    # 메시지가 끝난 뒤 저장 결과도 같다
    assert [t["id"] for t in open_todos(client)] == [next_id]


def test_spec4_6_system_prompt_has_repeat_lines(client, fake_llm):
    # 4.6 반복 줄 두 개 (POL-33)
    conv_id = create_conversation(client)
    fake_llm.queue("네.")
    assert send(client, conv_id, "안녕").status_code == 201

    system = fake_llm.calls[0].system
    assert (
        "- '매일', '매주 월요일'처럼 되풀이되는 일은 add_todo의 repeat로 만들어. "
        "반복은 매일 또는 매주 요일만 돼. 다른 반복(매월, 격주 등)은 아직 안 된다고 알려."
    ) in system
    assert "- 반복 할 일을 완료했으면 다음 회차의 마감일을 알려." in system


# 5장 API ------------------------------------------------------------------------


def test_spec5_todo_out_repeat_in_list_briefing_and_upcoming(client, container, clock):
    # 5장 TodoOut.repeat: RepeatOut {"kind", "weekdays"}, DAILY면 weekdays []
    set_today(clock)
    weekly = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    daily = seed(container, clock, "물 마시기", TODAY, DAILY)
    plain = seed(container, clock, "우유 사기", "2026-12-15")
    expected = {weekly: OUT_MON_THU, daily: OUT_DAILY, plain: None}

    listed = {t["id"]: t["repeat"] for t in todos(client)}
    assert listed == expected

    resp = client.get("/v1/todos/upcoming", headers=h())
    assert resp.status_code == 200, resp.text
    assert {t["id"]: t["repeat"] for t in resp.json()["items"]} == expected

    resp = client.get("/v1/todos/briefing", headers=h())
    assert resp.status_code == 200, resp.text
    assert [t["repeat"] for t in resp.json()["due_today"]["items"]] == [OUT_DAILY]


def test_spec5_patch_due_on_repeat_todo_checks_rule(client, container, clock):
    # 5장·W-6: 반복 할 일의 기한을 PATCH로 바꾸면 3.3 (5) 검사, 맞지 않으면 400 INVALID_REQUEST
    set_today(clock)
    todo_id = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    before = todos(client)

    resp = client.patch(f"/v1/todos/{todo_id}", json={"due_date": "2026-12-15"}, headers=h())
    assert_error(resp, 400, "INVALID_REQUEST")
    assert resp.json()["error"]["message"] == MSG_DUE_NOT_IN_REPEAT
    assert todos(client) == before

    resp = client.patch(f"/v1/todos/{todo_id}", json={"due_date": None}, headers=h())
    assert_error(resp, 400, "INVALID_REQUEST")
    assert resp.json()["error"]["message"] == MSG_NEEDS_DUE
    assert todos(client) == before

    resp = client.patch(f"/v1/todos/{todo_id}", json={"due_date": "2026-12-17"}, headers=h())
    assert resp.status_code == 200, resp.text
    assert resp.json()["due_date"] == "2026-12-17"
    assert resp.json()["repeat"] == OUT_MON_THU
    assert by_id(client, todo_id)["due_date"] == "2026-12-17"


def test_spec5_patch_ignores_repeat_field(client, container, clock):
    # 5장: PATCH는 repeat를 받지 않는다(모르는 필드 무시, KAN-13 W-2). 반복 설정은 대화로만
    set_today(clock)
    rep = seed(container, clock, "주간 보고", "2026-12-14", MON_THU)
    plain = seed(container, clock, "우유 사기", "2026-12-15")
    before = todos(client)

    # repeat만 주면 바꿀 값이 없는 요청과 같다 → 400, 그대로 (POL-25)
    resp = client.patch(f"/v1/todos/{rep}", json={"repeat": None}, headers=h())
    assert_error(resp, 400, "INVALID_REQUEST")
    assert todos(client) == before

    # 제목과 함께 repeat를 줘도 repeat는 무시된다
    resp = client.patch(
        f"/v1/todos/{rep}", json={"title": "주간 보고서", "repeat": None}, headers=h()
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "주간 보고서"
    assert resp.json()["repeat"] == OUT_MON_THU

    resp = client.patch(
        f"/v1/todos/{plain}", json={"title": "우유 두 개", "repeat": DAILY}, headers=h()
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["repeat"] is None
    assert resp.json()["due_date"] == "2026-12-15"

    stored = {t["id"]: t for t in todos(client)}
    assert stored[rep]["repeat"] == OUT_MON_THU
    assert stored[rep]["due_date"] == "2026-12-14"
    assert stored[plain]["repeat"] is None


def test_spec5_patch_due_on_plain_todo_is_unchanged_behaviour(client, container, clock):
    # 보통 할 일의 PATCH 기한 변경은 기존대로(요일 검사 없음, 기한 지우기 허용)
    clock.set(TODAY_NOW)
    plain = seed(container, clock, "우유 사기", "2026-12-14")

    resp = client.patch(f"/v1/todos/{plain}", json={"due_date": "2026-12-15"}, headers=h())
    assert resp.status_code == 200, resp.text
    resp = client.patch(f"/v1/todos/{plain}", json={"due_date": None}, headers=h())
    assert resp.status_code == 200, resp.text
    assert resp.json()["due_date"] is None
    assert resp.json()["repeat"] is None
