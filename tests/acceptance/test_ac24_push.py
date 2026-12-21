"""KAN-54 PR 7a·7b 인수 테스트 (QA): 웹 푸시 등록 API(7a)와 푸시 보내기(7b, 파일 아래쪽 장).

AC (docs/planning/01-requirements.md S24), 7a가 맡는 부분 (spec 17장 표 1행):
- AC24-1 (API): 브라우저가 등록된다. 잘못된 등록은 저장되지 않는다.
- AC24-4 (API): 끄면 그 등록이 지워진다. 다른 사용자의 등록은 보거나 지울 수 없다.
- AC24-5 (API: GET·POST): 서버에 푸시 키가 없으면 있음 여부가 거짓이고 등록은 409.
- AC24-6: 등록 5개인 사용자가 6번째를 등록하면 가장 오래된 등록이 지워진다.
"보내지 않음"(AC24-4), "메시지만"(AC24-5), 6번째 뒤 보내기(AC24-6)는 7b 몫이라 아래 7b 장에서
본다(7b: AC24-2, AC24-3, AC24-4 보내지 않음, AC24-5 메시지만, AC24-6 밀린 주소).

기대값은 docs/specs/KAN-54/spec.md 3.1·3.2(검사 표), 4.1~4.3·4.5(API 계약, 에러),
7.2·7.3(가짜·꺼진 어댑터), 12장(로그), 15장(AC 매핑), 18장 W-2·W-3·W-4·W-23과
docs/planning/01-policy.md 8장에서 가져온다.
쓰는 것: 공개 HTTP API, 하네스(`fake_push`, `FakePush(available=False)`, FixedClock,
`tests/push_keys.py`), PR 본문 "QA에 넘길 것"의 저장소 읽기(`uow.push_subscriptions.list`).
7b는 PR #64 "QA에 넘길 것"(`fake_push.sent`·`payloads()`·`gone`·`failing`, `container.reminders
.run_due()`)과 spec 5.4의 `ReminderService(uow_factory, clock, notifier)` 생성자.
애플리케이션 코드와 Dev의 테스트(`tests/api/test_push_api.py`, `tests/unit/test_push_*`,
`tests/unit/test_reminder_push.py`, `tests/unit/test_webpush.py`)는 읽지 않았다.
"""

from __future__ import annotations

import base64
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.push.fake import FakePush
from app.application.push_notifier import PushNotifier
from app.application.reminder_service import ReminderService
from app.config import Settings
from app.domain.models import ReminderState
from app.main import create_app
from tests.acceptance.helpers import create_conversation, h, parse_utc, send
from tests.push_keys import b64url, subscription_body, ua_keys

PUSH_MAX_PER_USER = 5  # POL-66, spec 3.1
FCM = "https://fcm.googleapis.com/fcm/send/"
ROUTE_DELETE = "/v1/push/subscriptions/{subscription_id}"  # spec 12장: 요청 로그 path는 라우트 경로


def endpoint(tag: str) -> str:
    return f"{FCM}{tag}"


def register(client: TestClient, url: str, user: str = "alice", keys=None):
    return client.post("/v1/push/subscriptions", json=subscription_body(url, keys), headers=h(user))


def status_of(client: TestClient, user: str = "alice") -> dict:
    resp = client.get("/v1/push", headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def sub_ids(client: TestClient, user: str = "alice") -> list[str]:
    return [s["id"] for s in status_of(client, user)["subscriptions"]]


def assert_error(resp, status: int, code: str) -> dict:
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"}, body
    assert body["error"]["code"] == code, body
    assert isinstance(body["error"]["message"], str) and body["error"]["message"], body
    return body["error"]


def assert_z(value: str) -> datetime:
    """POL-18: 시각은 UTC `Z`."""
    assert value.endswith("Z"), value
    return parse_utc(value.replace("Z", "+00:00"))


def stored(container, user: str):
    """PR 본문 "QA에 넘길 것": 저장소는 `uow.push_subscriptions`."""
    with container.uow_factory() as uow:
        return list(uow.push_subscriptions.list(user))


# ---------------------------------------------------------------- AC24-1 (API): 등록


def test_ac24_1_valid_subscription_is_registered(client, clock):
    """4.2 새 등록 201 `{"id", "created_at"}`. 4.1 GET에 그 하나. 응답에 주소·키가 없다(W-23)."""
    assert status_of(client)["subscriptions"] == []
    keys = ua_keys()
    url = endpoint("t-1")
    resp = register(client, url, keys=keys)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert set(body) == {"id", "created_at"}, body
    uuid.UUID(body["id"])  # 3.1 uuid4
    assert assert_z(body["created_at"]) == clock.now()

    st = status_of(client)
    assert st["available"] is True
    assert st["subscriptions"] == [{"id": body["id"], "created_at": body["created_at"]}]
    for text in (resp.text, client.get("/v1/push", headers=h()).text):
        for secret in (url, "t-1", keys.p256dh, keys.auth):
            assert secret not in text


def test_ac24_1_get_gives_vapid_public_key_when_available(client):
    """4.1: `public_key`는 base64url 65바이트(첫 바이트 0x04)."""
    key = status_of(client)["public_key"]
    assert isinstance(key, str) and "=" not in key
    raw = base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))
    assert len(raw) == 65 and raw[0] == 0x04


@pytest.mark.parametrize(
    "case",
    ["host_outside_list", "p256dh_64_bytes", "auth_15_bytes", "http_scheme"],
)
def test_ac24_1_spec_invalid_bodies_are_400_and_nothing_stored(client, container, case):
    """15장 AC24-1: 허용 목록 밖 호스트 / `p256dh` 64바이트 / `auth` 15바이트 / `http://` → 넷 다
    400 `INVALID_REQUEST`, 등록 0개."""
    body = subscription_body(endpoint("t-1"))
    if case == "host_outside_list":
        body["endpoint"] = "https://push.example.com/send/t-1"
    elif case == "p256dh_64_bytes":
        body["keys"]["p256dh"] = b64url(b"\x04" + b"\x01" * 63)
    elif case == "auth_15_bytes":
        body["keys"]["auth"] = b64url(b"\x02" * 15)
    else:
        body["endpoint"] = "http://fcm.googleapis.com/fcm/send/t-1"
    resp = client.post("/v1/push/subscriptions", json=body, headers=h())
    assert_error(resp, 400, "INVALID_REQUEST")
    assert status_of(client)["subscriptions"] == []
    assert stored(container, "alice") == []


ALLOWED = [
    "https://fcm.googleapis.com/fcm/send/abc",
    "https://updates.push.services.mozilla.com/wpush/v2/abc",
    "https://push.services.mozilla.com/abc",
    "https://web.push.apple.com/QAbc",
    "https://push.apple.com/abc",
    "https://wns2-par02p.notify.windows.com/w/?token=abc",  # 15장 단위 예
    "https://notify.windows.com/abc",
    "https://FCM.GoogleApis.COM/fcm/send/abc",  # 3.2-3 대소문자 무시
    "https://fcm.googleapis.com:443/fcm/send/abc",  # 3.2-2 포트 443
]


@pytest.mark.parametrize("url", ALLOWED)
def test_ac24_1_allowed_push_service_hosts_register(client, url):
    """3.2-3: 허용 목록 이름과 같거나 그 하위 이름. 포트는 없거나 443."""
    resp = register(client, url)
    assert resp.status_code == 201, resp.text
    assert len(sub_ids(client)) == 1


REJECTED = {
    # 3.2-3 허용 목록 (SSRF, W-1)
    "suffix_trick": "https://evil-fcm.googleapis.com.example/x",
    "allowed_name_as_label": "https://fcm.googleapis.com.evil.com/x",
    "not_dot_boundary": "https://notfcm.googleapis.com/x",
    "parent_of_allowed": "https://googleapis.com/x",
    "query_trick": "https://evil.com/?.fcm.googleapis.com",
    "percent_encoded_dots": "https://fcm%2egoogleapis%2ecom/x",
    "ipv4_loopback": "https://127.0.0.1/x",
    "ipv4_metadata": "https://169.254.169.254/latest/meta-data",
    "ipv4_private": "https://10.0.0.1/x",
    "ipv4_decimal": "https://2130706433/x",
    "ipv6_loopback": "https://[::1]/x",
    "localhost": "https://localhost/x",
    # 3.2-2 scheme·사용자 정보·포트·조각
    "http": "http://fcm.googleapis.com/x",
    "ftp": "ftp://fcm.googleapis.com/x",
    "wss": "wss://fcm.googleapis.com/x",
    "file": "file:///etc/passwd",
    "no_scheme": "fcm.googleapis.com/fcm/send/x",
    "scheme_relative": "//fcm.googleapis.com/x",
    "userinfo": "https://user@fcm.googleapis.com/x",
    "userinfo_password": "https://u:p@fcm.googleapis.com/x",
    "userinfo_redirect": "https://fcm.googleapis.com@evil.com/x",
    "backslash_userinfo": "https://fcm.googleapis.com\\@evil.com/x",
    "port_8443": "https://fcm.googleapis.com:8443/x",
    "port_80": "https://fcm.googleapis.com:80/x",
    "port_zero": "https://fcm.googleapis.com:0/x",
    "fragment": "https://fcm.googleapis.com/x#frag",
    "empty_fragment": "https://fcm.googleapis.com/x#",
    "fragment_host_trick": "https://evil.com#@fcm.googleapis.com/x",
    "no_host": "https:///fcm/send/x",
    # urlsplit이 ValueError를 내는 꼴: 500이 아니라 400이어야 한다
    "port_out_of_range": "https://fcm.googleapis.com:99999/x",
    "port_not_number": "https://fcm.googleapis.com:abc/x",
    "bad_ipv6_bracket": "https://[fcm.googleapis.com/x",
    "stray_bracket": "https://fcm.googleapis.com]/x",
    "nfkc_userinfo_trick": "https://evil.com\uff03@fcm.googleapis.com/x",
    "nfkc_fullwidth_at": "https://evil.com\uff20fcm.googleapis.com/x",
    "unicode_dot_host": "https://fcm.googleapis.com\u3002evil.com/x",
    "homograph_host": "https://fcm.googleapis.c\u03bfm/x",
    # 3.2-1 문자열, 공백, 길이 (+ Dev 보수적 해석: 안쪽 공백·제어 문자)
    "empty": "",
    "leading_space": " https://fcm.googleapis.com/x",
    "trailing_space": "https://fcm.googleapis.com/x ",
    "trailing_newline": "https://fcm.googleapis.com/x\n",
    "inner_tab": "https://fcm.goo\tgleapis.com/x",
    "inner_newline_host": "https://fcm.googleapis.com\n.evil.com/x",
    "inner_cr": "https://fcm.googleapis.com/x\ry",
    "inner_nul": "https://fcm.googleapis.com/x\x00y",
    "inner_space": "https://fcm.googleapis.com/x y",
    "too_long": FCM + "a" * (2049 - len(FCM)),
}


@pytest.mark.parametrize("url", REJECTED.values(), ids=REJECTED.keys())
def test_ac24_1_bad_endpoint_is_400_without_echo_and_not_stored(client, container, url):
    """3.2: 처음 걸린 곳에서 400 `INVALID_REQUEST`, 메시지는 값을 되풀이하지 않는다. 저장 없음."""
    if url == REJECTED["too_long"]:
        assert len(url) == 2049
    resp = register(client, url)
    err = assert_error(resp, 400, "INVALID_REQUEST")
    if url.strip():
        assert url.strip() not in err["message"]
    for part in ("evil", "127.0.0.1", "169.254", "localhost", "2130706433", "passwd"):
        assert part not in err["message"]
    assert status_of(client)["subscriptions"] == []
    assert stored(container, "alice") == []


def test_ac24_1_endpoint_of_2048_chars_is_accepted(client):
    """3.2-1 경계: 2,048자는 된다(2,049자는 위에서 400)."""
    url = FCM + "a" * (2048 - len(FCM))
    assert len(url) == 2048
    assert register(client, url).status_code == 201


def _key_case(case: str) -> dict:
    body = subscription_body(endpoint("k"))
    keys = body["keys"]
    good = base64.urlsafe_b64decode(keys["p256dh"] + "=")
    if case == "p256dh_not_uncompressed":
        keys["p256dh"] = b64url(b"\x02" + good[1:])
    elif case == "p256dh_66_bytes":
        keys["p256dh"] = b64url(good + b"\x00")
    elif case == "p256dh_not_base64url":
        keys["p256dh"] = keys["p256dh"][:-3] + "!!!"
    elif case == "p256dh_empty":
        keys["p256dh"] = ""
    elif case == "auth_17_bytes":
        keys["auth"] = b64url(b"\x05" * 17)
    elif case == "auth_not_base64url":
        keys["auth"] = "***" + keys["auth"][3:]
    elif case == "auth_empty":
        keys["auth"] = ""
    return body


@pytest.mark.parametrize(
    "case",
    [
        "p256dh_not_uncompressed",
        "p256dh_66_bytes",
        "p256dh_not_base64url",
        "p256dh_empty",
        "auth_17_bytes",
        "auth_not_base64url",
        "auth_empty",
    ],
)
def test_ac24_1_bad_keys_are_400_and_not_stored(client, container, case):
    """3.2-4·5: p256dh는 풀면 65바이트 0x04…, auth는 16바이트. 메시지에 키 값이 없다."""
    body = _key_case(case)
    resp = client.post("/v1/push/subscriptions", json=body, headers=h())
    err = assert_error(resp, 400, "INVALID_REQUEST")
    for value in body["keys"].values():
        if len(value) > 3:
            assert value not in err["message"]
    assert stored(container, "alice") == []


def test_ac24_1_padded_base64url_keys_are_accepted(client):
    """3.2-4·5: 끝 `=`를 허용한다(브라우저마다 다를 수 있음)."""
    keys = ua_keys()
    body = subscription_body(endpoint("pad"), keys)
    body["keys"]["p256dh"] = keys.p256dh + "=" * (-len(keys.p256dh) % 4)
    body["keys"]["auth"] = keys.auth + "=" * (-len(keys.auth) % 4)
    assert "=" in body["keys"]["p256dh"] + body["keys"]["auth"]
    resp = client.post("/v1/push/subscriptions", json=body, headers=h())
    assert resp.status_code == 201, resp.text


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b.pop("endpoint"),
        lambda b: b.update(endpoint=123),
        lambda b: b.update(endpoint=None),
        lambda b: b.pop("keys"),
        lambda b: b.update(keys=None),
        lambda b: b["keys"].pop("p256dh"),
        lambda b: b["keys"].pop("auth"),
        lambda b: b["keys"].update(auth=16),
    ],
    ids=[
        "no_endpoint",
        "endpoint_int",
        "endpoint_null",
        "no_keys",
        "keys_null",
        "no_p256dh",
        "no_auth",
        "auth_int",
    ],
)
def test_ac24_1_malformed_body_is_400(client, container, mutate):
    """4.2 ①: 몸통 형식이 틀리면 기존 검증 오류 400 `INVALID_REQUEST`."""
    body = subscription_body(endpoint("m"))
    mutate(body)
    assert_error(
        client.post("/v1/push/subscriptions", json=body, headers=h()), 400, "INVALID_REQUEST"
    )
    assert stored(container, "alice") == []


def test_ac24_1_unknown_fields_are_ignored(client):
    """4장: 모르는 칸은 무시(브라우저의 `expirationTime` 등)."""
    body = subscription_body(endpoint("x"))
    body["expirationTime"] = 1_800_000_000_000
    body["extra"] = {"a": 1}
    body["keys"]["other"] = "z"
    assert client.post("/v1/push/subscriptions", json=body, headers=h()).status_code == 201


def test_ac24_1_same_endpoint_again_is_200_same_id_and_new_keys(client, container, clock):
    """4.2·W-3: 같은 사용자가 같은 주소를 다시 → 200 같은 `id`, `created_at` 그대로, 키만 새 값,
    등록 수 그대로."""
    url = endpoint("again")
    first = register(client, url)
    assert first.status_code == 201
    clock.advance(seconds=30)
    new_keys = ua_keys()
    second = register(client, url, keys=new_keys)
    assert second.status_code == 200, second.text
    assert second.json() == first.json()
    assert status_of(client)["subscriptions"] == [first.json()]
    (sub,) = stored(container, "alice")
    assert sub.p256dh == new_keys.p256dh and sub.auth == new_keys.auth
    # 세 번째도 200
    assert register(client, url, keys=new_keys).status_code == 200
    assert len(sub_ids(client)) == 1


def test_ac24_1_endpoint_taken_by_other_user_moves(client, clock):
    """4.2·W-2: 주소는 전체에서 하나. 다른 사용자가 같은 주소를 등록하면 원래 등록이
    지워지고 201."""
    url = endpoint("shared-browser")
    a = register(client, url, user="alice")
    assert a.status_code == 201
    clock.advance(seconds=1)
    b = register(client, url, user="bob")
    assert b.status_code == 201, b.text
    assert b.json()["id"] != a.json()["id"]
    assert sub_ids(client, "alice") == []
    assert sub_ids(client, "bob") == [b.json()["id"]]
    # alice는 옮겨 간 등록을 지울 수 없다
    assert_error(
        client.delete(f"/v1/push/subscriptions/{a.json()['id']}", headers=h("alice")),
        404,
        "PUSH_SUBSCRIPTION_NOT_FOUND",
    )
    assert_error(
        client.delete(f"/v1/push/subscriptions/{b.json()['id']}", headers=h("alice")),
        404,
        "PUSH_SUBSCRIPTION_NOT_FOUND",
    )
    assert sub_ids(client, "bob") == [b.json()["id"]]


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/v1/push"),
        ("post", "/v1/push/subscriptions"),
        ("delete", "/v1/push/subscriptions/00000000-0000-4000-8000-000000000000"),
    ],
)
def test_ac24_1_all_push_paths_need_user_header(client, container, method, path):
    """4장·POL-1: `X-User-Id`가 필요하다(401 `UNAUTHORIZED`)."""
    kwargs = {"json": subscription_body(endpoint("u"))} if method == "post" else {}
    resp = getattr(client, method)(path, **kwargs)
    assert_error(resp, 401, "UNAUTHORIZED")
    with container.uow_factory() as uow:
        assert list(uow.push_subscriptions.list("")) == []


# ---------------------------------------------------------------- AC24-4 (API): 끄기, 다른 사용자


def test_ac24_4_other_user_cannot_see_or_delete(client):
    """15장 AC24-4: bob DELETE alice id → 404 / bob GET 비어 있음 / alice DELETE 204 →
    목록 비어 있음."""
    alice_id = register(client, endpoint("alice-1"), user="alice").json()["id"]
    resp = client.delete(f"/v1/push/subscriptions/{alice_id}", headers=h("bob"))
    assert_error(resp, 404, "PUSH_SUBSCRIPTION_NOT_FOUND")
    assert sub_ids(client, "alice") == [alice_id]  # 지워지지 않았다
    assert status_of(client, "bob")["subscriptions"] == []
    assert alice_id not in client.get("/v1/push", headers=h("bob")).text

    resp = client.delete(f"/v1/push/subscriptions/{alice_id}", headers=h("alice"))
    assert resp.status_code == 204, resp.text
    assert resp.content == b""
    assert sub_ids(client, "alice") == []


def test_ac24_4_not_found_does_not_reveal_existence(client):
    """4.3: 없거나 다른 사용자의 것이면 같은 404 (존재를 알리지 않음, POL-2와 같은 방식)."""
    alice_id = register(client, endpoint("a"), user="alice").json()["id"]
    others = client.delete(f"/v1/push/subscriptions/{alice_id}", headers=h("bob"))
    missing = client.delete(f"/v1/push/subscriptions/{uuid.uuid4()}", headers=h("bob"))
    junk = client.delete("/v1/push/subscriptions/not-a-uuid", headers=h("bob"))
    for resp in (others, missing, junk):
        assert_error(resp, 404, "PUSH_SUBSCRIPTION_NOT_FOUND")
    assert others.json() == missing.json() == junk.json()


def test_ac24_4_delete_only_removes_that_one_and_twice_is_404(client, clock):
    """끄면 그 등록만 지워진다. 두 번째 끄기는 404(화면은 404를 성공으로 봄, 4.5)."""
    ids = []
    for i in range(3):
        ids.append(register(client, endpoint(f"d{i}")).json()["id"])
        clock.advance(seconds=1)
    bob_id = register(client, endpoint("bob"), user="bob").json()["id"]
    assert client.delete(f"/v1/push/subscriptions/{ids[1]}", headers=h()).status_code == 204
    assert sub_ids(client) == [ids[0], ids[2]]
    assert sub_ids(client, "bob") == [bob_id]
    assert_error(
        client.delete(f"/v1/push/subscriptions/{ids[1]}", headers=h()),
        404,
        "PUSH_SUBSCRIPTION_NOT_FOUND",
    )


def test_ac24_4_deleted_endpoint_can_register_again_as_new(client, clock):
    """끈 뒤 같은 브라우저로 다시 켜면 새 등록(201, 새 id, 새 created_at)."""
    url = endpoint("again-after-off")
    first = register(client, url).json()
    assert client.delete(f"/v1/push/subscriptions/{first['id']}", headers=h()).status_code == 204
    clock.advance(minutes=5)
    resp = register(client, url)
    assert resp.status_code == 201
    assert resp.json()["id"] != first["id"]
    assert assert_z(resp.json()["created_at"]) == clock.now()


# ---------------------------------------------------------------- AC24-5 (API): 키 없음


def _app(db_url: str, push: FakePush | None, clock):
    settings = Settings(_env_file=None, database_url=db_url, llm_provider="fake")
    kwargs = {} if push is None else {"push": push}
    return create_app(settings=settings, llm=FakeLlm(), clock=clock, **kwargs)


def test_ac24_5_no_keys_get_is_unavailable_and_post_is_409(clock, tmp_path):
    """15장 AC24-5: `FakePush(available=False)` → GET `available == false`, `public_key is None`
    / POST 409 `PUSH_UNAVAILABLE`, 저장 없음."""
    app = _app(f"sqlite:///{tmp_path}/a.db", FakePush(available=False), clock)
    with TestClient(app, raise_server_exceptions=False) as client:
        st = status_of(client)
        assert st == {"available": False, "public_key": None, "subscriptions": []}
        assert_error(register(client, endpoint("t-1")), 409, "PUSH_UNAVAILABLE")
        assert status_of(client)["subscriptions"] == []
        with app.state.container.uow_factory() as uow:
            assert list(uow.push_subscriptions.list("alice")) == []
    app.state.container.engine.dispose()


def test_ac24_5_unavailable_is_checked_before_address_rules(clock, tmp_path):
    """4.2 처리 순서: ① 몸통 형식(400) → ② 키 없음(409) → ③ 3.2 검사(400)."""
    app = _app(f"sqlite:///{tmp_path}/a.db", FakePush(available=False), clock)
    with TestClient(app, raise_server_exceptions=False) as client:
        bad_host = subscription_body("https://push.example.com/x")
        assert_error(
            client.post("/v1/push/subscriptions", json=bad_host, headers=h()),
            409,
            "PUSH_UNAVAILABLE",
        )
        no_keys = {"endpoint": endpoint("x")}
        assert_error(
            client.post("/v1/push/subscriptions", json=no_keys, headers=h()),
            400,
            "INVALID_REQUEST",
        )
    app.state.container.engine.dispose()


def test_ac24_5_default_app_without_push_is_disabled(clock, tmp_path):
    """7.3: `push`를 넘기지 않으면 `DisabledPush`(키 없음과 같음, 7b 전 운영 기본)."""
    app = _app(f"sqlite:///{tmp_path}/a.db", None, clock)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert status_of(client) == {"available": False, "public_key": None, "subscriptions": []}
        assert_error(register(client, endpoint("t")), 409, "PUSH_UNAVAILABLE")
    app.state.container.engine.dispose()


def test_ac24_5_existing_registrations_are_listed_and_deletable_without_keys(clock, tmp_path):
    """4.1 "`available`이 false여도 남은 등록을 보여준다", 4.3·W-4 "`available`이 거짓이어도 지울
    수 있다". 키가 있을 때 등록한 DB를 키 없는 서버로 다시 연다."""
    db_url = f"sqlite:///{tmp_path}/a.db"
    on = _app(db_url, FakePush(), clock)
    with TestClient(on, raise_server_exceptions=False) as client:
        a1 = register(client, endpoint("a1")).json()
        clock.advance(seconds=1)
        a2 = register(client, endpoint("a2")).json()
        b1 = register(client, endpoint("b1"), user="bob").json()
    on.state.container.engine.dispose()

    off = _app(db_url, FakePush(available=False), clock)
    with TestClient(off, raise_server_exceptions=False) as client:
        st = status_of(client)
        assert st["available"] is False and st["public_key"] is None
        assert st["subscriptions"] == [a1, a2]
        # 다른 사용자 것은 키가 없어도 404
        assert_error(
            client.delete(f"/v1/push/subscriptions/{b1['id']}", headers=h()),
            404,
            "PUSH_SUBSCRIPTION_NOT_FOUND",
        )
        resp = client.delete(f"/v1/push/subscriptions/{a1['id']}", headers=h())
        assert resp.status_code == 204, resp.text
        assert status_of(client)["subscriptions"] == [a2]
        assert status_of(client, "bob")["subscriptions"] == [b1]
        # 같은 주소 다시 등록도 409 (키 없음이 먼저)
        assert_error(register(client, endpoint("a2")), 409, "PUSH_UNAVAILABLE")
    off.state.container.engine.dispose()


def test_ac24_5_new_error_codes_are_in_policy_table():
    """4.5·DS-7: 정책서 8장에 두 새 코드(409·404), 화면 문구 칸은 `(`로 시작."""
    policy = Path(__file__).resolve().parents[2] / "docs/planning/01-policy.md"
    rows = {}
    for line in policy.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0].strip("`") in {
            "PUSH_UNAVAILABLE",
            "PUSH_SUBSCRIPTION_NOT_FOUND",
        }:
            rows[cells[0].strip("`")] = cells
    assert rows["PUSH_UNAVAILABLE"][1] == "409"
    assert rows["PUSH_SUBSCRIPTION_NOT_FOUND"][1] == "404"
    assert all(r[3].startswith("(") for r in rows.values())


# ---------------------------------------------------------------- AC24-6: 6번째


def _five(client, clock, user: str = "alice", prefix: str = "e") -> list[dict]:
    subs = []
    for i in range(PUSH_MAX_PER_USER):
        resp = register(client, endpoint(f"{prefix}{i}"), user=user)
        assert resp.status_code == 201, resp.text
        subs.append(resp.json())
        clock.advance(seconds=1)  # 15장: 사이마다 1초
    return subs


def test_ac24_6_sixth_registration_drops_the_oldest(client, container, clock):
    """15장 AC24-6: 6번째 POST 201, 목록 5개, 처음 것 없음, 6번째 있음(`created_at` 오름차순)."""
    subs = _five(client, clock)
    assert status_of(client)["subscriptions"] == subs
    sixth = register(client, endpoint("e5"))
    assert sixth.status_code == 201, sixth.text
    assert set(sixth.json()) == {"id", "created_at"}  # 지운 것을 알리지 않는다(4.2)
    listed = status_of(client)["subscriptions"]
    assert listed == subs[1:] + [sixth.json()]
    assert [s.endpoint for s in stored(container, "alice")] == [
        endpoint(f"e{i}") for i in range(1, 6)
    ]
    # 밀려난 것은 지울 수도 없다
    assert_error(
        client.delete(f"/v1/push/subscriptions/{subs[0]['id']}", headers=h()),
        404,
        "PUSH_SUBSCRIPTION_NOT_FOUND",
    )


def test_ac24_6_seventh_drops_the_next_oldest(client, clock):
    subs = _five(client, clock)
    sixth = register(client, endpoint("e5")).json()
    clock.advance(seconds=1)
    seventh = register(client, endpoint("e6")).json()
    assert status_of(client)["subscriptions"] == subs[2:] + [sixth, seventh]


def test_ac24_6_same_endpoint_at_five_does_not_evict(client, clock):
    """5개일 때 이미 있는 주소를 다시 등록하면(W-3) 200이고 아무것도 지우지 않는다. 그 등록은
    `created_at`이 그대로라 여전히 가장 오래된 것이다."""
    subs = _five(client, clock)
    again = register(client, endpoint("e0"))
    assert again.status_code == 200, again.text
    assert again.json() == subs[0]
    assert status_of(client)["subscriptions"] == subs
    sixth = register(client, endpoint("e5")).json()
    assert status_of(client)["subscriptions"] == subs[1:] + [sixth]


def test_ac24_6_limit_is_per_user(client, clock):
    """상한은 사용자당이다. alice의 6번째가 bob의 등록을 지우지 않는다."""
    bob = _five(client, clock, user="bob", prefix="b")
    alice = _five(client, clock, user="alice", prefix="a")
    sixth = register(client, endpoint("a5")).json()
    assert status_of(client, "bob")["subscriptions"] == bob
    assert status_of(client)["subscriptions"] == alice[1:] + [sixth]


def test_ac24_6_endpoint_moved_to_full_user_drops_their_oldest(client, clock):
    """W-2 + 3.1: bob(5개)이 alice의 주소를 가져가면 alice에서 지워지고 bob은 가장 오래된
    것을 잃는다."""
    alice = register(client, endpoint("shared"), user="alice").json()
    clock.advance(seconds=1)
    bob = _five(client, clock, user="bob", prefix="b")
    moved = register(client, endpoint("shared"), user="bob")
    assert moved.status_code == 201
    assert moved.json()["id"] != alice["id"]
    assert status_of(client)["subscriptions"] == []
    assert status_of(client, "bob")["subscriptions"] == bob[1:] + [moved.json()]


# ---------------------------------------------------------------- 로그 (12장, POL-17, W-23)


def test_ac24_push_paths_never_log_endpoint_or_keys(client, clock, caplog):
    """12장: 브라우저 주소와 키는 어느 수준에서도 남기지 않는다. 등록 몸통은 `content_length`로도
    남기지 않는다. 요청 로그의 path는 라우트 경로."""
    caplog.set_level(logging.DEBUG)
    keys = ua_keys()
    secret_token = "s3cr3t-endpoint-token-" + uuid.uuid4().hex
    url = endpoint(secret_token)
    other = endpoint("other-" + uuid.uuid4().hex)

    created = register(client, url, keys=keys)
    assert created.status_code == 201
    sid = created.json()["id"]
    assert register(client, url, keys=keys).status_code == 200  # 같은 주소 다시
    assert register(client, url, user="bob", keys=keys).status_code == 201  # 옮김 (W-2)
    assert register(client, url.replace("https", "http"), keys=keys).status_code == 400
    assert register(client, url + "#frag", keys=keys).status_code == 400
    bad = subscription_body(other, keys)
    bad["keys"]["auth"] = b64url(b"\x07" * 15)
    assert client.post("/v1/push/subscriptions", json=bad, headers=h()).status_code == 400
    clock.advance(seconds=1)
    for i in range(6):
        register(client, endpoint(f"{secret_token}-{i}"), keys=keys)
        clock.advance(seconds=1)
    assert client.get("/v1/push", headers=h()).status_code == 200
    assert client.delete(f"/v1/push/subscriptions/{sid}", headers=h()).status_code == 404
    bob_id = sub_ids(client, "bob")[0]
    assert client.delete(f"/v1/push/subscriptions/{bob_id}", headers=h("bob")).status_code == 204

    forbidden = [secret_token, keys.p256dh, keys.auth, "fcm.googleapis.com", "fcm/send", other]
    texts = [caplog.text]
    for r in caplog.records:
        texts.append(r.getMessage())
        texts.append(json.dumps(r.__dict__, default=str, ensure_ascii=False))
    blob = "\n".join(texts)
    for secret in forbidden:
        assert secret not in blob, secret

    # 요청 로그는 남는다(빠진 것이 아니라 거른 것). POST 줄에는 content_length가 없다.
    push_records = [r for r in caplog.records if "/v1/push" in r.getMessage()]
    assert push_records, "요청 로그가 없다"
    assert any(ROUTE_DELETE in r.getMessage() for r in push_records)
    for r in push_records:
        msg = r.getMessage()
        if "/v1/push/subscriptions" in msg and "POST" in msg:
            assert "content_length" not in msg, msg


# ---------------------------------------------------------------- 시계


def test_ac24_created_at_follows_injected_clock(client, clock):
    """10장: 모든 "지금"은 주입 시계(UTC)."""
    clock.set(datetime(2026, 12, 13, 23, 59, 59, tzinfo=UTC))
    body = register(client, endpoint("c")).json()
    assert assert_z(body["created_at"]) == datetime(2026, 12, 13, 23, 59, 59, tzinfo=UTC)
    clock.advance(days=1)
    assert status_of(client)["subscriptions"][0]["created_at"] == body["created_at"]


# ================================================================ PR 7b: 푸시 보내기
#
# AC (spec 17장 표 2행): AC24-2, AC24-3, AC24-4(끈 뒤 보내지 않음), AC24-5(키 없음은 메시지만),
# 그리고 7a가 7b로 넘긴 AC24-6 "6번째 뒤 지운 주소로 안 감"(15장 AC24-6 행).
# 기대값: spec 5.1(원칙), 5.2(보내기, PushRunResult), 5.3(푸시 글 표), 5.4(리마인더 연결),
# 7.2(FakePush 기록·gone·failing·payloads), 12장(로그), 15장, 18장 W-6·W-7.
# 하네스: CLAUDE.md "알림 있는 할 일 직접 넣기", "알림 보내기", "푸시 등록 (KAN-54 7a)"(보내기 7b),
# PR #64 본문 "QA에 넘길 것". 실제 어댑터(`WebPushSender`)는 `test_qa_ac24_push_sending.py`.

REMIND_KST = "2026-12-13T09:00:00+09:00"
REMIND_UTC = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
PUSH_TITLE = "AI 비서 알림"  # 5.3
PUSH_TITLE_LATE = "AI 비서 늦은 알림"  # 5.3
PAYLOAD_KEYS = {"v", "kind", "title", "body", "conversation_id", "tag"}  # 5.2


def seed_reminder(container, title: str, *, user: str = "alice", **rem) -> str:
    """CLAUDE.md "알림 있는 할 일 직접 넣기 (KAN-49)"."""
    rem = rem or {"remind_at": REMIND_KST}
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None, **rem)
        uow.commit()
    return todo.id


def todo_state(container, todo_id: str, user: str = "alice"):
    with container.uow_factory() as uow:
        return uow.todos.get(todo_id, user).reminder_state


def all_notices(client, user: str = "alice") -> list[dict]:
    """사용자의 모든 대화의 `role=notice` 메시지 (대화 id를 붙여서)."""
    resp = client.get("/v1/conversations", params={"limit": 100}, headers=h(user))
    assert resp.status_code == 200, resp.text
    out = []
    for conv in resp.json()["items"]:
        msgs = client.get(f"/v1/conversations/{conv['id']}/messages", headers=h(user))
        assert msgs.status_code == 200, msgs.text
        for m in msgs.json()["items"]:
            if m["role"] == "notice":
                out.append({**m, "conversation_id": conv["id"]})
    return out


def register_ok(client, url: str, clock, user: str = "alice") -> str:
    resp = register(client, url, user=user)
    assert resp.status_code == 201, resp.text
    clock.advance(seconds=1)  # 보내는 차례는 created_at (CLAUDE.md, I-15)
    return resp.json()["id"]


def fire(clock, container, at: datetime = REMIND_UTC + timedelta(seconds=5)):
    clock.set(at)
    return container.reminders.run_due()


def sent_endpoints(fake: FakePush) -> list[str]:
    return [s.endpoint for s in fake.sent]


# ---------------------------------------------------------------- AC24-2: 등록마다 하나, 제목만


def test_ac24_2_each_registered_browser_gets_one_push_with_title_only(
    client, container, clock, fake_push, fake_llm
):
    """15장 AC24-2: 대화에 notice "알림: 보고서 제출" 1개, `fake_push.sent` 2개(e1, e2 각 1),
    페이로드 칸 집합 6개, `body == "보고서 제출"`, `title == "AI 비서 알림"`, `conversation_id` =
    메시지의 대화, `ttl_s == 3600`(W-7 급함 high), `tag == reminder-{todo_id}`(5.3)."""
    create_conversation(client)
    e1, e2 = endpoint("e1"), endpoint("e2")
    register_ok(client, e1, clock)
    register_ok(client, e2, clock)
    todo_id = seed_reminder(container, "보고서 제출")
    llm_calls = len(fake_llm.calls)

    fire(clock, container)

    (notice,) = all_notices(client)
    assert notice["content"] == "알림: 보고서 제출"
    assert todo_state(container, todo_id) is ReminderState.SENT
    assert sent_endpoints(fake_push) == [e1, e2]
    for sent in fake_push.sent:
        assert (sent.ttl_s, sent.urgency) == (3600, "high")
    payloads = fake_push.payloads()
    assert len(payloads) == 2
    assert fake_push.payloads(endpoint=e1) == [payloads[0]]
    assert fake_push.payloads(endpoint=e2) == [payloads[1]]
    for p in payloads:
        assert set(p) == PAYLOAD_KEYS, p
        assert p == {
            "v": 1,
            "kind": "reminder",
            "title": PUSH_TITLE,
            "body": "보고서 제출",
            "conversation_id": notice["conversation_id"],
            "tag": f"reminder-{todo_id}",
        }
    assert len(fake_llm.calls) == llm_calls  # 푸시 글에 LLM 없음


def test_ac24_2_push_text_has_no_other_content(client, container, clock, fake_push, fake_llm):
    """AC24-2 "푸시 글에는 할 일 제목만", 5.3 "대화 내용, 메시지 본문, 받아쓰기, 다른 할 일 제목은
    넣지 않는다". 대화에 사적인 문장, 다른 할 일, 다른 사용자의 할 일이 있어도 페이로드 글자
    어디에도 없다."""
    conv = create_conversation(client)
    fake_llm.queue("네, 기억할게요.")
    assert send(client, conv, "내 비밀번호 힌트는 고양이 이름이야").status_code == 201
    register_ok(client, endpoint("only"), clock)
    seed_reminder(container, "다른 할 일 연차 신청", remind_at="2026-12-20T09:00:00+09:00")
    seed_reminder(container, "밥의 병원 예약", user="bob")
    seed_reminder(container, "보고서 제출")

    fire(clock, container)

    assert len(fake_push.sent) == 1
    (payload,) = fake_push.payloads()
    assert payload["body"] == "보고서 제출"
    raw = json.dumps(payload, ensure_ascii=False)
    for leaked in ("비밀번호", "고양이", "연차", "병원", "네, 기억할게요", "알림: 보고서 제출"):
        assert leaked not in raw, leaked


@pytest.mark.parametrize(
    "delay,title",
    [
        (timedelta(minutes=4, seconds=59), PUSH_TITLE),
        (timedelta(minutes=5), PUSH_TITLE_LATE),
        (timedelta(minutes=10), PUSH_TITLE_LATE),
    ],
    ids=["4m59s_normal", "5m_late", "10m_late"],
)
def test_ac24_2_late_reminder_has_late_title(client, container, clock, fake_push, delay, title):
    """15장 AC24-2 "늦은 알림(+10분)은 `title == "AI 비서 늦은 알림"`", 5.3 "늦은 알림, 5분 이상".
    본문은 할 일 제목 그대로, TTL·급함 그대로."""
    create_conversation(client)
    register_ok(client, endpoint("late"), clock)
    todo_id = seed_reminder(container, "보고서 제출")

    fire(clock, container, REMIND_UTC + delay)

    (notice,) = all_notices(client)
    (payload,) = fake_push.payloads()
    assert payload["title"] == title
    assert payload["body"] == "보고서 제출"
    assert payload["tag"] == f"reminder-{todo_id}"
    assert payload["conversation_id"] == notice["conversation_id"]
    (sent,) = fake_push.sent
    assert (sent.ttl_s, sent.urgency) == (3600, "high")


def test_ac24_2_only_the_owners_browsers_get_the_push(client, container, clock, fake_push):
    """AC24-2 "등록한 브라우저마다"는 그 사용자의 등록이다. alice의 알림은 bob의 브라우저로
    가지 않고, 각자의 알림은 각자에게 한 번씩."""
    create_conversation(client)
    create_conversation(client, user="bob")
    a1, a2, b1 = endpoint("a1"), endpoint("a2"), endpoint("b1")
    register_ok(client, a1, clock)
    register_ok(client, b1, clock, user="bob")
    register_ok(client, a2, clock)
    seed_reminder(container, "앨리스 보고서")
    seed_reminder(container, "밥 회의", user="bob")

    fire(clock, container)

    by_endpoint = {s.endpoint: [] for s in fake_push.sent}
    for s in fake_push.sent:
        by_endpoint[s.endpoint].append(s.message.body)
    assert by_endpoint == {a1: ["앨리스 보고서"], a2: ["앨리스 보고서"], b1: ["밥 회의"]}
    (bob_notice,) = all_notices(client, "bob")
    (bob_payload,) = fake_push.payloads(endpoint=b1)
    assert bob_payload["conversation_id"] == bob_notice["conversation_id"]


def test_ac24_2_endpoint_moved_to_other_user_pushes_only_to_new_owner(
    client, container, clock, fake_push
):
    """W-2(주소는 한 사용자에게만): 같은 브라우저를 bob이 켜면 alice의 알림은 그 브라우저로
    가지 않는다."""
    shared = endpoint("shared")
    register_ok(client, shared, clock)
    register_ok(client, shared, clock, user="bob")
    seed_reminder(container, "앨리스 보고서")

    fire(clock, container)

    assert len(all_notices(client)) == 1
    assert fake_push.sent == []


def test_ac24_2_two_reminders_in_one_run_push_each_once(client, container, clock, fake_push):
    """5.1-3·5.4: 확인 한 번에 알림 둘 → 등록마다 알림 하나씩 푸시, 다시 확인해도 더 없음(W-6)."""
    create_conversation(client)
    e1 = endpoint("e1")
    register_ok(client, e1, clock)
    t1 = seed_reminder(container, "보고서")
    t2 = seed_reminder(container, "회의 준비")

    fire(clock, container)
    container.reminders.run_due()
    clock.advance(minutes=30)
    container.reminders.run_due()

    assert len(all_notices(client)) == 2
    tags = sorted(p["tag"] for p in fake_push.payloads(endpoint=e1))
    assert tags == sorted([f"reminder-{t1}", f"reminder-{t2}"])
    assert sorted(p["body"] for p in fake_push.payloads()) == ["보고서", "회의 준비"]


def test_ac24_2_pushes_after_the_notice_is_committed(client, container, clock):
    """5.1-1·5.1-3: 푸시는 대화 안 알림 메시지를 커밋한 뒤, 확인 한 번의 모든 메시지를 남긴 뒤에
    보낸다. 보내는 순간 다른 세션(새 읽기 트랜잭션)에서 두 알림 메시지와 `SENT`가 보인다."""
    seen: list[tuple[int, set]] = []

    class Probe(FakePush):
        def send(self, target, message, ttl_s, urgency):
            with container.uow_factory() as uow:
                states = {uow.todos.get(t, "alice").reminder_state for t in todo_ids}
            seen.append((len(all_notices(client)), states))
            return super().send(target, message, ttl_s, urgency)

    probe = Probe()  # 포트만 바꾼다: 5.4 `ReminderService(uow_factory, clock, notifier)`

    create_conversation(client)
    register_ok(client, endpoint("p1"), clock)
    register_ok(client, endpoint("p2"), clock)
    todo_ids = [seed_reminder(container, "보고서"), seed_reminder(container, "회의")]
    service = ReminderService(
        container.uow_factory, clock, notifier=PushNotifier(container.uow_factory, probe)
    )
    clock.set(REMIND_UTC + timedelta(seconds=5))
    service.run_due()

    assert len(seen) == 4  # 등록 2 × 알림 2
    for count, states in seen:
        assert count == 2
        assert states == {ReminderState.SENT}


def test_ac24_2_no_push_for_missed_deferred_or_completed(client, container, clock, fake_push):
    """5.4: `missed`·`deferred`·`skipped`·`failed`는 푸시 없음. 놓침(24시간 넘음), 답하는 중
    미룸(그 뒤 보내지면 그때 한 번), 완료한 할 일은 푸시가 가지 않는다."""
    create_conversation(client)
    register_ok(client, endpoint("e"), clock)
    # 놓침: +24시간 1분
    seed_reminder(container, "놓친 일")
    fire(clock, container, REMIND_UTC + timedelta(hours=24, minutes=1))
    assert fake_push.sent == []

    # 미룸: 전송 표시가 있는 동안
    later = REMIND_UTC + timedelta(days=2)
    seed_reminder(container, "미룬 일", remind_at=later.isoformat())
    now = later + timedelta(seconds=5)
    with container.uow_factory(write=True) as uow:
        uow.send_leases.acquire("alice", "lease-a", now, now + timedelta(seconds=90))
        uow.commit()
    fire(clock, container, now)
    assert fake_push.sent == []
    fire(clock, container, now + timedelta(seconds=91))  # 표시가 끝난 뒤 한 번
    assert [p["body"] for p in fake_push.payloads()] == ["미룬 일"]


# ---------------------------------------------------------------- AC24-3: 만료 등록


def test_ac24_3_expired_registration_is_removed_and_others_still_get_it(
    client, container, clock, fake_push
):
    """15장 AC24-3: `gone = {e1}` → 메시지 1개 그대로, 알림 `SENT`, e2만 받음, `GET /v1/push` 등록
    1개(e1 지워짐). 다음 알림은 e2로만 간다."""
    create_conversation(client)
    e1, e2 = endpoint("e1"), endpoint("e2")
    register_ok(client, e1, clock)
    id2 = register_ok(client, e2, clock)
    todo_id = seed_reminder(container, "보고서 제출")
    fake_push.gone.add(e1)

    fire(clock, container)

    assert [n["content"] for n in all_notices(client)] == ["알림: 보고서 제출"]
    assert todo_state(container, todo_id) is ReminderState.SENT
    assert sent_endpoints(fake_push) == [e2]
    assert sub_ids(client) == [id2]
    assert [s.endpoint for s in stored(container, "alice")] == [e2]

    # 만료 표시를 거둬도 지운 등록으로는 다시 가지 않는다
    fake_push.gone.clear()
    seed_reminder(container, "두 번째", remind_in_minutes=10)
    clock.advance(minutes=10, seconds=5)
    container.reminders.run_due()
    assert sent_endpoints(fake_push) == [e2, e2]


def test_ac24_3_failed_push_keeps_registration_and_is_not_retried(
    client, container, clock, fake_push
):
    """15장 AC24-3 "`failing = {e2}`면 e2는 남음", W-6 "푸시 실패는 다시 보내지 않음". 메시지와
    알림 상태는 그대로(5.1-2)."""
    create_conversation(client)
    e1, e2 = endpoint("e1"), endpoint("e2")
    id1 = register_ok(client, e1, clock)
    id2 = register_ok(client, e2, clock)
    todo_id = seed_reminder(container, "보고서 제출")
    fake_push.failing.add(e2)

    fire(clock, container)

    assert len(all_notices(client)) == 1
    assert todo_state(container, todo_id) is ReminderState.SENT
    assert sent_endpoints(fake_push) == [e1]
    assert sub_ids(client) == [id1, id2]

    fake_push.failing.clear()
    for _ in range(2):
        clock.advance(minutes=1)
        container.reminders.run_due()
    assert sent_endpoints(fake_push) == [e1]  # 다시 보내지 않음
    assert len(all_notices(client)) == 1


def test_ac24_3_all_registrations_expired_message_still_stays(client, container, clock, fake_push):
    """AC24-3 "대화 알림 메시지는 그대로": 등록이 모두 만료여도 메시지·상태는 남고 등록은 모두
    지워진다. 그 뒤 알림도 대화 안으로만."""
    create_conversation(client)
    for tag in ("g1", "g2"):
        register_ok(client, endpoint(tag), clock)
        fake_push.gone.add(endpoint(tag))
    todo_id = seed_reminder(container, "보고서 제출")

    fire(clock, container)

    assert len(all_notices(client)) == 1
    assert todo_state(container, todo_id) is ReminderState.SENT
    assert sub_ids(client) == []
    assert fake_push.sent == []


def test_ac24_3_push_logs_have_ids_and_counts_only(client, container, clock, fake_push, caplog):
    """12장: `push subscription removed subscription=<id> reason=gone`(INFO),
    `push run sent=<n> gone=<n> failed=<n> dropped=<n>`(INFO, 하나라도 0이 아닐 때). 주소, 키,
    페이로드, 할 일 제목은 어느 수준에도 없다(POL-17)."""
    caplog.set_level(logging.DEBUG)
    create_conversation(client)
    token = "tok-" + uuid.uuid4().hex
    keys = ua_keys()
    ok, gone, bad = endpoint(f"{token}-ok"), endpoint(f"{token}-gone"), endpoint(f"{token}-bad")
    for url in (ok, gone, bad):
        assert register(client, url, keys=keys).status_code == 201
        clock.advance(seconds=1)
    gone_id = [s.id for s in stored(container, "alice") if s.endpoint == gone][0]
    fake_push.gone.add(gone)
    fake_push.failing.add(bad)
    conv_secret = "사적인-대화-" + uuid.uuid4().hex[:6]
    seed_reminder(container, conv_secret)

    fire(clock, container)

    msgs = [r.getMessage() for r in caplog.records]
    assert f"push subscription removed subscription={gone_id} reason=gone" in msgs
    # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 요약 줄 끝에 skipped 칸
    assert "push run sent=1 gone=1 failed=1 dropped=0 skipped=0" in msgs
    removed = [r for r in caplog.records if r.getMessage().startswith("push subscription removed")]
    assert all(r.levelno == logging.INFO for r in removed)
    blob = "\n".join(
        [caplog.text]
        + [json.dumps(r.__dict__, default=str, ensure_ascii=False) for r in caplog.records]
    )
    for secret in (token, "fcm.googleapis.com", keys.p256dh, keys.auth, conv_secret, "reminder-"):
        assert secret not in blob, secret


def test_ac24_3_no_push_run_log_when_nothing_to_push(client, container, clock, caplog):
    """12장 `push run …`은 하나라도 0이 아닐 때만. 등록 없는 사용자의 알림은 그 줄이 없다."""
    caplog.set_level(logging.DEBUG)
    create_conversation(client)
    seed_reminder(container, "보고서")
    fire(clock, container)
    assert len(all_notices(client)) == 1
    assert not [r for r in caplog.records if r.getMessage().startswith("push run")]


# ---------------------------------------------------------------- AC24-4: 끈 뒤 보내지 않음


def test_ac24_4_after_turning_off_that_browser_gets_no_push(client, container, clock, fake_push):
    """AC24-4 "그 등록이 지워지고 이후 그 브라우저로 푸시가 가지 않는다". 다른 브라우저는 받는다."""
    create_conversation(client)
    e1, e2 = endpoint("e1"), endpoint("e2")
    id1 = register_ok(client, e1, clock)
    register_ok(client, e2, clock)
    assert client.delete(f"/v1/push/subscriptions/{id1}", headers=h()).status_code == 204
    seed_reminder(container, "보고서 제출")

    fire(clock, container)

    assert len(all_notices(client)) == 1
    assert sent_endpoints(fake_push) == [e2]


def test_ac24_4_all_turned_off_no_push_message_stays(client, container, clock, fake_push):
    """15장 AC24-4 "알림 보내기 → `fake_push.sent` 0개, 메시지는 남음". bob이 alice의 등록을
    지우려 한 것(404)은 alice의 푸시를 막지 않는다."""
    create_conversation(client)
    sid = register_ok(client, endpoint("only"), clock)
    resp = client.delete(f"/v1/push/subscriptions/{sid}", headers=h("bob"))
    assert_error(resp, 404, "PUSH_SUBSCRIPTION_NOT_FOUND")
    assert status_of(client, "bob")["subscriptions"] == []
    assert client.delete(f"/v1/push/subscriptions/{sid}", headers=h()).status_code == 204
    todo_id = seed_reminder(container, "보고서 제출")

    fire(clock, container)

    assert [n["content"] for n in all_notices(client)] == ["알림: 보고서 제출"]
    assert todo_state(container, todo_id) is ReminderState.SENT
    assert fake_push.sent == []


def test_ac24_4_other_users_failed_delete_does_not_stop_owner_push(
    client, container, clock, fake_push
):
    """AC24-4 "다른 사용자의 등록은 … 지울 수 없다": bob의 DELETE(404) 뒤에도 alice 브라우저로
    간다."""
    create_conversation(client)
    url = endpoint("alice-browser")
    sid = register_ok(client, url, clock)
    assert client.delete(f"/v1/push/subscriptions/{sid}", headers=h("bob")).status_code == 404
    seed_reminder(container, "보고서 제출")
    fire(clock, container)
    assert sent_endpoints(fake_push) == [url]


# ---------------------------------------------------------------- AC24-5: 키 없음은 메시지만


def test_ac24_5_without_keys_reminder_is_message_only(clock, tmp_path):
    """15장 AC24-5 "알림 보내기 → 메시지만, `sent` 0개": `FakePush(available=False)`."""
    fake = FakePush(available=False)
    app = _app(f"sqlite:///{tmp_path}/a.db", fake, clock)
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        create_conversation(client)
        todo_id = seed_reminder(container, "보고서 제출")
        result = fire(clock, container)
        assert [n["content"] for n in all_notices(client)] == ["알림: 보고서 제출"]
        assert todo_state(container, todo_id) is ReminderState.SENT
        assert result.sent == 1
    assert fake.sent == []
    container.engine.dispose()


def test_ac24_5_keys_removed_leftover_registrations_get_nothing(clock, tmp_path, caplog):
    """5.2-0 "`port.available`이 거짓이면 끝": 키가 있을 때 등록한 DB를 키 없는 서버로 열고 알림을
    보내면 메시지만 남고, 푸시는 시도하지 않으며 남은 등록도 지우지 않는다(4.1 남은 등록 보임)."""
    db_url = f"sqlite:///{tmp_path}/a.db"
    on = _app(db_url, FakePush(), clock)
    with TestClient(on, raise_server_exceptions=False) as client:
        create_conversation(client)
        ids = [register_ok(client, endpoint(t), clock) for t in ("l1", "l2")]
    on.state.container.engine.dispose()

    caplog.set_level(logging.DEBUG)
    off_push = FakePush(available=False)
    off = _app(db_url, off_push, clock)
    with TestClient(off, raise_server_exceptions=False) as client:
        seed_reminder(off.state.container, "보고서 제출")
        fire(clock, off.state.container)
        assert [n["content"] for n in all_notices(client)] == ["알림: 보고서 제출"]
        assert sub_ids(client) == ids
    assert off_push.sent == []
    assert not [r for r in caplog.records if r.getMessage().startswith("push run")]
    off.state.container.engine.dispose()


def test_ac24_5_default_app_without_keys_reminder_is_message_only(clock, tmp_path):
    """7.3·11장: `push`를 넘기지 않고 `WEB_PUSH_*`도 없으면 `DisabledPush`. 리마인더는 대화 안
    알림으로만 온다."""
    app = _app(f"sqlite:///{tmp_path}/a.db", None, clock)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert status_of(client)["available"] is False
        create_conversation(client)
        seed_reminder(app.state.container, "보고서 제출")
        fire(clock, app.state.container)
        assert [n["content"] for n in all_notices(client)] == ["알림: 보고서 제출"]
    app.state.container.engine.dispose()


# ---------------------------------------------------------------- AC24-6 (7b 몫): 밀린 주소


def test_ac24_6_evicted_endpoint_gets_no_push(client, container, clock, fake_push):
    """15장 AC24-6 "6번째 뒤 알림을 보내면 지워진 주소로는 안 감"(7a QA가 7b로 넘김)."""
    create_conversation(client)
    urls = [endpoint(f"s{i}") for i in range(PUSH_MAX_PER_USER + 1)]
    for url in urls:
        register_ok(client, url, clock)
    seed_reminder(container, "보고서 제출")

    fire(clock, container)

    assert sent_endpoints(fake_push) == urls[1:]
