"""통화 승인 3단계의 다시 하기 (KAN-56 spec 6.1 3-4·3-6, KAN-55 spec 5.2.3).

순번 충돌(`SeqConflictError`)과 한 통 색인 충돌(`ActiveCallConflictError`)은 SQLite에서 쓰기가
차례로 돼 실제로 나지 않으므로 가짜 저장소로 확인한다. 한 통 색인의 실제 두 세션 재현은
`tests/api/test_call_approval_races.py`의 `pg` 테스트.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest

from app.adapters.outbound.persistence.orm import ActivityRecordRow, SendLeaseRow
from app.application.call_service import CallCard
from app.application.harness.approvals import ApprovalDraft
from app.application.ports import ActiveCallConflictError, SeqConflictError
from app.config import Settings
from app.domain.models import ApprovalStatus, CallPurpose, CallStatus, Role
from tests.unit.test_approval_service_retry import RETRY_LOG, _flaky, _rows
from tests.unit.test_call_repository import make_call

CLAIM_RETRY_LOG = "call claim retry reason=active_call"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


def seed_call_approval(container, clock, n: int = 1) -> tuple[str, str, str]:
    """통화 승인 요청 하나와 그 REQUESTED 통화 (chat_service._apply와 같은 모양)."""
    conv = container.conversations.create("alice", None)
    card = CallCard(
        f"call-{n}", "01012345678", "정비소", CallPurpose.INQUIRY, "수리 묻기", (), None, 3
    )
    draft = ApprovalDraft(
        f"appr-{n}", f"act-{n}", "request_call", {"call_id": card.call_id}, None, "정비소"
    )
    with container.uow_factory(write=True) as uow:
        uow.calls.add(card.to_call("alice", conv.id, draft.id, clock.now()))
        uow.approvals.add(draft.to_approval("alice", conv.id, clock.now(), timedelta(minutes=30)))
        uow.commit()
    return card.call_id, draft.id, conv.id


def _call_status(container, call_id: str) -> CallStatus:
    with container.uow_factory() as uow:
        call = uow.calls.get("alice", call_id)
    assert call is not None
    return call.status


def _notices(container, conv_id: str) -> list[str]:
    with container.uow_factory() as uow:
        return [m.content for m in uow.messages.list_all(conv_id) if m.role is Role.NOTICE]


@pytest.mark.parametrize(
    ("choice", "status", "call_status"),
    [("ONCE", ApprovalStatus.ALLOWED, "placed"), ("DENY", ApprovalStatus.DENIED, "DENIED")],
)
def test_first_seq_conflict_is_retried_once(
    container, clock, monkeypatch, caplog, choice, status, call_status
):
    call_id, approval_id, conv_id = seed_call_approval(container, clock)
    factory = _flaky(container, monkeypatch, [SeqConflictError()])
    caplog.set_level(logging.INFO, logger="app.approval")

    result = container.approvals.decide("alice", approval_id, choice)

    assert result.approval.status is status
    assert factory.errors == [] and factory.writes == 3  # 잡기, 3단계 두 번
    assert [r.getMessage() for r in caplog.records].count(RETRY_LOG) == 1
    assert len(_notices(container, conv_id)) == 1
    got = _call_status(container, call_id)
    if call_status == "placed":
        assert got in (CallStatus.DIALING, CallStatus.IN_PROGRESS)
    else:
        assert got.value == call_status
    assert _rows(container, ActivityRecordRow) == (1 if choice == "ONCE" else 0)
    assert _rows(container, SendLeaseRow) == 0


@pytest.mark.parametrize("choice", ["ONCE", "DENY"])
def test_second_seq_conflict_rolls_back_call_and_approval(container, clock, monkeypatch, choice):
    call_id, approval_id, conv_id = seed_call_approval(container, clock)
    _flaky(container, monkeypatch, [SeqConflictError(), SeqConflictError()])

    with pytest.raises(SeqConflictError):
        container.approvals.decide("alice", approval_id, choice)

    assert _call_status(container, call_id) is CallStatus.REQUESTED  # 다시 결정할 수 있다
    with container.uow_factory() as uow:
        assert uow.approvals.get(approval_id, "alice").status is ApprovalStatus.PENDING
        call = uow.calls.get("alice", call_id)
    assert call is not None and call.placed_at is None
    assert _notices(container, conv_id) == []
    assert _rows(container, SendLeaseRow) == 0
    assert container.telephony.calls == []

    monkeypatch.undo()
    assert container.approvals.decide("alice", approval_id, choice).approval.status in (
        ApprovalStatus.ALLOWED,
        ApprovalStatus.DENIED,
    )


def test_active_call_conflict_restarts_and_blocks(container, clock, monkeypatch, caplog):
    """6.1 3-4: 다른 통화가 막 `DIALING`이 되어 한 통 색인에 걸리면 새 트랜잭션에서 `BLOCKED`."""
    call_id, approval_id, conv_id = seed_call_approval(container, clock)
    factory = _flaky(container, monkeypatch, [])
    real_claim = type(_repo(container)).claim
    tries: list[str] = []

    def racing_claim(self, cid, now):
        tries.append(cid)
        if len(tries) == 1:  # 이 사이 다른 통화가 먼저 진행 중이 됐다(아래 before_write[3])
            raise ActiveCallConflictError()
        return real_claim(self, cid, now)

    factory.before_write[3] = lambda: _seed_active(container, clock)
    monkeypatch.setattr(type(_repo(container)), "claim", racing_claim)
    caplog.set_level(logging.INFO, logger="app.approval")

    result = container.approvals.decide("alice", approval_id, "ONCE")

    assert (result.approval.status, result.approval.result_code) == (
        ApprovalStatus.ALLOWED,
        "CALL_IN_PROGRESS",
    )
    assert tries == [call_id]  # 다시 할 때는 다시 검사가 막아 잡기까지 가지 않는다
    assert _call_status(container, call_id) is CallStatus.BLOCKED
    assert _notices(container, conv_id) == ["진행 중인 통화가 있어 걸지 않았어요: 정비소"]
    assert CLAIM_RETRY_LOG in caplog.text
    assert container.telephony.calls == []
    assert _rows(container, SendLeaseRow) == 0


def _repo(container):
    with container.uow_factory() as uow:
        return uow.calls


def _seed_active(container, clock) -> None:
    with container.uow_factory(write=True) as uow:
        uow.calls.add(make_call(9, status=CallStatus.DIALING, placed_at=clock.now()))
        uow.commit()


def test_call_of_another_approval_is_never_placed(container, clock):
    """리뷰 9c S-1: `tool_input`의 통화가 이 승인 요청의 것이 아니면 걸지 않는다(409)."""
    from app.domain.errors import ApprovalAlreadyDecidedError

    call_id, _, conv_id = seed_call_approval(container, clock)
    other = ApprovalDraft("appr-x", "act-x", "request_call", {"call_id": call_id}, None, "정비소")
    with container.uow_factory(write=True) as uow:
        uow.approvals.add(other.to_approval("alice", conv_id, clock.now(), timedelta(minutes=30)))
        uow.commit()

    with pytest.raises(ApprovalAlreadyDecidedError):
        container.approvals.decide("alice", "appr-x", "ONCE")

    assert _call_status(container, call_id) is CallStatus.REQUESTED
    assert container.telephony.calls == []
    assert _rows(container, SendLeaseRow) == 0
    with container.uow_factory() as uow:
        assert uow.approvals.get("appr-x", "alice").status is ApprovalStatus.PENDING
