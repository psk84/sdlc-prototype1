"""KAN-54 PR 7b QA 인수 테스트: 실제 어댑터(`WebPushSender`)로 끝까지 보내기, 설정·시작 로그,
키 스크립트, 경합, 운영 환경 점검(spec 14장).

AC24-2·AC24-3을 `FakePush` 대신 실제 어댑터로 한 번 더 본다. 푸시 서비스로는 아무 요청도
보내지 않는다: spec 7.4의 시험용 `transport`(`Callable[[url, headers, body, timeout], status]`)를
넣고, 리다이렉트 검사만 127.0.0.1 임시 HTTP 서버를 쓴다. VAPID 키와 브라우저 쪽 키는 모두
테스트 실행 때 만든다(Q-39). 푸시 글은 테스트가 RFC 8291대로 직접 풀어(브라우저가 하는 일) 본다.

기대값: spec 5.1·5.2(W-6·W-8)·5.3, 7.1(`PushOutcome`), 7.4(키 검사 표, VAPID 헤더, 암호화, 보내기,
응답 대응, 리다이렉트), 7.6(키 스크립트), 9.4 마지막 행(리마인더 확인 둘), 11장(환경 변수),
12장(로그), 14장(운영 환경). 공개 인터페이스: HTTP API, `create_app(settings=..., push=...)`,
`Settings`의 `web_push_*` 칸(11장 변수), spec 7.4의 `WebPushSender(private_key, public_key,
subject, timeout_s, transport, wall_clock)`·`PushTarget`·`PushMessage`(7.1, 5.2),
spec 5.2·5.4의 `PushNotifier(uow_factory, port, monotonic)`·`ReminderService(..., notifier)`,
CLAUDE.md의 `container.push_notifier`. 생성자 인자 이름은 `inspect.signature`로만 확인했고
애플리케이션 코드와 Dev 테스트는 읽지 않았다.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import uuid
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.push.fake import FakePush
from app.adapters.outbound.push.webpush import WebPushSender
from app.application.ports import PushMessage, PushOutcome, PushTarget
from app.application.push_notifier import PushNotifier, PushRunResult
from app.application.reminder_service import ReminderService
from app.config import Settings
from app.main import create_app
from tests.acceptance.helpers import create_conversation, h
from tests.push_keys import UaKeys, b64url, subscription_body, ua_keys

REPO = Path(__file__).resolve().parents[2]
REMIND_KST = "2026-12-13T09:00:00+09:00"
REMIND_UTC = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
WALL = 1_800_000_000.0  # VAPID exp용 벽시계 (10장: 주입 가능)
SUBJECT = "mailto:qa-push@example.invalid"
FCM = "https://fcm.googleapis.com/fcm/send/"
ENV_NAMES = ("WEB_PUSH_VAPID_PUBLIC_KEY", "WEB_PUSH_VAPID_PRIVATE_KEY", "WEB_PUSH_SUBJECT")


# ---------------------------------------------------------------- 도우미


def b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def vapid_pair() -> tuple[str, str, ec.EllipticCurvePrivateKey]:
    """실행 때 만든 VAPID 키 (public b64url 65바이트, private b64url 32바이트)."""
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    private = key.private_numbers().private_value.to_bytes(32, "big")
    return b64url(public), b64url(private), key


def decrypt(body: bytes, ua: UaKeys) -> bytes:
    """RFC 8291 + RFC 8188 aes128gcm 풀기 (브라우저 쪽). spec 7.4의 식을 거꾸로."""
    salt, rs, idlen = body[:16], int.from_bytes(body[16:20], "big"), body[20]
    as_public = body[21 : 21 + idlen]
    ciphertext = body[21 + idlen :]
    assert rs == 4096 and idlen == 65 and as_public[0] == 0x04
    ua_public = b64d(ua.p256dh)
    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public)
    ecdh_secret = ua.private_key.exchange(ec.ECDH(), peer)

    def mac(key: bytes, data: bytes) -> bytes:
        return hmac.new(key, data, hashlib.sha256).digest()

    prk_key = mac(ua.auth_secret, ecdh_secret)
    ikm = mac(prk_key, b"WebPush: info\x00" + ua_public + as_public + b"\x01")
    prk = mac(salt, ikm)
    cek = mac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = mac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    plain = AESGCM(cek).decrypt(nonce, ciphertext, None)
    plain = plain.rstrip(b"\x00")
    assert plain.endswith(b"\x02"), "마지막 레코드 구분 바이트 0x02"
    return plain[:-1]


def verify_vapid(auth_header: str, public_b64: str) -> dict:
    """RFC 8292: `vapid t=<JWT>, k=<공개 키>`. 서명을 공개 키로 검증하고 내용을 돌려준다."""
    m = re.fullmatch(r"vapid t=([^,\s]+),\s*k=(\S+)", auth_header)
    assert m, auth_header
    token, k = m.groups()
    assert k == public_b64
    head_b64, claims_b64, sig_b64 = token.split(".")
    assert json.loads(b64d(head_b64)) == {"typ": "JWT", "alg": "ES256"}
    sig = b64d(sig_b64)
    assert len(sig) == 64  # r‖s
    der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64d(public_b64))
    pub.verify(der, f"{head_b64}.{claims_b64}".encode(), ec.ECDSA(hashes.SHA256()))
    return json.loads(b64d(claims_b64))


class Recorder:
    """spec 7.4 시험용 transport. 네트워크를 쓰지 않는다."""

    def __init__(self, responses: dict[str, object] | None = None, default: object = 201):
        self.calls: list[tuple[str, dict[str, str], bytes, float]] = []
        self.responses = responses or {}
        self.default = default
        self.lock = threading.Lock()

    def __call__(self, url: str, headers: dict[str, str], body: bytes, timeout: float) -> int:
        with self.lock:
            self.calls.append((url, dict(headers), body, timeout))
        result = self.responses.get(url, self.default)
        if isinstance(result, BaseException):
            raise result
        return int(result)


def lower_keys(headers: dict[str, str]) -> dict[str, str]:
    return {k.lower(): v for k, v in headers.items()}


def make_app(tmp_path, clock, push, name: str = "a.db"):
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path}/{name}", llm_provider="fake"
    )
    return create_app(settings=settings, llm=FakeLlm(), clock=clock, push=push)


def seed_reminder(container, title: str, user: str = "alice", **rem) -> str:
    rem = rem or {"remind_at": REMIND_KST}
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None, **rem)
        uow.commit()
    return todo.id


def register(client, url: str, keys: UaKeys, clock, user: str = "alice") -> str:
    resp = client.post("/v1/push/subscriptions", json=subscription_body(url, keys), headers=h(user))
    assert resp.status_code == 201, resp.text
    clock.advance(seconds=1)
    return resp.json()["id"]


def sub_ids(client, user: str = "alice") -> list[str]:
    resp = client.get("/v1/push", headers=h(user))
    assert resp.status_code == 200, resp.text
    return [s["id"] for s in resp.json()["subscriptions"]]


def notice_texts(client, user: str = "alice") -> list[str]:
    out = []
    convs = client.get("/v1/conversations", params={"limit": 100}, headers=h(user)).json()
    for conv in convs["items"]:
        msgs = client.get(f"/v1/conversations/{conv['id']}/messages", headers=h(user)).json()
        out += [m["content"] for m in msgs["items"] if m["role"] == "notice"]
    return out


def log_blob(caplog) -> str:
    return "\n".join(
        [caplog.text]
        + [json.dumps(r.__dict__, default=str, ensure_ascii=False) for r in caplog.records]
    )


@pytest.fixture
def vapid():
    return vapid_pair()


@pytest.fixture
def recorder():
    return Recorder()


@pytest.fixture
def real_app(tmp_path, clock, vapid, recorder):
    public, private, _ = vapid
    sender = WebPushSender(
        private_key=private,
        public_key=public,
        subject=SUBJECT,
        transport=recorder,
        wall_clock=lambda: WALL,
    )
    app = make_app(tmp_path, clock, sender)
    yield app
    app.state.container.engine.dispose()


@pytest.fixture
def real_client(real_app):
    with TestClient(real_app, raise_server_exceptions=False) as c:
        yield c


# ---------------------------------------------------------------- AC24-2 실제 어댑터: 선로 위의 글


def test_ac24_2_real_adapter_sends_encrypted_title_only_payload(
    real_app, real_client, recorder, clock, vapid
):
    """AC24-2를 실제 어댑터로: 등록마다 POST 한 번(5.2), 머리(7.4 보내기·W-7), VAPID JWT(RFC 8292,
    `aud`=scheme://host, `exp`=벽시계+12시간, `sub`), aes128gcm 몸통을 브라우저 키로 풀면 5.2의
    여섯 칸이고 `body`는 할 일 제목뿐(5.3)."""
    public, _, _ = vapid
    container = real_app.state.container
    assert real_client.get("/v1/push", headers=h()).json()["public_key"] == public
    create_conversation(real_client)
    k1, k2 = ua_keys(), ua_keys()
    e1, e2 = FCM + "wire-1", "https://updates.push.services.mozilla.com/wpush/v2/wire-2"
    register(real_client, e1, k1, clock)
    register(real_client, e2, k2, clock)
    todo_id = seed_reminder(container, "보고서 제출")
    clock.set(REMIND_UTC + timedelta(seconds=5))

    container.reminders.run_due()

    assert notice_texts(real_client) == ["알림: 보고서 제출"]
    assert [c[0] for c in recorder.calls] == [e1, e2]
    salts = set()
    for (url, headers, body, timeout), keys in zip(recorder.calls, (k1, k2), strict=True):
        hd = lower_keys(headers)
        assert hd["content-encoding"] == "aes128gcm"
        assert hd["content-type"] == "application/octet-stream"
        assert hd["ttl"] == "3600"
        assert hd["urgency"] == "high"
        assert timeout == 5  # WEB_PUSH_TIMEOUT_SECONDS 기본 5 (11장)
        claims = verify_vapid(hd["authorization"], public)
        host = url.split("/")[2]
        assert claims == {"aud": f"https://{host}", "exp": int(WALL) + 12 * 3600, "sub": SUBJECT}
        payload = json.loads(decrypt(body, keys).decode("utf-8"))
        conv_id = payload["conversation_id"]
        assert payload == {
            "v": 1,
            "kind": "reminder",
            "title": "AI 비서 알림",
            "body": "보고서 제출",
            "conversation_id": conv_id,
            "tag": f"reminder-{todo_id}",
        }
        salts.add(body[:16])
        assert "보고서".encode() not in body  # 평문 제목이 선로에 없음
    assert len(salts) == 2  # 보낼 때마다 새 salt (7.4)
    # 대화 id는 실제 알림 메시지의 대화
    convs = real_client.get("/v1/conversations", headers=h()).json()["items"]
    assert conv_id in {c["id"] for c in convs}


def test_ac24_2_real_adapter_wrong_key_cannot_read_payload(real_app, real_client, recorder, clock):
    """5.3 "푸시 글"은 그 브라우저 키로만 풀린다: 다른 브라우저 키로는 복호화가 실패한다."""
    create_conversation(real_client)
    keys = ua_keys()
    register(real_client, FCM + "only", keys, clock)
    seed_reminder(real_app.state.container, "보고서 제출")
    clock.set(REMIND_UTC + timedelta(seconds=5))
    real_app.state.container.reminders.run_due()
    (_, _, body, _) = recorder.calls[0]
    assert json.loads(decrypt(body, keys))["body"] == "보고서 제출"
    with pytest.raises(Exception):  # noqa: B017 - 어느 예외든 풀리면 안 된다
        decrypt(body, ua_keys())


# ---------------------------------------------------------------- AC24-3 실제 어댑터: 응답 대응


@pytest.mark.parametrize(
    "response,kept,reason",
    [
        (200, True, None),
        (201, True, None),
        (202, True, None),
        (404, False, None),
        (410, False, None),
        (400, True, "http_400"),
        (403, True, "http_403"),  # SQ-6: 지우지 않고 로그만
        (413, True, "http_413"),
        (429, True, "http_429"),
        (500, True, "http_500"),
        (503, True, "http_503"),
        (TimeoutError("timed out"), True, "timeout"),
        (urllib.error.URLError("unreachable"), True, "network"),
    ],
    ids=lambda v: str(v) if isinstance(v, int | bool) or v is None else type(v).__name__,
)
def test_ac24_3_real_adapter_outcome_table(tmp_path, clock, vapid, caplog, response, kept, reason):
    """7.4 응답 대응: 2xx → SENT, 404·410 → GONE(등록 지움, 12장 INFO 로그), 그 밖 HTTP 상태·시간
    초과·`URLError` → FAILED(남김, 12장 WARNING `push send failed subscription=<id> reason=…`).
    어떻게 끝나도 메시지와 알림 상태는 그대로(5.1-2), 다시 보내지 않는다(W-6).
    다른 등록은 받는다."""
    caplog.set_level(logging.DEBUG)
    public, private, _ = vapid
    token = "tok-" + uuid.uuid4().hex
    target, other = FCM + token, FCM + "other-" + token
    rec = Recorder({target: response})
    sender = WebPushSender(
        private_key=private, public_key=public, subject=SUBJECT, transport=rec, wall_clock=time.time
    )
    app = make_app(tmp_path, clock, sender)
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        create_conversation(client)
        keys = ua_keys()
        target_id = register(client, target, keys, clock)
        other_id = register(client, other, keys, clock)
        seed_reminder(container, "보고서 제출")
        clock.set(REMIND_UTC + timedelta(seconds=5))
        container.reminders.run_due()
        clock.advance(minutes=1)
        container.reminders.run_due()  # 다시 보내지 않음

        assert notice_texts(client) == ["알림: 보고서 제출"]
        assert [c[0] for c in rec.calls] == [target, other]
        assert sub_ids(client) == ([target_id, other_id] if kept else [other_id])
    app.state.container.engine.dispose()

    msgs = [(r.levelno, r.getMessage()) for r in caplog.records]
    removed = f"push subscription removed subscription={target_id} reason=gone"
    failed = f"push send failed subscription={target_id} reason={reason}"
    if kept and reason is None:
        # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 요약 줄 끝에 skipped 칸
        assert "push run sent=2 gone=0 failed=0 dropped=0 skipped=0" in [m for _, m in msgs]
    elif not kept:
        assert (logging.INFO, removed) in msgs
        # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 요약 줄 끝에 skipped 칸
        assert "push run sent=1 gone=1 failed=0 dropped=0 skipped=0" in [m for _, m in msgs]
    else:
        assert (logging.WARNING, failed) in msgs
        # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 요약 줄 끝에 skipped 칸
        assert "push run sent=1 gone=0 failed=1 dropped=0 skipped=0" in [m for _, m in msgs]
    blob = log_blob(caplog)
    for secret in (token, "fcm.googleapis.com", keys.p256dh, keys.auth, private, public):
        assert secret not in blob, secret
    assert "보고서 제출" not in blob


def test_ac24_3_transport_bug_is_failed_not_crash(tmp_path, clock, vapid, caplog):
    """5.2 "`port.send`가 예외를 내면 FAILED로 세고 다음 등록으로". 예상 밖 예외도 메시지·다른
    등록을 막지 않는다. 12장 `reason=error`."""
    caplog.set_level(logging.INFO)
    public, private, _ = vapid
    target, other = FCM + "bug", FCM + "fine"
    rec = Recorder({target: RuntimeError("boom")})
    sender = WebPushSender(private_key=private, public_key=public, subject=SUBJECT, transport=rec)
    app = make_app(tmp_path, clock, sender)
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        create_conversation(client)
        tid = register(client, target, ua_keys(), clock)
        oid = register(client, other, ua_keys(), clock)
        seed_reminder(container, "보고서 제출")
        clock.set(REMIND_UTC + timedelta(seconds=5))
        container.reminders.run_due()
        assert notice_texts(client) == ["알림: 보고서 제출"]
        assert [c[0] for c in rec.calls] == [target, other]
        assert sub_ids(client) == [tid, oid]
    app.state.container.engine.dispose()
    msgs = [r.getMessage() for r in caplog.records]
    assert f"push send failed subscription={tid} reason=error" in msgs
    # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 요약 줄 끝에 skipped 칸
    assert "push run sent=1 gone=0 failed=1 dropped=0 skipped=0" in msgs


# ---------------------------------------------------------------- 리다이렉트 (7.4, SSRF)


class _Handler(BaseHTTPRequestHandler):
    hits: list[str] = []

    def do_POST(self):  # noqa: N802
        type(self).hits.append(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        if self.path.startswith("/redirect-"):
            self.send_response(int(self.path.split("-")[1]))
            self.send_header("Location", "/landed")
            self.end_headers()
            return
        code = int(self.path.strip("/").split("-")[-1]) if self.path != "/landed" else 201
        self.send_response(code)
        self.end_headers()

    def log_message(self, *args):  # 서버 접근 로그를 찍지 않는다
        pass


@pytest.fixture
def local_server(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.delenv("http_proxy", raising=False)
    _Handler.hits = []
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
def test_ac24_3_default_transport_does_not_follow_redirects(local_server, vapid, code, monkeypatch):
    """7.4 "리다이렉트를 따르지 않는다(SSRF)": 기본 transport(urllib)로 127.0.0.1에 보내면 3xx는
    FAILED이고 `Location`으로 가지 않는다. 같은 서버의 201은 SENT, 410은 GONE(실제 urllib 경로)."""
    # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 전송 함수가 https 밖 scheme을 거절하므로 로컬 http 시험
    # 서버용으로 허용 scheme만 이 테스트 안에서 바꾼다. 리다이렉트 검사는 그대로다
    monkeypatch.setattr("app.adapters.outbound.push.webpush._SCHEME", "http")
    public, private, _ = vapid
    sender = WebPushSender(private_key=private, public_key=public, subject=SUBJECT, timeout_s=3)
    keys = ua_keys()
    msg = PushMessage("reminder", "AI 비서 알림", "보고서", "c-1", "reminder-t")

    def target(path: str) -> PushTarget:
        return PushTarget(str(uuid.uuid4()), local_server + path, keys.p256dh, keys.auth)

    assert sender.send(target("/ok-201"), msg, 60, "high") is PushOutcome.SENT
    assert sender.send(target("/gone-410"), msg, 60, "high") is PushOutcome.GONE
    assert sender.send(target(f"/redirect-{code}"), msg, 60, "high") is PushOutcome.FAILED
    assert _Handler.hits == ["/ok-201", "/gone-410", f"/redirect-{code}"]


# ---------------------------------------------------------------- 시간 예산 (W-8)


@pytest.mark.parametrize("spent,sent,dropped", [(30.0, 2, 1), (30.5, 1, 2)])
def test_ac24_3_budget_drops_remaining_pushes_but_keeps_messages(
    client, container, clock, spent, sent, dropped, caplog
):
    """5.2-2b·W-8: 확인 한 번의 푸시가 30초를 넘으면(`>`) 남은 것은 `dropped`로 세고 보내지 않는다.
    대화 알림은 남는다. 정확히 30초는 넘지 않음: 한 번에 30초면 둘째(30초 지남)까지 가고
    셋째(60초)는 버림. 30.5초면 둘째부터 버림."""
    caplog.set_level(logging.INFO)
    now = [100.0]

    class Slow(FakePush):
        def send(self, target, message, ttl_s, urgency):
            now[0] += spent
            return super().send(target, message, ttl_s, urgency)

    port = Slow()
    notifier = PushNotifier(container.uow_factory, port, monotonic=lambda: now[0])
    service = ReminderService(container.uow_factory, clock, notifier=notifier)
    create_conversation(client)
    for i in range(3):
        register(client, FCM + f"b{i}", ua_keys(), clock)
    seed_reminder(container, "보고서 제출")
    clock.set(REMIND_UTC + timedelta(seconds=5))

    service.run_due()

    assert notice_texts(client) == ["알림: 보고서 제출"]
    assert len(port.sent) == sent
    assert len(sub_ids(client)) == 3  # 버린 등록은 지우지 않는다
    msgs = [r.getMessage() for r in caplog.records]
    # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 요약 줄 끝에 skipped 칸
    assert f"push run sent={sent} gone=0 failed=0 dropped={dropped} skipped=0" in msgs


def test_ac24_3_push_notifier_result_counts(client, container, clock, fake_push):
    """5.2-3: `PushRunResult(sent, gone, failed, dropped)`. CLAUDE.md "보내기만 따로"."""
    from app.application.push_notifier import PushItem

    ok, gone, bad = FCM + "r-ok", FCM + "r-gone", FCM + "r-bad"
    for url in (ok, gone, bad):
        register(client, url, ua_keys(), clock)
    fake_push.gone.add(gone)
    fake_push.failing.add(bad)
    msg = PushMessage("reminder", "AI 비서 알림", "보고서", "c-1", "reminder-x")
    result = container.push_notifier.send([PushItem("alice", msg)])
    assert result == PushRunResult(sent=1, gone=1, failed=1, dropped=0)
    assert container.push_notifier.send([]) == PushRunResult()
    assert container.push_notifier.send([PushItem("nobody", msg)]) == PushRunResult()


# ---------------------------------------------------------------- 운영 환경: 트랜잭션·경합


def test_ac24_2_no_transaction_held_while_sending(db, clock):
    """14장 "푸시 동안 DB 트랜잭션을 쥐지 않음"(5.1-1): 보내는 도중 다른 요청의 쓰기(등록 끄기
    DELETE)가 바로 끝난다. 파일 SQLite·PostgreSQL."""
    probes: list[tuple[int, float]] = []
    holder: dict = {}

    class Probe(FakePush):
        def send(self, target, message, ttl_s, urgency):
            if not probes:
                started = time.monotonic()
                resp = holder["client"].delete(
                    f"/v1/push/subscriptions/{holder['bob']}", headers=h("bob")
                )
                probes.append((resp.status_code, time.monotonic() - started))
            return super().send(target, message, ttl_s, urgency)

    settings = Settings(_env_file=None, database_url=db, llm_provider="fake")
    app = create_app(settings=settings, llm=FakeLlm(), clock=clock, push=Probe())
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        holder["client"] = client
        create_conversation(client)
        register(client, FCM + "tx-a", ua_keys(), clock)
        holder["bob"] = register(client, FCM + "tx-b", ua_keys(), clock, user="bob")
        seed_reminder(container, "보고서 제출")
        clock.set(REMIND_UTC + timedelta(seconds=5))
        container.reminders.run_due()
        assert notice_texts(client) == ["알림: 보고서 제출"]
        assert sub_ids(client, "bob") == []
    container.engine.dispose()
    ((status, elapsed),) = probes
    assert status == 204
    assert elapsed < 1.5, elapsed


def test_ac24_2_two_reminder_runs_push_once(db, clock):
    """9.4 마지막 행 "리마인더 확인 둘: 푸시는 잡은 쪽만 보냄": `ReminderService` 둘(같은 팩토리,
    같은 notifier)이 `Barrier` 뒤 동시에 `run_due()` → 메시지 1개, 등록마다 푸시 1개."""
    fake = FakePush()
    settings = Settings(_env_file=None, database_url=db, llm_provider="fake")
    app = create_app(settings=settings, llm=FakeLlm(), clock=clock, push=fake)
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        create_conversation(client)
        e1, e2 = FCM + "cc-1", FCM + "cc-2"
        register(client, e1, ua_keys(), clock)
        register(client, e2, ua_keys(), clock)
        seed_reminder(container, "보고서 제출")
        clock.set(REMIND_UTC + timedelta(seconds=5))
        services = [
            ReminderService(container.uow_factory, clock, notifier=container.push_notifier)
            for _ in range(2)
        ]
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []

        def run(svc):
            try:
                barrier.wait()
                svc.run_due()
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=run, args=(s,)) for s in services]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert errors == []
        assert notice_texts(client) == ["알림: 보고서 제출"]
        assert sorted(s.endpoint for s in fake.sent) == [e1, e2]
    container.engine.dispose()


# ---------------------------------------------------------------- 설정·시작 (7.4 첫 표, 11장, 12장)


def _settings(tmp_path, **web_push) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/cfg.db",
        llm_provider="fake",
        **web_push,
    )


def _start(tmp_path, clock, caplog, **web_push):
    """`push`를 넘기지 않고 앱을 만든다(`build_push(settings)`). 시작 로그와 GET 결과를 돌려준다."""
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    app = create_app(settings=_settings(tmp_path, **web_push), llm=FakeLlm(), clock=clock)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/health").status_code == 200  # 어느 경우에도 앱은 뜬다 (W-5)
        status = client.get("/v1/push", headers=h()).json()
        post = client.post(
            "/v1/push/subscriptions", json=subscription_body(FCM + "cfg"), headers=h()
        )
    app.state.container.engine.dispose()
    push_logs = [(r.levelno, r.getMessage()) for r in caplog.records if r.name == "app.push"]
    return status, post, push_logs


def test_ac24_5_config_none_is_disabled_info(tmp_path, clock, caplog):
    """7.4 첫 표 1행: 셋 다 비어 있음 → `DisabledPush`, INFO `push disabled reason=not_configured`.
    빈 글자는 없음과 같다(11장)."""
    for kwargs in ({}, {"web_push_vapid_public_key": "", "web_push_vapid_private_key": "",
                        "web_push_subject": ""}):  # fmt: skip
        status, post, logs = _start(tmp_path, clock, caplog, **kwargs)
        assert status["available"] is False and status["public_key"] is None
        assert post.status_code == 409
        assert logs == [(logging.INFO, "push disabled reason=not_configured")]


@pytest.mark.parametrize(
    "present,missing",
    [
        (("public", "private"), {"WEB_PUSH_SUBJECT"}),
        (("public",), {"WEB_PUSH_VAPID_PRIVATE_KEY", "WEB_PUSH_SUBJECT"}),
        (("subject",), {"WEB_PUSH_VAPID_PUBLIC_KEY", "WEB_PUSH_VAPID_PRIVATE_KEY"}),
        (("private", "subject"), {"WEB_PUSH_VAPID_PUBLIC_KEY"}),
    ],
)
def test_ac24_5_config_partial_is_disabled_with_names_only(
    tmp_path, clock, caplog, vapid, present, missing
):
    """7.4 첫 표 2행: 일부만 → `DisabledPush`, WARNING `push disabled reason=missing_config
    missing=<빠진 이름,…>`. 값은 로그에 없다."""
    public, private, _ = vapid
    values = {"public": public, "private": private, "subject": SUBJECT}
    names = {
        "public": "web_push_vapid_public_key",
        "private": "web_push_vapid_private_key",
        "subject": "web_push_subject",
    }
    status, post, logs = _start(tmp_path, clock, caplog, **{names[p]: values[p] for p in present})
    assert status["available"] is False and post.status_code == 409
    ((level, msg),) = logs
    assert level == logging.WARNING
    m = re.fullmatch(r"push disabled reason=missing_config missing=(\S+)", msg)
    assert m, msg
    assert set(m.group(1).split(",")) == missing
    blob = log_blob(caplog)
    for value in (public, private, SUBJECT):
        assert value not in blob


def _bad_config(case: str, public: str, private: str) -> tuple[dict, set[str]]:
    other_public, other_private, _ = vapid_pair()
    raw_pub = b64d(public)
    base = {
        "web_push_vapid_public_key": public,
        "web_push_vapid_private_key": private,
        "web_push_subject": SUBJECT,
    }
    fields = {
        "private_31_bytes": ("web_push_vapid_private_key", b64url(b64d(private)[:31]),
                             {"WEB_PUSH_VAPID_PRIVATE_KEY"}),
        "private_not_base64url": ("web_push_vapid_private_key", "!!" + private[2:],
                                  {"WEB_PUSH_VAPID_PRIVATE_KEY"}),
        "public_64_bytes": ("web_push_vapid_public_key", b64url(raw_pub[:64]),
                            {"WEB_PUSH_VAPID_PUBLIC_KEY"}),
        "public_compressed_prefix": ("web_push_vapid_public_key", b64url(b"\x02" + raw_pub[1:]),
                                     {"WEB_PUSH_VAPID_PUBLIC_KEY"}),
        # "비밀 키에서 나온 공개 키와 다름": 어느 이름으로 알릴지는 spec이 정하지 않았다
        "pair_mismatch": ("web_push_vapid_public_key", other_public,
                          {"WEB_PUSH_VAPID_PUBLIC_KEY", "WEB_PUSH_VAPID_PRIVATE_KEY"}),
        "subject_plain_email": ("web_push_subject", "qa-push@example.invalid",
                                {"WEB_PUSH_SUBJECT"}),
        "subject_http": ("web_push_subject", "http://example.invalid", {"WEB_PUSH_SUBJECT"}),
    }  # fmt: skip
    key, value, allowed = fields[case]
    base[key] = value
    del other_private
    return base, allowed


@pytest.mark.parametrize(
    "case",
    [
        "private_31_bytes",
        "private_not_base64url",
        "public_64_bytes",
        "public_compressed_prefix",
        "pair_mismatch",
        "subject_plain_email",
        "subject_http",
    ],
)
def test_ac24_5_config_invalid_is_disabled_with_field_name(tmp_path, clock, caplog, vapid, case):
    """7.4 첫 표 3행: 셋 다 있지만 틀림 → `DisabledPush`, WARNING
    `push disabled reason=invalid_config field=<변수 이름>`. 앱은 뜨고 값은 로그에 없다(W-5)."""
    public, private, _ = vapid
    config, allowed = _bad_config(case, public, private)
    status, post, logs = _start(tmp_path, clock, caplog, **config)
    assert status["available"] is False and status["public_key"] is None
    assert post.status_code == 409
    ((level, msg),) = logs
    assert level == logging.WARNING
    m = re.fullmatch(r"push disabled reason=invalid_config field=(\S+)", msg)
    assert m, msg
    assert m.group(1) in allowed
    blob = log_blob(caplog)
    for value in config.values():
        assert value not in blob


@pytest.mark.parametrize("subject", [SUBJECT, "https://example.invalid/contact"])
def test_ac24_5_config_valid_is_enabled(tmp_path, clock, caplog, vapid, subject):
    """7.4 첫 표 4행: 셋 다 맞음 → `WebPushSender`, INFO `push enabled`. GET은 그 공개 키를 준다.
    `subject`는 `mailto:`·`https://` 둘 다. 등록만 하고 보내지 않으므로 네트워크를 쓰지 않는다."""
    public, private, _ = vapid
    status, post, logs = _start(
        tmp_path,
        clock,
        caplog,
        web_push_vapid_public_key=public,
        web_push_vapid_private_key=private,
        web_push_subject=subject,
    )
    assert status["available"] is True and status["public_key"] == public
    assert post.status_code == 201
    assert logs == [(logging.INFO, "push enabled")]
    blob = log_blob(caplog)
    for value in (public, private):
        assert value not in blob


def test_ac24_5_config_private_key_is_hidden(vapid):
    """11장: 비밀 키는 `repr`에 없고(`Field(repr=False)`), 설정 오류 문장에도 값이 없다.
    `WEB_PUSH_TIMEOUT_SECONDS`는 기본 5, `gt=0`·`le=30`."""
    public, private, _ = vapid
    s = Settings(
        _env_file=None,
        llm_provider="fake",
        web_push_vapid_public_key=public,
        web_push_vapid_private_key=private,
        web_push_subject=SUBJECT,
    )
    assert private not in repr(s) and private not in str(s)
    assert s.web_push_timeout_seconds == 5
    assert Settings(_env_file=None, llm_provider="fake", web_push_timeout_seconds=30)
    for bad in (0, -1, 31):
        with pytest.raises(ValidationError) as err:
            Settings(
                _env_file=None,
                llm_provider="fake",
                web_push_vapid_private_key=private,
                web_push_timeout_seconds=bad,
            )
        assert private not in str(err.value)


def test_ac24_5_config_reads_environment_variable_names(
    tmp_path, clock, caplog, vapid, monkeypatch
):
    """11장 변수 이름 그대로 환경에서 읽는다(배포 비밀값)."""
    public, private, _ = vapid
    monkeypatch.setenv("WEB_PUSH_VAPID_PUBLIC_KEY", public)
    monkeypatch.setenv("WEB_PUSH_VAPID_PRIVATE_KEY", private)
    monkeypatch.setenv("WEB_PUSH_SUBJECT", SUBJECT)
    monkeypatch.setenv("WEB_PUSH_TIMEOUT_SECONDS", "7")
    s = _settings(tmp_path)
    assert s.web_push_vapid_public_key == public and s.web_push_timeout_seconds == 7
    status, _, logs = _start(tmp_path, clock, caplog)
    assert status["available"] is True and logs == [(logging.INFO, "push enabled")]


def test_ac24_5_env_example_has_names_without_values():
    """11장·2장: `.env.example`에는 이름과 주석만, 키 값은 비운다."""
    lines = (REPO / ".env.example").read_text(encoding="utf-8").splitlines()
    values = {}
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            name, _, value = line.partition("=")
            values[name.strip()] = value.strip()
    for name in ENV_NAMES:
        assert name in values and values[name] == "", name
    assert values.get("WEB_PUSH_TIMEOUT_SECONDS") in {"", "5"}


# ---------------------------------------------------------------- 키 스크립트 (7.6, Q-39)


def _run_keys_script(cwd: Path) -> str:
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    for name in ENV_NAMES:
        env.pop(name, None)
    out = subprocess.run(
        [sys.executable, str(REPO / "scripts/make_vapid_keys.py")],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert out.stderr == "", out.stderr
    return out.stdout


def test_ac24_5_key_script_prints_two_matching_lines_and_writes_nothing(tmp_path, clock, caplog):
    """7.6: 표준 출력에 두 줄만(`WEB_PUSH_VAPID_PUBLIC_KEY=<b64url 65바이트>`,
    `WEB_PUSH_VAPID_PRIVATE_KEY=<b64url 32바이트>`), 짝이 맞고, 파일을 쓰지 않는다. 그 값으로
    서버를 켜면 `push enabled`. 키는 이 테스트 안에서만 쓰고 어디에도 남기지 않는다."""
    work = tmp_path / "cwd"
    work.mkdir()
    first = _run_keys_script(work)
    assert list(work.iterdir()) == []
    lines = first.splitlines()
    assert len(lines) == 2, lines
    m_pub = re.fullmatch(r"WEB_PUSH_VAPID_PUBLIC_KEY=([A-Za-z0-9_-]+)", lines[0])
    m_priv = re.fullmatch(r"WEB_PUSH_VAPID_PRIVATE_KEY=([A-Za-z0-9_-]+)", lines[1])
    assert m_pub and m_priv, lines
    public, private = m_pub.group(1), m_priv.group(1)
    raw_pub, raw_priv = b64d(public), b64d(private)
    assert len(raw_pub) == 65 and raw_pub[0] == 0x04 and len(raw_priv) == 32
    derived = ec.derive_private_key(int.from_bytes(raw_priv, "big"), ec.SECP256R1())
    assert (
        derived.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint) == raw_pub
    )
    assert _run_keys_script(work) != first  # 실행마다 새 키
    assert list(work.iterdir()) == []

    status, _, logs = _start(
        tmp_path,
        clock,
        caplog,
        web_push_vapid_public_key=public,
        web_push_vapid_private_key=private,
        web_push_subject=SUBJECT,
    )
    assert status["public_key"] == public and logs == [(logging.INFO, "push enabled")]


# ---------------------------------------------------------------- 운영 환경: 로그 수준 (14장)


def test_ac24_2_debug_logging_never_shows_secrets_on_the_real_send_path(
    real_app, real_client, recorder, clock, vapid, caplog
):
    """14장 로그 수준 "DEBUG로 올려도 주소·키·페이로드는 어떤 수준에도 찍히지 않음": 모든 로거를
    DEBUG로 두고 실제 어댑터로 보내기(성공·만료·실패)를 거친 뒤 레코드 전체에 주소, 브라우저 키,
    VAPID 키, JWT, 페이로드(할 일 제목, 대화 id, tag)가 없다."""
    caplog.set_level(logging.DEBUG)
    public, private, _ = vapid
    container = real_app.state.container
    conv = create_conversation(real_client)
    token = "dbg-" + uuid.uuid4().hex
    keys = ua_keys()
    ok, gone, bad = FCM + f"{token}-ok", FCM + f"{token}-gone", FCM + f"{token}-bad"
    recorder.responses.update({gone: 410, bad: 500})
    for url in (ok, gone, bad):
        register(real_client, url, keys, clock)
    title = "비밀-제목-" + uuid.uuid4().hex[:8]
    todo_id = seed_reminder(container, title)
    clock.set(REMIND_UTC + timedelta(seconds=5))

    container.reminders.run_due()

    assert len(recorder.calls) == 3
    jwt = lower_keys(recorder.calls[0][1])["authorization"].split("t=")[1].split(",")[0]
    blob = log_blob(caplog)
    for secret in (token, "fcm.googleapis.com", keys.p256dh, keys.auth, public, private, jwt,
                   title, f"reminder-{todo_id}", "aes128gcm"):  # fmt: skip
        assert secret not in blob, secret
    assert conv not in [r.getMessage() for r in caplog.records if r.name == "app.push"]
