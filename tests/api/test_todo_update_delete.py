from tests.conftest import headers


def _add(container, user, title, due=None, done=False):
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    return todo


def _items(client, user="alice"):
    return client.get("/v1/todos", headers=headers(user)).json()["items"]


def test_patch_title_and_clear_due(client, container):
    todo = _add(container, "alice", "견적서", "2026-12-14")
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"title": " 새 제목 "})
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "새 제목"
    assert body["due_date"] == "2026-12-14"
    assert set(body) == {
        "id",
        "title",
        "status",
        "due_date",
        "created_at",
        "completed_at",
        "repeat",
        # 기대 바뀜: 알림 칸 2개 (KAN-47 spec 5.1·14.1)
        "remind_at",
        "reminder_state",
    }
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"due_date": None})
    assert r.status_code == 200
    assert r.json()["due_date"] is None
    assert _items(client)[0]["title"] == "새 제목"


def test_patch_bad_bodies_are_400_and_unchanged(client, container):
    todo = _add(container, "alice", "견적서", "2026-12-14")
    for body in (
        {},
        {"status": "DONE"},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": None},
        {"title": 123},
        {"due_date": "2026/12/31"},
    ):
        r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json=body)
        assert r.status_code == 400, body
        assert r.json()["error"]["code"] == "INVALID_REQUEST"
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), content=b"[1]")
    assert r.status_code == 400
    item = _items(client)[0]
    assert (item["title"], item["due_date"], item["status"]) == ("견적서", "2026-12-14", "OPEN")


def test_patch_messages_come_from_service(client, container):
    todo = _add(container, "alice", "t")
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={})
    assert r.json()["error"]["message"] == "바꿀 내용이 없어요."


def test_patch_done_keeps_status(client, container):
    todo = _add(container, "alice", "끝낸 일", done=True)
    before = _items(client)[0]
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"title": "고친 제목"})
    assert r.status_code == 200
    assert r.json()["status"] == "DONE"
    assert r.json()["completed_at"] == before["completed_at"]


def test_delete_then_404(client, container):
    todo = _add(container, "alice", "지울 것")
    r = client.delete(f"/v1/todos/{todo.id}", headers=headers())
    assert r.status_code == 204
    assert r.content == b""
    assert _items(client) == []
    for r in (
        client.delete(f"/v1/todos/{todo.id}", headers=headers()),
        client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"title": "x"}),
    ):
        assert r.status_code == 404
        assert r.json()["error"] == {"code": "TODO_NOT_FOUND", "message": "할 일을 찾을 수 없어요."}


def test_other_users_todo_is_404(client, container):
    todo = _add(container, "bob", "bob's")
    assert (
        client.patch(
            f"/v1/todos/{todo.id}", headers=headers("alice"), json={"title": "x"}
        ).status_code
        == 404
    )
    assert client.delete(f"/v1/todos/{todo.id}", headers=headers("alice")).status_code == 404
    assert _items(client, "bob")[0]["title"] == "bob's"


def test_auth_before_body_and_lookup(client):
    assert client.patch("/v1/todos/none", json={}).status_code == 401
    assert client.delete("/v1/todos/none").status_code == 401
    r = client.patch("/v1/todos/none", headers=headers(), json={})
    assert r.status_code == 400
    assert client.patch("/v1/todos/none", headers=headers(), json={"title": "x"}).status_code == 404


def test_list_path_still_rejects_put(client):
    r = client.put("/v1/todos", headers=headers(), json={})
    assert r.status_code == 405
    assert r.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_patch_same_values_is_200_and_past_due_is_accepted(client, container):
    """KAN-13 spec 11장 W-1(같은 값도 성공), W-4(과거 날짜도 기한으로 받음)."""
    todo = _add(container, "alice", "견적서", "2026-12-14")
    r = client.patch(
        f"/v1/todos/{todo.id}",
        headers=headers(),
        json={"title": "견적서", "due_date": "2026-12-14"},
    )
    assert r.status_code == 200
    assert (r.json()["title"], r.json()["due_date"]) == ("견적서", "2026-12-14")
    r = client.patch(f"/v1/todos/{todo.id}", headers=headers(), json={"due_date": "2020-01-01"})
    assert r.status_code == 200
    assert _items(client)[0]["due_date"] == "2020-01-01"
