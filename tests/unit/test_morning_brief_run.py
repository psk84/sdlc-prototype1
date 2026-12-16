"""아침 브리핑 보내기 `MorningBriefService.run_due` (KAN-54 spec 6.1·6.2·12장, POL-67, W-10~W-14).

저장소는 `memory_or_pg(db)`(`[sqlite]` 메모리, `[pg]` CI `pg` 잡), 푸시는 `FakePush`. LLM 없음.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.repositories import (
    SqlMessageRepository,
    SqlUnitOfWorkFactory,
)
from app.adapters.outbound.push.fake import FakePush
from app.application import morning_brief_service as mbs
from app.application.morning_brief_service import BriefRunResult, MorningBriefService
from app.application.ports import SeqConflictError
from app.application.push_notifier import PushNotifier
from app.application.todo_service import TodoService
from app.domain.models import (
    BriefResult,
    Conversation,
    Message,
    PushSubscription,
    Role,
)
from tests.pg import memory_or_pg

TODAY = date(2026, 12, 13)
AT_0500 = datetime(2026, 12, 12, 20, 0, tzinfo=UTC)  # 12-13 05:00 KST
AT_0800_05 = datetime(2026, 12, 12, 23, 0, 5, tzinfo=UTC)  # 12-13 08:00:05 KST
AT_1100 = datetime(2026, 12, 13, 2, 0, 0, tzinfo=UTC)  # 08:00 + 정확히 3시간
ENDPOINT = "https://fcm.googleapis.com/fcm/send/e-1"


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(AT_0500)


@pytest.fixture
def push() -> FakePush:
    return FakePush()


@pytest.fixture
def service(uow_factory, clock, push) -> MorningBriefService:
    return MorningBriefService(uow_factory, clock, notifier=PushNotifier(uow_factory, push))


def enable(service: MorningBriefService, user: str = "alice", time: str = "08:00") -> None:
    """그날 시각 전(05:00)에 켠다. 지나서 켜면 다음 날부터다(W-10)."""
    service.update(user, True, time)


def add_todo(uow_factory, clock, user: str, title: str, due: str | None = None) -> None:
    with uow_factory(write=True) as uow:
        TodoService(clock).add(uow, user, title, due)
        uow.commit()
    clock.advance(seconds=1)  # 만든 순서를 시계로 (I-15)


def add_conversation(uow_factory, clock, user: str, conv_id: str) -> None:
    with uow_factory(write=True) as uow:
        now = clock.now()
        uow.conversations.add(Conversation(conv_id, user, "대화", now, now))
        uow.commit()
    clock.advance(seconds=1)


def notices_of(uow_factory, user: str = "alice") -> list[Message]:
    with uow_factory() as uow:
        found = []
        for conv in uow.conversations.list(user, 100, 0):
            found += [m for m in uow.messages.list_all(conv.id) if m.role is Role.NOTICE]
        return found


def last_result(uow_factory, user: str = "alice") -> BriefResult | None:
    with uow_factory() as uow:
        row = uow.morning_briefs.get(user)
        return row.last_result if row else None


def ready(service, uow_factory, clock, user: str = "alice") -> None:
    """켜고, 대화 하나, OPEN 할 일 하나(기한 오늘)."""
    enable(service, user)
    add_conversation(uow_factory, clock, user, f"conv-{user}")
    add_todo(uow_factory, clock, user, "보고서", "2026-12-13")


def test_nothing_due_reads_once_and_logs_nothing(service, uow_factory, clock, caplog):
    ready(service, uow_factory, clock)
    clock.set(AT_0800_05 - timedelta(seconds=10))  # 07:59:55
    with caplog.at_level(logging.INFO, logger="app.morning_brief"):
        assert service.run_due() == BriefRunResult()
    assert caplog.records == []
    assert notices_of(uow_factory) == []


def test_sends_once_to_latest_conversation_and_logs_without_titles(
    service, uow_factory, clock, push, caplog
):
    ready(service, uow_factory, clock)
    add_conversation(uow_factory, clock, "alice", "conv-new")  # 가장 최근 대화
    clock.set(AT_0800_05)
    with caplog.at_level(logging.DEBUG):
        assert service.run_due() == BriefRunResult(sent=1)
    [msg] = notices_of(uow_factory)
    assert msg.conversation_id == "conv-new"
    assert msg.content == (
        "아침 브리핑: 오늘 할 일 1개\n기한 지남 0개\n오늘 마감 1개: 보고서\n남은 일 0개"
    )
    assert msg.created_at == AT_0800_05
    assert last_result(uow_factory) is BriefResult.SENT
    with uow_factory() as uow:
        assert uow.conversations.get("conv-new", "alice").last_message_at == AT_0800_05
    brief_lines = [r.getMessage() for r in caplog.records if r.name == "app.morning_brief"]
    assert brief_lines == [
        "morning brief sent user=alice",
        "morning brief run sent=1 empty=0 late=0 deferred=0 skipped=0 failed=0",
    ]
    assert "보고서" not in caplog.text and "아침 브리핑" not in caplog.text
    assert push.sent == []  # 등록이 없으면 보내지 않는다
    assert service.run_due() == BriefRunResult()  # 하루 한 번
    assert len(notices_of(uow_factory)) == 1


def test_user_without_conversation_gets_new_conversation(service, uow_factory, clock):
    enable(service)
    add_todo(uow_factory, clock, "alice", "보고서")
    clock.set(AT_0800_05)
    assert service.run_due() == BriefRunResult(sent=1)
    with uow_factory() as uow:
        [conv] = uow.conversations.list("alice", 10, 0)
    assert conv.title == "새 대화"
    assert [m.conversation_id for m in notices_of(uow_factory)] == [conv.id]


def test_push_goes_after_commit_with_counts_only(service, uow_factory, clock, push):
    ready(service, uow_factory, clock)
    with uow_factory(write=True) as uow:
        uow.push_subscriptions.add(PushSubscription("sub-1", "alice", ENDPOINT, "p", "a", AT_0500))
        uow.commit()
    clock.set(AT_0800_05)
    assert service.run_due() == BriefRunResult(sent=1)
    [sent] = push.sent
    assert (sent.endpoint, sent.ttl_s, sent.urgency) == (ENDPOINT, 10800, "normal")
    assert sent.message.kind == "brief"
    assert sent.message.body == "오늘 할 일 1개: 기한 지남 0, 오늘 마감 1, 남은 일 0"
    assert sent.message.conversation_id == "conv-alice"
    assert sent.message.tag == "brief-2026-12-13"
    assert "보고서" not in json.dumps(push.payloads(), ensure_ascii=False)


@pytest.mark.parametrize(
    ("at", "outcome", "result"),
    [
        (datetime(2026, 12, 13, 1, 30, tzinfo=UTC), BriefRunResult(sent=1), BriefResult.SENT),
        (AT_1100, BriefRunResult(sent=1), BriefResult.SENT),  # 정확히 3시간 (W-13)
        (AT_1100 + timedelta(seconds=1), BriefRunResult(late=1), BriefResult.LATE),
    ],
    ids=["2h30", "3h", "3h+1s"],
)
def test_late_limit_boundaries(service, uow_factory, clock, caplog, at, outcome, result):
    ready(service, uow_factory, clock)
    clock.set(at)
    with caplog.at_level(logging.INFO, logger="app.morning_brief"):
        assert service.run_due() == outcome
    assert last_result(uow_factory) is result
    assert len(notices_of(uow_factory)) == (1 if result is BriefResult.SENT else 0)
    if result is BriefResult.LATE:
        assert "morning brief skipped user=alice reason=late" in caplog.text


def test_late_day_then_next_morning_sends(service, uow_factory, clock):
    ready(service, uow_factory, clock)
    clock.set(datetime(2026, 12, 13, 2, 30, 5, tzinfo=UTC))  # 11:30
    assert service.run_due() == BriefRunResult(late=1)
    clock.set(datetime(2026, 12, 13, 23, 0, 5, tzinfo=UTC))  # 다음 날 08:00:05
    assert service.run_due() == BriefRunResult(sent=1)
    assert len(notices_of(uow_factory)) == 1


def test_no_open_todos_is_empty_for_the_whole_day(service, uow_factory, clock, caplog):
    """W-11: OPEN 0개로 건너뛴 날은 나중에 할 일이 생겨도 그날 다시 보내지 않는다."""
    enable(service)
    clock.set(AT_0800_05)
    with caplog.at_level(logging.INFO, logger="app.morning_brief"):
        assert service.run_due() == BriefRunResult(empty=1)
    assert "morning brief skipped user=alice reason=empty" in caplog.text
    assert last_result(uow_factory) is BriefResult.EMPTY
    add_todo(uow_factory, clock, "alice", "새 일")
    clock.set(datetime(2026, 12, 13, 0, 0, tzinfo=UTC))  # 09:00
    assert service.run_due() == BriefRunResult()
    assert notices_of(uow_factory) == []


def test_send_in_progress_defers_to_next_check(service, uow_factory, clock, caplog):
    """W-12: 답하는 중(전송 표시)이면 그날을 잡지 않고 다음 확인으로."""
    ready(service, uow_factory, clock)
    clock.set(AT_0800_05)
    with uow_factory(write=True) as uow:
        assert uow.send_leases.acquire(
            "alice", "lease-1", AT_0800_05, AT_0800_05 + timedelta(seconds=90)
        )
        uow.commit()
    with caplog.at_level(logging.INFO, logger="app.morning_brief"):
        assert service.run_due() == BriefRunResult(deferred=1)
    assert "morning brief deferred user=alice reason=send_in_progress" in caplog.text
    assert last_result(uow_factory) is None
    with uow_factory(write=True) as uow:
        uow.send_leases.release("alice", "lease-1")
        uow.commit()
    assert service.run_due() == BriefRunResult(sent=1)


def test_seq_conflict_is_retried_once(service, uow_factory, clock, monkeypatch):
    ready(service, uow_factory, clock)
    real_add = SqlMessageRepository.add
    calls = {"n": 0}

    def flaky_add(self, message):
        calls["n"] += 1
        if calls["n"] == 1:
            raise SeqConflictError()
        return real_add(self, message)

    monkeypatch.setattr(SqlMessageRepository, "add", flaky_add)
    clock.set(AT_0800_05)
    assert service.run_due() == BriefRunResult(sent=1)
    assert calls["n"] == 2
    assert len(notices_of(uow_factory)) == 1
    assert last_result(uow_factory) is BriefResult.SENT


def test_seq_conflict_twice_rolls_back_and_next_check_sends(
    service, uow_factory, clock, monkeypatch, caplog
):
    ready(service, uow_factory, clock)

    def always_conflict(self, message):
        raise SeqConflictError()

    monkeypatch.setattr(SqlMessageRepository, "add", always_conflict)
    clock.set(AT_0800_05)
    with caplog.at_level(logging.WARNING, logger="app.morning_brief"):
        assert service.run_due() == BriefRunResult(failed=1)
    assert "morning brief failed user=alice reason=SeqConflictError" in caplog.text
    assert last_result(uow_factory) is None  # 그날은 잡히지 않았다
    monkeypatch.undo()
    clock.advance(seconds=15)
    assert service.run_due() == BriefRunResult(sent=1)


def test_other_failure_skips_only_that_user(service, uow_factory, clock, push, monkeypatch, caplog):
    for user in ("alice", "bob"):
        ready(service, uow_factory, clock, user)
    real_add = SqlMessageRepository.add

    def fail_for_alice(self, message):
        if message.user_id == "alice":
            raise RuntimeError(f"boom {message.content}")
        return real_add(self, message)

    monkeypatch.setattr(SqlMessageRepository, "add", fail_for_alice)
    clock.set(AT_0800_05)
    with caplog.at_level(logging.WARNING, logger="app.morning_brief"):
        assert service.run_due() == BriefRunResult(sent=1, failed=1)
    assert "morning brief failed user=alice reason=RuntimeError" in caplog.text
    assert "보고서" not in caplog.text
    monkeypatch.undo()
    assert last_result(uow_factory, "alice") is None
    assert len(notices_of(uow_factory, "bob")) == 1


class _SteppingClock(FixedClock):
    """`now()`를 부를 때마다 다음 시각을 준다(①과 ② 사이에 시각이 바뀐 경우를 만든다)."""

    def __init__(self, times: list[datetime]) -> None:
        super().__init__(times[0])
        self._times = list(times)

    def now(self) -> datetime:
        if len(self._times) > 1:
            return self._times.pop(0)
        return self._times[0]


def test_not_yet_is_counted_but_not_logged(uow_factory, caplog):
    """① 후보로 읽은 뒤 ②에서 시각이 아직이면 되돌린다(세지만 로그 없음)."""
    setup = MorningBriefService(uow_factory, FixedClock(AT_0500))
    enable(setup)
    with uow_factory(write=True) as uow:
        TodoService(FixedClock(AT_0500)).add(uow, "alice", "보고서", None)
        uow.commit()
    # ① 08:00:05 (후보) → ② 다음 날 KST 날짜로 바뀌어 그날 08:00 전(이론상 꼴)
    clock = _SteppingClock([AT_0800_05, datetime(2026, 12, 13, 15, 0, 5, tzinfo=UTC)])
    with caplog.at_level(logging.INFO, logger="app.morning_brief"):
        assert MorningBriefService(uow_factory, clock).run_due() == BriefRunResult(not_yet=1)
    assert caplog.records == []
    assert last_result(uow_factory) is None


class _ChangeBeforeClaim:
    """① 읽기 뒤, ② 쓰기 트랜잭션을 열기 직전에 한 번 `change()`를 부르는 uow 팩토리."""

    def __init__(self, inner, change) -> None:
        self._inner = inner
        self._change = change

    def __call__(self, write: bool = False):
        if write and self._change is not None:
            change, self._change = self._change, None
            change()
        return self._inner(write=write)


@pytest.mark.parametrize(
    ("enabled", "time"), [(False, None), (True, "08:30")], ids=["turned_off", "moved"]
)
def test_settings_changed_between_read_and_claim_is_skipped(
    service, uow_factory, clock, enabled, time
):
    """① 뒤 설정을 끄거나 시각을 바꾸면 ②의 조건부 갱신이 0행이라 건너뛴다 (spec 6.1, 9.4)."""
    ready(service, uow_factory, clock)
    clock.set(AT_0800_05)
    racing = MorningBriefService(
        _ChangeBeforeClaim(uow_factory, lambda: service.update("alice", enabled, time)), clock
    )
    assert racing.run_due() == BriefRunResult(skipped=1)
    assert notices_of(uow_factory) == []
    assert last_result(uow_factory) is None


def test_batch_limit_leaves_the_rest_for_next_check(service, uow_factory, clock, monkeypatch):
    monkeypatch.setattr(mbs, "BRIEF_BATCH", 2)
    for user in ("u1", "u2", "u3"):
        ready(service, uow_factory, clock, user)
    clock.set(AT_0800_05)
    assert service.run_due() == BriefRunResult(sent=2)
    assert service.run_due() == BriefRunResult(sent=1)
