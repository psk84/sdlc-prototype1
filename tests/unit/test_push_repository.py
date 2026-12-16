"""푸시 등록 저장소 (KAN-54 spec 9.1·9.3, POL-66, W-2). sqlite·pg 둘로 돈다 (KAN-55 spec 5.1.4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.application.ports import PushEndpointTakenError
from app.domain.models import PushSubscription
from tests.pg import memory_or_pg

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def sub(n: int, user: str = "alice", seconds: int = 0, **kw) -> PushSubscription:
    values = {
        "id": f"sub-{n}",
        "user_id": user,
        "endpoint": f"https://fcm.googleapis.com/fcm/send/e-{n}",
        "p256dh": f"key-{n}",
        "auth": f"auth-{n}",
        "created_at": NOW + timedelta(seconds=seconds),
    }
    values.update(kw)
    return PushSubscription(**values)


def add_all(factory, *subs: PushSubscription) -> None:
    with factory(write=True) as uow:
        for s in subs:
            uow.push_subscriptions.add(s)
        uow.commit()


def test_add_list_and_by_endpoint_round_trip(uow_factory):
    add_all(uow_factory, sub(2, seconds=1), sub(1), sub(3, user="bob"))
    with uow_factory() as uow:
        listed = uow.push_subscriptions.list("alice")
        found = uow.push_subscriptions.by_endpoint("https://fcm.googleapis.com/fcm/send/e-3")
        missing = uow.push_subscriptions.by_endpoint("https://fcm.googleapis.com/fcm/send/none")
    assert [s.id for s in listed] == ["sub-1", "sub-2"]  # created_at 오름차순
    assert listed[0] == sub(1)
    assert listed[0].created_at.tzinfo is not None
    assert found == sub(3, user="bob")  # 모든 사용자에서 찾는다
    assert missing is None


def test_list_ties_on_created_at_break_by_id(uow_factory):
    add_all(uow_factory, sub(2, id="b"), sub(1, id="a"), sub(3, id="c"))
    with uow_factory() as uow:
        assert [s.id for s in uow.push_subscriptions.list("alice")] == ["a", "b", "c"]


def test_same_endpoint_for_another_user_raises_taken(uow_factory):
    add_all(uow_factory, sub(1))
    with uow_factory(write=True) as uow, pytest.raises(PushEndpointTakenError):
        uow.push_subscriptions.add(sub(9, user="bob", endpoint=sub(1).endpoint))
    with uow_factory() as uow:
        assert uow.push_subscriptions.list("bob") == []
        assert uow.push_subscriptions.list("alice") == [sub(1)]


def test_update_keys_keeps_id_and_created_at(uow_factory):
    add_all(uow_factory, sub(1))
    with uow_factory(write=True) as uow:
        uow.push_subscriptions.update_keys("sub-1", "new-key", "new-auth")
        uow.commit()
    with uow_factory() as uow:
        (stored,) = uow.push_subscriptions.list("alice")
    assert stored == sub(1, p256dh="new-key", auth="new-auth")


def test_delete_only_own_row(uow_factory):
    add_all(uow_factory, sub(1))
    with uow_factory(write=True) as uow:
        assert uow.push_subscriptions.delete("sub-1", "bob") is False
        assert uow.push_subscriptions.delete("nope", "alice") is False
        assert uow.push_subscriptions.delete("sub-1", "alice") is True
        uow.commit()
    with uow_factory() as uow:
        assert uow.push_subscriptions.list("alice") == []


def test_trim_keeps_newest_and_leaves_other_users(uow_factory):
    add_all(
        uow_factory,
        *(sub(n, seconds=n) for n in range(1, 8)),
        sub(20, user="bob"),
    )
    with uow_factory(write=True) as uow:
        assert uow.push_subscriptions.trim("alice", 5) == 2
        assert uow.push_subscriptions.trim("alice", 5) == 0
        uow.commit()
    with uow_factory() as uow:
        assert [s.id for s in uow.push_subscriptions.list("alice")] == [
            f"sub-{n}" for n in range(3, 8)
        ]
        assert [s.id for s in uow.push_subscriptions.list("bob")] == ["sub-20"]


def test_trim_tie_on_created_at_drops_smallest_id(uow_factory):
    add_all(uow_factory, *(sub(n, id=f"id-{n}") for n in range(1, 4)))
    with uow_factory(write=True) as uow:
        assert uow.push_subscriptions.trim("alice", 2) == 1
        uow.commit()
    with uow_factory() as uow:
        assert [s.id for s in uow.push_subscriptions.list("alice")] == ["id-2", "id-3"]


def test_trim_never_drops_the_protected_row(uow_factory):
    """시각이 같거나(같은 시계 값) 앞서도(파드 시계 차이) 방금 넣은 등록은 남는다 (R-1, AC24-6)."""
    add_all(uow_factory, *(sub(n, id=f"id-{n}", seconds=1) for n in range(2, 4)), sub(1, id="id-1"))
    with uow_factory(write=True) as uow:
        assert uow.push_subscriptions.trim("alice", 2, protect="id-1") == 1
        uow.commit()
    with uow_factory() as uow:
        assert [s.id for s in uow.push_subscriptions.list("alice")] == ["id-1", "id-3"]


def test_lock_user_runs_inside_write_transaction(uow_factory):
    add_all(uow_factory, sub(1))
    with uow_factory(write=True) as uow:
        uow.push_subscriptions.lock_user("alice")
        uow.push_subscriptions.lock_user("nobody")  # 행이 없어도 오류 없음 (W-24)
        uow.push_subscriptions.add(sub(2, seconds=1))
        uow.commit()
    with uow_factory() as uow:
        assert len(uow.push_subscriptions.list("alice")) == 2


@pytest.mark.pg
def test_lock_user_blocks_second_session_on_postgresql(pg_url, pg_admin):
    """PostgreSQL에서 `lock_user`는 같은 사용자의 다른 쓰기 세션을 기다리게 한다 (spec 9.3·9.4)."""
    import threading

    from tests.pg import database_name, wait_for_lock_wait

    engine = memory_or_pg(pg_url)
    factory = SqlUnitOfWorkFactory(engine)
    add_all(factory, sub(1))
    done = threading.Event()
    try:
        with factory(write=True) as first:
            first.push_subscriptions.lock_user("alice")

            def second() -> None:
                with factory(write=True) as uow:
                    uow.push_subscriptions.lock_user("alice")
                    done.set()

            worker = threading.Thread(target=second)
            worker.start()
            wait_for_lock_wait(pg_admin, database_name(pg_url))
            assert not done.is_set()
            first.commit()
        worker.join(10)
        assert done.is_set()
    finally:
        engine.dispose()


def test_delete_ids_removes_only_given_rows_across_users(uow_factory):
    """만료 등록 지우기 (KAN-54 spec 5.2-c, 9.3). 사용자를 가리지 않고, 없는 id는 세지 않는다."""
    add_all(uow_factory, sub(1), sub(2), sub(3, user="bob"))
    with uow_factory(write=True) as uow:
        removed = uow.push_subscriptions.delete_ids(["sub-1", "sub-3", "sub-404"])
        nothing = uow.push_subscriptions.delete_ids([])
        uow.commit()
    with uow_factory() as uow:
        left = [s.id for s in uow.push_subscriptions.list("alice")]
        left += [s.id for s in uow.push_subscriptions.list("bob")]
    assert (removed, nothing, left) == (2, 0, ["sub-2"])
