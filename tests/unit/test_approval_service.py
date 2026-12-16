"""승인 결정 서비스, 알림 문구, 만료 계산 (KAN-36 spec 4.5·4.7, POL-43·44)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.persistence.orm import SendLeaseRow
from app.application import notices
from app.application.approval_service import _result_code
from app.application.harness.approvals import ApprovalDraft, input_too_long, is_expired
from app.application.harness.staging import OpGroup, Skipped
from app.domain.errors import (
    ApprovalAlreadyDecidedError,
    ApprovalNotFoundError,
    InvalidRequestError,
    LlmUnavailableError,
    SendInProgressError,
)
from app.domain.models import ApprovalStatus, Role

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


# ---- 알림 문구 (spec 4.7) ----


def test_notice_texts():
    assert notices.allowed("delete_todo", "보고서", "OK") == '할 일 "보고서"을(를) 지웠어요.'
    assert notices.allowed("add_todo", "x", "OK") == "승인한 작업을 실행했어요: 할 일 추가"
    assert (
        notices.allowed("delete_todo", "보고서", "TARGET_MISSING")
        == '할 일 "보고서"이(가) 이미 없어서 실행하지 않았어요.'
    )
    assert (
        notices.allowed("update_todo", None, "INVALID_TITLE")
        == "승인한 작업을 실행하지 못했어요: 할 일 고치기"
    )
    assert notices.denied("delete_todo", None) == '할 일 "(제목 없음)" 지우기를 거부했어요.'
    assert notices.denied("add_todo", "x") == "승인 요청을 거부했어요: 할 일 추가"
    assert notices.tool_label("new_tool") == "new_tool"


def test_tool_labels_cover_registered_tools():
    from app.adapters.outbound.clock import FixedClock
    from app.adapters.outbound.telephony.practice import PracticeTelephony
    from app.application.call_service import CallService
    from app.application.todo_service import TodoService
    from app.application.tools import call_tools, todo_tools

    names = {d.name for d in todo_tools.definitions(TodoService(FixedClock(NOW)))}
    # KAN-56 12b (spec 9.9): 통화 도구 이름도 표에 있다
    calls = CallService(lambda: None, FixedClock(NOW), False, PracticeTelephony())
    names |= {d.name for d in call_tools.definitions(calls)}
    assert set(notices.TOOL_LABELS) == names


# ---- 만료·초안 (spec 4.4) ----


def test_expiry_and_draft():
    draft = ApprovalDraft("a1", "r1", "delete_todo", {"todo_id": "t"}, "t", "보고서")
    approval = draft.to_approval("alice", "c1", NOW, timedelta(hours=24))
    assert (approval.status, approval.scope, approval.expires_at) == (
        ApprovalStatus.PENDING,
        None,
        NOW + timedelta(hours=24),
    )
    assert not is_expired(approval, NOW + timedelta(hours=24) - timedelta(seconds=1))
    assert is_expired(approval, NOW + timedelta(hours=24))
    assert not input_too_long({"x": "a" * 3990})
    assert input_too_long({"x": "a" * 4000})


def test_result_code():
    group = OpGroup("c1")
    assert _result_code({"deleted": {}}, group, []) == "OK"
    assert _result_code({"deleted": {}}, group, [Skipped(group, "TARGET_MISSING")]) == (
        "TARGET_MISSING"
    )
    assert _result_code({"error": "TODO_NOT_FOUND"}, None, []) == "TARGET_MISSING"
    assert _result_code({"error": "UNKNOWN_TOOL"}, None, []) == "UNKNOWN_TOOL"


# ---- 결정 (spec 4.5) ----


def _seed(container, clock, user="alice", title="보고서", created=None):
    """할 일 하나와 그 삭제 승인 요청 하나를 넣는다."""
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
    draft = ApprovalDraft(
        "a-" + todo.id[:8], "r-" + todo.id[:8], "delete_todo", {"todo_id": todo.id}
    )
    draft.target_todo_id, draft.target_title = todo.id, title
    conv = container.conversations.create(user, None)
    with container.uow_factory(write=True) as uow:
        uow.approvals.add(
            draft.to_approval(user, conv.id, created or clock.now(), timedelta(hours=24))
        )
        uow.commit()
    return todo, draft.id, conv.id


def test_decide_rejects_bad_choice_first(container):
    for choice in (None, "", "ALWAYS", 1):
        with pytest.raises(InvalidRequestError):
            container.approvals.decide("alice", "no-such-id", choice)


def test_decide_once_deletes_and_saves_notice(container, clock):
    todo, approval_id, conv_id = _seed(container, clock)
    clock.advance(minutes=1)
    result = container.approvals.decide("alice", approval_id, "ONCE")

    assert (result.approval.status, result.approval.scope.value, result.approval.result_code) == (
        ApprovalStatus.ALLOWED,
        "ONCE",
        "OK",
    )
    assert result.approval.decided_at == clock.now()
    assert result.notice_message.role is Role.NOTICE
    assert result.notice_message.content == '할 일 "보고서"을(를) 지웠어요.'
    with container.uow_factory() as uow:
        assert uow.todos.get(todo.id, "alice") is None
        assert uow.session.query(SendLeaseRow).count() == 0  # 표시를 풀었다
        (message,) = uow.messages.list_all(conv_id)
        assert message.id == result.notice_message.id


def test_decide_deny_keeps_todo(container, clock):
    todo, approval_id, _ = _seed(container, clock)
    result = container.approvals.decide("alice", approval_id, "DENY")
    assert result.approval.status is ApprovalStatus.DENIED
    assert result.approval.scope is None and result.approval.result_code is None
    assert result.notice_message.content == '할 일 "보고서" 지우기를 거부했어요.'
    with container.uow_factory() as uow:
        assert uow.todos.get(todo.id, "alice") is not None


def test_decide_errors(container, clock):
    _, approval_id, _ = _seed(container, clock)
    with pytest.raises(ApprovalNotFoundError):
        container.approvals.decide("bob", approval_id, "ONCE")
    container.approvals.decide("alice", approval_id, "DENY")
    with pytest.raises(ApprovalAlreadyDecidedError):
        container.approvals.decide("alice", approval_id, "ONCE")


def test_decide_expired_marks_expired(container, clock):
    todo, approval_id, _ = _seed(container, clock)
    clock.advance(hours=24)
    with pytest.raises(ApprovalAlreadyDecidedError):
        container.approvals.decide("alice", approval_id, "ONCE")
    with container.uow_factory() as uow:
        assert uow.approvals.get(approval_id, "alice").status is ApprovalStatus.EXPIRED
        assert uow.todos.get(todo.id, "alice") is not None


def test_decide_while_sending_is_409(container, clock):
    _, approval_id, _ = _seed(container, clock)
    with container.uow_factory(write=True) as uow:
        assert uow.send_leases.acquire(
            "alice", "other", clock.now(), clock.now() + timedelta(seconds=60)
        )
        uow.commit()
    with pytest.raises(SendInProgressError):
        container.approvals.decide("alice", approval_id, "DENY")
    with container.uow_factory() as uow:
        assert uow.approvals.get(approval_id, "alice").status is ApprovalStatus.PENDING


def test_w4_failure_keeps_pending_and_frees_lease(container, clock, monkeypatch):
    _, approval_id, _ = _seed(container, clock)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(container.approvals._tools, "execute_approved", boom)
    with pytest.raises(RuntimeError):
        container.approvals.decide("alice", approval_id, "ONCE")
    with container.uow_factory() as uow:
        assert uow.approvals.get(approval_id, "alice").status is ApprovalStatus.PENDING
        assert uow.session.query(SendLeaseRow).count() == 0
    monkeypatch.undo()
    assert container.approvals.decide("alice", approval_id, "ONCE").approval.result_code == "OK"


def test_list_pending_expires_and_orders(container, clock):
    _, old, _ = _seed(
        container, clock, title="오래된 것", created=clock.now() - timedelta(hours=30)
    )
    _, first, _ = _seed(container, clock, title="첫째")
    clock.advance(minutes=1)
    _, second, _ = _seed(container, clock, title="둘째")
    assert [a.id for a in container.approvals.list_pending("alice")] == [second, first]
    assert container.approvals.list_pending("bob") == []
    with container.uow_factory() as uow:
        assert uow.approvals.get(old, "alice").status is ApprovalStatus.EXPIRED


# ---- 3단계 다시 확인 (spec 4.5-3, R-6과 같은 규칙) ----


def _during_execution(container, monkeypatch, action):
    """2단계(실행) 중에 action을 한 번 실행한다. 실행 자체는 원래대로 한다."""
    real = container.approvals._tools.execute_approved

    def wrapped(*args, **kwargs):
        out = real(*args, **kwargs)
        action()
        return out

    monkeypatch.setattr(container.approvals._tools, "execute_approved", wrapped)


def test_lease_lost_before_apply_is_503_and_applies_nothing(container, clock, monkeypatch):
    todo, approval_id, conv_id = _seed(container, clock)

    def take_over():
        # 표시가 만료되고 다른 요청이 잡은 상황 (R-6)
        with container.uow_factory(write=True) as uow:
            later = clock.now() + timedelta(seconds=91)  # 표시 만료 90초(KAN-46 Q-24) + 1
            assert uow.send_leases.acquire("alice", "other", later, later + timedelta(seconds=60))
            uow.commit()

    _during_execution(container, monkeypatch, take_over)
    with pytest.raises(LlmUnavailableError):
        container.approvals.decide("alice", approval_id, "ONCE")
    with container.uow_factory() as uow:
        assert uow.todos.get(todo.id, "alice") is not None
        assert uow.approvals.get(approval_id, "alice").status is ApprovalStatus.PENDING
        assert uow.messages.list_all(conv_id) == []
        (lease,) = uow.session.query(SendLeaseRow).all()
        assert lease.lease_id == "other"  # 다른 요청의 표시는 풀지 않는다


def test_status_changed_before_apply_is_409_and_applies_nothing(container, clock, monkeypatch):
    todo, approval_id, conv_id = _seed(container, clock)

    def expire_elsewhere():
        # 결정 중에 다른 경로(목록 조회의 만료 처리)가 상태를 바꾼 상황
        with container.uow_factory(write=True) as uow:
            uow.approvals.expire_due("alice", clock.now() + timedelta(hours=25))
            uow.commit()

    _during_execution(container, monkeypatch, expire_elsewhere)
    with pytest.raises(ApprovalAlreadyDecidedError):
        container.approvals.decide("alice", approval_id, "ONCE")
    with container.uow_factory() as uow:
        assert uow.todos.get(todo.id, "alice") is not None
        assert uow.approvals.get(approval_id, "alice").status is ApprovalStatus.EXPIRED
        assert uow.messages.list_all(conv_id) == []
        assert uow.session.query(SendLeaseRow).count() == 0  # 이 결정의 표시만 풀었다
