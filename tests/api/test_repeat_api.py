"""반복 할 일의 API 형식과 PATCH 기한 검사 (KAN-28 spec 5장, 3.3, W-6). 오늘 = 2026-12-12(토)."""

from __future__ import annotations

import pytest

from tests.conftest import headers

MON_THU = {"kind": "WEEKLY", "weekdays": ["MON", "THU"]}


def seed(container, title, due=None, repeat=None):
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, "alice", title, due, repeat)
        uow.commit()
    return todo.id


def patch(client, tid, body):
    return client.patch(f"/v1/todos/{tid}", headers=headers(), json=body)


def test_todo_out_has_repeat(client, container, clock):
    seed(container, "주간 보고", repeat=MON_THU)
    clock.advance(seconds=1)  # 목록은 created_at 순 (QA HR-5)
    seed(container, "운동", repeat={"kind": "DAILY"})
    clock.advance(seconds=1)
    seed(container, "우유")
    items = client.get("/v1/todos", headers=headers()).json()["items"]
    assert [(t["title"], t["repeat"]) for t in items] == [
        ("주간 보고", MON_THU),
        ("운동", {"kind": "DAILY", "weekdays": []}),
        ("우유", None),
    ]


def test_briefing_and_upcoming_items_have_repeat(client, container):
    seed(container, "운동", repeat={"kind": "DAILY"})
    briefing = client.get("/v1/todos/briefing", headers=headers()).json()
    assert briefing["due_today"]["items"][0]["repeat"] == {"kind": "DAILY", "weekdays": []}
    upcoming = client.get("/v1/todos/upcoming", headers=headers()).json()
    assert upcoming["items"][0]["repeat"]["kind"] == "DAILY"


def test_patch_due_on_matching_day_keeps_repeat(client, container):
    tid = seed(container, "주간 보고", repeat=MON_THU)
    r = patch(client, tid, {"due_date": "2026-12-17", "title": "주간 보고서"})
    assert r.status_code == 200
    assert r.json()["repeat"] == MON_THU
    assert r.json()["due_date"] == "2026-12-17"


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({"due_date": "2026-12-15"}, "마감일이 반복 요일과 맞지 않아요."),
        ({"due_date": None}, "반복 할 일은 마감일이 있어야 해요. 반복을 먼저 꺼 주세요."),
    ],
)
def test_patch_repeat_todo_bad_due_is_400(client, container, body, message):
    tid = seed(container, "주간 보고", repeat=MON_THU)
    r = patch(client, tid, body)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_REQUEST"
    assert r.json()["error"]["message"] == message
    (todo,) = client.get("/v1/todos", headers=headers()).json()["items"]
    assert todo["due_date"] == "2026-12-14"


def test_patch_ignores_repeat_field(client, container):
    tid = seed(container, "우유")
    r = patch(client, tid, {"title": "우유 사기", "repeat": MON_THU})
    assert r.status_code == 200
    assert r.json()["repeat"] is None
    tid2 = seed(container, "주간 보고", repeat=MON_THU)
    assert patch(client, tid2, {"repeat": None}).status_code == 400  # 바꿀 내용 없음(NO_CHANGES)
    items = {t["id"]: t for t in client.get("/v1/todos", headers=headers()).json()["items"]}
    assert items[tid2]["repeat"] == MON_THU
