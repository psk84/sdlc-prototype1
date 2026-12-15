"""브라우저 쪽 푸시 키를 실행 때 만든다 (KAN-54 spec 15장, Q-39). repo에 키를 두지 않는다.

`ua_keys()`는 브라우저 `PushSubscription.toJSON()`의 `keys`와 같은 모양(base64url, 끝 `=` 없음)과
푸는 데 쓸 비밀 키를 함께 준다. `subscription_body(endpoint)`는 `POST /v1/push/subscriptions` 몸통.
"""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


@dataclass(frozen=True)
class UaKeys:
    private_key: ec.EllipticCurvePrivateKey
    p256dh: str  # 65바이트 비압축 공개 키
    auth: str  # 16바이트 인증 비밀

    @property
    def auth_secret(self) -> bytes:
        return base64.urlsafe_b64decode(self.auth + "==")


def ua_keys() -> UaKeys:
    key = ec.generate_private_key(ec.SECP256R1())
    raw = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return UaKeys(private_key=key, p256dh=b64url(raw), auth=b64url(os.urandom(16)))


def subscription_body(endpoint: str, keys: UaKeys | None = None) -> dict:
    keys = keys or ua_keys()
    return {
        "endpoint": endpoint,
        "expirationTime": None,
        "keys": {"p256dh": keys.p256dh, "auth": keys.auth},
    }
