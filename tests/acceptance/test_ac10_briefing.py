"""S10 대화로 오늘 브리핑 받기 (KAN-29): AC10-1 ~ AC10-5.

기대값: docs/specs/KAN-28/spec.md 3.1(도메인 규칙), 4.2·4.3(도구 결과 형식), 4.6(프롬프트),
5장(API 계약), 8장(KST), 10장(매핑), 정책서 POL-29·30·31, 기획서 AC10-1 ~ AC10-5.
공개 HTTP API, FakeLlm 각본(get_briefing), FixedClock, 할 일 직접 넣기 픽스처만 쓴다.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from tests.acceptance.briefing_seed import TODAY, seed, set_today
from tests.acceptance.helpers import (
    chat_with_tool,
    create_conversation,
    h,
    parse_utc,
    todos,
    tool_call,
)

EMPTY_GROUP = {"count": 0, "items": [], "more": 0}


def _briefing(client, user: str = "alice") -> dict[str, Any]:
    resp = client.get("/v1/todos/briefing", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _titles(group: dict[str, Any]) -> list[str]:
    return [t["title"] for t in group["items"]]


def _normalized(result: dict[str, Any]) -> dict[str, Any]:
    out = json.loads(json.dumps(result))
    for key in ("overdue", "due_today"):
        for t in out[key]["items"]:
            for f in ("created_at", "completed_at"):
                if t.get(f) is not None:
                    t[f] = parse_utc(t[f]).isoformat()
    return out


def _ids_in(result: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for key in ("overdue", "due_today", "rest"):
        ids |= {t["id"] for t in result[key].get("items", [])}
    return ids


def _seed_ac10_1(container, clock) -> dict[str, str]:
    # spec 10장 AC10-1: OPEN 기한 12-12 1개, 12-13 2개, 12-20 1개, 없음 1개, DONE(12-13) 1개
    return {
        "rest_future": seed(container, clock, "다음 주 회의", "2026-12-20"),
        "today_a": seed(container, clock, "보고서 내기", "2026-12-13"),
        "no_due": seed(container, clock, "책 읽기", None),
        "overdue": seed(container, clock, "세금 내기", "2026-12-12"),
        "today_b": seed(container, clock, "우유 사기", "2026-12-13"),
        "done": seed(container, clock, "끝낸 일", "2026-12-13", done=True),
    }


# AC10-1 -------------------------------------------------------------------------


def test_ac10_1_get_briefing_tool_groups_open_todos_and_excludes_done(
    client, container, clock, fake_llm
):
    set_today(clock)
    ids = _seed_ac10_1(container, clock)
    conv_id = create_conversation(client)

    # When "오늘 뭐 해야 해?"에 LLM이 get_briefing을 부르면
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("get_briefing"),
        final_text="기한 지남: 세금 내기. 오늘 마감: 보고서 내기, 우유 사기.",
        content="오늘 뭐 해야 해?",
    )

    # Then 비서가 받는 정보는 기한 지남 1, 오늘 마감 2, 남은 일 2이고 DONE은 없다
    assert result["today"] == TODAY
    assert result["overdue"]["count"] == 1
    assert result["due_today"]["count"] == 2
    assert result["rest"]["count"] == 2
    assert ids["done"] not in _ids_in(result)
    assert "끝낸 일" not in _titles(result["overdue"]) + _titles(result["due_today"])

    # 두 묶음의 제목이 도구 결과(=LLM이 받는 정보)에 있다. 순서: 기한 → created_at (spec 3.1)
    assert _titles(result["overdue"]) == ["세금 내기"]
    assert _titles(result["due_today"]) == ["보고서 내기", "우유 사기"]
    assert result["overdue"]["more"] == 0
    assert result["due_today"]["more"] == 0

    # rest는 개수만 준다 (spec 3.1, 4.3)
    assert "items" not in result["rest"]

    # 답변 텍스트는 각본이 정한다. 각본 답변이 그대로 저장·응답된다
    assert "세금 내기" in resp.json()["assistant_message"]["content"]


def test_ac10_1_briefing_api_has_same_counts_as_tool(client, container, clock, fake_llm):
    # spec 5장·W-1: GET /v1/todos/briefing은 4.3 get_briefing과 같은 형식, 같은 계산
    set_today(clock)
    _seed_ac10_1(container, clock)
    conv_id = create_conversation(client)
    _, tool_result = chat_with_tool(client, fake_llm, conv_id, tool_call("get_briefing"))

    api = _briefing(client)

    # 시각 표기는 ISO-8601 UTC면 된다(KAN-4 spec 4장).
    # 도구는 "+00:00", API는 "Z"로 쓰므로 값으로 비교한다
    assert _normalized(api) == _normalized(tool_result)


# AC10-2 -------------------------------------------------------------------------


def test_ac10_2_kst_date_boundary_after_utc_midnight_offset(client, container, clock):
    # Given 한국 시간 2026-12-14 00:30 (UTC로는 12-13 15:30)
    clock.set(datetime(2026, 12, 13, 15, 30, tzinfo=UTC))
    d13 = seed(container, clock, "어제 마감", "2026-12-13")
    d14 = seed(container, clock, "오늘 마감", "2026-12-14")

    body = _briefing(client)

    # Then 12-13은 기한 지남, 12-14는 오늘 마감 (POL-29)
    assert body["today"] == "2026-12-14"
    assert [t["id"] for t in body["overdue"]["items"]] == [d13]
    assert [t["id"] for t in body["due_today"]["items"]] == [d14]
    assert body["rest"]["count"] == 0


def test_ac10_2_just_before_kst_midnight_is_still_previous_day(client, container, clock):
    # 경계 반대쪽: KST 12-13 23:59:59 (= 14:59:59Z)에는 12-13이 오늘 마감, 12-14는 남은 일
    clock.set(datetime(2026, 12, 13, 14, 59, 59, tzinfo=UTC))
    seed(container, clock, "오늘 마감", "2026-12-13")
    clock.set(datetime(2026, 12, 13, 14, 59, 59, tzinfo=UTC))
    seed(container, clock, "내일 마감", "2026-12-14")
    clock.set(datetime(2026, 12, 13, 14, 59, 59, tzinfo=UTC))

    body = _briefing(client)

    assert body["today"] == "2026-12-13"
    assert body["overdue"]["count"] == 0
    assert _titles(body["due_today"]) == ["오늘 마감"]
    assert body["rest"]["count"] == 1


# AC10-3 -------------------------------------------------------------------------


def test_ac10_3_overdue_shows_ten_earliest_titles_and_more(client, container, clock):
    set_today(clock)
    # 기한 지남 12개(12-01 ~ 12-12, 서로 다름). 만든 순서를 기한과 반대로 섞는다
    days = [7, 12, 1, 9, 3, 11, 5, 2, 10, 4, 8, 6]
    for d in days:
        seed(container, clock, f"지난 일 {d:02d}", f"2026-12-{d:02d}")

    body = _briefing(client)

    # Then 개수 12, 기한이 이른 10개의 제목, "외 2개"
    overdue = body["overdue"]
    assert overdue["count"] == 12
    assert len(overdue["items"]) == 10
    assert [t["due_date"] for t in overdue["items"]] == [f"2026-12-{d:02d}" for d in range(1, 11)]
    assert _titles(overdue) == [f"지난 일 {d:02d}" for d in range(1, 11)]
    assert overdue["more"] == 2


def test_ac10_3_exactly_ten_has_no_more(client, container, clock):
    # 경계: 정확히 10개면 items 10, more 0
    set_today(clock)
    for d in range(1, 11):
        seed(container, clock, f"지난 일 {d:02d}", f"2026-12-{d:02d}")

    overdue = _briefing(client)["overdue"]

    assert overdue["count"] == 10
    assert len(overdue["items"]) == 10
    assert overdue["more"] == 0


def test_ac10_3_due_today_cap_ten_in_created_order(client, container, clock, fake_llm):
    # 10개 규칙은 오늘 마감 묶음에도 같다 (spec 3.1). 같은 기한이면 created_at 오름차순
    set_today(clock)
    ids = [seed(container, clock, f"오늘 일 {i:02d}", TODAY) for i in range(11)]
    conv_id = create_conversation(client)

    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("get_briefing"))

    due_today = result["due_today"]
    assert due_today["count"] == 11
    assert [t["id"] for t in due_today["items"]] == ids[:10]
    assert due_today["more"] == 1


# AC10-4 -------------------------------------------------------------------------


def test_ac10_4_no_open_todos_gives_three_empty_groups(client, container, clock, fake_llm):
    set_today(clock)
    # DONE만 있는 경우도 OPEN 할 일 없음과 같다 (POL-30)
    seed(container, clock, "끝낸 일", "2026-12-12", done=True)

    expected = {
        "today": TODAY,
        "overdue": EMPTY_GROUP,
        "due_today": EMPTY_GROUP,
        "rest": {"count": 0},
    }
    assert _briefing(client) == expected

    conv_id = create_conversation(client)
    _, result = chat_with_tool(
        client, fake_llm, conv_id, tool_call("get_briefing"), final_text="할 일이 없어요."
    )
    assert result == expected


# AC10-5 -------------------------------------------------------------------------


def _snapshot(client) -> dict[str, list[dict]]:
    return {s: todos(client, status=s) for s in (None, "OPEN", "DONE")}  # type: ignore[misc]


def test_ac10_5_briefing_does_not_change_todos(client, container, clock, fake_llm):
    set_today(clock)
    _seed_ac10_1(container, clock)
    before = _snapshot(client)

    _briefing(client)
    client.get("/v1/todos/upcoming", headers=h())
    conv_id = create_conversation(client)
    chat_with_tool(client, fake_llm, conv_id, tool_call("get_briefing"))
    chat_with_tool(client, fake_llm, conv_id, tool_call("list_upcoming"))

    assert _snapshot(client) == before


def test_ac10_5_system_prompt_says_brief_only_when_asked(client, fake_llm):
    # 루프로 보낸 지시문(FakeLlm이 받은 system)에 4.6 "물을 때만" 조각 (POL-31)
    conv_id = create_conversation(client)
    fake_llm.queue("안녕하세요.")
    resp = client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": "안녕"}, headers=h()
    )
    assert resp.status_code == 201, resp.text

    system = fake_llm.calls[0].system
    assert "- 브리핑은 사용자가 물을 때만 해. 묻지 않았는데 먼저 브리핑하지 마." in system


def test_spec4_6_system_prompt_has_briefing_and_upcoming_lines(client, fake_llm):
    # spec 4.6의 PR 1 몫 나머지 두 줄 (get_briefing, list_upcoming 안내)
    conv_id = create_conversation(client)
    fake_llm.queue("안녕하세요.")
    client.post(f"/v1/conversations/{conv_id}/messages", json={"content": "안녕"}, headers=h())

    system = fake_llm.calls[0].system
    assert (
        "- 사용자가 오늘 할 일이나 급한 일을 물으면 get_briefing으로 확인하고, "
        "기한 지남과 오늘 마감을 먼저 알려." in system
    )
    assert "- 이번 주 마감이나 다가오는 일을 물으면 list_upcoming을 써." in system


# spec 5장 공통 -------------------------------------------------------------------


def test_spec5_briefing_requires_user_header(client):
    resp = client.get("/v1/todos/briefing")
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_spec5_todo_out_and_tool_todo_have_repeat_null(client, container, clock, fake_llm):
    # spec 4.1·5장: 할 일 형식에 repeat. PR 1에서는 반복 규칙이 없어 null
    set_today(clock)
    seed(container, clock, "세금 내기", "2026-12-12")

    assert all(t["repeat"] is None for t in todos(client))
    assert _briefing(client)["overdue"]["items"][0]["repeat"] is None

    conv_id = create_conversation(client)
    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("get_briefing"))
    assert result["overdue"]["items"][0]["repeat"] is None
