"""S11 다가오는 일 보기 (KAN-30): AC11-1 ~ AC11-5.

기대값: docs/specs/KAN-28/spec.md 3.1(도메인 규칙), 4.2·4.3(도구 결과·50개 상한),
5장(API 계약, W-7), 10장(매핑), 정책서 POL-16·29·32, 기획서 AC11-1 ~ AC11-5.
공개 HTTP API, FakeLlm 각본(list_upcoming), FixedClock, 할 일 직접 넣기 픽스처만 쓴다.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from tests.acceptance.briefing_seed import TODAY, UNTIL, seed, set_today
from tests.acceptance.helpers import (
    assert_error,
    chat_with_tool,
    create_conversation,
    h,
    send,
    tool_call,
)

DAILY_LIMIT = 100  # POL-16
TOOL_ITEMS_MAX = 50  # spec 4.3, 하네스 규칙 DH-7


def _upcoming(client, user: str = "alice") -> dict[str, Any]:
    resp = client.get("/v1/todos/upcoming", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _seed_ac11_1(container, clock) -> dict[str, str]:
    # spec 10장 AC11-1: OPEN 12-10, 12-13, 12-19, 12-20, 없음 + DONE(12-14).
    # 만든 순서는 기한과 섞는다
    return {
        "d19": seed(container, clock, "주말 장보기", "2026-12-19"),
        "d20": seed(container, clock, "7일 밖", "2026-12-20"),
        "none": seed(container, clock, "기한 없음", None),
        "d13": seed(container, clock, "오늘 마감", "2026-12-13"),
        "done": seed(container, clock, "끝낸 일", "2026-12-14", done=True),
        "d10": seed(container, clock, "지난 일", "2026-12-10"),
    }


# AC11-1 -------------------------------------------------------------------------


def test_ac11_1_upcoming_is_overdue_plus_seven_days_in_due_order(client, container, clock):
    set_today(clock)
    ids = _seed_ac11_1(container, clock)

    body = _upcoming(client)

    # Then 12-10, 12-13, 12-19 세 개가 이 순서 (12-20은 7일 밖, 기한 없음·DONE 제외)
    assert body["today"] == TODAY
    assert body["until"] == UNTIL
    assert [t["due_date"] for t in body["items"]] == ["2026-12-10", "2026-12-13", "2026-12-19"]
    assert [t["id"] for t in body["items"]] == [ids["d10"], ids["d13"], ids["d19"]]
    returned = {t["id"] for t in body["items"]}
    assert ids["d20"] not in returned
    assert ids["none"] not in returned
    assert ids["done"] not in returned
    assert all(t["status"] == "OPEN" for t in body["items"])

    # spec 5장·W-7: 대화 없는 API는 상한이 없어 truncated·total 필드가 없다
    assert set(body) == {"today", "until", "items"}


def test_ac11_1_window_boundaries_today_plus_6_in_today_plus_7_out(client, container, clock):
    # 경계: today+6(12-19) 포함, today+7(12-20) 제외, 오래 지난 기한도 포함
    set_today(clock)
    old = seed(container, clock, "오래 지난 일", "2025-01-01")
    d19 = seed(container, clock, "today+6", "2026-12-19")
    seed(container, clock, "today+7", "2026-12-20")
    seed(container, clock, "today+8", "2026-12-21")

    assert [t["id"] for t in _upcoming(client)["items"]] == [old, d19]


# AC11-2 -------------------------------------------------------------------------


def test_ac11_2_same_due_date_earlier_created_comes_first(client, container, clock):
    set_today(clock)
    # 같은 기한 5개를 1초 간격으로 만든다(seed가 시계를 옮김). id 순서와 우연히 같을 확률 1/120
    ids = [seed(container, clock, f"같은 기한 {i}", "2026-12-15") for i in range(5)]

    assert [t["id"] for t in _upcoming(client)["items"]] == ids


# AC11-3 -------------------------------------------------------------------------


def test_ac11_3_other_users_todos_are_not_visible(client, container, clock, fake_llm):
    set_today(clock)
    mine = seed(container, clock, "내 일", "2026-12-14")
    bobs = seed(container, clock, "밥의 일", "2026-12-14", user="bob")
    seed(container, clock, "밥의 지난 일", "2026-12-01", user="bob")

    assert [t["id"] for t in _upcoming(client)["items"]] == [mine]
    assert [t["id"] for t in _upcoming(client, "bob")["items"]][-1] == bobs

    # 브리핑도 사용자별 (POL-30 "내 OPEN 할 일")
    briefing = client.get("/v1/todos/briefing", headers=h()).json()
    assert briefing["overdue"]["count"] == 0
    assert briefing["rest"]["count"] == 1

    # 비서 도구도 요청한 사용자 것만
    conv_id = create_conversation(client)
    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("list_upcoming"))
    assert [t["id"] for t in result["items"]] == [mine]
    assert result["total"] == 1


# AC11-4 -------------------------------------------------------------------------


def test_ac11_4_list_upcoming_tool_returns_same_list_as_api(client, container, clock, fake_llm):
    set_today(clock)
    _seed_ac11_1(container, clock)
    api_ids = [t["id"] for t in _upcoming(client)["items"]]
    conv_id = create_conversation(client)

    # When "이번 주에 마감인 거 뭐 있어?"에 LLM이 list_upcoming을 부르면
    resp, result = chat_with_tool(
        client,
        fake_llm,
        conv_id,
        tool_call("list_upcoming"),
        final_text="지난 일, 오늘 마감, 주말 장보기가 있어요.",
        content="이번 주에 마감인 거 뭐 있어?",
    )

    # Then 도구는 AC11-1과 같은 목록을 같은 순서로 돌려준다 (spec 4.3 형식)
    assert [t["id"] for t in result["items"]] == api_ids
    assert [t["title"] for t in result["items"]] == ["지난 일", "오늘 마감", "주말 장보기"]
    assert result["today"] == TODAY
    assert result["until"] == UNTIL
    assert result["truncated"] is False
    assert result["total"] == 3
    assert all(t["repeat"] is None for t in result["items"])
    assert "주말 장보기" in resp.json()["assistant_message"]["content"]


def _seed_in_window(container, clock, n: int) -> list[str]:
    # 기한 지남 ~ today+6 사이에 n개. 기한을 날짜마다 돌려 넣어 순서 검사가 의미 있게 한다
    start = date(2026, 12, 10)
    return [
        seed(container, clock, f"일 {i:02d}", (start + timedelta(days=i % 10)).isoformat())
        for i in range(n)
    ]


def test_ac11_4_tool_caps_at_50_with_truncated_and_total(client, container, clock, fake_llm):
    # spec 4.3: 결과 상한 50개. 넘으면 앞 50개, truncated=true, total=전체 개수
    set_today(clock)
    _seed_in_window(container, clock, 52)
    api_items = _upcoming(client)["items"]
    conv_id = create_conversation(client)

    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("list_upcoming"))

    assert len(result["items"]) == TOOL_ITEMS_MAX
    assert [t["id"] for t in result["items"]] == [t["id"] for t in api_items[:TOOL_ITEMS_MAX]]
    assert result["truncated"] is True
    assert result["total"] == 52

    # W-7: 대화 없는 API에는 상한이 없다
    assert len(api_items) == 52


def test_ac11_4_tool_exactly_50_is_not_truncated(client, container, clock, fake_llm):
    set_today(clock)
    _seed_in_window(container, clock, 50)
    conv_id = create_conversation(client)

    _, result = chat_with_tool(client, fake_llm, conv_id, tool_call("list_upcoming"))

    assert len(result["items"]) == 50
    assert result["truncated"] is False
    assert result["total"] == 50


# AC11-5 -------------------------------------------------------------------------


def test_ac11_5_user_at_daily_limit_can_still_get_upcoming_and_briefing(client, container, clock):
    set_today(clock)
    seed(container, clock, "오늘 마감", TODAY)
    conv_id = create_conversation(client)
    for i in range(DAILY_LIMIT):
        assert send(client, conv_id, f"메시지 {i}").status_code == 201, i
    # 한도를 다 썼다
    assert_error(send(client, conv_id, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")

    # When 대화 없이 조회하면 Then 한도와 상관없이 처리된다 (POL-16)
    upcoming = client.get("/v1/todos/upcoming", headers=h())
    briefing = client.get("/v1/todos/briefing", headers=h())
    assert upcoming.status_code == 200, upcoming.text
    assert briefing.status_code == 200, briefing.text
    assert len(upcoming.json()["items"]) == 1
    assert briefing.json()["due_today"]["count"] == 1


def test_ac11_5_reads_do_not_count_toward_daily_limit(client, container, clock):
    # spec 3.1: 대화 없는 API는 하루 한도를 세지도 않는다. 99개 + 조회 여러 번 뒤에도 100번째는 201
    set_today(clock)
    conv_id = create_conversation(client)
    for i in range(DAILY_LIMIT - 1):
        assert send(client, conv_id, f"메시지 {i}").status_code == 201, i
    for _ in range(3):
        assert client.get("/v1/todos/upcoming", headers=h()).status_code == 200
        assert client.get("/v1/todos/briefing", headers=h()).status_code == 200

    assert send(client, conv_id, "100번째").status_code == 201
    assert_error(send(client, conv_id, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")


# spec 5장 공통 -------------------------------------------------------------------


def test_spec5_upcoming_requires_user_header(client):
    assert_error(client.get("/v1/todos/upcoming"), 401, "UNAUTHORIZED")


def test_spec5_upcoming_ignores_unknown_query_keys(client, container, clock):
    set_today(clock)
    tid = seed(container, clock, "오늘 마감", TODAY)
    resp = client.get("/v1/todos/upcoming", params={"foo": "bar", "limit": "1"}, headers=h())
    assert resp.status_code == 200, resp.text
    assert [t["id"] for t in resp.json()["items"]] == [tid]
