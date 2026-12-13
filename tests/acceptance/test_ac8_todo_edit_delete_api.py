"""S8 대화 없이 할 일 고치고 지우기 (KAN-19): AC8-1 ~ AC8-6.

기대값: docs/specs/KAN-13/spec.md 3장(도메인 규칙), 5장(API 계약), 8장,
정책서 POL-13·16·25·26. 준비 데이터는 공개 API와 FakeLlm 각본(add_todo, complete_todo)으로 만든다.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.acceptance.helpers import (
    add_todo_via_chat,
    assert_error,
    complete_todo_via_chat,
    create_conversation,
    h,
    parse_utc,
    send,
    todos,
)

TOMORROW = "2026-12-13"
DAILY_LIMIT = 100  # POL-16


def _patch(client, todo_id: str, body: Any, user: str = "alice"):
    return client.patch(f"/v1/todos/{todo_id}", json=body, headers=h(user))


def _delete(client, todo_id: str, user: str = "alice"):
    return client.delete(f"/v1/todos/{todo_id}", headers=h(user))


def _snapshot(client, user: str = "alice") -> list[tuple]:
    # status를 빼면 모든 상태의 할 일 (KAN-4 spec 4장: status는 선택)
    return [
        (t["id"], t["title"], t["due_date"], t["status"], t["created_at"], t["completed_at"])
        for t in todos(client, user)
    ]


@pytest.fixture
def todo(client, fake_llm) -> dict[str, Any]:
    conv_id = create_conversation(client)
    return add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기", due_date=TOMORROW)


def test_ac8_1_patch_title_only_changes_title_and_returns_todo(client, todo, clock):
    clock.advance(minutes=5)

    # When 제목만 보내 고치면
    resp = _patch(client, todo["id"], {"title": "견적서 다시 보내기"})

    # Then 200, 바뀐 할 일을 돌려받는다. 제목만 바뀐다
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == todo["id"]
    assert body["title"] == "견적서 다시 보내기"
    assert body["due_date"] == TOMORROW
    assert body["status"] == "OPEN"
    assert body["completed_at"] is None
    assert parse_utc(body["created_at"]) == parse_utc(todo["created_at"])

    stored = todos(client)
    assert len(stored) == 1
    assert stored[0] == body


def test_ac8_1_patch_due_date_null_clears_due_date(client, todo):
    # When 기한을 "없음"(null)으로 보내면, Then 기한이 지워지고 제목은 그대로
    resp = _patch(client, todo["id"], {"due_date": None})

    assert resp.status_code == 200, resp.text
    assert resp.json()["due_date"] is None
    assert resp.json()["title"] == "견적서 보내기"
    stored = todos(client)[0]
    assert stored["due_date"] is None
    assert stored["title"] == "견적서 보내기"


def test_ac8_1_patch_title_is_stored_stripped(client, todo):
    # spec 3장: title은 strip한 값을 저장
    resp = _patch(client, todo["id"], {"title": "  새 제목  "})
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "새 제목"
    assert todos(client)[0]["title"] == "새 제목"


def test_ac8_1_patch_title_200_chars_is_accepted(client, todo):
    # POL-11 경계값: 200자는 받는다
    resp = _patch(client, todo["id"], {"title": "가" * 200})
    assert resp.status_code == 200, resp.text
    assert todos(client)[0]["title"] == "가" * 200


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"status": "OPEN"},
        {"status": "DONE"},
        {"title": "   "},
        {"title": "가" * 201},
        {"title": None},
        {"due_date": "2026/12/31"},
        {"title": 123},
        ["title"],
    ],
    ids=[
        "empty",
        "status-only-open",
        "status-only-done",
        "blank-title",
        "title-201",
        "title-null",
        "bad-due-format",
        "title-not-string",
        "not-object",
    ],
)
def test_ac8_2_invalid_patch_is_400_and_todo_unchanged(client, todo, body):
    before = _snapshot(client)

    # When 바꿀 값이 없거나 제목이 공백뿐·201자·null이거나 형식이 틀리면
    resp = _patch(client, todo["id"], body)

    # Then INVALID_REQUEST(400)이고 할 일은 그대로다
    assert_error(resp, 400, "INVALID_REQUEST")
    assert _snapshot(client) == before


def test_ac8_2_status_field_with_title_does_not_change_status(client, todo):
    # spec 5장·POL-25: status는 무시한다. 제목만 바뀌고 상태는 OPEN 그대로
    resp = _patch(client, todo["id"], {"title": "새 제목", "status": "DONE"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "OPEN"
    assert todos(client)[0]["status"] == "OPEN"
    assert todos(client, status="DONE") == []


def test_ac8_3_patch_done_todo_keeps_status_and_completed_at(client, fake_llm, clock):
    # Given DONE 할 일
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "견적서 보내기")
    clock.advance(minutes=5)
    done = complete_todo_via_chat(client, fake_llm, conv_id, todo["id"])["todo"]
    assert done["status"] == "DONE"
    clock.advance(hours=1)

    # When 제목을 고치면
    resp = _patch(client, todo["id"], {"title": "견적서 보낸 것 확인"})

    # Then 제목이 바뀌고 상태 DONE과 완료 시각(·만든 시각)은 그대로다
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["title"] == "견적서 보낸 것 확인"
    assert body["status"] == "DONE"
    assert parse_utc(body["completed_at"]) == parse_utc(done["completed_at"])
    assert parse_utc(body["created_at"]) == parse_utc(todo["created_at"])

    stored = todos(client, status="DONE")
    assert len(stored) == 1
    assert stored[0]["title"] == "견적서 보낸 것 확인"
    assert parse_utc(stored[0]["completed_at"]) == parse_utc(done["completed_at"])
    assert todos(client, status="OPEN") == []  # OPEN으로 돌아가지 않았다


def test_ac8_4_delete_then_gone_and_repeat_is_not_found(client, fake_llm):
    # Given 내 할 일(과 남을 할 일)
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "지울 할 일")
    keep = add_todo_via_chat(client, fake_llm, conv_id, "남을 할 일")

    # When 지우면, Then 성공(204, 본문 없음)하고 이후 목록에 없다
    resp = _delete(client, todo["id"])
    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    assert [t["id"] for t in todos(client)] == [keep["id"]]
    assert todos(client, status="DONE") == []

    # 같은 할 일을 다시 지우거나 고치면 TODO_NOT_FOUND(404)
    assert_error(_delete(client, todo["id"]), 404, "TODO_NOT_FOUND")
    assert_error(_patch(client, todo["id"], {"title": "되살리기"}), 404, "TODO_NOT_FOUND")
    assert [(t["id"], t["title"]) for t in todos(client)] == [(keep["id"], "남을 할 일")]


def test_ac8_4_delete_done_todo(client, fake_llm):
    # POL-26: 상태와 상관없이 지운 할 일은 어디서도 보이지 않는다
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "끝낸 할 일")
    complete_todo_via_chat(client, fake_llm, conv_id, todo["id"])

    assert _delete(client, todo["id"]).status_code == 204
    assert todos(client, status="DONE") == []
    assert todos(client) == []


def test_ac8_4_unknown_todo_id_is_not_found(client):
    unknown = "00000000-0000-4000-8000-000000000000"
    assert_error(_patch(client, unknown, {"title": "x"}), 404, "TODO_NOT_FOUND")
    assert_error(_delete(client, unknown), 404, "TODO_NOT_FOUND")


def test_ac8_5_other_users_todo_patch_and_delete_are_not_found(client, fake_llm):
    # Given 다른 사용자(B)의 할 일
    b_conv = create_conversation(client, "bob")
    b_todo = add_todo_via_chat(client, fake_llm, b_conv, "B의 할 일", due_date=TOMORROW, user="bob")
    b_before = _snapshot(client, "bob")

    # When A가 고치거나 지우면, Then TODO_NOT_FOUND(404)
    assert_error(
        _patch(client, b_todo["id"], {"title": "A가 바꿈"}, user="alice"), 404, "TODO_NOT_FOUND"
    )
    assert_error(_patch(client, b_todo["id"], {}, user="alice"), 400, "INVALID_REQUEST")
    assert_error(_delete(client, b_todo["id"], user="alice"), 404, "TODO_NOT_FOUND")

    # 그 할 일은 그대로다
    assert _snapshot(client, "bob") == b_before
    assert todos(client, "alice") == []


def test_ac8_6_patch_and_delete_work_after_daily_message_limit(client, fake_llm):
    # Given 오늘 메시지 100개를 다 쓴 사용자 (할 일 2개 추가 메시지 포함, FixedClock 같은 날)
    conv_id = create_conversation(client)
    edit = add_todo_via_chat(client, fake_llm, conv_id, "고칠 할 일", due_date=TOMORROW)
    gone = add_todo_via_chat(client, fake_llm, conv_id, "지울 할 일")
    for i in range(DAILY_LIMIT - 2):
        resp = send(client, conv_id, f"메시지 {i}")
        assert resp.status_code == 201, (i, resp.text)
    assert_error(send(client, conv_id, "101번째"), 429, "DAILY_LIMIT_EXCEEDED")

    # When 할 일을 고치거나 지우면, Then 한도와 상관없이 처리된다 (POL-16)
    resp = _patch(client, edit["id"], {"title": "고친 할 일", "due_date": None})
    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "고친 할 일"
    assert resp.json()["due_date"] is None
    assert _delete(client, gone["id"]).status_code == 204

    assert [(t["id"], t["title"], t["due_date"]) for t in todos(client)] == [
        (edit["id"], "고친 할 일", None)
    ]
    # 수정·삭제는 사용량을 늘리거나 줄이지 않는다: 여전히 429
    assert_error(send(client, conv_id, "아직 한도"), 429, "DAILY_LIMIT_EXCEEDED")
