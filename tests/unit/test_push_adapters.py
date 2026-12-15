"""꺼진 푸시·가짜 푸시 (KAN-54 spec 7.2·7.3). 시험용 키는 실행 때 만든다(Q-39)."""

from __future__ import annotations

import base64

from app.adapters.outbound.push.disabled import DisabledPush
from app.adapters.outbound.push.fake import FakePush


def _raw(key: str) -> bytes:
    return base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))


def test_disabled_push_is_unavailable_without_key():
    push = DisabledPush()
    assert push.available is False
    assert push.public_key is None


def test_fake_push_makes_a_fresh_p256_public_key():
    first, second = FakePush(), FakePush()
    assert first.available is True
    raw = _raw(first.public_key)
    assert len(raw) == 65 and raw[0] == 0x04
    assert "=" not in first.public_key
    assert first.public_key != second.public_key  # 고정 키가 아니다


def test_fake_push_keeps_given_key_and_drops_it_when_unavailable():
    assert FakePush(public_key="BKey").public_key == "BKey"
    off = FakePush(available=False, public_key="BKey")
    assert off.available is False and off.public_key is None
