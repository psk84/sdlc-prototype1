"""승인 결정 3단계의 순번 충돌 한 번 다시 하기 (KAN-55 spec 5.2.3, `AC26-3`, 12장 로그).

SQLite에서는 쓰기가 차례로 돼 실제 충돌이 나지 않으므로, 3단계의 `messages.add`가
`SeqConflictError`를 내는 가짜 저장소로 확인한다. 실제 두 세션 재현은
`tests/acceptance/test_ac26_analysis_high.py`의 `[pg]` 테스트.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest

from app.adapters.outbound.persistence.orm import ActivityRecordRow, SendLeaseRow
from app.application.approval_service import APPLY_ATTEMPTS
from app.application.harness.approvals import ApprovalDraft
from app.application.ports import SeqConflictError
from app.domain.models import ApprovalStatus, Role

RETRY_LOG = "apply retry reason=seq_conflict"


class _FlakyMessages:
    def __init__(self, inner, errors: list[Exception]) -> None:
        self._inner = inner
        self._errors = errors

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def add(self, message) -> None:
        if self._errors:
            raise self._errors.pop(0)
        self._inner.add(message)


class _FlakyFactory:
    """쓰기 트랜잭션의 `messages.add`가 errors를 차례로 던진다(앞 쓰기는 롤백된다)."""

    def __init__(self, inner, errors: list[Exception]) -> None:
        self._inner = inner
        self.errors = list(errors)
        self.writes = 0

    def __call__(self, write: bool = False):
        uow = self._inner(write)
        factory = self
        if write:
            factory.writes += 1

        class _Wrapped:
            def __enter__(self_inner):
                entered = uow.__enter__()
                entered.messages = _FlakyMessages(entered.messages, factory.errors)
                return entered

            def __exit__(self_inner, *exc):
                return uow.__exit__(*exc)

        return _Wrapped()


def _seed(container, clock):
    """할 일 하나와 그 삭제 승인 요청 하나."""
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    draft = ApprovalDraft("a1", "r1", "delete_todo", {"todo_id": todo.id}, todo.id, "보고서")
    conv = container.conversations.create("alice", None)
    with container.uow_factory(write=True) as uow:
        uow.approvals.add(draft.to_approval("alice", conv.id, clock.now(), timedelta(hours=24)))
        uow.commit()
    return todo, draft.id, conv.id


def _flaky(container, monkeypatch, errors: list[Exception]) -> _FlakyFactory:
    factory = _FlakyFactory(container.uow_factory, errors)
    monkeypatch.setattr(container.approvals, "_uow", factory)
    return factory


def _rows(container, row_type) -> int:
    with container.uow_factory() as uow:
        return uow.session.query(row_type).count()


def test_ac26_3_apply_attempts_matches_chat():
    from app.application import chat_service

    assert APPLY_ATTEMPTS == chat_service.APPLY_ATTEMPTS == 2


@pytest.mark.parametrize(
    ("choice", "status", "records"),
    [("ONCE", ApprovalStatus.ALLOWED, 1), ("DENY", ApprovalStatus.DENIED, 0)],
)
def test_ac26_3_first_seq_conflict_is_retried_once(
    container, clock, monkeypatch, caplog, choice, status, records
):
    todo, approval_id, conv_id = _seed(container, clock)
    factory = _flaky(container, monkeypatch, [SeqConflictError()])
    caplog.set_level(logging.INFO, logger="app.approval")

    result = container.approvals.decide("alice", approval_id, choice)

    assert result.approval.status is status
    assert result.notice_message.role is Role.NOTICE
    assert factory.errors == [] and factory.writes == 3  # 잡기, 3단계 두 번
    retry = [r for r in caplog.records if r.getMessage() == RETRY_LOG]
    assert len(retry) == 1 and retry[0].levelno == logging.INFO
    with container.uow_factory() as uow:
        assert uow.approvals.get(approval_id, "alice").status is status
        notices = [m for m in uow.messages.list_all(conv_id) if m.role is Role.NOTICE]
        assert [m.id for m in notices] == [result.notice_message.id]  # 알림 하나
        deleted = uow.todos.get(todo.id, "alice") is None
    assert deleted is (choice == "ONCE")
    assert _rows(container, ActivityRecordRow) == records  # 기록을 두 번 쓰지 않는다
    assert _rows(container, SendLeaseRow) == 0


@pytest.mark.parametrize("choice", ["ONCE", "DENY"])
def test_ac26_3_second_seq_conflict_raises_and_releases_lease(
    container, clock, monkeypatch, caplog, choice
):
    todo, approval_id, conv_id = _seed(container, clock)
    _flaky(container, monkeypatch, [SeqConflictError(), SeqConflictError()])
    caplog.set_level(logging.INFO, logger="app.approval")

    with pytest.raises(SeqConflictError):
        container.approvals.decide("alice", approval_id, choice)

    assert [r.getMessage() for r in caplog.records].count(RETRY_LOG) == 1
    with container.uow_factory() as uow:
        assert uow.approvals.get(approval_id, "alice").status is ApprovalStatus.PENDING
        assert uow.messages.list_all(conv_id) == []
        assert uow.todos.get(todo.id, "alice") is not None  # 롤백됐다
    assert _rows(container, ActivityRecordRow) == 0
    assert _rows(container, SendLeaseRow) == 0  # decide가 표시를 풀었다

    # 표시가 풀려 다시 결정할 수 있다
    monkeypatch.undo()
    assert container.approvals.decide("alice", approval_id, choice).approval.status in (
        ApprovalStatus.ALLOWED,
        ApprovalStatus.DENIED,
    )


def test_ac26_3_other_errors_are_not_retried(container, clock, monkeypatch, caplog):
    _, approval_id, _ = _seed(container, clock)
    factory = _flaky(container, monkeypatch, [RuntimeError("boom")])
    caplog.set_level(logging.INFO, logger="app.approval")

    with pytest.raises(RuntimeError):
        container.approvals.decide("alice", approval_id, "DENY")

    assert factory.writes == 3  # 잡기, 3단계 한 번, 표시 풀기
    assert RETRY_LOG not in caplog.text
    assert _rows(container, SendLeaseRow) == 0
