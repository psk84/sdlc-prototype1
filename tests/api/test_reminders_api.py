"""GET /v1/reminders (KAN-47 spec 5.3, AC21-1·AC21-4·AC21-5의 이 경로 부분, W-13).

지금 = 2026-12-12 12:00 KST (FixedClock). 보낸 알림은 clock.set 뒤 `run_due()`로 만든다
(확인 작업 스레드는 테스트에서 꺼져 있다). 이 모듈은 하루 메시지 한도를 2로 둔다.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.config import Settings
from tests.api.test_harness_flow import new_conversation, send, tool
from tests.conftest import headers

AT = "2026-12-13T09:00:00+09:00"
AT_Z = "2026-12-13T00:00:00Z"
AT_UTC = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
ITEM_KEYS = {"todo_id", "title", "remind_at", "state", "conversation_id", "fired_at", "late"}


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", daily_message_limit=2
    )


def _add(container, title="보고서", user="alice", at=AT, conversation_id=None) -> str:
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(
            uow, user, title, None, remind_at=at, reminder_conversation_id=conversation_id
        )
        uow.commit()
    return todo.id


def _get(client, query="", user="alice"):
    return client.get(f"/v1/reminders{query}", headers=headers(user))


def _ok(client, query="", user="alice") -> dict:
    r = _get(client, query, user)
    assert r.status_code == 200, r.text
    return r.json()


def _assert_400(r):
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_REQUEST"


def _iso(at: datetime) -> str:
    return at.isoformat().replace("+00:00", "Z")


# ---- 응답 모양 ----


def test_empty_overview_has_server_time(client):
    assert _ok(client) == {"now": "2026-12-12T03:00:00Z", "upcoming": [], "fired": []}


def test_upcoming_item_shape(client, container):
    conv = new_conversation(client)
    todo_id = _add(container, conversation_id=conv)
    body = _ok(client)
    (item,) = body["upcoming"]
    assert set(item) == ITEM_KEYS
    assert item == {
        "todo_id": todo_id,
        "title": "보고서",
        "remind_at": AT_Z,
        "state": "SCHEDULED",
        "conversation_id": conv,
        "fired_at": None,
        "late": False,
    }
    assert body["fired"] == []


def test_patch_set_reminder_has_no_conversation_and_uses_current_title(client, container):
    with container.uow_factory(write=True) as uow:
        todo_id = container.todo_service.add(uow, "alice", "보고서", None).id
        uow.commit()
    r = client.patch(
        f"/v1/todos/{todo_id}", headers=headers(), json={"remind_at": AT, "title": "새 제목"}
    )
    assert r.status_code == 200
    (item,) = _ok(client)["upcoming"]
    assert (item["todo_id"], item["title"], item["conversation_id"]) == (todo_id, "새 제목", None)


def test_sent_item_shape(client, container, clock):
    conv = new_conversation(client)
    todo_id = _add(container, conversation_id=conv)
    clock.set(AT_UTC + timedelta(seconds=5))
    container.reminders.run_due()
    body = _ok(client)
    assert body["now"] == "2026-12-13T00:00:05Z"
    assert body["upcoming"] == []
    assert body["fired"] == [
        {
            "todo_id": todo_id,
            "title": "보고서",
            "remind_at": AT_Z,
            "state": "SENT",
            "conversation_id": conv,
            "fired_at": "2026-12-13T00:00:05Z",
            "late": False,
        }
    ]


def test_api_set_reminder_shows_conversation_it_was_sent_to(client, container, clock):
    conv = new_conversation(client)
    with container.uow_factory(write=True) as uow:
        todo_id = container.todo_service.add(uow, "alice", "보고서", None).id
        uow.commit()
    client.patch(f"/v1/todos/{todo_id}", headers=headers(), json={"remind_at": AT})
    assert _ok(client)["upcoming"][0]["conversation_id"] is None
    clock.set(AT_UTC)
    container.reminders.run_due()
    assert _ok(client)["fired"][0]["conversation_id"] == conv  # 보낼 때의 가장 최근 대화 (6.3)


def test_late_is_true_from_five_minutes(client, container, clock):
    on_time = _add(container, "제때", at="2026-12-13T09:00:00+09:00")
    late = _add(container, "늦음", at="2026-12-13T08:55:00+09:00")
    clock.set(AT_UTC + timedelta(minutes=4, seconds=59))  # "제때"는 4분59초, "늦음"은 9분59초
    container.reminders.run_due()
    fired = {i["todo_id"]: i for i in _ok(client)["fired"]}
    assert (fired[on_time]["late"], fired[late]["late"]) == (False, True)


# ---- AC21-1: 대화로 정한 알림이 upcoming에 ----


def test_ac21_1_chat_set_reminder_is_upcoming(client, container, fake_llm):
    with container.uow_factory(write=True) as uow:
        todo_id = container.todo_service.add(uow, "alice", "보고서", None).id
        uow.commit()
    cid = new_conversation(client)
    fake_llm.queue(
        tool("update_todo", todo_id=todo_id, remind_at=AT), "내일 오전 9시에 알려 드릴게요."
    )
    assert send(client, cid, "보고서 내일 9시에 알려줘").status_code == 201
    (item,) = _ok(client)["upcoming"]
    assert (item["todo_id"], item["remind_at"], item["state"]) == (todo_id, AT_Z, "SCHEDULED")
    assert item["conversation_id"] == cid


# ---- AC21-4: 완료·지운 할 일의 알림은 목록에 없다 ----


def test_ac21_4_completed_and_deleted_reminders_are_gone(client, container, clock):
    a = _add(container, "A")
    b = _add(container, "B")
    assert len(_ok(client)["upcoming"]) == 2
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", a)
        uow.commit()
    assert client.delete(f"/v1/todos/{b}", headers=headers()).status_code == 204
    clock.set(AT_UTC + timedelta(minutes=1))
    container.reminders.run_due()
    body = _ok(client)
    assert (body["upcoming"], body["fired"]) == ([], [])


# ---- AC21-5: 늦은 알림과 놓침이 fired에 ----


@pytest.mark.parametrize("after", [timedelta(hours=23, minutes=59), timedelta(hours=24)])
def test_ac21_5_late_reminder_is_fired_with_late_true(client, container, clock, after):
    todo_id = _add(container)
    clock.set(AT_UTC + after)
    container.reminders.run_due()
    (item,) = _ok(client)["fired"]
    assert (item["todo_id"], item["state"], item["late"]) == (todo_id, "SENT", True)
    assert item["fired_at"] == _iso(AT_UTC + after)


def test_ac21_5_missed_reminder_is_fired_with_state_missed(client, container, clock):
    conv = new_conversation(client)
    todo_id = _add(container, conversation_id=conv)
    clock.set(AT_UTC + timedelta(hours=24, minutes=1))
    container.reminders.run_due()
    body = _ok(client)
    (item,) = body["fired"]
    assert (item["todo_id"], item["state"], item["late"]) == (todo_id, "MISSED", False)
    assert item["fired_at"] == "2026-12-14T00:01:00Z"
    assert item["conversation_id"] == conv  # MISSED면 정해 둔 대화
    assert body["upcoming"] == []


# ---- since (5.3 질의) ----


def test_since_with_z_or_encoded_plus(client, container, clock):
    todo_id = _add(container)
    clock.set(AT_UTC)
    container.reminders.run_due()  # fired_at = 2026-12-13T00:00:00Z
    clock.set(AT_UTC + timedelta(minutes=1))
    assert [i["todo_id"] for i in _ok(client, "?since=2026-12-12T23:59:59Z")["fired"]] == [todo_id]
    assert _ok(client, "?since=2026-12-13T00:00:00Z")["fired"] == []
    assert _ok(client, "?since=2026-12-13T09:00:00%2B09:00")["fired"] == []
    assert len(_ok(client, "?since=2026-12-13T08:59:59%2B09:00")["fired"]) == 1


def test_since_from_previous_now_minus_60_seconds(client, container, clock):
    """화면은 앞 응답의 now에서 60초를 뺀 값을 since로 넘긴다 (KAN-48 7.4)."""
    _add(container)
    first = _ok(client)
    previous = datetime.fromisoformat(first["now"]) - timedelta(seconds=60)
    clock.set(AT_UTC)
    container.reminders.run_due()
    body = _ok(client, f"?since={_iso(previous)}")
    assert [i["state"] for i in body["fired"]] == ["SENT"]


@pytest.mark.parametrize(
    "query",
    [
        "?since=2026-12-13T09:00:00+09:00",  # 날것의 +는 공백으로 풀린다: 형식 오류
        "?since=2026-12-13T09:00:00",
        "?since=2026-12-13",
        "?since=",
        "?since=yesterday",
        "?since=2026-13-40T00:00:00Z",
    ],
)
def test_bad_since_is_400(client, container, query):
    _add(container)
    _assert_400(_get(client, query))


def test_unknown_query_is_ignored(client, container):
    _add(container)
    assert len(_ok(client, "?limit=1&x=1")["upcoming"]) == 1


# ---- 사용자·한도·쓰기 없음·로그 ----


def test_other_users_reminders_are_not_visible(client, container):
    _add(container, "bob 알림", user="bob")
    assert _ok(client)["upcoming"] == []
    assert len(_ok(client, user="bob")["upcoming"]) == 1


def test_needs_user_id(client):
    r = client.get("/v1/reminders")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_reading_does_not_use_daily_limit_or_llm_or_change_anything(
    client, container, clock, fake_llm
):
    _add(container)
    clock.set(AT_UTC + timedelta(days=3))  # 지났지만 확인 작업 전: 읽기가 놓침으로 바꾸지 않는다
    cid = new_conversation(client)
    for _ in range(2):
        assert send(client, cid, "hi").status_code == 201
    assert send(client, cid, "hi").status_code == 429
    calls = len(fake_llm.calls)
    todos = client.get("/v1/todos", headers=headers()).json()

    first, second = _ok(client), _ok(client)

    assert first == second
    assert [i["state"] for i in first["upcoming"]] == ["SCHEDULED"]
    assert len(fake_llm.calls) == calls
    assert send(client, cid, "hi").status_code == 429
    assert client.get("/v1/todos", headers=headers()).json() == todos
    with container.uow_factory() as uow:
        assert uow.session.query(ActivityRecordRow).count() == 0


def test_request_log_has_path_but_no_since_or_titles(client, container, caplog):
    _add(container, "비밀 제목")
    with caplog.at_level(logging.INFO):
        _ok(client, "?since=2026-12-11T01:02:03Z")
        _get(client, "?since=bad-since-value")
    text = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("app"))
    assert "path=/v1/reminders" in text
    assert "error_code=INVALID_REQUEST" in text
    for secret in ("비밀 제목", "2026-12-11T01:02:03", "bad-since-value"):
        assert secret not in text
