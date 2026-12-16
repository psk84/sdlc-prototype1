"""30일 지우기 (KAN-56 spec 6.6, POL-62, W-15, W-19, 리뷰 10a S-2). PR 10b.

`[sqlite]`(메모리)·`[pg]` 둘로 돈다. 두 파드 동시 지우기는 `[sqlite]` 파일 DB와 `[pg]`.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.orm import CallAccessLogRow, CallLineRow, CallRow
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.call_service import PURGE_BATCH, CallService, TickResult
from app.domain.models import CallStatus, Conversation, Role, ShareItem
from tests.pg import memory_or_pg
from tests.unit.test_call_repository import make_call

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
DELETED = "통화 요약은 30일이 지나 지웠어요."
SHARE = (ShareItem("생년월일", "1990-01-02"),)


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


def _ended_call(uow_factory, clock, share=SHARE, script="asks_private"):
    """통화를 걸어 끝까지 돌린다: 줄·요약·요약 알림이 생긴다. 끝난 서비스와 통화 id."""
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        uow.calls.add(make_call(1, status=CallStatus.DIALING, placed_at=NOW, share=share))
        uow.commit()
    port = PracticeTelephony()
    port.queue(script)
    service = CallService(uow_factory, clock, True, port)
    service.place("alice", "call-1")
    clock.advance(seconds=20)
    service.run_due()
    call = _get(uow_factory)
    assert call.status is CallStatus.ENDED and call.summary
    return service


def _get(uow_factory, call_id: str = "call-1"):
    with uow_factory() as uow:
        return uow.calls.get("alice", call_id)


def _line_count(uow_factory) -> int:
    with uow_factory() as uow:
        return uow.session.scalar(select(func.count()).select_from(CallLineRow))


def _notices(uow_factory) -> list[str]:
    with uow_factory() as uow:
        return [m.content for m in uow.messages.list_all("conv-1") if m.role is Role.NOTICE]


def test_after_30_days_lines_summary_and_share_go_and_the_notice_changes(
    uow_factory, clock, caplog
):
    service = _ended_call(uow_factory, clock)
    ended_at = _get(uow_factory).ended_at
    summary = _get(uow_factory).summary
    assert _notices(uow_factory) == [summary]
    clock.set(ended_at + timedelta(days=30, minutes=1))
    with caplog.at_level(logging.INFO, logger="app.call"):
        service.run_due()
    call = _get(uow_factory)
    assert (call.summary, call.share, call.content_deleted_at) == (None, (), clock.now())
    assert _line_count(uow_factory) == 0
    assert _notices(uow_factory) == [DELETED]
    # 번호·이름·용건·상태·시각은 목록을 위해 남는다
    assert (call.callee_number, call.callee_name, call.task) == (
        "01012345678",
        "정비소",
        "수리 끝났는지 묻기",
    )
    assert (call.status, call.ended_at, call.summary_message_id is not None) == (
        CallStatus.ENDED,
        ended_at,
        True,
    )
    detail = service.detail("alice", "call-1")
    assert (detail.lines, detail.call.summary, detail.call.share) == ([], None, ())
    assert "call purge content=1 rows=0" in caplog.text
    for secret in (summary, "1990-01-02", "01012345678", "정비소", "생년월일"):
        assert secret not in caplog.text


@pytest.mark.parametrize("age", [timedelta(days=29), timedelta(days=30)])
def test_calls_ended_30_days_ago_or_later_are_kept(uow_factory, clock, age):
    service = _ended_call(uow_factory, clock)
    clock.set(_get(uow_factory).ended_at + age)  # 경계: ended_at < now − 30일만 지운다
    service.run_due()
    call = _get(uow_factory)
    assert call.content_deleted_at is None and call.summary is not None
    assert call.share == SHARE
    assert _line_count(uow_factory) > 0


def test_purge_runs_at_most_every_ten_minutes_per_pod(uow_factory, clock):
    service = _ended_call(uow_factory, clock)  # 끝내던 회차가 지우기를 한 번 돌렸다
    ended_at = _get(uow_factory).ended_at
    clock.set(NOW + timedelta(minutes=9, seconds=59))
    service.run_due()
    clock.set(ended_at + timedelta(days=30, minutes=1))
    service.run_due()  # 30일이 지나 처음 회차: 지난 지우기로부터 10분이 넘었다
    assert _get(uow_factory).content_deleted_at == clock.now()

    assert service.purge(clock.now()) == (0, 0)  # 다시 돌려도 바뀌는 것이 없다


def test_ten_minute_gate_skips_a_purge_before_it(uow_factory, clock):
    service = CallService(uow_factory, clock, True, PracticeTelephony())
    service.run_due()  # 첫 회차는 바로 지운다(지울 것 없음)
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        old = NOW - timedelta(days=31)
        uow.calls.add(make_call(1, status=CallStatus.ENDED, placed_at=old, ended_at=old))
        uow.commit()
    clock.advance(minutes=9)
    service.run_due()
    assert _get(uow_factory).content_deleted_at is None
    clock.advance(minutes=1)
    service.run_due()
    assert _get(uow_factory).content_deleted_at == clock.now()


def test_unplaced_requests_older_than_30_days_are_deleted(uow_factory, clock):
    old = NOW - timedelta(days=30, minutes=1)
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        for n, status in enumerate(
            [CallStatus.REQUESTED, CallStatus.DENIED, CallStatus.BLOCKED], start=1
        ):
            uow.calls.add(make_call(n, status=status, created_at=old))
            uow.calls.add(make_call(n + 10, status=status, created_at=NOW - timedelta(days=29)))
        uow.calls.add(
            make_call(20, status=CallStatus.ENDED, created_at=old, placed_at=old, ended_at=NOW)
        )
        uow.commit()
    service = CallService(uow_factory, clock, True, PracticeTelephony())
    assert service.purge(NOW) == (0, 3)
    with uow_factory() as uow:
        left = sorted(uow.session.scalars(select(CallRow.id)))
    assert left == ["call-11", "call-12", "call-13", "call-20"]


def test_access_logs_stay_after_purge(uow_factory, clock):
    service = _ended_call(uow_factory, clock)
    service.detail("alice", "call-1")
    clock.advance(days=31)
    service.purge(clock.now())
    with uow_factory() as uow:
        assert uow.session.scalar(select(func.count()).select_from(CallAccessLogRow)) == 1


def test_more_than_one_batch_is_purged_in_one_pass(uow_factory, clock):
    old = NOW - timedelta(days=31)
    count = PURGE_BATCH + 1
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        for n in range(1, count + 1):
            uow.calls.add(
                make_call(n, user=f"u{n}", status=CallStatus.ENDED, placed_at=old, ended_at=old)
            )
            uow.calls.add(make_call(n + 1000, user=f"u{n}", created_at=old))
        uow.commit()
    service = CallService(uow_factory, clock, True, PracticeTelephony())
    assert service.purge(NOW) == (count, count)
    assert service.purge(NOW) == (0, 0)


# ---- 읽기 실패 수 정리 (리뷰 10a S-2) ----


def test_purge_pass_forgets_failures_of_calls_that_are_no_longer_active(uow_factory, clock):
    service = CallService(uow_factory, clock, True, PracticeTelephony())
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        uow.calls.add(make_call(1, status=CallStatus.IN_PROGRESS, placed_at=NOW, started_at=NOW))
        uow.commit()
    service._failures.update({"call-1": 2, "ended-elsewhere": 2})
    assert service.run_due() == TickResult(active=1, advanced=0, ended=0)
    assert service._failures == {"call-1": 2}  # 진행 중인 통화의 수는 남는다
    service._failures["ended-elsewhere"] = 1
    clock.advance(minutes=5)
    service.run_due()
    assert "ended-elsewhere" in service._failures  # 지우기 회차(10분)에만 치운다
    clock.advance(minutes=5)
    service.run_due()
    assert service._failures == {}  # call-1은 5분에 끝나며 이 파드가 지웠다


def test_failures_are_kept_when_the_active_list_was_cut(uow_factory, clock, monkeypatch):
    from app.application import call_service

    monkeypatch.setattr(call_service, "TICK_CALLS_MAX", 1)
    service = CallService(uow_factory, clock, True, PracticeTelephony())
    with uow_factory(write=True) as uow:
        uow.conversations.add(Conversation("conv-1", "alice", "대화", NOW, NOW))
        uow.calls.add(make_call(1, status=CallStatus.IN_PROGRESS, placed_at=NOW, started_at=NOW))
        uow.commit()
    service._failures["beyond-the-list"] = 2
    service.run_due()
    assert service._failures == {"beyond-the-list": 2}


# ---- 두 파드가 같이 지움 (spec 15장: 결과가 같음) ----


def test_two_pods_purging_at_once_purge_each_call_once(db):
    engine = build_engine(db)
    run_migrations(engine)
    factory = SqlUnitOfWorkFactory(engine)
    clock = FixedClock(NOW)
    _ended_call(factory, clock)
    clock.advance(days=31)
    pods = [CallService(factory, clock, True, PracticeTelephony()) for _ in range(2)]
    barrier = threading.Barrier(2)
    results: list[tuple[int, int]] = []
    errors: list[BaseException] = []

    def run(pod: CallService) -> None:
        barrier.wait(5)
        try:
            results.append(pod.purge(clock.now()))
        except BaseException as exc:  # pragma: no cover - 실패 때만
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(p,)) for p in pods]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert errors == []
    assert sorted(results) == [(0, 0), (1, 0)]
    assert _notices(factory) == [DELETED]
    assert _line_count(factory) == 0
    engine.dispose()
