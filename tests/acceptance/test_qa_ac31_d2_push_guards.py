"""QA `AC31-5` (KAN-62 PR D2, spec 5장): 저장된 주소 다시 검사·보내기 한 번 전체 시간 상한.

기준: spec 5.1(규칙 밖 저장 주소는 포트를 안 부르고 `skipped`, 등록 유지, 로그에 주소 없음),
5.2(막히는 전송도 상한 + 0.5초 안에 `FAILED reason=timeout`, 풀 4개가 막혀도 다음 보내기가 영원히
굶지 않음), SQ-D4. 하네스: 실제 `WebPushSender` + 시험용 전송 함수(네트워크 없음).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.push.webpush import WebPushSender
from app.application.ports import PushMessage, PushOutcome, PushTarget
from app.domain.models import PushSubscription
from tests.acceptance.helpers import create_conversation, h
from tests.acceptance.test_qa_ac24_push_sending import (
    FCM,
    REMIND_UTC,
    SUBJECT,
    WALL,
    Recorder,
    make_app,
    notice_texts,
    register,
    seed_reminder,
    sub_ids,
    vapid_pair,
)
from tests.push_keys import subscription_body, ua_keys

GOOD = FCM + "qa-good"
MESSAGE = PushMessage("reminder", "AI 비서 알림", "보고서 제출", "conv-1", "reminder-t1")

# (이름, 주소, 규칙 밖인가). None은 등록 API가 받는지로 정한다(저장된 규칙과 같은 기준)
CANDIDATES = [
    ("http", "http://fcm.googleapis.com/fcm/send/x", True),
    ("other-host", "https://evil.example.com/fcm/send/x", True),
    ("ip-v4", "https://192.168.0.10/fcm/send/x", True),
    ("ip-loopback", "https://127.0.0.1/fcm/send/x", True),
    ("ip-v6", "https://[::1]/fcm/send/x", True),
    ("userinfo", "https://user@fcm.googleapis.com/fcm/send/x", True),
    ("userinfo-trick", "https://fcm.googleapis.com@evil.example.com/fcm/send/x", True),
    ("port-8443", "https://fcm.googleapis.com:8443/fcm/send/x", True),
    ("suffix-trick", "https://fcm.googleapis.com.evil.example.com/fcm/send/x", True),
    ("prefix-trick", "https://evilfcm.googleapis.com.example/fcm/send/x", True),
    ("underscore-host", "https://fcm_googleapis.com/fcm/send/x", True),
    ("file", "file:///etc/hosts", True),
    ("ftp", "ftp://fcm.googleapis.com/x", True),
    ("fragment", "https://fcm.googleapis.com/fcm/send/x#frag", True),
    ("leading-space", " https://fcm.googleapis.com/fcm/send/x", True),
    ("uppercase-host", "https://FCM.GOOGLEAPIS.COM/fcm/send/x", None),
    ("trailing-dot", "https://fcm.googleapis.com./fcm/send/x", None),
    ("port-443", "https://fcm.googleapis.com:443/fcm/send/x", None),
]


def store_raw(container, endpoint: str, n: int, user: str = "alice") -> str:
    """등록 API를 거치지 않고 저장소에 바로 넣는다(옛 데이터·손으로 고친 행)."""
    sub_id = f"qa-raw-{n}"
    keys = ua_keys()
    with container.uow_factory(write=True) as uow:
        uow.push_subscriptions.add(
            PushSubscription(
                sub_id, user, endpoint, keys.p256dh, keys.auth, REMIND_UTC - timedelta(hours=n + 1)
            )
        )
        uow.commit()
    return sub_id


def real_sender(transport, timeout_s: float = 5.0) -> WebPushSender:
    public, private, _ = vapid_pair()
    return WebPushSender(private, public, SUBJECT, timeout_s, transport, lambda: WALL)


@pytest.mark.parametrize(
    ("name", "endpoint", "invalid"), CANDIDATES, ids=[c[0] for c in CANDIDATES]
)
def test_qa_ac31_5_stored_endpoint_outside_the_rules_is_skipped(
    name, endpoint, invalid, tmp_path, clock, caplog
):
    transport = Recorder()
    sender = real_sender(transport)
    app = make_app(tmp_path, clock, sender)
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        create_conversation(client)
        good_id = register(client, GOOD, ua_keys(), clock)
        # 등록 API가 받는 주소인지(= 저장된 규칙)를 기준으로 삼는다
        probe = client.post(
            "/v1/push/subscriptions",
            json=subscription_body(endpoint.replace("/send/x", "/send/probe"), ua_keys()),
            headers=h("bob"),
        )
        rule_rejects = probe.status_code == 400
        if invalid is not None:
            assert rule_rejects is invalid, (name, probe.status_code)
        raw_id = store_raw(container, endpoint, 1)
        seed_reminder(container, "보고서 제출")
        clock.set(REMIND_UTC + timedelta(seconds=5))
        caplog.clear()
        with caplog.at_level(logging.DEBUG):
            container.reminders.run_due()

        urls = [c[0] for c in transport.calls]
        assert notice_texts(client) == ["알림: 보고서 제출"]  # 대화 알림 메시지는 저장
        with container.uow_factory() as uow:
            kept = {s.id for s in uow.push_subscriptions.list("alice")}
        assert kept == {good_id, raw_id}  # 등록 유지 (SQ-D4)
        summary = [m for m in caplog.messages if m.startswith("push run ")]
        if rule_rejects:
            assert urls == [GOOD], urls  # 규칙 밖 주소로는 전송 함수가 불리지 않음
            assert summary == ["push run sent=1 gone=0 failed=0 dropped=0 skipped=1"], summary
            assert f"push send skipped subscription={raw_id} reason=invalid_endpoint" in (
                caplog.messages
            )
        else:
            assert GOOD in urls and len(urls) == 2, urls  # 규칙 안이면 그대로 보냄
            assert summary == ["push run sent=2 gone=0 failed=0 dropped=0 skipped=0"], summary
        blob = caplog.text
        for fragment in (
            endpoint.strip(),
            "evil.example.com",
            "192.168",
            "127.0.0.1",
            "etc/hosts",
            "8443",
            "googleapis",
            "보고서",
        ):
            assert fragment not in blob, fragment
    app.state.container.engine.dispose()


def test_qa_ac31_5_all_endpoints_skipped_does_not_resend_next_run(tmp_path, clock, caplog):
    transport = Recorder()
    app = make_app(tmp_path, clock, real_sender(transport))
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        create_conversation(client)
        raw_id = store_raw(container, "http://fcm.googleapis.com/x", 1)
        seed_reminder(container, "보고서 제출")
        clock.set(REMIND_UTC + timedelta(seconds=5))
        container.reminders.run_due()
        clock.advance(minutes=2)
        container.reminders.run_due()
        assert transport.calls == []
        assert notice_texts(client) == ["알림: 보고서 제출"]  # 한 번만
        with container.uow_factory() as uow:
            assert [s.id for s in uow.push_subscriptions.list("alice")] == [raw_id]
    app.state.container.engine.dispose()


def test_qa_ac31_5_invalid_ones_first_do_not_stop_the_good_one(tmp_path, clock):
    # 뒤섞인 목록: 규칙 밖 하나가 앞에 있어도 뒤의 정상 등록은 받는다
    transport = Recorder()
    app = make_app(tmp_path, clock, real_sender(transport))
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as client:
        create_conversation(client)
        store_raw(container, "https://evil.example.com/x", 1)
        store_raw(container, "http://fcm.googleapis.com/y", 2)
        register(client, GOOD, ua_keys(), clock)
        seed_reminder(container, "보고서 제출")
        clock.set(REMIND_UTC + timedelta(seconds=5))
        container.reminders.run_due()
        assert [c[0] for c in transport.calls] == [GOOD]
    app.state.container.engine.dispose()


# --- 전체 시간 상한 ---------------------------------------------------------------------------


def target(sub_id: str = "sub-1") -> PushTarget:
    keys = ua_keys()
    return PushTarget(sub_id, GOOD, keys.p256dh, keys.auth)


def test_qa_ac31_5_blocked_send_returns_failed_timeout_within_cap_plus_half_second(caplog):
    release = threading.Event()

    def stuck(url, headers, body, timeout):
        release.wait(10)
        return 201

    sender = real_sender(stuck, timeout_s=0.3)
    try:
        started = time.monotonic()
        with caplog.at_level(logging.DEBUG, logger="app.push"):
            outcome = sender.send(target(), MESSAGE, 3600, "high")
        elapsed = time.monotonic() - started
    finally:
        release.set()
    assert outcome is PushOutcome.FAILED
    assert 0.3 <= elapsed < 0.3 + 0.5, elapsed
    assert caplog.messages == ["push send failed subscription=sub-1 reason=timeout"]
    assert "googleapis" not in caplog.text and "보고서" not in caplog.text


def test_qa_ac31_5_slow_drip_that_never_hits_a_socket_limit_still_ends_at_the_cap():
    # 소켓 제한에 안 걸리는 느린 응답(작은 조각을 계속 흘림)을 흉내: 시험 전송이 오래 돈다
    done = threading.Event()

    def drip(url, headers, body, timeout):
        for _ in range(100):
            if done.wait(0.05):
                break
        return 201

    sender = real_sender(drip, timeout_s=0.25)
    try:
        started = time.monotonic()
        outcome = sender.send(target(), MESSAGE, 3600, "high")
        elapsed = time.monotonic() - started
    finally:
        done.set()
    assert outcome is PushOutcome.FAILED
    assert elapsed < 0.25 + 0.5, elapsed


def test_qa_ac31_5_fast_send_is_not_slowed_by_the_pool():
    sender = real_sender(Recorder(), timeout_s=5)
    started = time.monotonic()
    outcomes = [sender.send(target(), MESSAGE, 3600, "high") for _ in range(20)]
    assert outcomes == [PushOutcome.SENT] * 20
    assert time.monotonic() - started < 2.0


def test_qa_ac31_5_each_blocked_send_is_bounded_and_next_send_recovers_after_release():
    release = threading.Event()
    calls: list[int] = []

    def transport(url, headers, body, timeout):
        calls.append(1)
        if len(calls) <= 4:
            release.wait(10)  # 처음 넷(풀 크기)은 막힘
        return 201

    sender = real_sender(transport, timeout_s=0.2)
    try:
        # 동시에 막힌 넷
        results: list[tuple[PushOutcome, float]] = []

        def one():
            t0 = time.monotonic()
            results.append((sender.send(target(), MESSAGE, 3600, "high"), time.monotonic() - t0))

        threads = [threading.Thread(target=one) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(5)
        assert [r[0] for r in results] == [PushOutcome.FAILED] * 4
        assert all(r[1] < 0.2 + 0.5 for r in results), results
        # 풀이 꽉 찬 채 다음 보내기: 줄을 서다 같은 상한으로 timeout (무한정 기다리지 않음)
        t0 = time.monotonic()
        assert sender.send(target(), MESSAGE, 3600, "high") is PushOutcome.FAILED
        assert time.monotonic() - t0 < 0.2 + 0.5
    finally:
        release.set()
    # 막힌 작업이 끝난 뒤에는 다음 보내기가 다시 성공한다(굶지 않음)
    time.sleep(0.3)
    deadline = time.monotonic() + 3
    outcome = None
    while time.monotonic() < deadline:
        outcome = sender.send(target(), MESSAGE, 3600, "high")
        if outcome is PushOutcome.SENT:
            break
    assert outcome is PushOutcome.SENT


def test_qa_ac31_5_send_that_timed_out_in_the_queue_does_not_go_out_later():
    # 줄만 서다 timeout을 보고한 보내기가 나중에 몰래 실제로 나가면 안 된다(보고와 실제가 어긋남)
    release = threading.Event()
    seen: list[str] = []

    def transport(url, headers, body, timeout):
        seen.append(url)
        release.wait(10)
        return 201

    sender = real_sender(transport, timeout_s=0.15)
    outcomes = []
    try:
        for _ in range(6):  # 풀(4)을 넘는 둘은 줄에서 timeout
            outcomes.append(sender.send(target(), MESSAGE, 3600, "high"))
    finally:
        release.set()
    assert outcomes == [PushOutcome.FAILED] * 6
    time.sleep(0.5)
    assert len(seen) <= 4, f"timeout으로 보고한 보내기 {len(seen) - 4}건이 풀이 비자 뒤늦게 나감"


def test_qa_ac31_5_run_with_blocked_transport_finishes_near_cap_and_stores_notice(
    tmp_path, clock, caplog
):
    release = threading.Event()

    def stuck(url, headers, body, timeout):
        release.wait(10)
        return 201

    sender = real_sender(stuck, timeout_s=0.3)
    app = make_app(tmp_path, clock, sender)
    container = app.state.container
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            create_conversation(client)
            id1 = register(client, GOOD, ua_keys(), clock)
            seed_reminder(container, "보고서 제출")
            clock.set(REMIND_UTC + timedelta(seconds=5))
            started = time.monotonic()
            with caplog.at_level(logging.DEBUG):
                container.reminders.run_due()
            elapsed = time.monotonic() - started
            assert elapsed < 0.3 + 0.5, elapsed
            assert notice_texts(client) == ["알림: 보고서 제출"]
            assert sub_ids(client) == [id1]  # timeout은 실패: 등록 유지
            assert f"push send failed subscription={id1} reason=timeout" in caplog.messages
            assert "push run sent=0 gone=0 failed=1 dropped=0 skipped=0" in caplog.messages
    finally:
        release.set()
    app.state.container.engine.dispose()
