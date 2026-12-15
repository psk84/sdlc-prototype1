"""테스트용 푸시 (KAN-54 spec 7.2). 7a는 있음 여부와 공개 키만, 보낸 기록은 PR 7b에서 더한다."""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def _test_public_key() -> str:
    """실행 때 만든 시험용 P-256 공개 키(65바이트 비압축, base64url). repo에 키 없음(Q-39)."""
    key = ec.generate_private_key(ec.SECP256R1())
    raw = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class FakePush:
    """`FakePush()`는 켜진 푸시, `FakePush(available=False)`는 키 없음(`AC24-5`)."""

    def __init__(self, available: bool = True, public_key: str | None = None) -> None:
        self.available = available
        self.public_key = (public_key or _test_public_key()) if available else None
