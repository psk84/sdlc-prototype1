"""푸시 등록 API (KAN-54 spec 4.1~4.3·4.5·9.4, POL-66, AC24-1·4·5·6 API, W-2·W-3·W-4·W-23)."""

from __future__ import annotations

import logging
import threading

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.push.fake import FakePush
from app.config import Settings
from app.main import create_app
from tests.conftest import DEFAULT_NOW, headers
from tests.push_keys import subscription_body, ua_keys

URL = "/v1/push/subscriptions"


def endpoint(n: int) -> str:
    return f"https://fcm.googleapis.com/fcm/send/t-{n}"


def subscribe(client, n: int, user: str = "alice", keys=None):
    return client.post(URL, json=subscription_body(endpoint(n), keys), headers=headers(user))


def push_ids(client, user: str = "alice") -> list[str]:
    body = client.get("/v1/push", headers=headers(user)).json()
    return [s["id"] for s in body["subscriptions"]]


def test_ac24_5_get_push_reports_available_and_public_key(client, fake_push):
    res = client.get("/v1/push", headers=headers())
    assert res.status_code == 200
    assert res.json() == {
        "available": True,
        "public_key": fake_push.public_key,
        "subscriptions": [],
    }


def test_ac24_1_register_then_listed_with_id_and_time_only(client):
    res = subscribe(client, 1)
    assert res.status_code == 201
    body = res.json()
    assert set(body) == {"id", "created_at"}
    assert body["created_at"] == "2026-12-12T03:00:00Z"
    listed = client.get("/v1/push", headers=headers()).json()["subscriptions"]
    assert listed == [{"id": body["id"], "created_at": "2026-12-12T03:00:00Z"}]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda b: b.update(endpoint="https://example.com/push/1"),
            "지원하지 않는 푸시 서비스예요.",
        ),
        (lambda b: b.update(endpoint="http://fcm.googleapis.com/x"), "endpoint를 확인해 주세요."),
        (
            lambda b: b["keys"].update(p256dh=b["keys"]["p256dh"][:-2]),
            "keys.p256dh를 확인해 주세요.",
        ),
        (lambda b: b["keys"].update(auth=b["keys"]["auth"][:-2]), "keys.auth를 확인해 주세요."),
    ],
)
def test_ac24_1_invalid_subscription_is_400_and_stores_nothing(client, mutate, message):
    body = subscription_body(endpoint(1))
    mutate(body)
    res = client.post(URL, json=body, headers=headers())
    assert res.status_code == 400
    assert res.json() == {"error": {"code": "INVALID_REQUEST", "message": message}}
    assert push_ids(client) == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"endpoint": endpoint(1)},
        {"endpoint": endpoint(1), "keys": {"p256dh": "x"}},
        {"endpoint": 7, "keys": {"p256dh": "x", "auth": "y"}},
        {"endpoint": endpoint(1), "keys": {"p256dh": 1, "auth": "y"}},
        {"endpoint": endpoint(1), "keys": "x"},
    ],
)
def test_body_shape_errors_are_400_even_without_keys(app_without_push_keys, body):
    """처리 순서 ①이 ②보다 먼저다 (spec 4.2): 몸통 형식이 틀리면 키가 없어도 400."""
    res = app_without_push_keys.post(URL, json=body, headers=headers())
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_REQUEST"


def test_unknown_fields_are_ignored(client):
    body = subscription_body(endpoint(1)) | {"extra": 1}
    body["expirationTime"] = 1767225600000
    assert client.post(URL, json=body, headers=headers()).status_code == 201


def test_padded_keys_are_accepted(client):
    keys = ua_keys()
    body = subscription_body(endpoint(1))
    body["keys"] = {"p256dh": keys.p256dh + "=" * (-len(keys.p256dh) % 4), "auth": keys.auth + "=="}
    assert client.post(URL, json=body, headers=headers()).status_code == 201


def test_w3_same_user_same_endpoint_is_200_same_id(client, clock):
    first = subscribe(client, 1).json()
    clock.advance(minutes=10)
    again = subscribe(client, 1)
    assert again.status_code == 200
    assert again.json() == first  # 같은 id, created_at 그대로
    assert push_ids(client) == [first["id"]]


def test_w2_endpoint_moves_to_other_user(client):
    alice = subscribe(client, 1).json()
    bob = subscribe(client, 1, user="bob")
    assert bob.status_code == 201
    assert bob.json()["id"] != alice["id"]
    assert push_ids(client, "alice") == []
    assert push_ids(client, "bob") == [bob.json()["id"]]


def test_ac24_6_sixth_registration_drops_the_oldest(client, clock):
    ids = []
    for n in range(1, 6):
        ids.append(subscribe(client, n).json()["id"])
        clock.advance(seconds=1)
    sixth = subscribe(client, 6)
    assert sixth.status_code == 201
    assert set(sixth.json()) == {"id", "created_at"}  # 지운 것을 알리지 않는다
    assert push_ids(client) == ids[1:] + [sixth.json()["id"]]


def test_ac24_4_delete_is_per_user(client):
    sub_id = subscribe(client, 1).json()["id"]
    res = client.delete(f"{URL}/{sub_id}", headers=headers("bob"))
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "PUSH_SUBSCRIPTION_NOT_FOUND"
    assert push_ids(client, "bob") == []
    assert push_ids(client) == [sub_id]
    res = client.delete(f"{URL}/{sub_id}", headers=headers())
    assert res.status_code == 204
    assert res.content == b""
    assert push_ids(client) == []
    assert client.delete(f"{URL}/{sub_id}", headers=headers()).status_code == 404


def test_requests_need_user_header(client):
    assert client.get("/v1/push").status_code == 401
    assert client.post(URL, json=subscription_body(endpoint(1))).status_code == 401
    assert client.delete(f"{URL}/x").status_code == 401


@pytest.fixture
def app_without_push_keys(settings, fake_llm, monotonic):
    app = create_app(
        settings=settings,
        llm=fake_llm,
        clock=FixedClock(DEFAULT_NOW),
        monotonic=monotonic,
        push=FakePush(available=False),
    )
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.state.container.engine.dispose()


def test_ac24_5_without_keys_get_is_unavailable_and_post_is_409(app_without_push_keys):
    client = app_without_push_keys
    assert client.get("/v1/push", headers=headers()).json() == {
        "available": False,
        "public_key": None,
        "subscriptions": [],
    }
    res = subscribe(client, 1)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "PUSH_UNAVAILABLE"
    # 409는 입력 검사보다 먼저다 (spec 4.2 ②)
    body = subscription_body("https://example.com/x")
    assert client.post(URL, json=body, headers=headers()).status_code == 409
    assert push_ids(client) == []


def test_w4_without_keys_existing_rows_are_listed_and_deletable(tmp_path, fake_llm, monotonic):
    db_url = f"sqlite:///{tmp_path}/app.db"
    settings = Settings(_env_file=None, database_url=db_url, llm_provider="fake")
    clock = FixedClock(DEFAULT_NOW)
    on = create_app(settings=settings, llm=fake_llm, clock=clock, push=FakePush())
    with TestClient(on) as c:
        sub_id = subscribe(c, 1).json()["id"]
    on.state.container.engine.dispose()
    off = create_app(settings=settings, llm=fake_llm, clock=clock, push=FakePush(available=False))
    with TestClient(off) as c:
        body = c.get("/v1/push", headers=headers()).json()
        assert (body["available"], body["public_key"]) == (False, None)
        assert [s["id"] for s in body["subscriptions"]] == [sub_id]
        assert c.delete(f"{URL}/{sub_id}", headers=headers()).status_code == 204
        assert push_ids(c) == []
    off.state.container.engine.dispose()


def test_default_app_without_push_is_unavailable(settings, fake_llm):
    """`push`를 넘기지 않으면 꺼진 푸시다(spec 7.3, 키 설정은 PR 7b)."""
    app = create_app(settings=settings, llm=fake_llm)
    with TestClient(app) as c:
        assert c.get("/v1/push", headers=headers()).json()["available"] is False
    app.state.container.engine.dispose()


def test_logs_have_no_endpoint_or_keys(client, caplog):
    caplog.set_level(logging.DEBUG)
    keys = ua_keys()
    secret_path = "t-secret-path-123"
    url = f"https://fcm.googleapis.com/fcm/send/{secret_path}"
    res = client.post(URL, json=subscription_body(url, keys), headers=headers())
    assert res.status_code == 201
    client.get("/v1/push", headers=headers())
    client.post(URL, json=subscription_body("https://example.com/x"), headers=headers())
    text = caplog.text
    assert "/v1/push/subscriptions" in text  # 요청 로그는 남는다
    for secret in (secret_path, "fcm.googleapis.com", "example.com", keys.p256dh, keys.auth):
        assert secret not in text


class TestConcurrentRegistration:
    """경합 (spec 9.4): 파일 SQLite와 PostgreSQL(`[pg]`, CI `pg` 잡)에서."""

    @pytest.fixture
    def settings(self, db) -> Settings:
        return Settings(_env_file=None, database_url=db, llm_provider="fake")

    @staticmethod
    def _together(client, bodies: list[tuple[str, dict]]) -> list:
        barrier = threading.Barrier(len(bodies))
        results: list = [None] * len(bodies)

        def run(i: int, user: str, body: dict) -> None:
            barrier.wait(5)
            results[i] = client.post(URL, json=body, headers=headers(user))

        threads = [
            threading.Thread(target=run, args=(i, user, body))
            for i, (user, body) in enumerate(bodies)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(20)
        return results

    def test_concurrent_registration_keeps_five(self, client, clock):
        ids = []
        for n in range(1, 5):
            ids.append(subscribe(client, n).json()["id"])
            clock.advance(seconds=1)
        results = self._together(
            client,
            [("alice", subscription_body(endpoint(5))), ("alice", subscription_body(endpoint(6)))],
        )
        assert [r.status_code for r in results] == [201, 201]
        listed = push_ids(client)
        assert len(listed) == 5
        assert ids[0] not in listed
        assert set(ids[1:]) <= set(listed)

    def test_same_endpoint_twice_concurrently(self, client):
        results = self._together(
            client,
            [("alice", subscription_body(endpoint(1))), ("alice", subscription_body(endpoint(1)))],
        )
        assert sorted(r.status_code for r in results) == [200, 201]
        assert results[0].json()["id"] == results[1].json()["id"]
        assert push_ids(client) == [results[0].json()["id"]]

    def test_same_endpoint_two_users_concurrently(self, client):
        results = self._together(
            client,
            [("alice", subscription_body(endpoint(1))), ("bob", subscription_body(endpoint(1)))],
        )
        assert sorted(r.status_code for r in results) == [201, 201]
        owners = [u for u in ("alice", "bob") if push_ids(client, u)]
        assert len(owners) == 1  # 브라우저 주소는 한 사용자에게만 (W-2)
