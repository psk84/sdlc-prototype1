"""GET /v1/ideas 해볼 만한 일 (KAN-47 spec 5.4, 7장). 오늘은 2026-12-12 12:00 KST (FixedClock)."""

from __future__ import annotations

import logging

import pytest

from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.application.ideas import IDEAS
from app.config import Settings
from tests.conftest import headers

STARTER = ["add_todo", "add_repeat", "first_reminder"]


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", daily_message_limit=2)


def seed(container, clock, title, due, user="alice", done=False):
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    clock.advance(seconds=1)  # 만든 순서를 시계로 만든다 (I-15)
    return todo


def ideas(client, user="alice", query=""):
    r = client.get(f"/v1/ideas{query}", headers=headers(user))
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_ac19_1_overdue_comes_first(client, container, clock):
    seed(container, clock, "지난 일", "2026-12-10")
    seed(container, clock, "기한 없음", None)
    items = ideas(client)
    assert [i["id"] for i in items] == ["overdue", "remind", "set_due"]
    assert set(items[0]) == {"id", "title", "prompt"}
    assert items[0]["title"] == "기한 지난 일 정리하기"


@pytest.mark.parametrize("done_only", [False, True])
def test_ac19_2_starter_set_without_open_todos(client, container, clock, done_only):
    if done_only:
        seed(container, clock, "끝낸 일", "2026-12-10", done=True)
    items = ideas(client)
    assert [i["id"] for i in items] == STARTER
    for item in items:
        idea = IDEAS[item["id"]]
        assert (item["title"], item["prompt"]) == (idea.title, idea.prompt)


def test_ac19_4_reading_ideas_does_not_use_daily_limit(client, container, clock, fake_llm):
    seed(container, clock, "비밀 프로젝트 칠", None)
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    url = f"/v1/conversations/{cid}/messages"
    for _ in range(2):
        assert client.post(url, headers=headers(), json={"content": "hi"}).status_code == 201
    assert client.post(url, headers=headers(), json={"content": "hi"}).status_code == 429
    calls = len(fake_llm.calls)

    first, second = ideas(client), ideas(client)

    assert first == second
    assert len(fake_llm.calls) == calls  # LLM을 부르지 않음
    assert client.post(url, headers=headers(), json={"content": "hi"}).status_code == 429
    for item in first:
        assert "비밀" not in item["title"] + item["prompt"]
        assert (item["title"], item["prompt"]) == (
            IDEAS[item["id"]].title,
            IDEAS[item["id"]].prompt,
        )


def test_other_users_todos_are_not_used(client, container, clock):
    seed(container, clock, "bob의 지난 일", "2026-12-10", user="bob")
    assert [i["id"] for i in ideas(client)] == STARTER
    assert ideas(client, user="bob")[0]["id"] == "overdue"


def test_does_not_change_anything_and_ignores_query(client, container, clock):
    seed(container, clock, "지난 일", "2026-12-10")
    before = client.get("/v1/todos", headers=headers()).json()
    assert len(ideas(client, query="?limit=10&x=1")) == 3
    assert client.get("/v1/todos", headers=headers()).json() == before
    with container.uow_factory() as uow:
        assert uow.session.query(ActivityRecordRow).count() == 0  # 활동 기록 없음 (7.3)


def test_needs_user_id(client):
    r = client.get("/v1/ideas")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_request_log_has_path_but_no_titles(client, container, clock, caplog):
    seed(container, clock, "비밀 제목", "2026-12-10")
    with caplog.at_level(logging.INFO):
        ideas(client)
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "path=/v1/ideas" in text
    assert "비밀 제목" not in text
