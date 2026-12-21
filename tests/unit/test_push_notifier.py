"""푸시 보내기 `PushNotifier.send` (KAN-54 spec 5.1·5.2, POL-66, W-6·W-7·W-8, 12장·14장).

저장소는 파일 SQLite(트랜잭션을 쥐는지 보려고), 포트는 `FakePush`나 테스트 안의 작은 가짜다.
네트워크는 쓰지 않는다.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.adapters.outbound.push.fake import FakePush
from app.application.ports import PushMessage, PushOutcome, PushTarget
from app.application.push_notifier import (
    PUSH_RUN_BUDGET_S,
    PushItem,
    PushNotifier,
    PushRunResult,
)
from app.domain.models import PushSubscription

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
REMINDER = PushMessage("reminder", "AI 비서 알림", "보고서 제출", "conv-1", "reminder-t1")
BRIEF = PushMessage("brief", "AI 비서 아침 브리핑", "오늘 할 일 1개", "conv-2", "brief-2026-12-13")


def endpoint(n: int) -> str:
    return f"https://fcm.googleapis.com/fcm/send/e-{n}"


@pytest.fixture
def factory(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path}/app.db")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def add_subs(factory, user: str, *numbers: int) -> None:
    with factory(write=True) as uow:
        for n in numbers:
            uow.push_subscriptions.add(
                PushSubscription(
                    f"sub-{n}", user, endpoint(n), f"p-{n}", f"a-{n}", NOW + timedelta(seconds=n)
                )
            )
        uow.commit()


def sub_ids(factory, user: str) -> list[str]:
    with factory() as uow:
        return [s.id for s in uow.push_subscriptions.list(user)]


def test_sends_to_every_subscription_of_each_user_with_ttl_and_urgency(factory):
    add_subs(factory, "alice", 1, 2)
    add_subs(factory, "bob", 3)
    push = FakePush()
    result = PushNotifier(factory, push).send(
        [PushItem("alice", REMINDER), PushItem("bob", BRIEF), PushItem("carol", REMINDER)]
    )
    assert result == PushRunResult(sent=3)
    assert [(s.endpoint, s.message, s.ttl_s, s.urgency) for s in push.sent] == [
        (endpoint(1), REMINDER, 3600, "high"),
        (endpoint(2), REMINDER, 3600, "high"),
        (endpoint(3), BRIEF, 10800, "normal"),
    ]


def test_gone_subscriptions_are_removed_and_failed_ones_kept(factory, caplog):
    """W-6: 404·410(GONE)만 지우고, 그 밖 실패는 남기며 다시 보내지 않는다."""
    add_subs(factory, "alice", 1, 2, 3)
    push = FakePush()
    push.gone.add(endpoint(1))
    push.failing.add(endpoint(2))
    with caplog.at_level(logging.INFO, logger="app.push"):
        result = PushNotifier(factory, push).send([PushItem("alice", REMINDER)])
    assert result == PushRunResult(sent=1, gone=1, failed=1)
    assert [s.endpoint for s in push.sent] == [endpoint(3)]
    assert sub_ids(factory, "alice") == ["sub-2", "sub-3"]
    lines = [r.getMessage() for r in caplog.records]
    assert "push subscription removed subscription=sub-1 reason=gone" in lines
    # 기대 바뀜 (KAN-62 D2, spec 5.1·6장): 요약 줄 끝에 skipped 칸
    assert "push run sent=1 gone=1 failed=1 dropped=0 skipped=0" in lines


def test_unavailable_port_or_no_items_reads_nothing():
    class NoDb:
        def __call__(self, write: bool = False):
            raise AssertionError("DB를 읽으면 안 된다")

    off = FakePush(available=False)
    assert PushNotifier(NoDb(), off).send([PushItem("alice", REMINDER)]) == PushRunResult()
    assert PushNotifier(NoDb(), FakePush()).send([]) == PushRunResult()
    assert off.sent == []


def test_budget_drops_the_rest_without_sending(factory):
    """W-8: 시작부터 30초가 넘으면 남은 등록은 보내지 않고 dropped로 센다."""
    add_subs(factory, "alice", 1, 2)
    add_subs(factory, "bob", 3)
    clock = [100.0]
    push = FakePush()

    class Slow:
        available = True
        public_key = "k"

        def send(self, target, message, ttl_s, urgency):
            clock[0] += PUSH_RUN_BUDGET_S  # 첫 보내기가 예산을 다 씀
            return push.send(target, message, ttl_s, urgency)

    notifier = PushNotifier(factory, Slow(), monotonic=lambda: clock[0])
    result = notifier.send([PushItem("alice", REMINDER), PushItem("bob", REMINDER)])
    assert result == PushRunResult(sent=2, dropped=1)  # 정확히 30초는 아직 보냄
    assert [s.endpoint for s in push.sent] == [endpoint(1), endpoint(2)]


def test_port_exception_counts_as_failed_and_continues(factory, caplog):
    add_subs(factory, "alice", 1, 2)

    class Buggy:
        available = True
        public_key = "k"

        def send(self, target, message, ttl_s, urgency):
            if target.subscription_id == "sub-1":
                raise RuntimeError(target.endpoint)
            return PushOutcome.SENT

    with caplog.at_level(logging.INFO, logger="app.push"):
        result = PushNotifier(factory, Buggy()).send([PushItem("alice", REMINDER)])
    assert result == PushRunResult(sent=1, failed=1)
    assert "push send failed subscription=sub-1 reason=error" in caplog.messages
    assert sub_ids(factory, "alice") == ["sub-1", "sub-2"]


def test_remove_failure_is_logged_and_does_not_raise(factory, caplog):
    add_subs(factory, "alice", 1)
    push = FakePush()
    push.gone.add(endpoint(1))

    class Broken:
        def __call__(self, write: bool = False):
            if write:
                raise RuntimeError("db down")
            return factory()

    with caplog.at_level(logging.INFO, logger="app.push"):
        result = PushNotifier(Broken(), push).send([PushItem("alice", REMINDER)])
    assert result == PushRunResult(gone=1)
    assert "push subscription remove failed reason=RuntimeError" in caplog.messages
    assert sub_ids(factory, "alice") == ["sub-1"]  # 다음 푸시 때 다시 GONE이 와서 지운다


def test_no_transaction_held_while_sending(factory):
    """spec 14장: 보내는 동안 열린 UnitOfWork가 없고, 다른 쓰기 트랜잭션이 바로 열린다."""
    add_subs(factory, "alice", 1, 2)
    open_count = [0]

    class Counted:
        def __init__(self, write: bool) -> None:
            self._uow = factory(write)

        def __enter__(self):
            open_count[0] += 1
            return self._uow.__enter__()

        def __exit__(self, *exc):
            open_count[0] -= 1
            return self._uow.__exit__(*exc)

    seen: list[tuple[int, float]] = []

    class Port:
        available = True
        public_key = "k"

        def send(self, target, message, ttl_s, urgency):
            started = datetime.now(UTC)
            with factory(write=True) as uow:  # 파일 SQLite BEGIN IMMEDIATE
                uow.push_subscriptions.update_keys(target.subscription_id, "p", "a")
                uow.commit()
            seen.append((open_count[0], (datetime.now(UTC) - started).total_seconds()))
            return PushOutcome.GONE

    result = PushNotifier(lambda write=False: Counted(write), Port()).send(
        [PushItem("alice", REMINDER)]
    )
    assert result == PushRunResult(gone=2)
    assert [count for count, _ in seen] == [0, 0]
    assert all(waited < 1.0 for _, waited in seen)  # 잠금을 기다리지 않음(기다리면 5초)
    assert sub_ids(factory, "alice") == []


def test_logs_have_no_endpoint_keys_or_payload(factory, caplog):
    add_subs(factory, "alice", 1, 2, 3)
    push = FakePush()
    push.gone.add(endpoint(1))
    push.failing.add(endpoint(2))
    with caplog.at_level(logging.DEBUG):
        PushNotifier(factory, push).send([PushItem("alice", REMINDER)])
    text = caplog.text
    assert caplog.records
    for secret in ("fcm.googleapis.com", "p-1", "a-1", "보고서 제출", "conv-1", "reminder-t1"):
        assert secret not in text


def test_target_carries_stored_keys(factory):
    add_subs(factory, "alice", 7)
    seen: list[PushTarget] = []

    class Port:
        available = True
        public_key = "k"

        def send(self, target, message, ttl_s, urgency):
            seen.append(target)
            return PushOutcome.SENT

    PushNotifier(factory, Port()).send([PushItem("alice", REMINDER)])
    assert seen == [PushTarget("sub-7", endpoint(7), "p-7", "a-7")]


def test_one_users_read_failure_does_not_skip_the_others(factory, caplog, monkeypatch):
    """7b 리뷰 R-1: 한 사용자의 등록 읽기가 실패하면 로그 한 줄(예외 이름만), 다음 사용자로 간다."""
    from app.adapters.outbound.persistence.repositories import SqlPushSubscriptionRepository

    add_subs(factory, "alice", 1)
    add_subs(factory, "bob", 2)
    add_subs(factory, "carol", 3)
    real_list = SqlPushSubscriptionRepository.list

    def flaky_list(self, user_id):
        if user_id == "bob":
            raise RuntimeError(f"db down for {endpoint(2)}")
        return real_list(self, user_id)

    monkeypatch.setattr(SqlPushSubscriptionRepository, "list", flaky_list)
    push = FakePush()
    with caplog.at_level(logging.DEBUG, logger="app.push"):
        result = PushNotifier(factory, push).send(
            [PushItem("alice", REMINDER), PushItem("bob", BRIEF), PushItem("carol", BRIEF)]
        )
    assert result == PushRunResult(sent=2)
    assert [s.endpoint for s in push.sent] == [endpoint(1), endpoint(3)]
    lines = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert lines == ["push subscriptions read failed reason=RuntimeError"]
    assert "fcm.googleapis.com" not in caplog.text
    monkeypatch.undo()
    assert sub_ids(factory, "bob") == ["sub-2"]  # 지우지 않는다
