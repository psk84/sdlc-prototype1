"""보낸 리마인더를 앱 밖 푸시로 (KAN-54 spec 5.3·5.4, POL-66, `AC24-2`·`AC24-3`·`AC24-4`·`AC24-5`).

등록은 API(`POST /v1/push/subscriptions`), 푸시는 `fake_push`. 알림은 FixedClock 뒤로 정하고
`clock.set`으로 지나게 한 뒤 `container.reminders.run_due()`를 부른다.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

from app.adapters.outbound.push.fake import FakePush
from app.application import notices
from app.application.ports import PushMessage, SeqConflictError
from app.application.push_notifier import PushNotifier
from app.application.reminder_service import ReminderService, RunResult
from app.config import Settings
from app.container import build_container
from app.domain.models import ReminderState, Role
from tests.push_keys import subscription_body, ua_keys

AT = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)  # 2026-12-13 09:00 KST
AT_KST = "2026-12-13T09:00:00+09:00"
E1 = "https://fcm.googleapis.com/fcm/send/e1"
E2 = "https://updates.push.services.mozilla.com/wpush/v2/e2"
ALICE = {"X-User-Id": "alice"}


def _subscribe(client, endpoint: str, headers=ALICE) -> str:
    response = client.post(
        "/v1/push/subscriptions", json=subscription_body(endpoint), headers=headers
    )
    assert response.status_code == 201
    return response.json()["id"]


def _reminder(container, title="보고서 제출", user="alice", at=AT_KST) -> tuple[str, str]:
    conv = container.conversations.create(user, "대화")
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(
            uow, user, title, None, remind_at=at, reminder_conversation_id=conv.id
        )
        uow.commit()
    return todo.id, conv.id


def _notices(container, conv_id: str) -> list[str]:
    with container.uow_factory() as uow:
        return [m.content for m in uow.messages.list_all(conv_id) if m.role is Role.NOTICE]


def test_reminder_push_text():
    """5.3: 제목은 고정 문장, 본문은 할 일 제목 그대로, 늦은 알림은 다른 제목."""
    assert notices.reminder_push("t1", "보고서", "c1", late=False) == PushMessage(
        "reminder", "AI 비서 알림", "보고서", "c1", "reminder-t1"
    )
    assert notices.reminder_push("t1", "보고서", "c1", late=True).title == "AI 비서 늦은 알림"


def test_sent_reminder_is_pushed_to_every_subscription(container, client, clock, fake_push):
    """AC24-2: 메시지를 남기고, 등록마다 한 번, 할 일 제목만 싣는다."""
    _subscribe(client, E1)
    clock.advance(seconds=1)  # 등록 순서는 created_at으로 (I-15)
    _subscribe(client, E2)
    todo_id, conv = _reminder(container)
    clock.set(AT + timedelta(seconds=5))

    assert container.reminders.run_due() == RunResult(sent=1)

    assert _notices(container, conv) == ["알림: 보고서 제출"]
    assert [(s.endpoint, s.ttl_s, s.urgency) for s in fake_push.sent] == [
        (E1, 3600, "high"),
        (E2, 3600, "high"),
    ]
    expected = {
        "v": 1,
        "kind": "reminder",
        "title": "AI 비서 알림",
        "body": "보고서 제출",
        "conversation_id": conv,
        "tag": f"reminder-{todo_id}",
    }
    assert fake_push.payloads(E1) == [expected]
    assert fake_push.payloads(E2) == [expected]
    assert container.reminders.run_due() == RunResult()  # 다시 보내지 않음
    assert len(fake_push.sent) == 2


def test_late_reminder_has_late_title(container, client, clock, fake_push):
    _subscribe(client, E1)
    _reminder(container)
    clock.set(AT + timedelta(minutes=10))
    assert container.reminders.run_due() == RunResult(sent=1, late=1)
    assert [p["title"] for p in fake_push.payloads()] == ["AI 비서 늦은 알림"]
    assert [p["body"] for p in fake_push.payloads()] == ["보고서 제출"]


def test_missed_deferred_and_other_users_get_no_push(container, client, clock, fake_push):
    _subscribe(client, E1)
    _subscribe(client, E2, headers={"X-User-Id": "bob"})
    _reminder(container, at="2026-12-12T13:00:00+09:00")
    clock.set(datetime(2026, 12, 13, 4, 1, tzinfo=UTC))  # 24시간 1분 늦음 → MISSED
    assert container.reminders.run_due() == RunResult(missed=1)
    assert fake_push.sent == []

    _reminder(container, at="2026-12-13T13:10:00+09:00")
    now = datetime(2026, 12, 13, 4, 10, tzinfo=UTC)
    with container.uow_factory(write=True) as uow:
        uow.send_leases.acquire("alice", "lease", now, now + timedelta(seconds=90))
        uow.commit()
    clock.set(now)
    assert container.reminders.run_due() == RunResult(deferred=1)
    assert fake_push.sent == []


def test_gone_is_removed_failed_is_kept_and_message_stays(container, client, clock, fake_push):
    """AC24-3: 푸시 결과와 상관없이 메시지·알림 상태는 그대로."""
    first = _subscribe(client, E1)
    second = _subscribe(client, E2)
    fake_push.gone.add(E1)
    fake_push.failing.add(E2)
    todo_id, conv = _reminder(container)
    clock.set(AT)

    assert container.reminders.run_due() == RunResult(sent=1)

    assert _notices(container, conv) == ["알림: 보고서 제출"]
    with container.uow_factory() as uow:
        assert uow.todos.get(todo_id, "alice").reminder_state is ReminderState.SENT
    ids = [s["id"] for s in client.get("/v1/push", headers=ALICE).json()["subscriptions"]]
    assert ids == [second] and first not in ids
    assert fake_push.sent == []


def test_unsubscribed_or_unavailable_sends_nothing_but_message_stays(container, client, clock):
    """AC24-4(끈 뒤 보내지 않음)·AC24-5(키 없음은 메시지만)."""
    sub = _subscribe(client, E1)
    assert client.delete(f"/v1/push/subscriptions/{sub}", headers=ALICE).status_code == 204
    _, conv = _reminder(container)
    clock.set(AT)
    container.reminders.run_due()
    assert _notices(container, conv) == ["알림: 보고서 제출"]
    assert container.push.sent == []


def test_unavailable_push_keeps_message(clock):
    off = FakePush(available=False)
    c = build_container(
        Settings(_env_file=None, database_url="sqlite://", llm_provider="fake"),
        clock=clock,
        push=off,
    )
    try:
        _, conv = _reminder(c)
        clock.set(AT)
        assert c.reminders.run_due() == RunResult(sent=1)
        assert _notices(c, conv) == ["알림: 보고서 제출"]
        assert off.sent == []
    finally:
        c.engine.dispose()


def test_push_goes_after_every_message_is_committed(container, client, clock, fake_push):
    """5.1-3: 확인 한 번은 메시지를 모두 남긴 뒤 끝에 모아 보낸다."""
    _subscribe(client, E1)
    _, conv_a = _reminder(container, title="첫째")
    _, conv_b = _reminder(container, title="둘째", at="2026-12-13T09:01:00+09:00")
    seen: list[list[str]] = []
    real_send = fake_push.send

    def spy(target, message, ttl_s, urgency):
        seen.append(_notices(container, conv_a) + _notices(container, conv_b))
        return real_send(target, message, ttl_s, urgency)

    fake_push.send = spy
    clock.set(AT + timedelta(minutes=2))
    assert container.reminders.run_due() == RunResult(sent=2)
    assert seen == [["알림: 첫째", "알림: 둘째"]] * 2
    assert [p["body"] for p in fake_push.payloads()] == ["첫째", "둘째"]


def test_retry_after_seq_conflict_pushes_once(container, client, clock, fake_push):
    _subscribe(client, E1)
    _reminder(container)
    clock.set(AT)
    errors = [SeqConflictError()]

    class Flaky:  # 첫 쓰기 트랜잭션만 순번 충돌, 한 번 다시 한다
        def __call__(self, write: bool = False):
            if write and errors:
                raise errors.pop()
            return container.uow_factory(write)

    service = ReminderService(Flaky(), clock, PushNotifier(container.uow_factory, fake_push))
    assert service.run_due() == RunResult(sent=1)
    assert len(fake_push.sent) == 1


def test_two_concurrent_runs_push_once(tmp_path, clock):
    """9.4 마지막 행: 리마인더 확인 둘이 겹쳐도 잡은 쪽만 푸시한다."""
    push = FakePush()
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path}/app.db", llm_provider="fake"
    )
    c = build_container(settings, clock=clock, push=push)
    try:
        keys = ua_keys()
        c.push_subscriptions.register("alice", E1, keys.p256dh, keys.auth)
        _reminder(c)
        clock.set(AT)
        barrier = threading.Barrier(2)
        results: list[RunResult] = []

        def run():
            service = ReminderService(c.uow_factory, clock, c.push_notifier)
            barrier.wait(5)
            results.append(service.run_due())

        threads = [threading.Thread(target=run) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        assert sum(r.sent for r in results) == 1
        assert len(push.sent) == 1
    finally:
        c.engine.dispose()


def test_logs_have_no_title_or_endpoint(container, client, clock, fake_push, caplog):
    _subscribe(client, E1)
    _reminder(container, title="비밀 제목")
    clock.set(AT)
    with caplog.at_level(logging.DEBUG):
        container.reminders.run_due()
    # 기대 바뀜 (KAN-62 D2, spec 5.1): 요약 줄 끝에 skipped 칸
    assert "push run sent=1 gone=0 failed=0 dropped=0 skipped=0" in caplog.messages
    assert "비밀" not in caplog.text and "fcm.googleapis.com" not in caplog.text
