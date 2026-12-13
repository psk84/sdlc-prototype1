"""GET /v1/todos/briefing, GET /v1/todos/upcoming (KAN-28 spec 5장).

오늘은 2026-12-13 10:00 KST (FixedClock).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest

from app.config import Settings
from tests.conftest import headers


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", daily_message_limit=2)


@pytest.fixture(autouse=True)
def _today(clock):
    clock.set(datetime(2026, 12, 13, 1, 0, tzinfo=UTC))


def seed(container, clock, title, due, user="alice", done=False):
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    clock.advance(seconds=1)
    return todo


def get(client, path, user="alice"):
    r = client.get(path, headers=headers(user))
    assert r.status_code == 200, r.text
    return r.json()


def test_briefing_groups(client, container, clock):
    seed(container, clock, "지난 일", "2026-12-12")
    seed(container, clock, "오늘 1", "2026-12-13")
    seed(container, clock, "오늘 2", "2026-12-13")
    seed(container, clock, "다음 주", "2026-12-20")
    seed(container, clock, "기한 없음", None)
    seed(container, clock, "완료", "2026-12-13", done=True)

    body = get(client, "/v1/todos/briefing")
    assert set(body) == {"today", "overdue", "due_today", "rest"}
    assert body["today"] == "2026-12-13"
    assert body["overdue"]["count"] == 1
    assert body["due_today"]["count"] == 2
    assert body["rest"] == {"count": 2}
    assert [t["title"] for t in body["due_today"]["items"]] == ["오늘 1", "오늘 2"]
    item = body["overdue"]["items"][0]
    assert item["title"] == "지난 일" and item["status"] == "OPEN"
    assert item["repeat"] is None
    assert item["created_at"].endswith("Z")


def test_briefing_kst_boundary(client, container, clock):
    seed(container, clock, "13일", "2026-12-13")
    seed(container, clock, "14일", "2026-12-14")
    clock.set(datetime(2026, 12, 13, 15, 30, tzinfo=UTC))  # KST 12-14 00:30
    body = get(client, "/v1/todos/briefing")
    assert body["today"] == "2026-12-14"
    assert [t["title"] for t in body["overdue"]["items"]] == ["13일"]
    assert [t["title"] for t in body["due_today"]["items"]] == ["14일"]


def test_briefing_more_and_empty(client, container, clock):
    assert get(client, "/v1/todos/briefing") == {
        "today": "2026-12-13",
        "overdue": {"count": 0, "items": [], "more": 0},
        "due_today": {"count": 0, "items": [], "more": 0},
        "rest": {"count": 0},
    }
    for day in range(12, 0, -1):
        seed(container, clock, f"지난 {day}", f"2026-12-{day:02d}")
    overdue = get(client, "/v1/todos/briefing")["overdue"]
    assert overdue["count"] == 12 and overdue["more"] == 2
    assert [t["due_date"] for t in overdue["items"]] == [f"2026-12-{d:02d}" for d in range(1, 11)]


def test_upcoming(client, container, clock):
    seed(container, clock, "19일", "2026-12-19")
    seed(container, clock, "20일", "2026-12-20")
    seed(container, clock, "13일", "2026-12-13")
    seed(container, clock, "10일", "2026-12-10")
    seed(container, clock, "기한 없음", None)
    seed(container, clock, "완료 14일", "2026-12-14", done=True)

    body = get(client, "/v1/todos/upcoming")
    assert set(body) == {"today", "until", "items"}  # truncated·total 없음 (W-7)
    assert (body["today"], body["until"]) == ("2026-12-13", "2026-12-19")
    assert [t["title"] for t in body["items"]] == ["10일", "13일", "19일"]


def test_upcoming_same_due_first_created_first(client, container, clock):
    first = seed(container, clock, "먼저", "2026-12-15")
    second = seed(container, clock, "나중", "2026-12-15")
    items = get(client, "/v1/todos/upcoming")["items"]
    assert [t["id"] for t in items] == [first.id, second.id]


def test_upcoming_has_no_cap(client, container, clock):
    for i in range(55):
        seed(container, clock, f"할 일 {i}", "2026-12-15")
    assert len(get(client, "/v1/todos/upcoming")["items"]) == 55


def test_other_users_todos_are_hidden(client, container, clock):
    seed(container, clock, "bob 지난 일", "2026-12-12", user="bob")
    seed(container, clock, "bob 오늘", "2026-12-13", user="bob")
    assert get(client, "/v1/todos/upcoming")["items"] == []
    body = get(client, "/v1/todos/briefing")
    assert body["overdue"]["count"] == body["due_today"]["count"] == 0
    assert len(get(client, "/v1/todos/upcoming", user="bob")["items"]) == 2


def test_works_after_daily_limit(client, container, clock):
    seed(container, clock, "오늘", "2026-12-13")
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    url = f"/v1/conversations/{cid}/messages"
    for _ in range(2):
        assert client.post(url, headers=headers(), json={"content": "hi"}).status_code == 201
    assert client.post(url, headers=headers(), json={"content": "hi"}).status_code == 429
    assert get(client, "/v1/todos/briefing")["due_today"]["count"] == 1
    assert len(get(client, "/v1/todos/upcoming")["items"]) == 1
    # 조회는 한도를 쓰지 않는다
    assert client.post(url, headers=headers(), json={"content": "hi"}).status_code == 429


def test_does_not_change_todos_and_ignores_query(client, container, clock):
    seed(container, clock, "지난 일", "2026-12-12")
    before = get(client, "/v1/todos")
    get(client, "/v1/todos/briefing?status=DONE&x=1")
    get(client, "/v1/todos/upcoming?days=30")
    assert get(client, "/v1/todos") == before


def test_list_and_patch_include_null_repeat(client, container, clock):
    todo = seed(container, clock, "보통 할 일", "2026-12-14")
    assert get(client, "/v1/todos")["items"][0]["repeat"] is None
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"repeat": {"kind": "DAILY"}})
    assert r.status_code == 400  # repeat만 보내면 바꿀 것이 없다 (모르는 필드 무시)
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"title": "새 제목"})
    assert r.json()["repeat"] is None


def test_request_log_has_path_but_no_titles(client, container, clock, caplog):
    seed(container, clock, "비밀 제목", "2026-12-13")
    with caplog.at_level(logging.INFO):
        get(client, "/v1/todos/briefing")
        get(client, "/v1/todos/upcoming")
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "path=/v1/todos/briefing" in text
    assert "path=/v1/todos/upcoming" in text
    assert "비밀 제목" not in text and "2026-12-13" not in text
