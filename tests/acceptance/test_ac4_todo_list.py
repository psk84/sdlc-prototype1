"""S4 할 일 목록 직접 조회 (KAN-8): AC4-1 ~ AC4-3."""

from __future__ import annotations

import pytest

from tests.acceptance.helpers import (
    add_todo_via_chat,
    assert_error,
    complete_todo_via_chat,
    create_conversation,
    h,
    parse_utc,
    todos,
)


@pytest.fixture
def seeded(client, fake_llm, clock):
    """alice: OPEN 2개, DONE 1개 / bob: OPEN 1개. created_at이 서로 다르다."""
    a_conv = create_conversation(client, "alice")
    first = add_todo_via_chat(client, fake_llm, a_conv, "우유 사기", due_date="2026-12-13")
    clock.advance(minutes=1)
    second = add_todo_via_chat(client, fake_llm, a_conv, "운동하기")
    clock.advance(minutes=1)
    third = add_todo_via_chat(client, fake_llm, a_conv, "견적서 보내기")
    clock.advance(minutes=1)
    complete_todo_via_chat(client, fake_llm, a_conv, second["id"])
    b_conv = create_conversation(client, "bob")
    bob = add_todo_via_chat(client, fake_llm, b_conv, "B의 할 일", user="bob")
    return {"open": [first, third], "done": [second], "bob": bob}


def test_ac4_1_list_without_status_returns_all_three(client, seeded):
    # Given 내 할 일 OPEN 2개, DONE 1개, When 상태 없이 조회하면
    items = todos(client, "alice")

    # Then 3개가 온다 (spec 4장: created_at 오름차순)
    assert [t["title"] for t in items] == ["우유 사기", "운동하기", "견적서 보내기"]
    assert [t["status"] for t in items] == ["OPEN", "DONE", "OPEN"]
    created = [parse_utc(t["created_at"]) for t in items]
    assert created == sorted(created)
    # 응답 모델 필드 (spec 4장)
    assert set(items[0]) >= {"id", "title", "status", "due_date", "created_at", "completed_at"}
    assert items[0]["due_date"] == "2026-12-13"
    assert items[2]["due_date"] is None
    assert items[1]["completed_at"] is not None


def test_ac4_2_filter_by_open_returns_two(client, seeded):
    # When 상태 OPEN으로 거르면, Then 2개만 온다
    items = todos(client, "alice", status="OPEN")
    assert [t["id"] for t in items] == [t["id"] for t in seeded["open"]]
    assert {t["status"] for t in items} == {"OPEN"}

    done = todos(client, "alice", status="DONE")
    assert [t["id"] for t in done] == [seeded["done"][0]["id"]]


def test_ac4_2_invalid_status_is_invalid_request(client, seeded):
    # spec 4장: status는 OPEN/DONE 선택, 그 밖은 400
    resp = client.get("/v1/todos", params={"status": "LATER"}, headers=h())
    assert_error(resp, 400, "INVALID_REQUEST")


def test_ac4_3_other_users_todos_are_not_visible(client, seeded):
    # Given 다른 사용자의 할 일, When 조회하면, Then 보이지 않는다
    alice_ids = {t["id"] for t in todos(client, "alice")}
    assert seeded["bob"]["id"] not in alice_ids
    for status in ("OPEN", "DONE"):
        assert seeded["bob"]["id"] not in {t["id"] for t in todos(client, "alice", status)}

    bob_items = todos(client, "bob")
    assert [t["id"] for t in bob_items] == [seeded["bob"]["id"]]
    assert todos(client, "carol") == []
