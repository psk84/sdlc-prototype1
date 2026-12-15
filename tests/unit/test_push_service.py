"""푸시 등록 서비스 (KAN-54 spec 4.1~4.3·9.3, POL-66, W-2·W-3·W-4)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.adapters.outbound.push.fake import FakePush
from app.application.ports import PushEndpointTakenError
from app.application.push_service import PushService
from app.domain.errors import (
    InvalidRequestError,
    PushSubscriptionNotFoundError,
    PushUnavailableError,
)
from tests.push_keys import ua_keys

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def endpoint(n: int) -> str:
    return f"https://fcm.googleapis.com/fcm/send/t-{n}"


@pytest.fixture
def factory():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def service(factory, clock) -> PushService:
    return PushService(factory, clock, FakePush())


def register(service: PushService, user: str, n: int, keys=None):
    keys = keys or ua_keys()
    return service.register(user, endpoint(n), keys.p256dh, keys.auth)


def test_status_lists_own_subscriptions_and_public_key(service, clock):
    first = register(service, "alice", 1)
    clock.advance(seconds=1)
    second = register(service, "alice", 2)
    register(service, "bob", 3)
    status = service.status("alice")
    assert status.available is True
    assert status.public_key == service._push.public_key
    assert [s.id for s in status.subscriptions] == [
        first.subscription.id,
        second.subscription.id,
    ]


def test_new_registration_is_created_with_clock_time(service):
    keys = ua_keys()
    result = register(service, "alice", 1, keys)
    assert result.created is True
    sub = result.subscription
    assert (sub.user_id, sub.endpoint, sub.p256dh, sub.auth) == (
        "alice",
        endpoint(1),
        keys.p256dh,
        keys.auth,
    )
    assert sub.created_at == NOW


def test_same_user_same_endpoint_updates_keys_only(service, clock):
    first = register(service, "alice", 1).subscription
    clock.advance(minutes=5)
    keys = ua_keys()
    again = register(service, "alice", 1, keys)
    assert again.created is False
    assert again.subscription.id == first.id
    assert again.subscription.created_at == NOW  # W-3: 처음 시각 그대로
    (stored,) = service.status("alice").subscriptions
    assert (stored.id, stored.p256dh, stored.auth, stored.created_at) == (
        first.id,
        keys.p256dh,
        keys.auth,
        NOW,
    )


def test_other_users_endpoint_moves_to_new_user(service, clock):
    old = register(service, "alice", 1).subscription
    clock.advance(seconds=1)
    moved = register(service, "bob", 1)
    assert moved.created is True
    assert moved.subscription.id != old.id
    assert service.status("alice").subscriptions == []
    assert [s.id for s in service.status("bob").subscriptions] == [moved.subscription.id]


def test_sixth_registration_drops_the_oldest(service, clock):
    ids = []
    for n in range(1, 7):
        ids.append(register(service, "alice", n).subscription.id)
        clock.advance(seconds=1)
    listed = service.status("alice").subscriptions
    assert [s.id for s in listed] == ids[1:]
    assert endpoint(1) not in {s.endpoint for s in listed}


def test_sixth_registration_is_kept_when_times_are_equal(factory):
    """시계가 같은 값을 주어도 6번째(201로 알린 등록)는 남고 앞의 것 하나만 지운다 (R-1, AC24-6)."""
    service = PushService(factory, FixedClock(NOW), FakePush())
    for i in range(10):  # 시각이 같으면 uuid 순서가 우연히 정해지므로 사용자 열 명으로
        user = f"u-{i}"
        for n in range(1, 7):
            last = register(service, user, 100 * i + n)
        listed = service.status(user).subscriptions
        assert len(listed) == 5
        assert last.subscription.id in {s.id for s in listed}


def test_moving_an_endpoint_does_not_count_against_old_owner(service, clock):
    for n in range(1, 6):
        register(service, "alice", n)
        clock.advance(seconds=1)
    register(service, "bob", 3)
    assert len(service.status("alice").subscriptions) == 4
    assert len(service.status("bob").subscriptions) == 1


def test_unavailable_push_rejects_registration_before_checking_input(factory, clock):
    service = PushService(factory, clock, FakePush(available=False))
    with pytest.raises(PushUnavailableError):
        service.register("alice", "http://bad", "x", "y")
    status = service.status("alice")
    assert (status.available, status.public_key, list(status.subscriptions)) == (False, None, [])


def test_unavailable_push_still_shows_and_deletes_existing(factory, clock):
    sub = register(PushService(factory, clock, FakePush()), "alice", 1).subscription
    off = PushService(factory, clock, FakePush(available=False))
    assert [s.id for s in off.status("alice").subscriptions] == [sub.id]
    off.delete("alice", sub.id)  # W-4
    assert off.status("alice").subscriptions == []


def test_invalid_input_stores_nothing(service):
    keys = ua_keys()
    with pytest.raises(InvalidRequestError):
        service.register("alice", "https://example.com/x", keys.p256dh, keys.auth)
    assert service.status("alice").subscriptions == []


def test_delete_own_and_not_found(service):
    sub = register(service, "alice", 1).subscription
    with pytest.raises(PushSubscriptionNotFoundError):
        service.delete("bob", sub.id)
    with pytest.raises(PushSubscriptionNotFoundError):
        service.delete("alice", "no-such-id")
    service.delete("alice", sub.id)
    with pytest.raises(PushSubscriptionNotFoundError):
        service.delete("alice", sub.id)


class _StaleFirstRead:
    """첫 쓰기 트랜잭션의 `by_endpoint`가 다른 트랜잭션의 저장을 못 본 것처럼 None을 준다.

    그러면 `add`가 유일 위반(`PushEndpointTakenError`)을 내고 서비스는 처음부터 한 번 다시 한다.
    """

    def __init__(self, factory, misses: int = 1) -> None:
        self._factory = factory
        self.misses = misses
        self.writes = 0

    def __call__(self, write: bool = False):
        uow = self._factory(write)
        if not write:
            return uow
        self.writes += 1
        outer = self

        class Wrapped:
            def __enter__(self):
                inner = uow.__enter__()
                repo = inner.push_subscriptions
                real = repo.by_endpoint

                def by_endpoint(value):
                    if outer.misses > 0:
                        outer.misses -= 1
                        return None
                    return real(value)

                repo.by_endpoint = by_endpoint
                return inner

            def __exit__(self, *exc):
                return uow.__exit__(*exc)

        return Wrapped()


def test_endpoint_conflict_is_retried_once(factory, clock):
    first = register(PushService(factory, clock, FakePush()), "alice", 1).subscription
    hooked = _StaleFirstRead(factory, misses=1)
    result = register(PushService(hooked, clock, FakePush()), "alice", 1)
    assert hooked.writes == 2
    assert result.created is False and result.subscription.id == first.id


def test_second_conflict_is_raised(factory, clock):
    register(PushService(factory, clock, FakePush()), "alice", 1)
    hooked = _StaleFirstRead(factory, misses=2)
    with pytest.raises(PushEndpointTakenError):
        register(PushService(hooked, clock, FakePush()), "bob", 1)
    assert hooked.writes == 2
    assert len(PushService(factory, clock, FakePush()).status("alice").subscriptions) == 1
