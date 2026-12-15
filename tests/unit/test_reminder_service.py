"""리마인더 보내기 `ReminderService.run_due` (KAN-47 spec 6.1부터 6.4까지, POL-51·52, W-6~W-9).

시계는 FixedClock(2026-12-12 12:00 KST). 알림은 그 뒤로 정하고 clock.set으로 지나게 한 뒤
`container.reminders.run_due()`를 직접 부른다(확인 작업 스레드는 테스트에서 꺼져 있다, 6.5).
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.orm import SendLeaseRow
from app.application import notices
from app.application.ports import SeqConflictError
from app.application.reminder_service import BATCH, ReminderService, RunResult
from app.config import Settings
from app.container import build_container
from app.domain.models import ReminderState, Role, Todo, TodoStatus

AT = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)  # 2026-12-13 09:00 KST
AT_KST = "2026-12-13T09:00:00+09:00"


def _add(container, title="보고서", user="alice", conversation_id=None, at=AT_KST) -> str:
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(
            uow, user, title, None, remind_at=at, reminder_conversation_id=conversation_id
        )
        uow.commit()
    return todo.id


def _todo(container, todo_id: str, user: str = "alice") -> Todo:
    with container.uow_factory() as uow:
        todo = uow.todos.get(todo_id, user)
    assert todo is not None
    return todo


def _messages(container, conversation_id):
    with container.uow_factory() as uow:
        return list(uow.messages.list_all(conversation_id))


def _notices(container, user="alice"):
    """그 사용자의 모든 대화에 있는 알림 메시지 (대화 id, 본문)."""
    with container.uow_factory() as uow:
        out = []
        for conv in uow.conversations.list(user, 100, 0):
            out += [
                (conv.id, m.content)
                for m in uow.messages.list_all(conv.id)
                if m.role is Role.NOTICE
            ]
        return out


def _conversation(container, user="alice", title="대화"):
    conv = container.conversations.create(user, title)
    return conv.id


# ---- 문장 (6.4) ----


def test_notice_sentences():
    assert notices.reminder("보고서", AT, late=False) == "알림: 보고서"
    assert notices.reminder("보고서", AT, late=True) == "늦은 알림: 보고서 (12월 13일 09:00 알림)"
    # 월·일은 앞 0 없이, 시·분은 두 자리, 한국 시간
    jan = datetime(2027, 1, 4, 22, 5, tzinfo=UTC)  # 2027-01-05 07:05 KST
    assert notices.reminder("운동", jan, late=True) == "늦은 알림: 운동 (1월 5일 07:05 알림)"


# ---- 보통 알림 (AC21-2) ----


def test_sends_once_in_set_conversation(container, clock: FixedClock, fake_llm):
    conv = _conversation(container)
    todo_id = _add(container, conversation_id=conv)
    with container.uow_factory() as uow:
        user_count = uow.messages.count_user_messages(
            "alice", AT - timedelta(days=2), AT + timedelta(days=2)
        )
    clock.set(AT + timedelta(seconds=5))

    first = container.reminders.run_due()
    second = container.reminders.run_due()

    assert first == RunResult(sent=1)
    assert second == RunResult()
    msgs = _messages(container, conv)
    assert [(m.role, m.content, m.created_at) for m in msgs] == [
        (Role.NOTICE, "알림: 보고서", AT + timedelta(seconds=5))
    ]
    todo = _todo(container, todo_id)
    assert todo.reminder_state is ReminderState.SENT
    assert todo.reminder_fired_at == AT + timedelta(seconds=5)
    assert todo.remind_at == AT
    assert todo.reminder_conversation_id == conv
    assert (todo.status, todo.title, todo.due_date) == (TodoStatus.OPEN, "보고서", None)
    assert fake_llm.calls == []
    with container.uow_factory() as uow:
        assert (
            uow.messages.count_user_messages(
                "alice", AT - timedelta(days=2), AT + timedelta(days=2)
            )
            == user_count
        )
        assert uow.conversations.get(conv, "alice").last_message_at == AT + timedelta(seconds=5)


def test_not_due_yet(container, clock: FixedClock):
    todo_id = _add(container)
    clock.set(AT - timedelta(seconds=1))
    assert container.reminders.run_due() == RunResult()
    assert _todo(container, todo_id).reminder_state is ReminderState.SCHEDULED


def test_uses_current_title(container, clock: FixedClock):
    conv = _conversation(container)
    todo_id = _add(container, conversation_id=conv)
    with container.uow_factory(write=True) as uow:
        container.todo_service.update(uow, "alice", todo_id, title="새 제목")
        uow.commit()
    clock.set(AT)
    container.reminders.run_due()
    assert [m.content for m in _messages(container, conv)] == ["알림: 새 제목"]


# ---- 늦은 알림과 놓침 (6.2, AC21-5, W-6·W-7) ----


@pytest.mark.parametrize(
    ("late", "text", "state"),
    [
        (timedelta(minutes=4, seconds=59), "알림: 보고서", ReminderState.SENT),
        (timedelta(minutes=5), "늦은 알림: 보고서 (12월 13일 09:00 알림)", ReminderState.SENT),
        (
            timedelta(hours=23, minutes=59),
            "늦은 알림: 보고서 (12월 13일 09:00 알림)",
            ReminderState.SENT,
        ),
        (timedelta(hours=24), "늦은 알림: 보고서 (12월 13일 09:00 알림)", ReminderState.SENT),
        (timedelta(hours=24, microseconds=1), None, ReminderState.MISSED),
        (timedelta(hours=24, minutes=1), None, ReminderState.MISSED),
    ],
    ids=["4m59s", "5m", "23h59m", "24h", "24h+1us", "24h1m"],
)
def test_late_and_missed_boundaries(container, clock: FixedClock, late, text, state):
    conv = _conversation(container)
    todo_id = _add(container, conversation_id=conv)
    clock.set(AT + late)

    result = container.reminders.run_due()

    todo = _todo(container, todo_id)
    assert todo.reminder_state is state
    assert todo.reminder_fired_at == AT + late
    contents = [m.content for m in _messages(container, conv)]
    if text is None:
        assert contents == []
        assert result == RunResult(missed=1)
    else:
        assert contents == [text]
        is_late = late >= timedelta(minutes=5)
        assert result == RunResult(sent=1, late=1 if is_late else 0)


# ---- 대화 고르기 (6.3, AC21-9, W-9·W-16) ----


def test_api_set_goes_to_most_recent_conversation_at_send_time(container, client, clock):
    older = _conversation(container, title="먼저")
    clock.advance(seconds=1)
    newer = _conversation(container, title="나중")
    todo_id = _add(container, conversation_id=None)  # API로 정한 알림처럼 대화 없음
    # 정한 뒤에 older에 메시지가 생기면 보낼 때는 older가 가장 최근 대화다
    clock.advance(seconds=1)
    with container.uow_factory(write=True) as uow:
        uow.conversations.touch(older, clock.now())
        uow.commit()
    clock.set(AT)

    container.reminders.run_due()

    assert _notices(container) == [(older, "알림: 보고서")]
    assert _todo(container, todo_id).reminder_conversation_id == older
    assert [m.content for m in _messages(container, newer)] == []


def test_missing_or_foreign_conversation_falls_back_to_latest(container, clock):
    mine = _conversation(container)
    bobs = _conversation(container, user="bob")
    a = _add(container, conversation_id=bobs)  # 남의 대화는 쓰지 않는다
    b = _add(container, title="둘", conversation_id="no-such-conversation")
    clock.set(AT)

    assert container.reminders.run_due() == RunResult(sent=2)

    assert sorted(c for _, c in _notices(container)) == ["알림: 둘", "알림: 보고서"]
    assert {conv for conv, _ in _notices(container)} == {mine}
    assert _notices(container, "bob") == []
    assert _todo(container, a).reminder_conversation_id == mine
    assert _todo(container, b).reminder_conversation_id == mine


def test_no_conversation_creates_new_one(container, clock):
    todo_id = _add(container)
    clock.set(AT + timedelta(seconds=7))

    container.reminders.run_due()

    with container.uow_factory() as uow:
        convs = list(uow.conversations.list("alice", 10, 0))
    assert [(c.title, c.created_at, c.last_message_at) for c in convs] == [
        ("새 대화", AT + timedelta(seconds=7), AT + timedelta(seconds=7))
    ]
    assert _notices(container) == [(convs[0].id, "알림: 보고서")]
    assert _todo(container, todo_id).reminder_conversation_id == convs[0].id


def test_message_seq_follows_existing_messages(container, client, clock, fake_llm):
    conv = _conversation(container)
    fake_llm.queue("네")
    r = client.post(
        f"/v1/conversations/{conv}/messages",
        headers={"X-User-Id": "alice"},
        json={"content": "안녕"},
    )
    assert r.status_code == 201
    _add(container, conversation_id=conv)
    clock.set(AT)
    container.reminders.run_due()
    msgs = _messages(container, conv)
    assert [(m.seq, m.role) for m in msgs] == [
        (1, Role.USER),
        (2, Role.ASSISTANT),
        (3, Role.NOTICE),
    ]


# ---- 미룸·건너뜀·취소 (W-8, 6.6, AC21-4) ----


def test_deferred_while_send_in_progress_then_sent(container, clock):
    conv = _conversation(container)
    todo_id = _add(container, conversation_id=conv)
    clock.set(AT)
    with container.uow_factory(write=True) as uow:
        uow.send_leases.acquire("alice", "lease", AT, AT + timedelta(seconds=90))
        uow.commit()

    assert container.reminders.run_due() == RunResult(deferred=1)
    assert _todo(container, todo_id).reminder_state is ReminderState.SCHEDULED
    assert _messages(container, conv) == []

    with container.uow_factory(write=True) as uow:
        uow.send_leases.release("alice", "lease")
        uow.commit()
    assert container.reminders.run_due() == RunResult(sent=1)


def test_other_users_lease_does_not_defer(container, clock):
    _conversation(container)
    _add(container)
    clock.set(AT)
    with container.uow_factory(write=True) as uow:
        uow.session.add(SendLeaseRow(user_id="bob", lease_id="l", expires_at=AT + timedelta(1)))
        uow.commit()
    assert container.reminders.run_due() == RunResult(sent=1)


def test_missed_even_when_send_in_progress(container, clock):
    todo_id = _add(container)
    clock.set(AT + timedelta(hours=25))
    with container.uow_factory(write=True) as uow:
        uow.send_leases.acquire("alice", "lease", clock.now(), clock.now() + timedelta(seconds=90))
        uow.commit()
    assert container.reminders.run_due() == RunResult(missed=1)
    assert _todo(container, todo_id).reminder_state is ReminderState.MISSED


def test_completed_or_deleted_reminders_send_nothing(container, clock):
    conv = _conversation(container)
    a = _add(container, title="A", conversation_id=conv)
    b = _add(container, title="B", conversation_id=conv)
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", a)
        container.todo_service.delete(uow, "alice", b)
        uow.commit()
    clock.set(AT + timedelta(hours=1))
    assert container.reminders.run_due() == RunResult()
    assert _messages(container, conv) == []
    assert _todo(container, a).reminder_state is ReminderState.CANCELLED


class _HookedFactory:
    """첫 쓰기 트랜잭션 직전에 hook을 부른다: ①(읽기)과 ②(쓰기) 사이의 변경을 만든다."""

    def __init__(self, inner, hook):
        self._inner = inner
        self._hook = hook

    def __call__(self, write: bool = False):
        if write and self._hook is not None:
            hook, self._hook = self._hook, None
            hook()
        return self._inner(write)


@pytest.mark.parametrize("change", ["new_time", "off", "complete", "delete"])
def test_skipped_when_changed_between_read_and_claim(container, clock, change):
    conv = _conversation(container)
    todo_id = _add(container, conversation_id=conv)
    clock.set(AT + timedelta(minutes=1))

    def hook():
        with container.uow_factory(write=True) as uow:
            svc = container.todo_service
            if change == "new_time":
                svc.update(uow, "alice", todo_id, remind_at="2026-12-14T09:00:00+09:00")
            elif change == "off":
                svc.update(uow, "alice", todo_id, remind_at=None)
            elif change == "complete":
                svc.complete(uow, "alice", todo_id)
            else:
                svc.delete(uow, "alice", todo_id)
            uow.commit()

    service = ReminderService(_HookedFactory(container.uow_factory, hook), clock)
    assert service.run_due() == RunResult(skipped=1)
    assert _messages(container, conv) == []
    if change == "new_time":  # 새 시각은 그때 다시 due에 들어온다
        todo = _todo(container, todo_id)
        assert (todo.reminder_state, todo.reminder_fired_at) == (ReminderState.SCHEDULED, None)


# ---- 실패와 다시 하기 (6.1) ----


class _FlakyMessages:
    def __init__(self, inner, errors):
        self._inner = inner
        self._errors = errors

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def add(self, message):
        if self._errors:
            raise self._errors.pop(0)
        self._inner.add(message)


class _FlakyFactory:
    """쓰기 트랜잭션의 messages.add가 errors를 차례로 던진다."""

    def __init__(self, inner, errors):
        self._inner = inner
        self.errors = list(errors)

    def __call__(self, write: bool = False):
        uow = self._inner(write)
        factory = self

        class _Wrapped:
            def __enter__(self_inner):
                entered = uow.__enter__()
                entered.messages = _FlakyMessages(entered.messages, factory.errors)
                return entered

            def __exit__(self_inner, *exc):
                return uow.__exit__(*exc)

        return _Wrapped()


def test_seq_conflict_is_retried_once(container, clock):
    conv = _conversation(container)
    todo_id = _add(container, conversation_id=conv)
    clock.set(AT)
    service = ReminderService(_FlakyFactory(container.uow_factory, [SeqConflictError()]), clock)

    assert service.run_due() == RunResult(sent=1)
    assert [m.content for m in _messages(container, conv)] == ["알림: 보고서"]
    assert _todo(container, todo_id).reminder_state is ReminderState.SENT


def test_seq_conflict_twice_rolls_back_and_next_run_sends(container, clock, caplog):
    conv = _conversation(container)
    todo_id = _add(container, conversation_id=conv)
    clock.set(AT)
    errors = [SeqConflictError(), SeqConflictError()]
    service = ReminderService(_FlakyFactory(container.uow_factory, errors), clock)

    with caplog.at_level(logging.INFO, logger="app.reminder"):
        assert service.run_due() == RunResult(failed=1)
    todo = _todo(container, todo_id)
    assert (todo.reminder_state, todo.reminder_fired_at) == (ReminderState.SCHEDULED, None)
    assert _messages(container, conv) == []
    assert f"reminder send failed todo={todo_id} reason=SeqConflictError" in caplog.text

    assert service.run_due() == RunResult(sent=1)


def test_other_error_is_not_retried_and_does_not_block_others(container, clock):
    conv = _conversation(container)
    first = _add(container, title="첫째", conversation_id=conv)
    _add(container, title="둘째", conversation_id=conv, at="2026-12-13T09:01:00+09:00")
    clock.set(AT + timedelta(minutes=2))
    factory = _FlakyFactory(container.uow_factory, [RuntimeError("boom")])
    service = ReminderService(factory, clock)

    assert service.run_due() == RunResult(sent=1, failed=1)
    assert [m.content for m in _messages(container, conv)] == ["알림: 둘째"]
    assert _todo(container, first).reminder_state is ReminderState.SCHEDULED


# ---- 한 번에 100개 (6.1) ----


def test_batch_limit_oldest_first(tmp_path, clock):
    settings = Settings(
        _env_file=None,
        database_url="sqlite://",
        llm_provider="fake",
        reminder_pending_max=BATCH + 10,
    )
    c = build_container(settings, clock=clock)
    try:
        conv = _conversation(c)
        ids = []
        for i in range(BATCH + 1):
            at = (datetime(2026, 12, 13, 9, 0) + timedelta(minutes=i)).strftime(
                "%Y-%m-%dT%H:%M:00+09:00"
            )
            ids.append(_add(c, title=f"t{i}", conversation_id=conv, at=at))
        clock.set(AT + timedelta(hours=3))
        assert c.reminders.run_due().sent == BATCH
        assert _todo(c, ids[-1]).reminder_state is ReminderState.SCHEDULED  # 가장 덜 늦음
        assert _todo(c, ids[0]).reminder_state is ReminderState.SENT
        assert c.reminders.run_due() == RunResult(sent=1, late=1)
    finally:
        c.engine.dispose()


# ---- 동시 확인 (AC21-2, 6.6 첫 행) ----


def test_two_concurrent_runs_send_once(tmp_path, clock):
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path}/app.db", llm_provider="fake"
    )
    c = build_container(settings, clock=clock)
    try:
        conv = _conversation(c)
        _add(c, conversation_id=conv)
        clock.set(AT)
        barrier = threading.Barrier(2)
        results: list[RunResult] = []

        def run():
            service = ReminderService(c.uow_factory, clock)
            barrier.wait(5)
            results.append(service.run_due())

        threads = [threading.Thread(target=run) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        assert sum(r.sent for r in results) == 1
        assert sum(r.failed for r in results) == 0
        assert [m.content for m in _messages(c, conv)] == ["알림: 보고서"]
    finally:
        c.engine.dispose()


# ---- 로그 (12장, POL-17) ----


def test_logs_ids_and_counts_only(container, clock, caplog):
    conv = _conversation(container)
    sent = _add(container, title="비밀 제목", conversation_id=conv)
    missed = _add(container, title="비밀 둘", at="2026-12-12T13:00:00+09:00")
    clock.set(datetime(2026, 12, 13, 4, 1, tzinfo=UTC))  # sent 4시간 1분, missed 24시간 1분 늦음
    with caplog.at_level(logging.INFO, logger="app.reminder"):
        container.reminders.run_due()
    assert f"reminder sent todo={sent} late=true" in caplog.text
    assert f"reminder missed todo={missed}" in caplog.text
    assert "reminder run sent=1 missed=1 deferred=0 skipped=0 failed=0" in caplog.text
    assert "비밀" not in caplog.text
    assert "알림:" not in caplog.text


def test_no_run_log_when_nothing_happens(container, caplog):
    with caplog.at_level(logging.INFO, logger="app.reminder"):
        assert container.reminders.run_due() == RunResult()
    assert "reminder run" not in caplog.text
