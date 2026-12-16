"""꺼진 푸시 (KAN-54 spec 7.3). 서버에 키가 없거나 틀릴 때 운영·로컬 기본이다."""

from __future__ import annotations

from app.application.ports import PushMessage, PushOutcome, PushTarget


class DisabledPush:
    """`available = False`, `public_key = None`. 등록은 `PUSH_UNAVAILABLE`(409)로 거절된다."""

    available = False
    public_key: str | None = None

    def send(
        self, target: PushTarget, message: PushMessage, ttl_s: int, urgency: str
    ) -> PushOutcome:
        return PushOutcome.FAILED  # 보내는 쪽이 부르지 않는다(available이 거짓)
