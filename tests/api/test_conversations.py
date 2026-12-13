from tests.conftest import headers


def test_create_without_title_uses_default(client, clock):
    r = client.post("/v1/conversations", headers=headers(), json={})
    assert r.status_code == 201
    body = r.json()
    assert body["title"] == "새 대화"
    assert body["created_at"] == body["last_message_at"] == "2026-12-12T03:00:00Z"
    assert set(body) == {"id", "title", "created_at", "last_message_at"}


def test_create_without_body(client):
    r = client.post("/v1/conversations", headers=headers())
    assert r.status_code == 201
    assert r.json()["title"] == "새 대화"


def test_create_strips_title(client):
    r = client.post("/v1/conversations", headers=headers(), json={"title": "  여행 준비  "})
    assert r.json()["title"] == "여행 준비"


def test_title_limits(client):
    ok = client.post("/v1/conversations", headers=headers(), json={"title": "가" * 100})
    assert ok.status_code == 201
    too_long = client.post("/v1/conversations", headers=headers(), json={"title": "가" * 101})
    assert too_long.status_code == 400
    assert too_long.json()["error"]["code"] == "INVALID_REQUEST"
    blank = client.post("/v1/conversations", headers=headers(), json={"title": "   "})
    assert blank.status_code == 400


def test_wrong_type_is_400_not_422(client):
    r = client.post("/v1/conversations", headers=headers(), json={"title": 3})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_REQUEST"


def test_list_is_per_user_and_sorted(client, clock):
    ids = []
    for _ in range(3):
        ids.append(client.post("/v1/conversations", headers=headers("a"), json={}).json()["id"])
        clock.advance(minutes=1)
    client.post("/v1/conversations", headers=headers("b"), json={})

    r = client.get("/v1/conversations", headers=headers("a"))
    assert r.status_code == 200
    body = r.json()
    assert [c["id"] for c in body["items"]] == list(reversed(ids))
    assert body["next_offset"] is None


def test_list_orders_by_last_message(client, clock):
    first = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    clock.advance(minutes=1)
    second = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    clock.advance(minutes=1)
    client.post(f"/v1/conversations/{first}/messages", headers=headers(), json={"content": "hi"})

    items = client.get("/v1/conversations", headers=headers()).json()["items"]
    assert [c["id"] for c in items] == [first, second]


def test_pagination(client, clock):
    for _ in range(5):
        client.post("/v1/conversations", headers=headers(), json={})
        clock.advance(seconds=1)
    page1 = client.get("/v1/conversations?limit=2", headers=headers()).json()
    assert len(page1["items"]) == 2
    assert page1["next_offset"] == 2
    page3 = client.get("/v1/conversations?limit=2&offset=4", headers=headers()).json()
    assert len(page3["items"]) == 1
    assert page3["next_offset"] is None


def test_pagination_validation(client):
    for q in ["limit=0", "limit=101", "offset=-1", "limit=abc"]:
        r = client.get(f"/v1/conversations?{q}", headers=headers())
        assert r.status_code == 400, q
        assert r.json()["error"]["code"] == "INVALID_REQUEST"
