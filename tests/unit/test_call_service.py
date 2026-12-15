"""통화 요청 검사 `CallService.check_request` (KAN-56 spec 3.4, AC27-3·4·8 요청 때)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory
from app.adapters.outbound.telephony.practice import PracticeTelephony
from app.application.call_service import CallService
from app.domain.errors import CallRejectedError
from app.domain.models import CallPurpose, CallStatus, ShareItem
from tests.pg import memory_or_pg
from tests.unit.test_call_repository import make_call

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)  # 12:00 KST
ARGS = {
    "phone_number": "+82 10-1234-5678",
    "callee_name": " 정비소 ",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 묻기",
    "share": [{"label": "차량 번호", "value": "12가 3456"}],
    "caller_name": "박서준",
    "caller_id": "02-000-0000",  # 발신번호는 받지 않는다 (POL-63)
}


@pytest.fixture
def uow_factory(db):
    engine = memory_or_pg(db)
    yield SqlUnitOfWorkFactory(engine)
    engine.dispose()


def _service(uow_factory, enabled: bool = True) -> CallService:
    return CallService(uow_factory, FixedClock(NOW), enabled, PracticeTelephony())


def _seed(uow_factory, *calls) -> None:
    with uow_factory(write=True) as uow:
        for call in calls:
            uow.calls.add(call)
        uow.commit()


def _code(service: CallService, args=ARGS, now=NOW, user="alice") -> str:
    with pytest.raises(CallRejectedError) as info:
        service.check_request(user, args, now)
    return info.value.tool_code


def test_valid_request_returns_card_with_clean_number(uow_factory):
    card = _service(uow_factory).check_request("alice", ARGS, NOW)
    assert card.number == "01012345678"
    assert (card.callee_name, card.purpose, card.task) == (
        "정비소",
        CallPurpose.INQUIRY,
        "수리 끝났는지 묻기",
    )
    assert card.share == (ShareItem("차량 번호", "12가 3456"),)
    assert (card.caller_name, card.expected_minutes) == ("박서준", 3)
    assert len(card.call_id) == 36
    assert "caller_id" not in vars(card)
    assert _service(uow_factory).check_request("alice", ARGS, NOW).call_id != card.call_id


def test_switch_off_is_first(uow_factory):
    assert _code(_service(uow_factory, enabled=False), {}) == "CALLING_DISABLED"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"purpose": "COMPLAINT"}, "CALL_INVALID_INPUT"),
        ({"phone_number": "119"}, "CALL_EMERGENCY_NUMBER"),
        ({"phone_number": "060-123-4567"}, "CALL_INVALID_NUMBER"),
        ({"task": "광고 전화"}, "CALL_FORBIDDEN_PURPOSE"),
    ],
)
def test_static_checks_come_before_state_checks(uow_factory, change, code):
    _seed(uow_factory, make_call(1, status=CallStatus.IN_PROGRESS))  # 상태 검사면 IN_PROGRESS
    assert _code(_service(uow_factory), {**ARGS, **change}) == code


@pytest.mark.parametrize(
    "status", [CallStatus.DIALING, CallStatus.IN_PROGRESS, CallStatus.TAKEN_OVER]
)
def test_active_call_blocks_before_daily_limit(uow_factory, status):
    placed = [make_call(n, status=CallStatus.ENDED, placed_at=NOW) for n in range(2, 7)]
    _seed(uow_factory, make_call(1, status=status, placed_at=NOW), *placed)
    assert _code(_service(uow_factory)) == "CALL_IN_PROGRESS"
    _service(uow_factory).check_request("bob", ARGS, NOW)  # 다른 사용자는 상관없음


def test_waiting_requests_do_not_block(uow_factory):
    """W-5: 대기 중 요청(REQUESTED)이 있어도 새 요청은 만든다."""
    _seed(uow_factory, make_call(1), make_call(2, status=CallStatus.BLOCKED))
    _service(uow_factory).check_request("alice", ARGS, NOW)


def test_daily_limit_counts_placed_today_kst(uow_factory):
    day_start = datetime(2026, 12, 11, 15, 0, tzinfo=UTC)  # 12-12 00:00 KST
    four = [make_call(n, status=CallStatus.ENDED, placed_at=day_start) for n in range(1, 5)]
    yesterday = make_call(9, status=CallStatus.ENDED, placed_at=day_start - timedelta(seconds=1))
    _seed(uow_factory, *four, yesterday, make_call(10, user="bob", placed_at=NOW))
    _service(uow_factory).check_request("alice", ARGS, NOW)  # 4통: 됨
    _seed(uow_factory, replace(four[0], id="call-5", approval_id="appr-5"))
    assert _code(_service(uow_factory)) == "CALL_DAILY_LIMIT"


@pytest.mark.parametrize(
    ("kst", "ok"),
    [((8, 59), False), ((9, 0), True), ((19, 59), True), ((20, 0), False), ((23, 0), False)],
)
def test_call_hours_kst(uow_factory, kst, ok):
    hour, minute = kst
    now = datetime(2026, 12, 12, hour, minute, tzinfo=UTC) - timedelta(hours=9)
    service = _service(uow_factory)
    if ok:
        service.check_request("alice", ARGS, now)
    else:
        assert _code(service, now=now) == "CALL_OUTSIDE_HOURS"


# ---- 9c: 승인 때 다시 검사 (spec 6.1 3-2, 3.4의 1·3~8) ----


def _recheck(service: CallService, uow_factory, call, now=NOW) -> str:
    with uow_factory() as uow:
        return service.recheck(uow, call, now)


def test_recheck_passes_saved_request(uow_factory):
    call = make_call(1)
    _seed(uow_factory, call)
    assert _recheck(_service(uow_factory), uow_factory, call) == "OK"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"callee_number": "112"}, "CALL_EMERGENCY_NUMBER"),
        ({"callee_number": "0601234567"}, "CALL_INVALID_NUMBER"),
        ({"task": "광고 전화 돌리기"}, "CALL_FORBIDDEN_PURPOSE"),
        ({"share": (ShareItem("계좌", "123"),)}, "CALL_FORBIDDEN_PURPOSE"),
    ],
)
def test_recheck_runs_static_checks_on_the_saved_call(uow_factory, change, code):
    call = replace(make_call(1), **change)
    assert _recheck(_service(uow_factory), uow_factory, call) == code


def test_recheck_switch_off_comes_first(uow_factory):
    call = replace(make_call(1), callee_number="112")
    service = _service(uow_factory, enabled=False)
    assert _recheck(service, uow_factory, call) == "CALLING_DISABLED"


def test_recheck_state_checks_use_current_store_and_time(uow_factory):
    call = make_call(1)
    service = _service(uow_factory)
    _seed(uow_factory, call)
    late = datetime(2026, 12, 12, 11, 0, tzinfo=UTC)  # 20:00 KST
    assert _recheck(service, uow_factory, call, late) == "CALL_OUTSIDE_HOURS"
    placed = [make_call(n, status=CallStatus.ENDED, placed_at=NOW) for n in range(2, 7)]
    _seed(uow_factory, *placed)
    assert _recheck(service, uow_factory, call) == "CALL_DAILY_LIMIT"
    _seed(uow_factory, make_call(9, status=CallStatus.DIALING, placed_at=NOW))
    assert _recheck(service, uow_factory, call) == "CALL_IN_PROGRESS"
