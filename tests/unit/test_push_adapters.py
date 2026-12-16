"""꺼진 푸시·가짜 푸시 (KAN-54 spec 7.2·7.3). 시험용 키는 실행 때 만든다(Q-39)."""

from __future__ import annotations

import base64

from app.adapters.outbound.push.disabled import DisabledPush
from app.adapters.outbound.push.fake import FakePush, SentPush
from app.application.ports import PushMessage, PushOutcome, PushTarget

MSG = PushMessage("reminder", "AI 비서 알림", "보고서 제출", "conv-1", "reminder-t1")


def _target(n: int) -> PushTarget:
    return PushTarget(f"sub-{n}", f"https://fcm.googleapis.com/fcm/send/e-{n}", "p", "a")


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


def test_disabled_push_send_is_failed():
    assert DisabledPush().send(_target(1), MSG, 60, "high") is PushOutcome.FAILED


def test_fake_push_records_sends_in_order_and_reads_payloads():
    """spec 7.2 (7b): `.sent` 차례, `.gone`·`.failing`은 기록하지 않음, `payloads(endpoint)`."""
    push = FakePush()
    push.gone.add(_target(2).endpoint)
    push.failing.add(_target(3).endpoint)
    outcomes = [push.send(_target(n), MSG, 3600, "high") for n in (1, 2, 3, 4)]
    assert outcomes == [PushOutcome.SENT, PushOutcome.GONE, PushOutcome.FAILED, PushOutcome.SENT]
    assert push.sent == [
        SentPush(_target(1).endpoint, MSG, 3600, "high"),
        SentPush(_target(4).endpoint, MSG, 3600, "high"),
    ]
    expected = {
        "v": 1,
        "kind": "reminder",
        "title": "AI 비서 알림",
        "body": "보고서 제출",
        "conversation_id": "conv-1",
        "tag": "reminder-t1",
    }
    assert push.payloads() == [expected, expected]
    assert push.payloads(_target(4).endpoint) == [expected]
    assert push.payloads(_target(2).endpoint) == []


def test_push_message_payload_is_compact_utf8_with_six_fields():
    assert (
        MSG.payload()
        == (
            '{"v":1,"kind":"reminder","title":"AI 비서 알림","body":"보고서 제출",'
            '"conversation_id":"conv-1","tag":"reminder-t1"}'
        ).encode()
    )
