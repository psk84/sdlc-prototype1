"""실제 웹 푸시 어댑터 `WebPushSender`와 `build_push` (KAN-54 spec 7.4·11장·12장·14장, W-5·W-6).

푸시 서비스로는 요청을 보내지 않는다: `transport`를 넘기거나(가짜 HTTP), 리다이렉트 검사만
127.0.0.1의 임시 서버로 한다. VAPID 키는 테스트 안에서 만든다(Q-39). RFC 8291 부록 A의 값은
RFC에 실린 공개 시험 벡터이고 이 서비스의 키가 아니다.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.adapters.outbound.push.disabled import DisabledPush
from app.adapters.outbound.push.webpush import (
    PushConfigError,
    WebPushSender,
    b64url_decode,
    encrypt,
    load_vapid_key,
    urllib_transport,
)
from app.application.ports import PushMessage, PushOutcome, PushTarget
from app.config import Settings
from app.container import build_push
from tests.push_keys import b64url, ua_keys

ENDPOINT = "https://fcm.googleapis.com/fcm/send/secret-token-1"
MESSAGE = PushMessage("reminder", "AI 비서 알림", "보고서 제출", "conv-1", "reminder-t1")
NOW = 1_800_000_000.0
SUBJECT = "mailto:ops@example.com"


def vapid_pair() -> tuple[str, str, ec.EllipticCurvePrivateKey]:
    """(비밀 키, 공개 키, 키 객체). 실행 때마다 새로 만든다."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = b64url(key.private_numbers().private_value.to_bytes(32, "big"))
    public = b64url(key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
    return private, public, key


class Recorder:
    def __init__(self, status: int = 201, error: Exception | None = None) -> None:
        self.status, self.error = status, error
        self.calls: list[tuple[str, dict[str, str], bytes, float]] = []

    def __call__(self, url: str, headers: dict[str, str], body: bytes, timeout: float) -> int:
        self.calls.append((url, headers, body, timeout))
        if self.error is not None:
            raise self.error
        return self.status


def sender(transport, timeout_s: float = 5.0) -> tuple[WebPushSender, str]:
    private, public, _ = vapid_pair()
    return WebPushSender(private, public, SUBJECT, timeout_s, transport, lambda: NOW), public


def target(keys=None) -> PushTarget:
    keys = keys or ua_keys()
    return PushTarget("sub-1", ENDPOINT, keys.p256dh, keys.auth)


def decrypt(body: bytes, keys) -> bytes:
    """받는 쪽(브라우저) 계산으로 푼다 (RFC 8291 3장·4장)."""
    salt, record_size, id_len = body[:16], int.from_bytes(body[16:20], "big"), body[20]
    as_public, ciphertext = body[21 : 21 + id_len], body[21 + id_len :]
    assert (record_size, id_len) == (4096, 65)
    ua_public = b64url_decode(keys.p256dh)
    peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public)
    secret = keys.private_key.exchange(ec.ECDH(), peer)

    def mac(k: bytes, d: bytes) -> bytes:
        return hmac.new(k, d, hashlib.sha256).digest()

    ikm = mac(mac(keys.auth_secret, secret), b"WebPush: info\x00" + ua_public + as_public + b"\x01")
    prk = mac(salt, ikm)
    cek = mac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = mac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    plain = AESGCM(cek).decrypt(nonce, ciphertext, None)
    assert plain.endswith(b"\x02")
    return plain[:-1]


# ---- 암호화 (RFC 8291) ----


def test_rfc8291_appendix_a_vector():
    """RFC 8291 부록 A의 고정 키·salt로 결과 바이트가 RFC와 같다."""
    sender_private = ec.derive_private_key(
        int.from_bytes(b64url_decode("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"),
        ec.SECP256R1(),
    )
    ua_public = b64url_decode(
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
    )
    body = encrypt(
        b"When I grow up, I want to be a watermelon",
        ua_public,
        b64url_decode("BTBZMqHH6r4Tts7J_aSIgg"),
        salt=b64url_decode("DGv6ra1nlYgDCS1FRnbzlw"),
        sender_private=sender_private,
    )
    assert b64url(body) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6Tl"
        "zAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )


def test_sent_body_decrypts_to_payload_with_fresh_salt_and_key():
    keys = ua_keys()
    transport = Recorder()
    push, _ = sender(transport)
    assert push.send(target(keys), MESSAGE, 3600, "high") is PushOutcome.SENT
    assert push.send(target(keys), MESSAGE, 3600, "high") is PushOutcome.SENT
    first, second = transport.calls[0][2], transport.calls[1][2]
    assert decrypt(first, keys) == MESSAGE.payload() == decrypt(second, keys)
    assert first[:16] != second[:16] and first[21:86] != second[21:86]  # salt·보내는 쪽 키 새로


# ---- VAPID (RFC 8292)와 머리 ----


def test_request_headers_and_vapid_jwt():
    transport = Recorder()
    private, public, key = vapid_pair()
    push = WebPushSender(private + "=", public + "=", SUBJECT, 7.5, transport, lambda: NOW)
    assert push.available is True and push.public_key == public
    push.send(target(), MESSAGE, 10800, "normal")

    url, headers, _, timeout = transport.calls[0]
    assert (url, timeout) == (ENDPOINT, 7.5)
    assert headers["Content-Encoding"] == "aes128gcm"
    assert headers["Content-Type"] == "application/octet-stream"
    assert (headers["TTL"], headers["Urgency"]) == ("10800", "normal")
    scheme, rest = headers["Authorization"].split(" ", 1)
    t_part, k_part = rest.split(", ")
    assert scheme == "vapid" and k_part == f"k={public}"
    head, claims, signature = t_part.removeprefix("t=").split(".")
    assert json.loads(b64url_decode(head)) == {"typ": "JWT", "alg": "ES256"}
    assert json.loads(b64url_decode(claims)) == {
        "aud": "https://fcm.googleapis.com",
        "exp": int(NOW) + 12 * 3600,
        "sub": SUBJECT,
    }
    raw = b64url_decode(signature)
    assert len(raw) == 64
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    key.public_key().verify(der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))


# ---- 응답 대응 (W-6, SQ-6) ----


@pytest.mark.parametrize(
    ("status", "outcome"),
    [
        (200, PushOutcome.SENT),
        (201, PushOutcome.SENT),
        (404, PushOutcome.GONE),
        (410, PushOutcome.GONE),
        (301, PushOutcome.FAILED),
        (307, PushOutcome.FAILED),
        (400, PushOutcome.FAILED),
        (403, PushOutcome.FAILED),
        (413, PushOutcome.FAILED),
        (429, PushOutcome.FAILED),
        (500, PushOutcome.FAILED),
        (503, PushOutcome.FAILED),
    ],
)
def test_status_mapping(status, outcome, caplog):
    push, _ = sender(Recorder(status))
    with caplog.at_level(logging.WARNING, logger="app.push"):
        assert push.send(target(), MESSAGE, 3600, "high") is outcome
    failed = [f"push send failed subscription=sub-1 reason=http_{status}"]
    assert caplog.messages == (failed if outcome is PushOutcome.FAILED else [])


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (TimeoutError("timed out"), "timeout"),
        (urllib.error.URLError(TimeoutError("timed out")), "timeout"),
        (urllib.error.URLError("no route"), "network"),
        (ConnectionResetError(), "network"),
        (RuntimeError("bug"), "error"),
    ],
)
def test_transport_errors_are_failed_with_reason(error, reason, caplog):
    push, _ = sender(Recorder(error=error))
    with caplog.at_level(logging.WARNING, logger="app.push"):
        assert push.send(target(), MESSAGE, 3600, "high") is PushOutcome.FAILED
    assert caplog.messages == [f"push send failed subscription=sub-1 reason={reason}"]


def test_broken_stored_keys_are_failed_not_raised():
    push, _ = sender(Recorder())
    broken = PushTarget("sub-1", ENDPOINT, b64url(b"\x04" + b"\x00" * 64), b64url(b"a" * 16))
    assert push.send(broken, MESSAGE, 3600, "high") is PushOutcome.FAILED


def test_no_secret_in_logs(caplog):
    """14장: DEBUG로도 주소·키·페이로드가 로그에 없다."""
    private, public, _ = vapid_pair()
    keys = ua_keys()
    caplog.set_level(logging.DEBUG)
    for transport in (Recorder(500), Recorder(error=urllib.error.URLError("x"))):
        WebPushSender(private, public, SUBJECT, 5, transport, lambda: NOW).send(
            target(keys), MESSAGE, 3600, "high"
        )
    assert caplog.records
    for secret in (
        "secret-token",
        "fcm.googleapis.com",
        private,
        public,
        keys.p256dh,
        keys.auth,
        "보고서",
    ):
        assert secret not in caplog.text


# ---- 리다이렉트를 따르지 않음 (SSRF) ----


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
def test_urllib_transport_does_not_follow_redirects(monkeypatch, code):
    # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 전송 함수가 https 밖 scheme을 거절하므로, 로컬 http 시험
    # 서버를 쓰려고 허용 scheme만 이 테스트 안에서 바꾼다. 리다이렉트 검사는 그대로다
    monkeypatch.setattr("app.adapters.outbound.push.webpush._SCHEME", "http")
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "*")
    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            hits.append(self.path)
            self.rfile.read(int(self.headers["Content-Length"] or 0))
            self.send_response(code if self.path == "/push" else 201)
            self.send_header("Location", "/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = do_POST  # noqa: N815 - 기본 처리기는 302·303을 GET으로 따라간다

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/push"
        status = urllib_transport(url, {"TTL": "60"}, b"body", 5)
    finally:
        server.shutdown()
        server.server_close()
    assert (status, hits) == (code, ["/push"])


# ---- 키 검사 (7.4 첫 표, W-5) ----


def settings(**values) -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", llm_provider="fake", **values)


def test_build_push_not_configured_is_disabled(caplog):
    with caplog.at_level(logging.INFO, logger="app.push"):
        push = build_push(settings())
    assert isinstance(push, DisabledPush)
    assert caplog.messages == ["push disabled reason=not_configured"]
    assert [r.levelno for r in caplog.records] == [logging.INFO]


def test_build_push_missing_names_only(caplog):
    private, public, _ = vapid_pair()
    with caplog.at_level(logging.INFO, logger="app.push"):
        push = build_push(
            settings(web_push_vapid_public_key=public, web_push_vapid_private_key=" ")
        )
    assert isinstance(push, DisabledPush)
    assert caplog.messages == [
        "push disabled reason=missing_config missing=WEB_PUSH_VAPID_PRIVATE_KEY,WEB_PUSH_SUBJECT"
    ]
    assert [r.levelno for r in caplog.records] == [logging.WARNING]
    assert public not in caplog.text and private not in caplog.text


def _other_public() -> str:
    return vapid_pair()[1]


@pytest.mark.parametrize(
    ("field", "change"),
    [
        ("WEB_PUSH_VAPID_PRIVATE_KEY", {"web_push_vapid_private_key": b64url(b"\x01" * 31)}),
        ("WEB_PUSH_VAPID_PRIVATE_KEY", {"web_push_vapid_private_key": b64url(b"\x00" * 32)}),
        ("WEB_PUSH_VAPID_PRIVATE_KEY", {"web_push_vapid_private_key": "not base64 !"}),
        ("WEB_PUSH_VAPID_PUBLIC_KEY", {"web_push_vapid_public_key": b64url(b"\x04" * 64)}),
        ("WEB_PUSH_VAPID_PUBLIC_KEY", {"web_push_vapid_public_key": "%%%"}),
        ("WEB_PUSH_VAPID_PUBLIC_KEY", {"web_push_vapid_public_key": None}),  # 다른 키의 공개 키
        ("WEB_PUSH_SUBJECT", {"web_push_subject": "ops@example.com"}),
        ("WEB_PUSH_SUBJECT", {"web_push_subject": "http://example.com"}),
    ],
)
def test_build_push_invalid_config_names_field_only(field, change, caplog):
    private, public, _ = vapid_pair()
    values = {
        "web_push_vapid_private_key": private,
        "web_push_vapid_public_key": public,
        "web_push_subject": SUBJECT,
    }
    values.update(change)
    if values["web_push_vapid_public_key"] is None:
        values["web_push_vapid_public_key"] = _other_public()
    with caplog.at_level(logging.INFO, logger="app.push"):
        push = build_push(settings(**values))
    assert isinstance(push, DisabledPush)
    assert caplog.messages == [f"push disabled reason=invalid_config field={field}"]
    for value in values.values():
        assert value not in caplog.text


def test_build_push_enabled_with_valid_keys(caplog):
    private, public, _ = vapid_pair()
    with caplog.at_level(logging.INFO, logger="app.push"):
        push = build_push(
            settings(
                web_push_vapid_private_key=private,
                web_push_vapid_public_key=public,
                web_push_subject="https://example.com/contact",
                web_push_timeout_seconds=3,
            )
        )
    assert isinstance(push, WebPushSender)
    assert (push.available, push.public_key) == (True, public)
    assert caplog.messages == ["push enabled"]


def test_load_vapid_key_error_carries_only_the_name():
    with pytest.raises(PushConfigError) as info:
        load_vapid_key("short", "x", SUBJECT)
    assert info.value.field == "WEB_PUSH_VAPID_PRIVATE_KEY"
    assert str(info.value) == "WEB_PUSH_VAPID_PRIVATE_KEY"


def test_settings_reads_env_and_hides_private_key(monkeypatch):
    private, public, _ = vapid_pair()
    monkeypatch.setenv("WEB_PUSH_VAPID_PUBLIC_KEY", public)
    monkeypatch.setenv("WEB_PUSH_VAPID_PRIVATE_KEY", private)
    monkeypatch.setenv("WEB_PUSH_SUBJECT", "")
    loaded = Settings(_env_file=None)
    assert loaded.web_push_vapid_private_key == private
    assert loaded.web_push_subject is None  # 빈 글자는 없음으로
    assert loaded.web_push_timeout_seconds == 5
    assert private not in repr(loaded)


@pytest.mark.parametrize("timeout", [0, -1, 31])
def test_timeout_bounds(timeout):
    with pytest.raises(ValueError) as info:
        settings(web_push_timeout_seconds=timeout)
    assert "web_push_timeout_seconds" in str(info.value)


def test_default_container_without_keys_is_disabled(clock):
    from app.container import build_container

    c = build_container(settings(), clock=clock)
    try:
        assert isinstance(c.push, DisabledPush)
    finally:
        c.engine.dispose()


def test_padding_in_given_keys_is_accepted():
    private, public, _ = vapid_pair()
    padded = base64.urlsafe_b64encode(b64url_decode(public)).decode()
    assert padded.endswith("=")
    assert WebPushSender(private, padded, SUBJECT).public_key == public


# --- KAN-62 D2 (spec 5.1·5.2, `AC31-5`) ---------------------------------------------------


def test_send_times_out_as_a_whole(caplog):
    """보내기 한 번 전체에 상한: 전송이 막혀도 상한 + 0.5초 안에 FAILED로 돌아온다."""
    release = threading.Event()

    def stuck(url, headers, body, timeout):
        release.wait(5)  # 소켓 제한이 걸리지 않는 DNS 지연·천천히 흘리는 응답을 흉내
        return 201

    push, _ = sender(stuck, timeout_s=0.2)
    try:
        started = time.monotonic()
        with caplog.at_level(logging.WARNING, logger="app.push"):
            outcome = push.send(target(), MESSAGE, 3600, "high")
        elapsed = time.monotonic() - started
    finally:
        release.set()
    assert outcome is PushOutcome.FAILED
    assert elapsed < 0.2 + 0.5, elapsed
    assert caplog.messages == ["push send failed subscription=sub-1 reason=timeout"]


def test_full_pool_does_not_pile_up_and_times_out_too():
    """풀(4)이 다 막혀도 다음 보내기는 줄을 서다 같은 상한으로 timeout이 된다."""
    release = threading.Event()

    def stuck(url, headers, body, timeout):
        release.wait(5)
        return 201

    push, _ = sender(stuck, timeout_s=0.1)
    try:
        started = time.monotonic()
        outcomes = [push.send(target(), MESSAGE, 3600, "high") for _ in range(6)]
        elapsed = time.monotonic() - started
    finally:
        release.set()
    assert outcomes == [PushOutcome.FAILED] * 6
    assert elapsed < 6 * 0.1 + 1.0, elapsed


@pytest.mark.parametrize(
    "url", ["file:///etc/hosts", "ftp://example.com/x", "http://example.com/x"]
)
def test_transport_refuses_non_https(url, monkeypatch):
    opened: list[object] = []
    monkeypatch.setattr(
        urllib.request.OpenerDirector, "open", lambda *a, **k: opened.append(a), raising=True
    )
    with pytest.raises(ValueError):
        urllib_transport(url, {}, b"", 1.0)
    assert opened == []


def test_non_https_endpoint_is_failed_with_reason_error_and_never_sent(caplog):
    push, _ = sender(urllib_transport)
    bad = PushTarget("sub-1", "file:///etc/hosts", target().p256dh, target().auth)
    with caplog.at_level(logging.WARNING, logger="app.push"):
        assert push.send(bad, MESSAGE, 3600, "high") is PushOutcome.FAILED
    assert caplog.messages == ["push send failed subscription=sub-1 reason=error"]
    assert "etc/hosts" not in caplog.text
