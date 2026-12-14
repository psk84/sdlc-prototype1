"""알림 시각 API와 대화 흐름 (KAN-47 spec 5.1·5.2·4.4, POL-50, AC21 PR 3a 몫).

지금 = 2026-12-12 12:00 KST. 이 모듈은 상한 REMINDER_PENDING_MAX를 2로 둔다.
"""

from __future__ import annotations

import json

import pytest

from app.config import Settings
from tests.api.test_activity_records import records
from tests.api.test_harness_flow import new_conversation, send, tool
from tests.conftest import headers

AT = "2026-12-13T09:00:00+09:00"
AT_Z = "2026-12-13T00:00:00Z"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", reminder_pending_max=2
    )


def _add(container, title="보고서", user="alice", **kw):
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None, **kw)
        uow.commit()
    return todo


def _patch(client, todo_id, body, user="alice"):
    return client.patch(f"/v1/todos/{todo_id}", headers=headers(user), json=body)


def _item(client, todo_id, user="alice"):
    items = client.get("/v1/todos", headers=headers(user)).json()["items"]
    return next(t for t in items if t["id"] == todo_id)


def _stored(container, todo_id, user="alice"):
    with container.uow_factory() as uow:
        return uow.todos.get(todo_id, user)


def _assert_400(r):
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_REQUEST"


def test_ac21_9_patch_sets_reminder_without_conversation(client, container):
    todo = _add(container)
    r = _patch(client, todo.id, {"remind_at": AT})
    assert r.status_code == 200
    assert (r.json()["remind_at"], r.json()["reminder_state"]) == (AT_Z, "SCHEDULED")
    assert _item(client, todo.id)["remind_at"] == AT_Z
    assert _stored(container, todo.id).reminder_conversation_id is None


def test_ac21_9_patch_null_clears_and_works_without_reminder(client, container):
    todo = _add(container, remind_at=AT)
    r = _patch(client, todo.id, {"remind_at": None})
    assert r.status_code == 200
    assert (r.json()["remind_at"], r.json()["reminder_state"]) == (None, None)
    again = _patch(client, todo.id, {"remind_at": None})
    assert again.status_code == 200 and again.json()["remind_at"] is None


def test_patch_title_and_reminder_together(client, container):
    todo = _add(container)
    r = _patch(client, todo.id, {"title": "새 제목", "remind_at": "2026-12-12T15:30:00Z"})
    assert r.status_code == 200
    assert (r.json()["title"], r.json()["remind_at"]) == ("새 제목", "2026-12-12T15:30:00Z")


def test_patch_title_only_keeps_reminder(client, container):
    todo = _add(container, remind_at=AT)
    r = _patch(client, todo.id, {"title": "새 제목"})
    assert (r.json()["remind_at"], r.json()["reminder_state"]) == (AT_Z, "SCHEDULED")


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-13T09:00:00",  # 시간대 없음
        "2026-12-13T09:00:30+09:00",  # 초
        "2026-12-12T11:59:00+09:00",  # 지난 시각 (AC21-3)
        "2026-12-12T12:00:00+09:00",  # 지금
        "2027-12-13T09:00:00+09:00",  # 365일 넘음
        123,  # 문자열이 아님
        ["x"],
    ],
)
def test_ac21_3_bad_remind_at_is_400_and_unchanged(client, container, value):
    todo = _add(container, remind_at=AT)
    _assert_400(_patch(client, todo.id, {"title": "바뀌면 안 됨", "remind_at": value}))
    item = _item(client, todo.id)
    assert (item["title"], item["remind_at"], item["reminder_state"]) == (
        "보고서",
        AT_Z,
        "SCHEDULED",
    )


def test_remind_in_minutes_is_not_an_api_field(client, container):
    todo = _add(container)
    _assert_400(_patch(client, todo.id, {"remind_in_minutes": 30}))  # 무시 → 바꿀 것 없음
    assert _item(client, todo.id)["remind_at"] is None


def test_done_todo_cannot_get_reminder_but_can_clear(client, container):
    todo = _add(container, remind_at=AT)
    with container.uow_factory() as uow:
        container.todo_service.complete(uow, "alice", todo.id)
        uow.commit()
    assert _item(client, todo.id)["reminder_state"] == "CANCELLED"  # AC21-4 취소 상태
    _assert_400(_patch(client, todo.id, {"remind_at": AT}))
    r = _patch(client, todo.id, {"remind_at": None})
    assert r.status_code == 200 and r.json()["reminder_state"] is None


def test_ac21_7_limit_is_400_but_moving_existing_is_ok(client, container):
    first = _add(container, "하나", remind_at=AT)
    _add(container, "둘", remind_at=AT)
    other = _add(container, "셋")
    _assert_400(_patch(client, other.id, {"remind_at": AT}))
    assert _item(client, other.id)["remind_at"] is None
    r = _patch(client, first.id, {"remind_at": "2026-12-14T09:00:00+09:00"})
    assert r.status_code == 200 and r.json()["remind_at"] == "2026-12-14T00:00:00Z"


def test_ac21_9_other_users_or_missing_todo_is_404(client, container):
    bobs = _add(container, user="bob")
    for body in ({"remind_at": AT}, {"remind_at": None}):
        r = _patch(client, bobs.id, body)
        assert r.status_code == 404 and r.json()["error"]["code"] == "TODO_NOT_FOUND"
    assert _stored(container, bobs.id, "bob").remind_at is None
    assert _patch(client, "missing", {"remind_at": AT}).status_code == 404
    _assert_400(_patch(client, "missing", {"remind_at": "bad"}))  # 형식 오류가 먼저


def test_briefing_and_upcoming_items_have_reminder_fields(client, container):
    with container.uow_factory() as uow:
        container.todo_service.add(uow, "alice", "오늘", "2026-12-12", remind_at=AT)
        uow.commit()
    briefing = client.get("/v1/todos/briefing", headers=headers()).json()
    (item,) = briefing["due_today"]["items"]
    assert (item["remind_at"], item["reminder_state"]) == (AT_Z, "SCHEDULED")
    (upcoming,) = client.get("/v1/todos/upcoming", headers=headers()).json()["items"]
    assert upcoming["remind_at"] == AT_Z


# ---- 대화로 정하기 (AC21-1 도구 부분, spec 4.4) ----


def test_ac21_1_chat_sets_reminder_in_that_conversation(client, container, fake_llm):
    todo = _add(container)
    cid = new_conversation(client)
    fake_llm.queue(
        tool("update_todo", todo_id=todo.id, remind_at=AT), "내일 오전 9시에 알려 드릴게요."
    )
    assert send(client, cid, "보고서 내일 9시에 알려줘").status_code == 201
    result = json.loads(next(m.content for m in fake_llm.calls[-1].messages if m.role == "tool"))
    assert result["todo"]["remind_at"] == AT
    assert result["todo"]["reminder_state"] == "SCHEDULED"
    assert _item(client, todo.id)["remind_at"] == AT_Z
    assert _stored(container, todo.id).reminder_conversation_id == cid
    (record,) = records(container)
    assert (record.tool_name, record.decision, record.result_code) == ("update_todo", "ALLOW", "OK")


def test_ac21_3_chat_past_time_returns_error_with_now(client, container, fake_llm):
    todo = _add(container)
    cid = new_conversation(client)
    fake_llm.queue(
        tool("update_todo", todo_id=todo.id, remind_at="2026-12-12T11:59:00+09:00"),
        "몇 시로 할까요?",
    )
    send(client, cid, "알려줘")
    result = json.loads(next(m.content for m in fake_llm.calls[-1].messages if m.role == "tool"))
    assert result["error"] == "REMIND_AT_IN_PAST"
    assert "지금(2026-12-12 12:00)" in result["message"]
    assert _item(client, todo.id)["remind_at"] is None
    (record,) = records(container)
    assert record.result_code == "REMIND_AT_IN_PAST"


def test_ac21_4_chat_complete_cancels_reminder(client, container, fake_llm):
    todo = _add(container, remind_at=AT)
    cid = new_conversation(client)
    fake_llm.queue(tool("complete_todo", todo_id=todo.id), "완료했어요.")
    send(client, cid, "보고서 끝냈어")
    item = client.get("/v1/todos?status=DONE", headers=headers()).json()["items"][0]
    assert (item["reminder_state"], item["remind_at"]) == ("CANCELLED", AT_Z)
