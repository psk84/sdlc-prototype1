"""실제 웹 푸시 (KAN-54 spec 7.4, DS-4): 보내기 RFC 8030, VAPID RFC 8292, 암호화 RFC 8291 aes128gcm.

`cryptography`의 기본 요소(ECDSA·ECDH P-256, AES-128-GCM)만 쓰고 HKDF는 `hmac`, 보내기는 표준
`urllib.request`다(7.5). 리다이렉트는 따르지 않는다(SSRF). 주소·키·페이로드는 로그에 남기지 않는다.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.application.ports import PushMessage, PushOutcome, PushTarget

logger = logging.getLogger("app.push")

# (주소, 머리, 몸통, 시간 제한 초) -> HTTP 상태. 테스트는 네트워크 없이 이것을 넘긴다
Transport = Callable[[str, dict[str, str], bytes, float], int]
JWT_LIFETIME_S = 12 * 3600
RECORD_SIZE = 4096
_SCHEME = "https"  # 보낼 수 있는 주소 scheme은 이것뿐. 시험이 로컬 http 서버에 쓰려고 바꾼다
# 보내기 한 번 전체 시간 상한용 작은 풀 (KAN-62 5.2). 넘친 작업은 소켓 제한으로 결국 끝난다
_SEND_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="push-send")


class PushConfigError(ValueError):
    """키 설정이 틀림. `field`는 변수 이름이고 값은 담지 않는다."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _point(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def load_vapid_key(private_key: str, public_key: str, subject: str) -> ec.EllipticCurvePrivateKey:
    """7.4 첫 표의 키 검사. 틀리면 `PushConfigError(변수 이름)`."""
    try:
        raw = b64url_decode(private_key)
        if len(raw) != 32:
            raise ValueError
        key = ec.derive_private_key(int.from_bytes(raw, "big"), ec.SECP256R1())
    except (ValueError, binascii.Error):
        raise PushConfigError("WEB_PUSH_VAPID_PRIVATE_KEY") from None
    try:
        given = b64url_decode(public_key)
    except (ValueError, binascii.Error):
        given = b""
    if len(given) != 65 or given[0] != 0x04 or given != _point(key.public_key()):
        raise PushConfigError("WEB_PUSH_VAPID_PUBLIC_KEY")
    if not subject.startswith(("mailto:", "https://")):
        raise PushConfigError("WEB_PUSH_SUBJECT")
    return key


def encrypt(
    payload: bytes,
    ua_public: bytes,
    auth_secret: bytes,
    *,
    salt: bytes | None = None,
    sender_private: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """RFC 8291 aes128gcm, 레코드 하나·채움 없음. `salt`·`sender_private`은 시험 벡터용."""
    as_private = sender_private or ec.generate_private_key(ec.SECP256R1())
    as_public = _point(as_private.public_key())
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    ecdh_secret = as_private.exchange(ec.ECDH(), ua_key)
    prk_key = _hmac(auth_secret, ecdh_secret)
    ikm = _hmac(prk_key, b"WebPush: info\x00" + ua_public + as_public + b"\x01")
    salt = salt or os.urandom(16)
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    ciphertext = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    header = salt + RECORD_SIZE.to_bytes(4, "big") + bytes([len(as_public)]) + as_public
    return header + ciphertext


def vapid_jwt(key: ec.EllipticCurvePrivateKey, endpoint: str, subject: str, now: float) -> str:
    """RFC 8292 JWT. `aud`는 주소의 scheme://host, `exp`는 12시간 뒤(정수 초)."""
    parts = urlsplit(endpoint)
    claims = {"aud": f"{parts.scheme}://{parts.hostname}", "exp": int(now) + JWT_LIFETIME_S}
    claims["sub"] = subject
    segments = [
        _b64url(json.dumps(obj, separators=(",", ":")).encode())
        for obj in ({"typ": "JWT", "alg": "ES256"}, claims)
    ]
    signing_input = ".".join(segments).encode()
    r, s = decode_dss_signature(key.sign(signing_input, ec.ECDSA(hashes.SHA256())))
    return ".".join([*segments, _b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big"))])


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None  # 3xx는 HTTPError로 올라와 FAILED가 된다


def urllib_transport(url: str, headers: dict[str, str], body: bytes, timeout: float) -> int:
    if urlsplit(url).scheme != _SCHEME:  # file:·ftp: 처리기에 닿지 않게 (두 겹, W-3)
        raise ValueError("scheme")
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with opener.open(request, timeout=timeout) as response:
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


class WebPushSender:
    """키 셋이 모두 맞을 때만 만든다(`build_push`). 만들 때 키를 검사한다."""

    available = True

    def __init__(
        self,
        private_key: str,
        public_key: str,
        subject: str,
        timeout_s: float = 5.0,
        transport: Transport | None = None,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self._key = load_vapid_key(private_key, public_key, subject)
        self.public_key: str | None = public_key.rstrip("=")
        self._subject = subject
        self._timeout_s = timeout_s
        self._transport = transport or urllib_transport
        self._wall_clock = wall_clock

    def send(
        self, target: PushTarget, message: PushMessage, ttl_s: int, urgency: str
    ) -> PushOutcome:
        try:
            body = encrypt(
                message.payload(), b64url_decode(target.p256dh), b64url_decode(target.auth)
            )
            jwt = vapid_jwt(self._key, target.endpoint, self._subject, self._wall_clock())
            headers = {
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "TTL": str(ttl_s),
                "Urgency": urgency,
                "Authorization": f"vapid t={jwt}, k={self.public_key}",
            }
            future = _SEND_POOL.submit(
                self._transport, target.endpoint, headers, body, self._timeout_s
            )
            try:  # DNS 지연·천천히 흘리는 응답도 이 상한에 걸린다 (7b 리뷰 R-3)
                status = future.result(timeout=self._timeout_s)
            except TimeoutError:
                future.cancel()
                raise
        except TimeoutError:
            reason = "timeout"
        except urllib.error.URLError as exc:
            reason = "timeout" if isinstance(exc.reason, TimeoutError) else "network"
        except OSError:
            reason = "network"
        except Exception:
            reason = "error"
        else:
            if 200 <= status < 300:
                return PushOutcome.SENT
            if status in (404, 410):
                return PushOutcome.GONE
            reason = f"http_{status}"  # 403은 키가 바뀐 경우가 많다. 지우지 않는다 (SQ-6)
        logger.warning("push send failed subscription=%s reason=%s", target.subscription_id, reason)
        return PushOutcome.FAILED
