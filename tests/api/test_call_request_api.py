"""통화 요청 흐름 (KAN-56 PR 9b, spec 4장, AC27-1·3·4·8·9 요청 때). 인수 테스트는 QA 몫."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.persistence.orm import (
    ActivityRecordRow,
    ApprovalRequestRow,
    CallRow,
)
from app.application.harness.loop import TurnOrigin
from app.application.ports import LlmResponse, ToolCall
from app.config import Settings
from app.domain.models import CallStatus
from tests.conftest import headers
from tests.unit.test_call_repository import make_call

ARGS = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 묻기",
    "share": [{"label": "차량 번호", "value": "12가 3456"}],
    "caller_id": "02-987-6543",  # 발신번호 지정은 받지 않는다 (POL-63)
}
NUMBER_FORMS = ("010-1234-5678", "01012345678", "1234-5678", "02-987-6543", "029876543")


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


def new_conversation(client) -> str:
    return client.post("/v1/conversations", json={}, headers=headers()).json()["id"]


def ask_call(client, fake_llm: FakeLlm, cid: str, args=None, reply="승인이 필요해요."):
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "request_call", args or ARGS)]), reply
    )
    resp = client.post(
        f"/v1/conversations/{cid}/messages",
        json={"content": "정비소에 전화해 줘"},
        headers=headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp


def tool_result(fake_llm: FakeLlm) -> dict:
    (message,) = [m for m in fake_llm.calls[-1].messages if m.role == "tool"]
    return json.loads(message.content)


def rows(container, table):
    with container.uow_factory() as uow:
        found = uow.session.scalars(select(table)).all()
        uow.session.expunge_all()
    return found


def test_request_makes_requested_call_and_short_pending_approval(client, fake_llm, container):
    cid = new_conversation(client)
    resp = ask_call(client, fake_llm, cid)
    assert resp.json()["assistant_message"]["content"] == "승인이 필요해요."

    (approval,) = rows(container, ApprovalRequestRow)
    (call,) = rows(container, CallRow)
    assert approval.status == "PENDING" and approval.tool_name == "request_call"
    assert approval.expires_at - approval.created_at == timedelta(minutes=30)
    assert json.loads(approval.tool_input) == {"call_id": call.id}  # 번호 없음 (POL-62)
    assert approval.target_title == "정비소" and approval.target_todo_id is None
    assert (call.status, call.approval_id, call.conversation_id) == ("REQUESTED", approval.id, cid)
    assert (call.callee_number, call.callee_name, call.mode) == (
        "01012345678",
        "정비소",
        "PRACTICE",
    )
    assert call.created_at == approval.created_at and call.placed_at is None
    assert json.loads(call.share) == [{"label": "차량 번호", "value": "12가 3456"}]
    assert "02-987-6543" not in json.dumps(
        [c.__dict__ for c in rows(container, CallRow)], default=str
    )

    result = tool_result(fake_llm)
    assert result["approval_required"] is True and result["kind"] == "CALL"
    assert result["approval_id"] == approval.id
    assert not any(form in json.dumps(result) for form in NUMBER_FORMS)

    (record,) = rows(container, ActivityRecordRow)
    assert (record.tool_name, record.decision, record.result_code) == (
        "request_call",
        "ASK",
        "APPROVAL_PENDING",
    )
    assert (record.risk, record.target_title) == ("IRREVERSIBLE", "정비소")


def test_approval_list_and_messages_hold_no_number(client, fake_llm):
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid)
    listed = client.get("/v1/approvals", headers=headers()).json()
    history = client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()
    (item,) = listed["items"]
    # 9c부터 본인 승인 목록의 통화 칸에만 표시 번호가 있다 (spec 5.1, 저장이 아니라 응답)
    assert item["call"].pop("phone_number") == "010-1234-5678"
    text = json.dumps([listed, [m for m in history["items"] if m["role"] != "user"]])
    assert not any(form in text for form in NUMBER_FORMS)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"phone_number": "112"}, "CALL_EMERGENCY_NUMBER"),
        ({"task": "새 상품 홍보 전화"}, "CALL_FORBIDDEN_PURPOSE"),
        ({"phone_number": "+1 212 555 0100"}, "CALL_INVALID_NUMBER"),
        ({"purpose": "SALES"}, "CALL_INVALID_INPUT"),
    ],
)
def test_rejected_request_makes_no_approval_and_tells_the_assistant(
    client, fake_llm, container, change, code
):
    cid = new_conversation(client)
    resp = ask_call(client, fake_llm, cid, {**ARGS, **change}, reply="걸 수 없어요.")
    assert resp.json()["assistant_message"]["content"] == "걸 수 없어요."
    assert tool_result(fake_llm)["error"] == code
    assert rows(container, ApprovalRequestRow) == [] and rows(container, CallRow) == []
    (record,) = rows(container, ActivityRecordRow)
    assert (record.decision, record.result_code) == ("ASK", code)


def _seed(container, *calls) -> None:
    with container.uow_factory(write=True) as uow:
        for call in calls:
            uow.calls.add(call)
        uow.commit()


def test_daily_limit_and_active_call_and_hours(client, fake_llm, container, clock):
    now = clock.now()
    cid = new_conversation(client)
    _seed(container, *(make_call(n, status=CallStatus.ENDED, placed_at=now) for n in range(1, 6)))
    ask_call(client, fake_llm, cid)
    assert tool_result(fake_llm)["error"] == "CALL_DAILY_LIMIT"

    _seed(container, make_call(9, status=CallStatus.IN_PROGRESS, placed_at=now))
    ask_call(client, fake_llm, cid)
    assert tool_result(fake_llm)["error"] == "CALL_IN_PROGRESS"
    assert rows(container, ApprovalRequestRow) == []


def test_outside_hours(client, fake_llm, container, clock):
    clock.set(datetime(2026, 12, 12, 11, 0, tzinfo=UTC))  # 20:00 KST
    ask_call(client, fake_llm, new_conversation(client))
    assert tool_result(fake_llm)["error"] == "CALL_OUTSIDE_HOURS"
    assert rows(container, CallRow) == []


def test_unattended_turn_is_denied_without_approval(client, fake_llm, container):
    cid = new_conversation(client)
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "request_call", ARGS)]), "못 걸어요."
    )
    container.chat.send("alice", cid, "정비소에 전화해 줘", origin=TurnOrigin.UNATTENDED)
    assert tool_result(fake_llm)["error"] == "TOOL_DENIED"
    assert rows(container, ApprovalRequestRow) == [] and rows(container, CallRow) == []
    (record,) = rows(container, ActivityRecordRow)
    assert (record.decision, record.result_code) == ("DENY", "TOOL_DENIED")


def test_no_route_creates_approvals(client):
    assert client.post("/v1/approvals", json={}, headers=headers()).status_code in (404, 405)


def test_prompt_tells_the_assistant_about_calls(client, fake_llm):
    ask_call(client, fake_llm, new_conversation(client))
    system = fake_llm.calls[0].system
    assert "request_call" in system and "하루 5통" in system and "연습 통화" in system


def test_approving_with_switch_on_no_longer_gives_calling_disabled(client, fake_llm, container):
    """9b 리뷰 S-2: 9c 승인 분기 뒤로는 켠 스위치의 허용이 `CALLING_DISABLED`가 되지 않는다."""
    ask_call(client, fake_llm, new_conversation(client))
    (approval,) = rows(container, ApprovalRequestRow)
    resp = client.post(
        f"/v1/approvals/{approval.id}/decision", json={"choice": "ONCE"}, headers=headers()
    )
    assert resp.status_code == 200, resp.text
    (approval,) = rows(container, ApprovalRequestRow)
    assert approval.result_code == "OK" != "CALLING_DISABLED"
    (call,) = rows(container, CallRow)
    assert call.status != "REQUESTED" and call.placed_at is not None


def test_logs_hold_no_number_or_task(client, fake_llm, caplog):
    caplog.set_level(logging.DEBUG)
    ask_call(client, fake_llm, new_conversation(client))
    logged = caplog.text
    for secret in (*NUMBER_FORMS, "정비소", "수리 끝났는지", "12가 3456"):
        assert secret not in logged


def test_switch_off_by_default_rejects_every_request(fake_llm, clock, monotonic):
    from fastapi.testclient import TestClient

    from app.main import create_app

    off = Settings(_env_file=None, database_url="sqlite://", llm_provider="fake")
    app = create_app(settings=off, llm=fake_llm, clock=clock, monotonic=monotonic)
    with TestClient(app) as client:
        ask_call(client, fake_llm, new_conversation(client), reply="꺼져 있어요.")
        assert tool_result(fake_llm)["error"] == "CALLING_DISABLED"
        assert rows(app.state.container, ApprovalRequestRow) == []
        assert rows(app.state.container, CallRow) == []
    app.state.container.engine.dispose()
