"""통화 승인 결정 (KAN-56 PR 9c, spec 5.2·6.1, AC27-2 거부·만료, AC27-4·8 승인 때)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.adapters.outbound.persistence.orm import (
    ActivityRecordRow,
    ApprovalRequestRow,
    SendLeaseRow,
)
from app.config import Settings
from app.domain.models import CallStatus
from tests.api.call_helpers import (
    ask_call,
    call_rows,
    decide,
    new_conversation,
    notices_of,
    only_approval_id,
    pending,
    settings_on,
)
from tests.unit.test_call_repository import make_call


@pytest.fixture
def settings() -> Settings:
    return settings_on()


def _ask(client, fake_llm, **args) -> tuple[str, str]:
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid, **args)
    return cid, only_approval_id(client)


def _rows(container, table):
    with container.uow_factory() as uow:
        found = list(uow.session.scalars(select(table)).all())
        uow.session.expunge_all()
    return found


def _approval(container) -> ApprovalRequestRow:
    (row,) = _rows(container, ApprovalRequestRow)
    return row


def _seed(container, *calls) -> None:
    with container.uow_factory(write=True) as uow:
        for call in calls:
            uow.calls.add(call)
        uow.commit()


# ---- 선택지 (spec 5.2 첫 줄) ----


@pytest.mark.parametrize("choice", ["CONVERSATION", "ALWAYS", None])
def test_call_approval_rejects_other_choices_with_400(client, fake_llm, container, choice):
    _, approval_id = _ask(client, fake_llm)
    resp = decide(client, approval_id, choice)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"] == {
        "code": "INVALID_REQUEST",
        "message": "choice는 ONCE, CONVERSATION, DENY 중 하나여야 해요.",
    }
    assert _approval(container).status == "PENDING"
    (call,) = call_rows(container)
    assert call.status == "REQUESTED"
    assert _rows(container, SendLeaseRow) == []  # 표시를 잡지 않았다
    assert decide(client, approval_id, "ONCE").status_code == 200  # 다시 결정할 수 있다


def test_tool_approvals_still_take_conversation(client, fake_llm, container):
    from tests.api.test_approvals import add_todo, ask_delete

    cid = new_conversation(client)
    ask_delete(client, fake_llm, cid, add_todo(container, "보고서"))
    resp = decide(client, only_approval_id(client), "CONVERSATION")
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["kind"] == "TOOL"


# ---- 거부 (spec 5.2, 6.1의 5) ----


def test_deny_marks_call_denied_and_places_nothing(client, fake_llm, container):
    cid, approval_id = _ask(client, fake_llm)
    resp = decide(client, approval_id, "DENY")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["approval"]["status"], body["approval"]["kind"]) == ("DENIED", "CALL")
    assert body["approval"]["choices"] == ["ONCE", "DENY"]
    assert body["approval"]["call"]["status"] == "DENIED"
    assert body["notice_message"]["content"] == "통화 요청을 거부했어요: 정비소"
    (call,) = call_rows(container)
    assert (call.status, call.placed_at) == ("DENIED", None)
    assert container.telephony.calls == []
    assert notices_of(client, cid) == ["통화 요청을 거부했어요: 정비소"]


# ---- 허용 + 통과 (spec 5.2 마지막 줄, 6.1의 3) ----


def test_allow_claims_call_and_records_approval(client, fake_llm, container, clock):
    cid, approval_id = _ask(client, fake_llm)
    container.approvals._tools.execute_approved = _never  # 2단계(run)를 부르지 않는다
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["approval"]["status"], body["approval"]["scope"]) == ("ALLOWED", "ONCE")
    assert body["approval"]["result_code"] == "OK"
    assert body["notice_message"]["content"] == "연습 통화를 걸었어요: 정비소"
    (row,) = call_rows(container)
    with container.uow_factory() as uow:
        call = uow.calls.get("alice", row.id)
    assert call is not None and call.placed_at == clock.now()
    # 응답 전에 걸었다 (spec 5.2, 6.2): 연습 어댑터가 받아 IN_PROGRESS
    assert (call.status.value, body["approval"]["call"]["status"]) == ("IN_PROGRESS",) * 2
    assert call.provider_ref == f"practice:answer:{call.id}" and call.started_at == clock.now()
    assert container.telephony.calls == [("place", call.id)]
    allowed = [r for r in _rows(container, ActivityRecordRow) if r.decision == "APPROVED"]
    (record,) = allowed
    assert (record.tool_name, record.result_code, record.state) == (
        "request_call",
        "OK",
        "APPLIED",
    )
    assert record.target_title == "정비소"
    assert notices_of(client, cid) == ["연습 통화를 걸었어요: 정비소"]
    assert _rows(container, SendLeaseRow) == []


def _never(*_args, **_kwargs):
    raise AssertionError("통화 승인은 실행기(run)를 부르지 않는다")


# ---- 허용 + 다시 검사 실패 (spec 5.2, 6.1 3-2, AC27-4·8 승인 때) ----


def _assert_blocked(client, container, cid, resp, code: str, notice: str) -> None:
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["approval"]["status"], body["approval"]["result_code"]) == ("ALLOWED", code)
    assert body["approval"]["call"]["status"] == "BLOCKED"
    assert body["notice_message"]["content"] == notice
    calls = {c.approval_id: c for c in call_rows(container)}
    call = calls[body["approval"]["id"]]
    assert (call.status, call.placed_at, call.end_reason) == ("BLOCKED", None, None)
    assert container.telephony.calls == []
    assert notices_of(client, cid)[-1] == notice
    (record,) = [
        r
        for r in _rows(container, ActivityRecordRow)
        if r.decision == "APPROVED" and r.request_id == body["approval"]["id"]
    ]
    assert (record.result_code, record.state) == (code, "NOT_APPLICABLE")


def test_allow_outside_hours_blocks(client, fake_llm, container, clock):
    clock.set(datetime(2026, 12, 12, 10, 50, tzinfo=UTC))  # 19:50 KST에 요청
    cid, approval_id = _ask(client, fake_llm)
    clock.set(datetime(2026, 12, 12, 11, 0, tzinfo=UTC))  # 20:00 KST에 허용
    resp = decide(client, approval_id, "ONCE")
    _assert_blocked(
        client,
        container,
        cid,
        resp,
        "CALL_OUTSIDE_HOURS",
        "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: 정비소",
    )


def test_allow_after_five_placed_today_blocks(client, fake_llm, container, clock):
    cid, approval_id = _ask(client, fake_llm)
    _seed(
        container,
        *[make_call(n, status=CallStatus.ENDED, placed_at=clock.now()) for n in range(1, 6)],
    )
    resp = decide(client, approval_id, "ONCE")
    _assert_blocked(
        client,
        container,
        cid,
        resp,
        "CALL_DAILY_LIMIT",
        "오늘 통화 5통을 모두 써서 걸지 않았어요: 정비소",
    )


def test_allow_while_another_call_is_active_blocks(client, fake_llm, container, clock):
    cid, approval_id = _ask(client, fake_llm)
    _seed(container, make_call(1, status=CallStatus.IN_PROGRESS, placed_at=clock.now()))
    resp = decide(client, approval_id, "ONCE")
    _assert_blocked(
        client,
        container,
        cid,
        resp,
        "CALL_IN_PROGRESS",
        "진행 중인 통화가 있어 걸지 않았어요: 정비소",
    )


def test_allow_after_switch_turned_off_blocks(client, fake_llm, container, monkeypatch):
    cid, approval_id = _ask(client, fake_llm)
    monkeypatch.setattr(container.calls, "_enabled", False)  # 요청 뒤 스위치를 끔
    resp = decide(client, approval_id, "ONCE")
    _assert_blocked(
        client,
        container,
        cid,
        resp,
        "CALLING_DISABLED",
        "지금은 통화 기능이 꺼져 있어 걸지 않았어요: 정비소",
    )


def test_allow_with_saved_bad_number_blocks(client, fake_llm, container):
    cid, approval_id = _ask(client, fake_llm)
    with container.engine.begin() as conn:
        conn.execute(text("UPDATE calls SET callee_number = '119'"))
    resp = decide(client, approval_id, "ONCE")
    _assert_blocked(
        client,
        container,
        cid,
        resp,
        "CALL_EMERGENCY_NUMBER",
        "걸 수 없는 통화라 걸지 않았어요: 정비소",
    )


# ---- 만료·이미 결정 (spec 5.2, AC27-2) ----


def test_call_approval_expires_after_thirty_minutes(client, fake_llm, container, clock):
    _, approval_id = _ask(client, fake_llm)
    clock.advance(minutes=30)
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "APPROVAL_ALREADY_DECIDED"
    (call,) = call_rows(container)
    assert (call.status, call.placed_at) == ("REQUESTED", None)
    assert pending(client) == []


def test_call_approval_can_be_decided_just_before_expiry(client, fake_llm, clock):
    _, approval_id = _ask(client, fake_llm)
    clock.advance(minutes=29, seconds=59)
    assert decide(client, approval_id, "DENY").status_code == 200


def test_second_decision_is_409(client, fake_llm, container):
    _, approval_id = _ask(client, fake_llm)
    assert decide(client, approval_id, "ONCE").status_code == 200
    for choice in ("ONCE", "DENY"):
        resp = decide(client, approval_id, choice)
        assert (
            resp.status_code == 409 and resp.json()["error"]["code"] == "APPROVAL_ALREADY_DECIDED"
        )
    (call,) = call_rows(container)
    assert call.status != "REQUESTED"


def test_missing_call_row_is_409_and_leaves_approval_pending(client, fake_llm, container):
    _, approval_id = _ask(client, fake_llm)
    with container.engine.begin() as conn:
        conn.execute(text("DELETE FROM calls"))
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 409, resp.text
    assert _approval(container).status == "PENDING"
    assert _rows(container, SendLeaseRow) == []


def test_tool_input_keeps_only_call_id(client, fake_llm, container):
    _, approval_id = _ask(client, fake_llm)
    decide(client, approval_id, "ONCE")
    (call,) = call_rows(container)
    assert json.loads(_approval(container).tool_input) == {"call_id": call.id}


def test_decision_is_not_counted_as_a_message(client, fake_llm, container, clock):
    """W-20: 승인 결정은 하루 메시지 한도에 세지 않는다(알림은 notice)."""
    cid, approval_id = _ask(client, fake_llm)
    decide(client, approval_id, "ONCE")
    with container.uow_factory() as uow:
        day = (clock.now() - timedelta(days=1), clock.now() + timedelta(days=1))
        assert uow.messages.count_user_messages("alice", *day) == 1  # 요청 메시지 하나


# ---- 걸기 (spec 6.2) ----


def test_place_failure_does_not_change_the_response(client, fake_llm, container, clock):
    cid, approval_id = _ask(client, fake_llm)
    container.telephony.place_should_fail(True)
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["approval"]["result_code"], body["approval"]["call"]["status"]) == (
        "OK",
        "ENDED",
    )
    assert body["notice_message"]["content"] == "연습 통화를 걸었어요: 정비소"
    (call,) = call_rows(container)
    assert (call.status, call.end_reason) == ("ENDED", "PLACE_FAILED")
    assert notices_of(client, cid) == [
        "연습 통화를 걸었어요: 정비소",
        "[연습 통화] 정비소 · 문의\n결과: 연습 통화를 걸지 못했어요.\n"
        "상대 답: 없음\n사용자 확인 필요: 없음",
    ]
    # 걸기 실패도 하루 5통에 센다 (W-4): 다음 요청의 카드는 그대로지만 placed_at이 있다
    assert call.placed_at is not None


def test_unexpected_place_error_is_logged_and_response_is_kept(
    client, fake_llm, container, monkeypatch, caplog
):
    _, approval_id = _ask(client, fake_llm)

    def boom(*_a, **_k):
        raise RuntimeError("bug")

    monkeypatch.setattr(container.calls, "place", boom)
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["call"]["status"] == "DIALING"
    assert "call place error type=RuntimeError" in caplog.text


def test_place_is_called_once_per_allowed_call_only(client, fake_llm, container):
    _, first = _ask(client, fake_llm)
    decide(client, first, "DENY")
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid, callee_name="세탁소", task="옷 찾을 날 묻기")
    decide(client, only_approval_id(client), "ONCE")
    placed = [c for c in call_rows(container) if c.status == "IN_PROGRESS"]
    assert [("place", c.id) for c in placed] == container.telephony.calls


def test_decision_logs_hold_no_number_name_or_task(client, fake_llm, container, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    _, approval_id = _ask(client, fake_llm, share=[{"label": "예약자", "value": "김민수"}])
    container.telephony.place_should_fail(True)
    decide(client, approval_id, "ONCE")
    logged = "\n".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    for secret in (
        "010-1234-5678",
        "01012345678",
        "정비소",
        "수리 끝났는지",
        "김민수",
        "practice:",
    ):
        assert secret not in logged
    assert "call ended reason=PLACE_FAILED" in logged
