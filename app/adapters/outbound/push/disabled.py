"""꺼진 푸시 (KAN-54 spec 7.3). 서버에 키가 없을 때 운영·로컬 기본이다(7a부터)."""

from __future__ import annotations


class DisabledPush:
    """`available = False`, `public_key = None`. 등록은 `PUSH_UNAVAILABLE`(409)로 거절된다."""

    available = False
    public_key: str | None = None
