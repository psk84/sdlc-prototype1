"""KAN-62 PR D2 인수 테스트: 웹 푸시 보낼 때 점검 (`AC31-5`).

기준: spec `docs/specs/KAN-62/spec.md` 5.1(저장된 주소 다시 검사), 5.3(로그), 6장 `AC31-5` 행,
SQ-D4(규칙 밖 등록은 지우지 않음). 푸시 서비스로는 아무것도 보내지 않는다(`FakePush`).
"""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest

from app.application.reminder_service import RunResult
from app.domain.models import PushSubscription, Role
from tests.unit.test_reminder_push import AT, E1, _reminder, _subscribe

BAD_ENDPOINTS = [
    "http://fcm.googleapis.com/fcm/send/plain-http",
    "https://evil.example.com/fcm/send/other-host",
    "https://fcm.googleapis.com:8443/fcm/send/other-port",
    "https://fcm_googleapis.com/fcm/send/underscore-host",
    "file:///etc/hosts",
]


def _store_raw(container, endpoint: str, n: int) -> str:
    """등록 API를 거치지 않고 저장소에 바로 넣는다(옛 데이터·손으로 고친 행)."""
    sub_id = f"raw-{n}"
    with container.uow_factory(write=True) as uow:
        uow.push_subscriptions.add(
            PushSubscription(
                sub_id, "alice", endpoint, "p-raw", "a-raw", AT - timedelta(hours=n + 1)
            )
        )
        uow.commit()
    return sub_id


def _sub_ids(container) -> set[str]:
    with container.uow_factory() as uow:
        return {s.id for s in uow.push_subscriptions.list("alice")}


@pytest.mark.parametrize("bad", BAD_ENDPOINTS)
def test_ac31_5_invalid_stored_endpoint_is_skipped(
    bad, container, client, clock, fake_push, caplog
):
    good_id = _subscribe(client, E1)
    raw_id = _store_raw(container, bad, 1)
    _, conv = _reminder(container)
    clock.set(AT + timedelta(seconds=5))

    with caplog.at_level(logging.DEBUG):
        assert container.reminders.run_due() == RunResult(sent=1)

    # 대화 알림 메시지는 저장되고, 규칙 밖 주소로는 포트 호출이 없다
    with container.uow_factory() as uow:
        notices = [m.content for m in uow.messages.list_all(conv) if m.role is Role.NOTICE]
    assert notices == ["알림: 보고서 제출"]
    assert [s.endpoint for s in fake_push.sent] == [E1]
    # 등록은 지우지 않는다(SQ-D4)
    assert _sub_ids(container) == {good_id, raw_id}
    # 로그: 세는 줄과 건너뜀 줄, 주소 없음
    assert "push run sent=1 gone=0 failed=0 dropped=0 skipped=1" in caplog.messages
    assert f"push send skipped subscription={raw_id} reason=invalid_endpoint" in caplog.messages
    for fragment in (bad, "evil.example.com", "fcm.googleapis.com", "etc/hosts", "보고서"):
        assert fragment not in caplog.text


def test_ac31_5_all_stored_endpoints_invalid_still_stores_the_notice(
    container, clock, fake_push, caplog
):
    raw_id = _store_raw(container, "http://fcm.googleapis.com/x", 1)
    _, conv = _reminder(container)
    clock.set(AT + timedelta(seconds=5))
    with caplog.at_level(logging.INFO, logger="app.push"):
        assert container.reminders.run_due() == RunResult(sent=1)
    assert fake_push.sent == []
    assert _sub_ids(container) == {raw_id}
    assert "push run sent=0 gone=0 failed=0 dropped=0 skipped=1" in caplog.messages
