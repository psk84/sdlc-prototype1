"""테스트용 푸시 (KAN-54 spec 7.2). 네트워크 없이 보낸 것을 모아 둔다."""

from __future__ import annotations

import base64
import json
import threading
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.application.ports import PushMessage, PushOutcome, PushTarget


def _test_public_key() -> str:
    """실행 때 만든 시험용 P-256 공개 키(65바이트 비압축, base64url). repo에 키 없음(Q-39)."""
    key = ec.generate_private_key(ec.SECP256R1())
    raw = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


@dataclass(frozen=True)
class SentPush:
    endpoint: str
    message: PushMessage
    ttl_s: int
    urgency: str


class FakePush:
    """`FakePush()`는 켜진 푸시, `FakePush(available=False)`는 키 없음(`AC24-5`).

    `.sent`는 보낸 차례대로. `.gone`·`.failing`에 넣은 주소는 `GONE`·`FAILED`를 돌려주고 `.sent`에
    넣지 않는다. 화면 테스트 서버 스레드에서도 부르므로 잠금으로 기록을 지킨다.
    """

    def __init__(self, available: bool = True, public_key: str | None = None) -> None:
        self.available = available
        self.public_key = (public_key or _test_public_key()) if available else None
        self.sent: list[SentPush] = []
        self.gone: set[str] = set()
        self.failing: set[str] = set()
        self._lock = threading.Lock()

    def send(
        self, target: PushTarget, message: PushMessage, ttl_s: int, urgency: str
    ) -> PushOutcome:
        with self._lock:
            if target.endpoint in self.gone:
                return PushOutcome.GONE
            if target.endpoint in self.failing:
                return PushOutcome.FAILED
            self.sent.append(SentPush(target.endpoint, message, ttl_s, urgency))
            return PushOutcome.SENT

    def payloads(self, endpoint: str | None = None) -> list[dict[str, Any]]:
        """보낸 페이로드를 `json.loads`한 목록. `endpoint`를 주면 그 주소로 보낸 것만."""
        with self._lock:
            sent = [s for s in self.sent if endpoint is None or s.endpoint == endpoint]
        return [json.loads(s.message.payload()) for s in sent]
