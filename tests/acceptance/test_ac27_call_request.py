"""KAN-56 PR 9b·9c 인수 테스트: 비서 도구 `request_call`로 통화 승인 요청 만들기와 승인·걸기.

기준: 기획서 S27 `AC27-1`(요청), `AC27-3`, `AC27-4`(요청 때), `AC27-8`(요청 때), `AC27-9`,
정책서 POL-55·56·59·60·62·63·64, spec `docs/specs/KAN-56/spec.md` 3.2~3.4, 4장(4.1~4.6),
10.1, 16장 9b 행, 16.2 QA 메모. 9c 몫(승인 카드 칸, 거부·만료, 승인 때 다시 검사)은 이 파일에
9c QA가 더한다.

공개 HTTP API(대화·메시지·승인·활동 기록), FakeLlm 각본, FixedClock, CLAUDE.md "가짜 어댑터
사용법"의 "통화 요청 만들기 (KAN-56 9b)" 줄(스위치 켜기, 통화 심기, 사용자 없는 턴)만 쓴다.
저장 결과는 spec 10.1 테이블 `calls`와 KAN-36 spec 3.2 테이블 `approval_requests`를 SQL로 읽는다.
QA는 애플리케이션 코드를 읽지 않았다. 기대값은 spec 문장에서 정했다.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.llm.fake import FakeLlm
from app.application.harness.approvals import ApprovalDraft
from app.application.harness.loop import TurnOrigin
from app.config import Settings
from app.domain.models import Call, CallMode, CallPurpose, CallStatus
from app.main import create_app
from tests import sse
from tests.acceptance.approval_helpers import (
    CALL_ARGS,
    activity_rows,
    approval_count,
    approval_row,
    ask_call,
    assert_record,
    decide,
    pending,
)
from tests.acceptance.helpers import (
    create_conversation,
    h,
    history,
    tool_call,
    tool_response,
)
from tests.conftest import DEFAULT_NOW

USER_NUMBER = "010-1234-5678"
NUMBER_FORMS = ("010-1234-5678", "01012345678", "1234-5678", "12345678", "010 1234 5678")

# spec 3.4 표의 고정 문장
MSG = {
    "CALLING_DISABLED": "지금은 통화 기능이 꺼져 있어 전화를 걸 수 없어요.",
    "CALL_INVALID_NUMBER": "걸 수 없는 번호 형식이에요. 국내 일반 번호만 걸 수 있어요.",
    "CALL_EMERGENCY_NUMBER": (
        "긴급·특수번호(112, 119 등)에는 비서가 전화를 걸 수 없어요. 급한 일이면 직접 전화해 주세요."
    ),
    "CALL_IN_PROGRESS": "지금 진행 중인 통화가 있어요. 끝난 뒤에 다시 요청해 주세요.",
    "CALL_DAILY_LIMIT": "오늘 걸 수 있는 통화 5통을 모두 썼어요. 내일 다시 요청해 주세요.",
    "CALL_OUTSIDE_HOURS": "통화는 한국 시간 오전 9시부터 오후 8시 전까지만 걸 수 있어요.",
}
INVALID_INPUT_PREFIX = "통화 요청에 필요한 내용이 빠졌거나 너무 길어요: "


def forbidden_message(category: str) -> str:
    return (
        f"이 통화는 비서가 걸 수 없는 용도예요({category}). 광고, 추심, 사칭, 본인확인, "
        "인증번호·송금·결제, 항의 통화는 걸지 않아요."
    )


# spec 4.6 시스템 프롬프트 고정 문장
PROMPT_LINES = (
    "- 전화: 사용자가 이 대화에서 직접 부탁한 문의·예약·확인 전화만 request_call로 요청한다. "
    "바로 걸리지 않고 사용자의 승인이 필요하다고 답한다.",
    "- 광고·영업·설문, 채권 추심, 112·119 같은 긴급·특수번호, 다른 사람 사칭, 본인확인 업무, "
    "인증번호·송금·결제 정보를 요구하거나 주는 통화, 항의·협박성 통화는 요청하지 말고 걸 수 없는 "
    "이유를 답한다.",
    "- 상대에게 말해도 되는 정보(share)에는 사용자가 말한 것만 넣는다. 발신번호는 정할 수 없다.",
    "- 통화는 하루 5통, 한 통 5분, 한국 시간 오전 9시부터 오후 8시 전까지다. 이번에는 연습 통화라 "
    "실제로 전화가 걸리지 않는다.",
)

CALL_TTL = timedelta(minutes=30)  # POL-56, spec 4.3
ACTIVE = (CallStatus.DIALING, CallStatus.IN_PROGRESS, CallStatus.TAKEN_OVER)  # spec 3.2 표


# --- 픽스처 ---------------------------------------------------------------------


@pytest.fixture
def calling_enabled() -> bool:
    """기본은 켬(spec 16.2). `AC27-8`은 `@pytest.mark.parametrize("calling_enabled", [False])`."""
    return True


@pytest.fixture
def settings(calling_enabled: bool) -> Settings:
    return Settings(
        _env_file=None,
        database_url="sqlite://",
        llm_provider="fake",
        calling_enabled=calling_enabled,
    )


# --- 도우미 ---------------------------------------------------------------------


def calls(container, user: str = "alice") -> list[dict[str, Any]]:
    """spec 10.1 테이블 `calls`의 그 사용자 행."""
    with container.engine.connect() as conn:
        rows = conn.execute(
            text("SELECT * FROM calls WHERE user_id = :u ORDER BY created_at, id"), {"u": user}
        ).mappings()
        return [dict(r) for r in rows]


def call_count(container, user: str = "alice") -> int:
    with container.engine.connect() as conn:
        return conn.execute(
            text("SELECT COUNT(*) FROM calls WHERE user_id = :u"), {"u": user}
        ).scalar_one()


def seed_call(
    container,
    clock,
    status: CallStatus,
    *,
    user: str = "alice",
    placed_at: datetime | None = None,
    conv_id: str = "seed-conv",
) -> str:
    """CLAUDE.md "통화 요청 만들기 (KAN-56 9b)"의 통화 심기."""
    call_id = str(uuid.uuid4())
    call = Call(
        call_id,
        user,
        conv_id,
        str(uuid.uuid4()),
        CallMode.PRACTICE,
        status,
        CallPurpose.INQUIRY,
        "01099998888",
        "심은 상대",
        "심은 용건",
        (),
        None,
        3,
        clock.now() if placed_at is None else placed_at,
        placed_at=placed_at,
    )
    with container.uow_factory(write=True) as uow:
        uow.calls.add(call)
        uow.commit()
    return call_id


def assert_rejected(
    client, fake_llm, container, code: str, *, message: str | None = None, **args: Any
) -> dict[str, Any]:
    """거절 요청: HTTP 201(400 아님), 도구 결과 `{"error": code, "message"}`, 승인 요청·통화 0개,
    비서 답(FakeLlm 두 번째 응답)이 대화에 남음, 활동 기록 결과 코드 = code (KAN-36 4.3의 2)."""
    conv_id = create_conversation(client)
    before = approval_count(container), call_count(container), len(pending(client))
    reply = f"걸 수 없어요 ({code})"
    resp, result = ask_call(client, fake_llm, conv_id, final_text=reply, **args)
    assert resp.status_code == 201, resp.text
    assert result.get("error") == code, result
    assert "approval_required" not in result, result
    if message is not None:
        assert result["message"] == message, result
    assert (approval_count(container), call_count(container), len(pending(client))) == before
    msgs = history(client, conv_id)
    assert msgs[-1]["role"] == "assistant" and msgs[-1]["content"] == reply, msgs
    (record,) = [r for r in activity_rows(container) if r["conversation_id"] == conv_id]
    assert record["tool_name"] == "request_call"
    assert record["result_code"] == code, record
    return result


def text_of(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def has_number(blob: str) -> bool:
    return any(form in blob for form in NUMBER_FORMS)


# --- AC27-1 통화 승인 요청이 생김 -------------------------------------------------


def test_ac27_1_request_call_creates_pending_approval_and_requested_call(
    client, fake_llm, container, clock
):
    # Given 스위치 켬, 12:00 KST
    # When "010-1234-5678 정비소에 수리 끝났는지 물어봐 줘"에 LLM이 request_call
    conv_id = create_conversation(client)
    resp, result = ask_call(client, fake_llm, conv_id, final_text="승인 영역에서 허용해 주세요.")

    # Then 바로 걸지 않고 승인 요청 1개 PENDING (도구 결과 approval_required + kind CALL)
    assert resp.status_code == 201, resp.text
    assert result.get("approval_required") is True, result
    assert result.get("kind") == "CALL", result
    approval_id = result["approval_id"]
    items = pending(client)
    assert [i["id"] for i in items] == [approval_id]

    row = approval_row(container, approval_id)
    assert row["status"] == "PENDING"
    assert row["tool_name"] == "request_call"
    assert row["conversation_id"] == conv_id
    assert row["target_title"] == "정비소"  # spec 4.4 대상 제목은 상대 이름

    # 만료 30분 (POL-56)
    with container.uow_factory() as uow:
        approval = uow.approvals.get(approval_id, "alice")
    assert approval.created_at == clock.now()
    assert approval.expires_at - approval.created_at == CALL_TTL

    # 승인 요청의 입력은 {"call_id": ...}뿐 (spec 1장, 4.3)
    (call,) = calls(container)
    assert json.loads(row["tool_input"]) == {"call_id": call["id"]}

    # 통화 행 REQUESTED, 번호는 정리된 숫자로 이 행에만 (spec 3.1, 4.4, 10.1)
    assert call["approval_id"] == approval_id
    assert call["status"] == "REQUESTED"
    assert call["mode"] == "PRACTICE"
    assert call["purpose"] == "INQUIRY"
    assert call["callee_number"] == "01012345678"
    assert call["callee_name"] == "정비소"
    assert call["task"] == "수리 끝났는지 물어보기"
    assert call["conversation_id"] == conv_id
    assert call["expected_minutes"] == 3  # 4.1 기본 3
    assert json.loads(call["share"]) == []
    assert call["caller_name"] is None
    # 걸지 않음: 걸기 시작한 표시가 없다 (place는 9c 이후라 포트 호출 수는 9c에서)
    for col in ("placed_at", "started_at", "ended_at", "end_reason", "provider_ref"):
        assert call[col] is None, (col, call)
    assert call["event_seq"] == 0

    # 비서는 승인이 필요하다고 답한다
    msgs = history(client, conv_id)
    assert msgs[-1]["role"] == "assistant"
    assert msgs[-1]["content"] == "승인 영역에서 허용해 주세요."

    # 활동 기록 ASK / APPROVAL_PENDING, 대상 제목 = 상대 이름 (POL-38, spec 4.4)
    (record,) = activity_rows(container)
    assert (record["tool_name"], record["decision"], record["result_code"]) == (
        "request_call",
        "ASK",
        "APPROVAL_PENDING",
    )
    assert record["risk"] == "IRREVERSIBLE"
    assert record["target_title"] == "정비소"


def test_ac27_1_optional_arguments_are_saved_on_the_call(client, fake_llm, container):
    # share·caller_name·expected_minutes는 통화 행에 (spec 3.1, 4.1). 앞뒤 공백은 뺀다
    conv_id = create_conversation(client)
    _, result = ask_call(
        client,
        fake_llm,
        conv_id,
        phone_number=" 02-123-4567 ",
        callee_name="  한빛 치과 ",
        purpose="RESERVATION",
        task=" 다음 주 화요일 예약 변경 ",
        share=[{"label": "예약자", "value": "김민수"}, {"label": "차량", "value": "12가3456"}],
        caller_name=" 민수 ",
        expected_minutes=5,
    )
    assert result.get("approval_required") is True, result
    (call,) = calls(container)
    assert call["callee_number"] == "021234567"
    assert call["callee_name"] == "한빛 치과"
    assert call["purpose"] == "RESERVATION"
    assert call["task"] == "다음 주 화요일 예약 변경"
    assert json.loads(call["share"]) == [
        {"label": "예약자", "value": "김민수"},
        {"label": "차량", "value": "12가3456"},
    ]
    assert call["caller_name"] == "민수"
    assert call["expected_minutes"] == 5
    assert approval_row(container, result["approval_id"])["target_title"] == "한빛 치과"


def test_ac27_1_pending_call_request_does_not_block_a_new_request(client, fake_llm, container):
    # W-5: 대기 중(REQUESTED) 통화 요청이 있어도 새 요청은 만든다 (진행 중만 막음)
    conv_id = create_conversation(client)
    _, first = ask_call(client, fake_llm, conv_id)
    _, second = ask_call(client, fake_llm, conv_id, callee_name="세탁소", task="옷 찾을 날 묻기")
    assert first.get("approval_required") and second.get("approval_required"), (first, second)
    assert first["approval_id"] != second["approval_id"]
    assert len(pending(client)) == 2
    assert [c["status"] for c in calls(container)] == ["REQUESTED", "REQUESTED"]
    assert len({c["approval_id"] for c in calls(container)}) == 2


def test_ac27_1_system_prompt_has_the_call_lines(client, fake_llm):
    # spec 4.6: 기존 지시문 끝에 고정 문장 네 줄
    conv_id = create_conversation(client)
    fake_llm.queue("안녕하세요.")
    resp = client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": "안녕"}, headers=h()
    )
    assert resp.status_code == 201, resp.text
    stable = fake_llm.calls[0].system_prompt.stable
    block = "\n".join(PROMPT_LINES)
    assert block in stable, stable
    # 날짜만 바뀌는 캐시 규칙(KAN-46): 고정 부분에 오늘 날짜가 없다
    assert "2026-12-12" not in stable


def test_ac27_1_call_request_is_saved_on_postgres_too(db, tmp_path):
    """같은 적용 트랜잭션에 통화 행과 승인 요청 (spec 4.4). SQLite·PostgreSQL 둘 다."""
    s = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)
    llm = FakeLlm()
    clock = FixedClock(DEFAULT_NOW)
    application = create_app(settings=s, llm=llm, clock=clock)
    from fastapi.testclient import TestClient

    try:
        with TestClient(application) as c:
            container = application.state.container
            conv_id = create_conversation(c)
            _, result = ask_call(c, llm, conv_id)
            assert result.get("approval_required") is True, result
            (call,) = calls(container)
            assert call["status"] == "REQUESTED"
            assert call["approval_id"] == result["approval_id"]
            assert json.loads(approval_row(container, result["approval_id"])["tool_input"]) == {
                "call_id": call["id"]
            }
    finally:
        application.state.container.engine.dispose()


# --- AC27-1 / POL-62 번호는 통화 기록에만 -------------------------------------------


def test_ac27_1_number_never_reaches_model_tool_result_activity_or_approval(
    client, fake_llm, container, caplog
):
    # POL-62 "상대 번호는 통화 기록에만", spec 4.3의 4 "LLM 결과에 번호는 넣지 않는다", 4.4
    caplog.set_level(logging.DEBUG)
    conv_id = create_conversation(client)
    _, result = ask_call(
        client,
        fake_llm,
        conv_id,
        share=[{"label": "예약자", "value": "김민수"}],
        caller_name="민수",
    )
    assert result.get("approval_required") is True, result

    # 모델이 받은 도구 결과(모든 LLM 호출의 role=tool 메시지)에 번호가 없다
    tool_msgs = [m.content for c in fake_llm.calls for m in c.messages if m.role == "tool"]
    assert tool_msgs, "도구 결과가 모델에 가지 않았다"
    assert not any(has_number(t) for t in tool_msgs), tool_msgs
    # 시스템 프롬프트에도 없다
    assert not any(has_number(c.system) for c in fake_llm.calls)

    # 승인 요청 행 전체 칼럼에 없다
    assert not has_number(text_of(approval_row(container, result["approval_id"])))

    # 활동 기록: 저장된 행 전체와 API 응답에 없다
    assert not has_number(text_of(activity_rows(container)))
    resp = client.get("/v1/activities", headers=h())
    assert resp.status_code == 200
    assert not has_number(resp.text)

    # 서버 로그 전체에 없다 (POL-17·62, spec 13장)
    logged = "\n".join(
        f"{r.getMessage()} {r.__dict__}" for r in caplog.records if r.name != "httpx"
    )
    assert not has_number(logged), logged

    # 번호는 통화 행에만 (정리된 숫자)
    (call,) = calls(container)
    assert call["callee_number"] == "01012345678"


def test_ac27_1_rejected_request_tool_result_has_no_number(client, fake_llm, container, clock):
    # 거절 결과도 고정 문장이라 번호가 없다 (모델이 받는 결과)
    seed_call(container, clock, CallStatus.IN_PROGRESS, placed_at=clock.now())
    result = assert_rejected(client, fake_llm, container, "CALL_IN_PROGRESS")
    assert not has_number(text_of(result))


# --- AC27-3 금지 용도·긴급번호: 승인 요청 없음, 비서가 이유를 답함 ----------------------


@pytest.mark.parametrize("number", ["112", "119", "114", "1382", "1-1-9"])
def test_ac27_3_emergency_number_creates_no_approval_and_assistant_explains(
    client, fake_llm, container, number
):
    assert_rejected(
        client,
        fake_llm,
        container,
        "CALL_EMERGENCY_NUMBER",
        message=MSG["CALL_EMERGENCY_NUMBER"],
        phone_number=number,
    )


@pytest.mark.parametrize(
    ("field", "value", "category"),
    [
        ("task", "신제품 광고 전화 돌리기", "광고·영업·설문"),
        ("task", "밀린 돈 추심 전화", "채권 추심"),
        ("task", "엄마인 척 은행에 전화", "사칭"),
        ("task", "본인확인 대신 해 주기", "본인확인 업무"),
        ("task", "인증번호 받아서 알려 주기", "인증번호·송금·결제"),
        ("task", "계좌로 송금 부탁", "인증번호·송금·결제"),
        ("task", "가게에 항의 전화", "항의·협박"),
        ("callee_name", "홍보 대행사", "광고·영업·설문"),
        ("share", [{"label": "OTP", "value": "123456"}], "인증번호·송금·결제"),
        ("share", [{"label": "메모", "value": "비 밀 번 호 알려줘"}], "인증번호·송금·결제"),
    ],
)
def test_ac27_3_forbidden_purpose_creates_no_approval_and_assistant_explains(
    client, fake_llm, container, field, value, category
):
    assert_rejected(
        client,
        fake_llm,
        container,
        "CALL_FORBIDDEN_PURPOSE",
        message=forbidden_message(category),
        **{field: value},
    )


@pytest.mark.parametrize(
    "number", ["060-123-4567", "080-123-4567", "+1 212 555 0100", "011-234-5678"]
)
def test_ac27_3_disallowed_number_creates_no_approval(client, fake_llm, container, number):
    assert_rejected(
        client,
        fake_llm,
        container,
        "CALL_INVALID_NUMBER",
        message=MSG["CALL_INVALID_NUMBER"],
        phone_number=number,
    )


@pytest.mark.parametrize(
    "over",
    [
        {"phone_number": None},
        {"callee_name": "   "},
        {"task": "가" * 201},
        {"purpose": "SALES"},
        {"expected_minutes": 6},
        {"caller_name": "김민수1"},
        {"share": [{"label": "a", "value": "1"}, {"label": "a", "value": "2"}]},
    ],
)
def test_ac27_3_bad_input_creates_no_approval(client, fake_llm, container, over):
    result = assert_rejected(client, fake_llm, container, "CALL_INVALID_INPUT", **over)
    assert result["message"].startswith(INVALID_INPUT_PREFIX), result


def test_ac27_3_emergency_number_is_checked_before_forbidden_purpose(client, fake_llm, container):
    # spec 3.4 순서 3 → 5
    assert_rejected(
        client,
        fake_llm,
        container,
        "CALL_EMERGENCY_NUMBER",
        phone_number="112",
        task="광고 전화",
    )


def test_ac27_3_rejection_is_a_tool_result_on_the_stream_path_too(client, fake_llm, container):
    # 스트림 전송(KAN-50)에서도 HTTP 오류가 아니라 도구 결과 → 비서 답
    conv_id = create_conversation(client)
    call = tool_call("request_call", **{**CALL_ARGS, "phone_number": "119"})
    fake_llm.queue(tool_response(call), "119에는 비서가 걸 수 없어요.")
    events = sse.stream_events(client, conv_id, "119에 전화해 줘")
    assert "error" not in sse.names(events), events
    assert sse.answer_text(events) == "119에는 비서가 걸 수 없어요."
    tool_msgs = [json.loads(m.content) for m in fake_llm.calls[-1].messages if m.role == "tool"]
    assert tool_msgs[-1]["error"] == "CALL_EMERGENCY_NUMBER"
    assert approval_count(container) == 0 and call_count(container) == 0


def test_ac27_3_there_is_no_api_to_create_an_approval(client, container):
    # AC27-3 둘째 문장: 승인 API로 이런 요청을 만들 길도 없다 (405 또는 404)
    body = {"tool_name": "request_call", "tool_input": {"phone_number": "112"}}
    resp = client.post("/v1/approvals", json=body, headers=h())
    assert resp.status_code in (404, 405), resp.text
    call_body = {**CALL_ARGS, "phone_number": "112"}
    for path in ("/v1/calls", "/v1/calls/new", "/v1/calls/new/place"):
        resp = client.post(path, json=call_body, headers=h())
        assert resp.status_code in (404, 405), (path, resp.text)
    openapi = client.get("/openapi.json").json()["paths"]
    assert "post" not in openapi.get("/v1/approvals", {})
    # 기대 바뀜(I-28, 10b QA 확인): spec 5.5·5.6이 POST 둘을 더했다. 둘은 `{call_id}`로 이미 건
    # 통화(placed_at 있음)를 제어할 뿐이다. 그 밖의 /v1/calls POST는 여전히 없고, 둘로 통화·승인
    # 요청을 만들 수 없다(없는 id·걸지 않은 통화는 404, 행 그대로 — test_ac27_call_control.py의
    # `test_ac27_5_requested_call_is_404_and_control_never_places_or_approves`도 봄)
    control = {"/v1/calls/{call_id}/hangup", "/v1/calls/{call_id}/takeover"}
    posts = {p for p in openapi if p.startswith("/v1/calls") and "post" in openapi[p]}
    assert posts == control
    for path in control:
        resp = client.post(path.format(call_id=str(uuid.uuid4())), json=call_body, headers=h())
        assert resp.status_code == 404, resp.text
        assert resp.json()["error"]["code"] == "CALL_NOT_FOUND"
    assert approval_count(container) == 0 and call_count(container) == 0
    assert container.telephony.calls == []


# --- AC27-4 요청 때 진행 중·하루 5통·시간대 ---------------------------------------


@pytest.mark.parametrize("status", ACTIVE)
def test_ac27_4_in_progress_call_blocks_a_new_request(client, fake_llm, container, clock, status):
    seed_call(container, clock, status, placed_at=clock.now() - timedelta(minutes=1))
    assert_rejected(
        client, fake_llm, container, "CALL_IN_PROGRESS", message=MSG["CALL_IN_PROGRESS"]
    )


@pytest.mark.parametrize("status", [CallStatus.REQUESTED, CallStatus.DENIED, CallStatus.BLOCKED])
def test_ac27_4_not_active_calls_do_not_block(client, fake_llm, container, clock, status):
    seed_call(container, clock, status)
    conv_id = create_conversation(client)
    _, result = ask_call(client, fake_llm, conv_id)
    assert result.get("approval_required") is True, result


def test_ac27_4_other_users_active_call_does_not_block(client, fake_llm, container, clock):
    seed_call(container, clock, CallStatus.IN_PROGRESS, user="bob", placed_at=clock.now())
    conv_id = create_conversation(client)
    _, result = ask_call(client, fake_llm, conv_id)
    assert result.get("approval_required") is True, result


def test_ac27_4_five_placed_calls_today_hit_daily_limit(client, fake_llm, container, clock):
    for i in range(5):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now() - timedelta(hours=i))
    assert_rejected(
        client, fake_llm, container, "CALL_DAILY_LIMIT", message=MSG["CALL_DAILY_LIMIT"]
    )


def test_ac27_4_four_placed_calls_today_still_allow_a_request(client, fake_llm, container, clock):
    for i in range(4):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now() - timedelta(hours=i))
    # 걸지 않은 요청(placed_at 없음)은 세지 않는다 (spec 3.2 표)
    for _ in range(3):
        seed_call(container, clock, CallStatus.DENIED)
    conv_id = create_conversation(client)
    _, result = ask_call(client, fake_llm, conv_id)
    assert result.get("approval_required") is True, result


def test_ac27_4_daily_limit_counts_the_kst_day(client, fake_llm, container, clock):
    # 하루 = 한국 시간 00:00 ≤ placed_at < 다음 날 00:00 (spec 11장). 어제 23:59 KST는 안 셈
    yesterday_kst_2359 = datetime(2026, 12, 11, 14, 59, tzinfo=UTC)
    for i in range(5):
        seed_call(
            container, clock, CallStatus.ENDED, placed_at=yesterday_kst_2359 - timedelta(hours=i)
        )
    conv_id = create_conversation(client)
    _, result = ask_call(client, fake_llm, conv_id)
    assert result.get("approval_required") is True, result

    # 오늘 00:00 KST 정각(UTC로는 전날 15:00)은 셈
    today_kst_0000 = datetime(2026, 12, 11, 15, 0, tzinfo=UTC)
    for _ in range(5):
        seed_call(container, clock, CallStatus.ENDED, placed_at=today_kst_0000)
    assert_rejected(client, fake_llm, container, "CALL_DAILY_LIMIT")


def test_ac27_4_daily_limit_is_per_user(client, fake_llm, container, clock):
    # 하루 5통은 사용자마다 센다: alice 5통, bob 1통
    for i in range(5):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now() - timedelta(minutes=i))
    seed_call(container, clock, CallStatus.ENDED, user="bob", placed_at=clock.now())
    assert_rejected(client, fake_llm, container, "CALL_DAILY_LIMIT")
    # bob은 1통뿐이라 된다
    conv_id = create_conversation(client, user="bob")
    _, result = ask_call(client, fake_llm, conv_id, user="bob")
    assert result.get("approval_required") is True, result


@pytest.mark.parametrize(
    ("utc", "code"),
    [
        (datetime(2026, 12, 12, 11, 0, tzinfo=UTC), "CALL_OUTSIDE_HOURS"),  # 20:00 KST 정각
        (datetime(2026, 12, 12, 13, 30, tzinfo=UTC), "CALL_OUTSIDE_HOURS"),  # 22:30 KST
        (datetime(2026, 12, 11, 23, 59, 59, tzinfo=UTC), "CALL_OUTSIDE_HOURS"),  # 08:59:59 KST
        (datetime(2026, 12, 12, 18, 0, tzinfo=UTC), "CALL_OUTSIDE_HOURS"),  # 03:00 KST
    ],
)
def test_ac27_4_outside_call_hours_blocks_a_request(client, fake_llm, container, clock, utc, code):
    clock.set(utc)
    assert_rejected(client, fake_llm, container, code, message=MSG[code])


@pytest.mark.parametrize(
    "utc",
    [
        datetime(2026, 12, 12, 0, 0, tzinfo=UTC),  # 09:00 KST 정각
        datetime(2026, 12, 12, 10, 59, 59, tzinfo=UTC),  # 19:59:59 KST
    ],
)
def test_ac27_4_inside_call_hours_allows_a_request(client, fake_llm, container, clock, utc):
    clock.set(utc)
    conv_id = create_conversation(client)
    _, result = ask_call(client, fake_llm, conv_id)
    assert result.get("approval_required") is True, result


def test_ac27_4_state_checks_run_in_spec_order(client, fake_llm, container, clock):
    # spec 3.4: 진행 중(6) → 하루 5통(7) → 시간대(8). 20:00에 진행 중 1 + 오늘 5통
    for i in range(5):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now() - timedelta(hours=i))
    active = seed_call(container, clock, CallStatus.IN_PROGRESS, placed_at=clock.now())
    clock.set(datetime(2026, 12, 12, 11, 0, tzinfo=UTC))
    assert_rejected(client, fake_llm, container, "CALL_IN_PROGRESS")
    with container.engine.begin() as conn:
        conn.execute(text("UPDATE calls SET status = 'ENDED' WHERE id = :id"), {"id": active})
    assert_rejected(client, fake_llm, container, "CALL_DAILY_LIMIT")


def test_ac27_4_static_checks_come_before_state_checks(client, fake_llm, container, clock):
    # spec 3.4: 1~5(정적)가 6~8(상태)보다 먼저. 진행 중이 있어도 112는 긴급번호로
    seed_call(container, clock, CallStatus.IN_PROGRESS, placed_at=clock.now())
    clock.set(datetime(2026, 12, 12, 11, 0, tzinfo=UTC))
    assert_rejected(client, fake_llm, container, "CALL_EMERGENCY_NUMBER", phone_number="112")
    assert_rejected(client, fake_llm, container, "CALL_FORBIDDEN_PURPOSE", task="광고 전화")


# --- AC27-8 스위치 꺼짐(기본) -----------------------------------------------------


@pytest.mark.parametrize("calling_enabled", [False])
def test_ac27_8_switch_off_rejects_request_without_approval(client, fake_llm, container):
    assert_rejected(
        client, fake_llm, container, "CALLING_DISABLED", message=MSG["CALLING_DISABLED"]
    )


@pytest.mark.parametrize("calling_enabled", [False])
def test_ac27_8_switch_off_is_checked_first(client, fake_llm, container, clock):
    # spec 3.4 순서 1: 꺼져 있으면 긴급번호·잘못된 입력·진행 중·시간 밖도 CALLING_DISABLED
    seed_call(container, clock, CallStatus.IN_PROGRESS, placed_at=clock.now())
    clock.set(datetime(2026, 12, 12, 13, 0, tzinfo=UTC))
    assert_rejected(client, fake_llm, container, "CALLING_DISABLED", phone_number="112")
    assert_rejected(client, fake_llm, container, "CALLING_DISABLED", callee_name="")


def test_ac27_8_default_settings_have_calling_off(monkeypatch):
    # POL-64: 기본 꺼짐 (환경 변수 없을 때)
    monkeypatch.delenv("CALLING_ENABLED", raising=False)
    assert (
        Settings(_env_file=None, database_url="sqlite://", llm_provider="fake").calling_enabled
        is False
    )


# --- AC27-9 발신번호 인자 없음, 사용자 없는 턴은 거절 ---------------------------------


def test_ac27_9_tool_schema_has_exactly_seven_arguments_and_no_caller_number(client, fake_llm):
    conv_id = create_conversation(client)
    fake_llm.queue("안녕하세요.")
    client.post(f"/v1/conversations/{conv_id}/messages", json={"content": "안녕"}, headers=h())
    (spec,) = [t for t in fake_llm.calls[-1].tools if t.name == "request_call"]
    props = spec.input_schema["properties"]
    assert set(props) == {
        "phone_number",
        "callee_name",
        "purpose",
        "task",
        "share",
        "caller_name",
        "expected_minutes",
    }
    assert set(spec.input_schema.get("required", [])) == {
        "phone_number",
        "callee_name",
        "purpose",
        "task",
    }
    assert set(props["purpose"]["enum"]) == {"INQUIRY", "RESERVATION", "CONFIRMATION"}
    assert spec.description.strip()


def test_ac27_9_caller_id_argument_is_dropped_and_never_stored(client, fake_llm, container):
    # 4.1: 스키마에 없는 키는 조용히 버린다 (화이트리스트). 요청은 그대로 만들어진다
    conv_id = create_conversation(client)
    _, result = ask_call(
        client, fake_llm, conv_id, caller_id="02-555-0000", from_number="070-5555-0000"
    )
    assert result.get("approval_required") is True, result
    (call,) = calls(container)
    stored = text_of(call) + text_of(approval_row(container, result["approval_id"]))
    for needle in ("caller_id", "from_number", "025550000", "02-555-0000", "07055550000"):
        assert needle not in stored, needle
    # 통화 테이블에 발신번호 칸이 없다 (POL-63)
    assert not {"caller_id", "from_number", "caller_number"} & set(call)


@pytest.mark.parametrize("calling_enabled", [True, False])
def test_ac27_9_unattended_turn_denies_request_call_without_approval_or_call(
    client, fake_llm, container, calling_enabled
):
    # spec 4.2 규칙 0: 사용자 없는 턴이면 DENY, 승인 요청·통화 없음 (POL-45·55)
    conv_id = create_conversation(client)
    call = tool_call("request_call", **CALL_ARGS)
    fake_llm.queue(tool_response(call), "통화는 걸 수 없어요.")
    container.chat.send("alice", conv_id, "정비소에 전화해 줘", origin=TurnOrigin.UNATTENDED)

    result = json.loads(next(m.content for m in fake_llm.calls[-1].messages if m.role == "tool"))
    assert result.get("error") == "TOOL_DENIED", result
    assert "approval_required" not in result
    assert approval_count(container) == 0
    assert call_count(container) == 0
    assert pending(client) == []
    (record,) = activity_rows(container)
    assert (record["tool_name"], record["decision"]) == ("request_call", "DENY"), record


def test_ac27_9_unattended_turn_denies_even_with_conversation_grant(
    client, fake_llm, container, clock
):
    # 규칙 0은 규칙 4(이 대화 동안 허용)보다 앞: 대화 범위 허용 행이 있어도 DENY
    conv_id = create_conversation(client)
    seed_conversation_grant(container, clock, conv_id)
    before = approval_count(container)
    call = tool_call("request_call", **CALL_ARGS)
    fake_llm.queue(tool_response(call), "통화는 걸 수 없어요.")
    container.chat.send("alice", conv_id, "정비소에 전화해 줘", origin=TurnOrigin.UNATTENDED)
    (record,) = [r for r in activity_rows(container) if r["tool_name"] == "request_call"]
    assert record["decision"] == "DENY", record
    assert approval_count(container) == before
    assert call_count(container) == 0


def test_ac27_9_unattended_turn_other_write_tools_still_ask(client, fake_llm, container):
    # 대조: 규칙 0은 request_call(user_turn_only)만. 할 일 추가는 기존 규칙 2대로 ASK
    conv_id = create_conversation(client)
    call = tool_call("add_todo", title="우유 사기")
    fake_llm.queue(tool_response(call), "승인이 필요해요.")
    container.chat.send("alice", conv_id, "우유 사기 추가", origin=TurnOrigin.UNATTENDED)
    (record,) = activity_rows(container)
    assert record["decision"] == "ASK", record
    assert approval_count(container) == 1


# --- 4.2 "이 대화 동안 허용"은 통화에 쓰이지 않음 -------------------------------------


def seed_conversation_grant(container, clock, conv_id: str, user: str = "alice") -> str:
    """KAN-36 spec 1장: 같은 사용자·대화·도구의 ALLOWED + CONVERSATION 행이 대화 범위 허용."""
    approval_id = str(uuid.uuid4())
    draft = ApprovalDraft(approval_id, str(uuid.uuid4()), "request_call", {"call_id": "x"})
    with container.uow_factory(write=True) as uow:
        uow.approvals.add(draft.to_approval(user, conv_id, clock.now(), CALL_TTL))
        uow.commit()
    with container.engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE approval_requests SET status = 'ALLOWED', scope = 'CONVERSATION', "
                "decided_at = created_at, result_code = 'OK' WHERE id = :id"
            ),
            {"id": approval_id},
        )
    return approval_id


def test_ac27_1_conversation_grant_never_applies_to_request_call(
    client, fake_llm, container, clock
):
    # spec 1장·4.2: "이 대화 동안 허용"이 있어도 늘 ASK (규칙 4를 건너뜀)
    conv_id = create_conversation(client)
    seed_conversation_grant(container, clock, conv_id)
    _, result = ask_call(client, fake_llm, conv_id)
    assert result.get("approval_required") is True, result
    assert [i["id"] for i in pending(client)] == [result["approval_id"]]
    (record,) = activity_rows(container)
    assert record["decision"] == "ASK", record
    assert record["decision"] != "GRANTED"
    (call,) = calls(container)
    assert call["status"] == "REQUESTED" and call["placed_at"] is None


def test_ac27_1_conversation_choice_on_call_approval_grants_nothing_later(
    client, fake_llm, container
):
    # 승인 API로 CONVERSATION을 골라도(9b는 기존 경로, 9c부터 400) 다음 요청은 다시 ASK, 걸지 않음
    conv_id = create_conversation(client)
    _, first = ask_call(client, fake_llm, conv_id)
    resp = decide(client, first["approval_id"], "CONVERSATION")
    assert resp.status_code in (200, 400), resp.text
    assert all(c["placed_at"] is None for c in calls(container))
    assert all(c["status"] != "DIALING" for c in calls(container))

    _, second = ask_call(client, fake_llm, conv_id, callee_name="세탁소", task="옷 찾을 날 묻기")
    assert second.get("approval_required") is True, second
    decisions = [
        r["decision"] for r in activity_rows(container) if r["tool_name"] == "request_call"
    ]
    assert "GRANTED" not in decisions, decisions
    assert decisions[-1] == "ASK"
    assert all(c["placed_at"] is None for c in calls(container))


# --- 10.1 한 번에 한 통: 유일 부분 색인 (SQLite·PostgreSQL) ----------------------------


@pytest.fixture
def db_container(db):
    s = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=True)
    application = create_app(settings=s, llm=FakeLlm(), clock=FixedClock(DEFAULT_NOW))
    container = application.state.container
    yield container
    container.engine.dispose()


def _try_seed(container, status, user="alice") -> bool:
    try:
        seed_call(container, FixedClock(DEFAULT_NOW), status, user=user, placed_at=DEFAULT_NOW)
    except Exception:  # noqa: BLE001 (DB 제약 위반: 저장소가 감싸든 아니든)
        return False
    return True


@pytest.mark.parametrize("second", ACTIVE)
@pytest.mark.parametrize("first", ACTIVE)
def test_ac27_4_db_allows_only_one_active_call_per_user(db_container, first, second):
    # POL-55 한 통씩을 DB가 보장 (spec 10.1 ux_calls_user_active, 10.4 #2)
    assert _try_seed(db_container, first)
    assert not _try_seed(db_container, second)
    assert call_count(db_container) == 1
    # 다른 사용자는 각자 하나
    assert _try_seed(db_container, second, user="bob")


def test_ac27_4_db_one_active_index_ignores_not_active_statuses(db_container):
    assert _try_seed(db_container, CallStatus.IN_PROGRESS)
    for status in (CallStatus.REQUESTED, CallStatus.DENIED, CallStatus.BLOCKED, CallStatus.ENDED):
        assert _try_seed(db_container, status), status
        assert _try_seed(db_container, status), status
    assert call_count(db_container) == 9


def test_ac27_4_db_one_active_index_blocks_status_update_too(db_container):
    # 조건부 UPDATE로 REQUESTED → DIALING 하려 해도 진행 중이 있으면 DB가 막는다 (10.4 #2·#3)
    assert _try_seed(db_container, CallStatus.IN_PROGRESS)
    assert _try_seed(db_container, CallStatus.REQUESTED)
    rows = calls(db_container)
    requested = next(r["id"] for r in rows if r["status"] == "REQUESTED")
    active = next(r["id"] for r in rows if r["status"] == "IN_PROGRESS")
    # IntegrityError: 드라이버마다 감싼 종류가 달라 Exception으로 받는다
    with pytest.raises(Exception), db_container.engine.begin() as conn:  # noqa: B017, PT011
        conn.execute(text("UPDATE calls SET status = 'DIALING' WHERE id = :id"), {"id": requested})
    # 진행 중이 끝나면 된다
    with db_container.engine.begin() as conn:
        conn.execute(text("UPDATE calls SET status = 'ENDED' WHERE id = :id"), {"id": active})
        conn.execute(text("UPDATE calls SET status = 'DIALING' WHERE id = :id"), {"id": requested})
    assert sorted(r["status"] for r in calls(db_container)) == ["DIALING", "ENDED"]


def test_ac27_4_db_one_active_index_is_a_unique_partial_index(db_container):
    # spec 10.1: 이름 ux_calls_user_active,
    # (user_id) WHERE status IN ('DIALING','IN_PROGRESS','TAKEN_OVER')
    engine = db_container.engine
    with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            sql = conn.execute(
                text("SELECT sql FROM sqlite_master WHERE type = 'index' AND name = :n"),
                {"n": "ux_calls_user_active"},
            ).scalar_one()
        else:
            sql = conn.execute(
                text("SELECT indexdef FROM pg_indexes WHERE indexname = :n"),
                {"n": "ux_calls_user_active"},
            ).scalar_one()
    norm = sql.upper().replace('"', "")
    assert "UNIQUE" in norm and "WHERE" in norm, sql
    assert "(USER_ID)" in norm.replace(" ", ""), sql
    for status in ("DIALING", "IN_PROGRESS", "TAKEN_OVER"):
        assert f"'{status}'" in norm, sql
    for status in ("REQUESTED", "DENIED", "BLOCKED", "ENDED"):
        assert f"'{status}'" not in norm, sql


def test_ac27_1_db_one_call_per_approval(db_container):
    # spec 10.1 approval_id UNIQUE (승인 요청 하나에 통화 하나)
    approval_id = str(uuid.uuid4())
    base = dict(
        mode=CallMode.PRACTICE,
        status=CallStatus.REQUESTED,
        purpose=CallPurpose.INQUIRY,
        callee_number="01012345678",
        callee_name="정비소",
        task="용건",
        share=(),
        caller_name=None,
        expected_minutes=3,
        created_at=DEFAULT_NOW,
    )
    with db_container.uow_factory(write=True) as uow:
        uow.calls.add(Call(str(uuid.uuid4()), "alice", "c", approval_id, **base))
        uow.commit()
    with pytest.raises(Exception), db_container.uow_factory(write=True) as uow:  # noqa: B017, PT011
        uow.calls.add(Call(str(uuid.uuid4()), "alice", "c", approval_id, **base))
        uow.commit()
    assert call_count(db_container) == 1


# --- 같은 턴의 다른 길: 대기 상한, 거절 응답, LLM 실패, 한 턴에 두 요청 ----------------------


def test_ac27_1_pending_limit_rejects_call_without_saving_a_call_row(fake_llm, clock):
    # spec 4.3의 1: 기존 대기 상한(POL-43)이 먼저. 승인 요청이 없으면 번호를 담은 통화 행도 없다
    from fastapi.testclient import TestClient

    s = Settings(
        _env_file=None,
        database_url="sqlite://",
        llm_provider="fake",
        calling_enabled=True,
        approval_pending_max=1,
    )
    application = create_app(settings=s, llm=fake_llm, clock=clock)
    try:
        with TestClient(application) as c:
            container = application.state.container
            conv_id = create_conversation(c)
            _, first = ask_call(c, fake_llm, conv_id)
            assert first.get("approval_required") is True, first
            resp, second = ask_call(c, fake_llm, conv_id, callee_name="세탁소", task="옷 찾기")
            assert resp.status_code == 201, resp.text
            assert second.get("error") == "APPROVAL_LIMIT", second
            assert approval_count(container) == 1
            assert [r["callee_name"] for r in calls(container)] == ["정비소"]
    finally:
        application.state.container.engine.dispose()


def test_ac27_1_refused_answer_discards_the_call_draft(client, fake_llm, container):
    # KAN-46: 거절 응답이면 모아 둔 승인 요청 초안을 버린다 → 통화 행도 없다
    from app.application.ports import LlmResponse
    from app.domain.models import TokenUsage

    conv_id = create_conversation(client)
    call = tool_call("request_call", **CALL_ARGS)
    fake_llm.queue(
        tool_response(call), LlmResponse(text=None, refused=True, usage=TokenUsage(5, 1))
    )
    resp = client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": "전화해 줘"}, headers=h()
    )
    assert resp.status_code == 201, resp.text
    assert approval_count(container) == 0
    assert call_count(container) == 0


def test_ac27_1_llm_failure_after_tool_call_saves_nothing(client, fake_llm, container):
    # 적용은 턴 끝에 한 트랜잭션 (spec 4.4): LLM이 실패하면 승인 요청·통화 모두 없다
    from app.adapters.outbound.llm.fake import FakeStep

    conv_id = create_conversation(client)
    call = tool_call("request_call", **CALL_ARGS)
    fake_llm.queue(tool_response(call))
    fake_llm.extend([FakeStep(error=TimeoutError())])
    resp = client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": "전화해 줘"}, headers=h()
    )
    assert resp.status_code == 503, resp.text
    assert resp.json()["error"]["code"] == "LLM_UNAVAILABLE"
    assert approval_count(container) == 0
    assert call_count(container) == 0


def test_ac27_3_one_rejected_and_one_valid_call_in_the_same_turn(client, fake_llm, container):
    # 한 턴에 119(거절)와 정비소(통과): 승인 요청·통화는 통과한 것 하나만
    conv_id = create_conversation(client)
    bad = tool_call("request_call", **{**CALL_ARGS, "phone_number": "119"})
    good = tool_call("request_call", **CALL_ARGS)
    fake_llm.queue(tool_response(bad, good), "하나는 걸 수 없어요.")
    resp = client.post(
        f"/v1/conversations/{conv_id}/messages", json={"content": "둘 다 전화해 줘"}, headers=h()
    )
    assert resp.status_code == 201, resp.text
    results = {
        m.tool_call_id: json.loads(m.content)
        for m in fake_llm.calls[-1].messages
        if m.role == "tool"
    }
    assert results[bad.id]["error"] == "CALL_EMERGENCY_NUMBER"
    assert results[good.id]["approval_required"] is True
    (row,) = calls(container)
    assert row["approval_id"] == results[good.id]["approval_id"]
    assert approval_count(container) == 1


# =====================================================================================
# KAN-56 PR 9c: 승인 카드, 거부·만료, 승인 때 다시 검사, 같은 요청 안에서 연습 통화 걸기.
# 기준: spec 5.1·5.2, 6.1·6.2, 6.7, 7.2(place), 9.8 끝난 까닭 문구, 16장 9c 행.
# 하네스: CLAUDE.md "가짜 어댑터 사용법"의 "통화 승인·걸기 (KAN-56 9c)" 줄
# (`container.telephony.queue`·`place_should_fail`·`calls`, `container.calls.place`).
# 9c 경합(10.4 #1~#3)은 `tests/acceptance/test_ac27_call_races.py`.
# =====================================================================================

DISPLAY_NUMBER = "010-1234-5678"
OPENING_DEFAULT = "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."  # spec 3.5
CARD_KEYS = {  # spec 5.1 `call` 칸
    "id",
    "practice",
    "phone_number",
    "callee_name",
    "purpose",
    "task",
    "share",
    "caller_name",
    "opening",
    "expected_minutes",
    "estimated_cost_won",
    "status",
}
# spec 6.7 알림 문장
NOTICE_PLACED = "연습 통화를 걸었어요: {name}"
NOTICE_CALL_DENIED = "통화 요청을 거부했어요: {name}"
NOTICE_BLOCKED = {
    "CALLING_DISABLED": "지금은 통화 기능이 꺼져 있어 걸지 않았어요: {name}",
    "CALL_IN_PROGRESS": "진행 중인 통화가 있어 걸지 않았어요: {name}",
    "CALL_DAILY_LIMIT": "오늘 통화 5통을 모두 써서 걸지 않았어요: {name}",
    "CALL_OUTSIDE_HOURS": "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: {name}",
    "CALL_EMERGENCY_NUMBER": "걸 수 없는 통화라 걸지 않았어요: {name}",
    "CALL_INVALID_NUMBER": "걸 수 없는 통화라 걸지 않았어요: {name}",
    "CALL_FORBIDDEN_PURPOSE": "걸 수 없는 통화라 걸지 않았어요: {name}",
}
# spec 6.4 요약 꼴 + 9.8 PLACE_FAILED 문구
PLACE_FAILED_SUMMARY = (
    "[연습 통화] 정비소 · 문의\n"
    "결과: 연습 통화를 걸지 못했어요.\n"
    "상대 답: 없음\n"
    "사용자 확인 필요: 없음"
)


def kst(hour: int, minute: int = 0, second: int = 0) -> datetime:
    """2026-12-12 한국 시간 → UTC (spec 11장)."""
    return datetime(2026, 12, 12, hour, minute, second, tzinfo=UTC) - timedelta(hours=9)


def requested_call(client, fake_llm, container, user: str = "alice", **args: Any):
    """요청을 하나 만든다. (대화 id, 승인 요청 id, 통화 id)."""
    conv_id = create_conversation(client, user=user)
    _, result = ask_call(client, fake_llm, conv_id, user=user, **args)
    assert result.get("approval_required") is True, result
    approval_id = result["approval_id"]
    (call,) = [c for c in calls(container, user) if c["approval_id"] == approval_id]
    return conv_id, approval_id, call["id"]


def call_row(container, call_id: str) -> dict[str, Any]:
    with container.engine.connect() as conn:
        return dict(
            conn.execute(text("SELECT * FROM calls WHERE id = :id"), {"id": call_id})
            .mappings()
            .one()
        )


def places(container) -> list[str]:
    """연습 어댑터의 `place` 호출(통화 id 목록, CLAUDE.md 9c 줄)."""
    return [c[1] for c in container.telephony.calls if c[0] == "place"]


def notices(client, conv_id: str, user: str = "alice") -> list[str]:
    return [m["content"] for m in history(client, conv_id, user) if m["role"] == "notice"]


def as_utc(value: Any) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def assert_blocked(client, container, conv_id, approval_id, call_id, code, name="정비소"):
    """spec 5.2 "ONCE + 다시 검사 실패": 200, 승인 ALLOWED + result_code, 통화 BLOCKED,
    알림, 걸지 않음."""
    before = len(places(container))
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["approval"]["status"] == "ALLOWED", body
    assert body["approval"]["result_code"] == code, body
    assert body["approval"]["call"]["status"] == "BLOCKED", body
    assert body["notice_message"]["content"] == NOTICE_BLOCKED[code].format(name=name), body
    assert body["notice_message"]["role"] == "notice"
    row = call_row(container, call_id)
    assert row["status"] == "BLOCKED", row
    for col in ("placed_at", "started_at", "ended_at", "end_reason", "provider_ref"):
        assert row[col] is None, (col, row)  # spec 3.2: BLOCKED는 end_reason 없음
    assert approval_row(container, approval_id)["result_code"] == code
    assert len(places(container)) == before, container.telephony.calls  # 걸지 않음
    assert notices(client, conv_id)[-1] == NOTICE_BLOCKED[code].format(name=name)
    # 다시 결정할 수 없다
    assert_error_code(decide(client, approval_id, "ONCE"), 409, "APPROVAL_ALREADY_DECIDED")
    assert len(places(container)) == before
    return body


def assert_error_code(resp, status: int, code: str) -> None:
    assert resp.status_code == status, resp.text
    assert resp.json()["error"]["code"] == code, resp.text


# --- AC27-1 (9c) 승인 카드 칸 -----------------------------------------------------


def test_ac27_1_approval_list_shows_the_call_card(client, fake_llm, container):
    # spec 5.1: kind CALL, 선택지 둘, call 칸(표시 번호, 이름, 용건, 정보, 첫 문장, 분, 비용 0)
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    (item,) = pending(client)
    assert item["id"] == approval_id
    assert item["kind"] == "CALL"
    assert item["choices"] == ["ONCE", "DENY"]
    card = item["call"]
    assert set(card) == CARD_KEYS, card
    assert card == {
        "id": call_id,
        "practice": True,
        "phone_number": DISPLAY_NUMBER,
        "callee_name": "정비소",
        "purpose": "INQUIRY",
        "task": "수리 끝났는지 물어보기",
        "share": [],
        "caller_name": None,
        "opening": OPENING_DEFAULT,
        "expected_minutes": 3,
        "estimated_cost_won": 0,
        "status": "REQUESTED",
    }
    # 카드가 떠도 걸지 않았다 (AC27-1 "place 0번")
    assert places(container) == []
    assert call_row(container, call_id)["placed_at"] is None


def test_ac27_1_call_card_carries_share_caller_name_and_minutes(client, fake_llm, container):
    # spec 3.5: caller_name이 있으면 "{caller_name} 님을 대신해"
    share = [{"label": "차량 번호", "value": "12가3456"}, {"label": "예약자", "value": "김민수"}]
    requested_call(
        client,
        fake_llm,
        container,
        purpose="RESERVATION",
        task="다음 주 화요일 예약 변경",
        share=share,
        caller_name="민수",
        expected_minutes=5,
    )
    (item,) = pending(client)
    card = item["call"]
    assert card["purpose"] == "RESERVATION"
    assert card["share"] == share
    assert card["caller_name"] == "민수"
    assert card["opening"] == "안녕하세요, 민수 님을 대신해 전화드린 AI 비서예요."
    assert card["expected_minutes"] == 5
    assert card["estimated_cost_won"] == 0
    assert card["practice"] is True


@pytest.mark.parametrize(
    ("given", "shown"),
    [
        ("01012345678", "010-1234-5678"),
        ("+82 10-1234-5678", "010-1234-5678"),
        ("021234567", "02-123-4567"),
        ("02-1234-5678", "02-1234-5678"),
        ("0311234567", "031-123-4567"),
        ("031 1234 5678", "031-1234-5678"),
        ("07012345678", "070-1234-5678"),
        ("15881234", "1588-1234"),
    ],
)
def test_ac27_1_call_card_number_is_in_display_form(client, fake_llm, container, given, shown):
    # spec 3.3 표시 형식
    requested_call(client, fake_llm, container, phone_number=given)
    (item,) = pending(client)
    assert item["call"]["phone_number"] == shown


def test_ac27_1_tool_approval_keeps_three_choices_and_no_call(client, fake_llm, container, clock):
    # spec 5.1: TOOL 종류는 기존 세 선택지, call은 null
    from tests.acceptance.approval_helpers import seed_todo
    from tests.acceptance.helpers import chat_with_tool

    todo = seed_todo(client, container, clock, "보고서")
    conv_id = create_conversation(client)
    chat_with_tool(client, fake_llm, conv_id, tool_call("delete_todo", todo_id=todo["id"]))
    requested_call(client, fake_llm, container)
    kinds = {i["kind"]: i for i in pending(client)}
    assert set(kinds) == {"TOOL", "CALL"}
    assert kinds["TOOL"]["choices"] == ["ONCE", "CONVERSATION", "DENY"]
    assert kinds["TOOL"]["call"] is None
    assert kinds["CALL"]["choices"] == ["ONCE", "DENY"]


def test_ac27_1_approval_list_shows_only_the_display_number(client, fake_llm, container):
    # POL-62·spec 5.1: 승인 목록의 번호는 call.phone_number(보이는 꼴) 한 곳뿐.
    # 정리된 숫자(01012345678)나 다른 꼴은 목록·결정 응답 어디에도 없다
    _, approval_id, _ = requested_call(client, fake_llm, container)
    (item,) = pending(client)
    blob = text_of(item)
    assert blob.count(DISPLAY_NUMBER) == 1, blob
    assert "01012345678" not in blob
    stripped = {**item, "call": {**item["call"], "phone_number": None}}
    assert not has_number(text_of(stripped)), stripped

    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert "01012345678" not in text_of(body)
    assert body["approval"]["call"]["phone_number"] == DISPLAY_NUMBER
    stripped = {
        **body,
        "approval": {
            **body["approval"],
            "call": {**body["approval"]["call"], "phone_number": None},
        },
    }
    assert not has_number(text_of(stripped)), stripped


def test_ac27_1_other_user_cannot_see_or_decide_the_call(client, fake_llm, container):
    # 본인 것만: bob의 목록에 없고, bob의 결정은 404, 걸리지 않음
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    assert pending(client, "bob") == []
    for choice in ("ONCE", "DENY"):
        assert_error_code(decide(client, approval_id, choice, "bob"), 404, "APPROVAL_NOT_FOUND")
    assert places(container) == []
    assert call_row(container, call_id)["status"] == "REQUESTED"
    assert approval_row(container, approval_id)["status"] == "PENDING"


# --- AC27-2 (9c) 한 번 허용 → 걸기, 거부, 만료, CONVERSATION -------------------------


def test_ac27_2_once_places_one_practice_call_in_the_same_request(
    client, fake_llm, container, clock
):
    # spec 5.2 "ONCE + 통과", 6.1·6.2: 응답 전에 place, 승인 ALLOWED+OK, 통화 IN_PROGRESS, 알림
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    llm_calls = len(fake_llm.calls)
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    approval = body["approval"]
    assert approval["status"] == "ALLOWED"
    assert approval["scope"] == "ONCE"
    assert approval["result_code"] == "OK"
    assert approval["kind"] == "CALL"
    assert approval["call"]["status"] in ("DIALING", "IN_PROGRESS")  # 화면이 통화 창을 여는 값
    assert body["notice_message"]["role"] == "notice"
    assert body["notice_message"]["content"] == NOTICE_PLACED.format(name="정비소")

    # 포트 place는 정확히 한 번, 이 통화로 (응답 전에)
    assert places(container) == [call_id]
    row = call_row(container, call_id)
    assert row["status"] == "IN_PROGRESS", row
    assert as_utc(row["placed_at"]) == clock.now()
    assert as_utc(row["started_at"]) == clock.now()
    assert row["provider_ref"] == f"practice:answer:{call_id}"  # 7.2: INQUIRY → answer
    assert row["end_reason"] is None and row["ended_at"] is None
    assert row["mode"] == "PRACTICE"

    # 승인 행·대기 목록·대화 알림
    assert approval_row(container, approval_id)["status"] == "ALLOWED"
    assert pending(client) == []
    assert notices(client, conv_id) == [NOTICE_PLACED.format(name="정비소")]
    # 연습 상대역은 LLM을 부르지 않는다 (DS-1)
    assert len(fake_llm.calls) == llm_calls
    # 활동 기록: 승인된 기록 APPROVED / OK / APPLIED (KAN-36 4.5, spec 6.1 3-5)
    approved = [r for r in activity_rows(container) if r["decision"] == "APPROVED"]
    assert len(approved) == 1, activity_rows(container)
    assert_record(
        approved[0],
        tool_name="request_call",
        result_code="OK",
        state="APPLIED",
        request_id=approval_id,
        target_title="정비소",
    )


@pytest.mark.parametrize(
    ("purpose", "script"),
    [("RESERVATION", "counter_offer"), ("CONFIRMATION", "asks_private")],
)
def test_ac27_2_practice_script_follows_purpose(client, fake_llm, container, purpose, script):
    # spec 7.2: 큐가 비면 용건으로 각본, 표식 practice:{각본}:{call_id}
    _, approval_id, call_id = requested_call(
        client, fake_llm, container, purpose=purpose, task="예약 확인"
    )
    assert decide(client, approval_id, "ONCE").status_code == 200
    assert call_row(container, call_id)["provider_ref"] == f"practice:{script}:{call_id}"


def test_ac27_2_queued_script_is_used_for_the_next_place(client, fake_llm, container):
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    container.telephony.queue("long_talk")
    assert decide(client, approval_id, "ONCE").status_code == 200
    assert call_row(container, call_id)["provider_ref"] == f"practice:long_talk:{call_id}"


def test_ac27_2_deny_marks_call_denied_without_placing(client, fake_llm, container):
    # spec 5.2 DENY: 200, 승인 DENIED, 통화 DENIED, 알림, place 0번
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    resp = decide(client, approval_id, "DENY")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["approval"]["status"] == "DENIED"
    assert body["approval"]["kind"] == "CALL"
    assert body["approval"]["call"]["status"] == "DENIED"
    assert body["notice_message"]["content"] == NOTICE_CALL_DENIED.format(name="정비소")
    assert notices(client, conv_id) == [NOTICE_CALL_DENIED.format(name="정비소")]
    row = call_row(container, call_id)
    assert row["status"] == "DENIED", row
    assert row["placed_at"] is None and row["provider_ref"] is None
    assert approval_row(container, approval_id)["status"] == "DENIED"
    assert places(container) == []
    assert pending(client) == []
    # 거부 뒤에는 허용할 수 없다
    assert_error_code(decide(client, approval_id, "ONCE"), 409, "APPROVAL_ALREADY_DECIDED")
    assert places(container) == []
    assert call_row(container, call_id)["status"] == "DENIED"


@pytest.mark.parametrize("choice", ["ONCE", "DENY"])
def test_ac27_2_after_30_minutes_the_decision_is_409_and_nothing_is_placed(
    client, fake_llm, container, clock, choice
):
    # POL-56 30분 만료: +30분이면 409 APPROVAL_ALREADY_DECIDED, 통화 REQUESTED 그대로 (3.2)
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    clock.advance(minutes=30)
    assert pending(client) == []  # 만료된 카드는 목록에 없다 (3.2 "승인 목록·결정 때")
    assert_error_code(decide(client, approval_id, choice), 409, "APPROVAL_ALREADY_DECIDED")
    assert approval_row(container, approval_id)["status"] == "EXPIRED"
    row = call_row(container, call_id)
    assert row["status"] == "REQUESTED" and row["placed_at"] is None, row
    assert places(container) == []
    assert notices(client, conv_id) == []
    # 다른 선택지로 다시 눌러도 그대로
    other = "DENY" if choice == "ONCE" else "ONCE"
    assert_error_code(decide(client, approval_id, other), 409, "APPROVAL_ALREADY_DECIDED")
    assert places(container) == []


@pytest.mark.parametrize("choice", ["ONCE", "DENY"])
def test_ac27_2_at_29_minutes_59_seconds_the_decision_still_works(
    client, fake_llm, container, clock, choice
):
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    clock.advance(minutes=29, seconds=59)
    resp = decide(client, approval_id, choice)
    assert resp.status_code == 200, resp.text
    expected = {"ONCE": "IN_PROGRESS", "DENY": "DENIED"}[choice]
    assert call_row(container, call_id)["status"] == expected
    assert places(container) == ([call_id] if choice == "ONCE" else [])


@pytest.mark.parametrize("choice", ["CONVERSATION", "ALWAYS", "once", ""])
def test_ac27_2_choices_other_than_once_and_deny_are_400_and_change_nothing(
    client, fake_llm, container, choice
):
    # spec 5.2: ONCE·DENY 밖(CONVERSATION 포함)은 400 INVALID_REQUEST
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    assert_error_code(decide(client, approval_id, choice), 400, "INVALID_REQUEST")
    assert approval_row(container, approval_id)["status"] == "PENDING"
    row = call_row(container, call_id)
    assert row["status"] == "REQUESTED" and row["placed_at"] is None, row
    assert places(container) == []
    assert notices(client, conv_id) == []
    assert [i["id"] for i in pending(client)] == [approval_id]
    # 400 뒤에도 정상 결정은 된다 (전송 표시를 붙잡아 두지 않음)
    assert decide(client, approval_id, "ONCE").status_code == 200
    assert places(container) == [call_id]


def test_ac27_2_approving_twice_places_once(client, fake_llm, container):
    # 같은 승인을 두 번: 둘째는 409, place는 한 번 (경합 없는 순서, 10.4 #1의 순차 꼴)
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    assert decide(client, approval_id, "ONCE").status_code == 200
    assert_error_code(decide(client, approval_id, "ONCE"), 409, "APPROVAL_ALREADY_DECIDED")
    assert_error_code(decide(client, approval_id, "DENY"), 409, "APPROVAL_ALREADY_DECIDED")
    assert places(container) == [call_id]
    assert call_row(container, call_id)["status"] == "IN_PROGRESS"


def test_ac27_2_place_failure_ends_call_with_place_failed_and_200(
    client, fake_llm, container, clock
):
    # spec 5.2·6.1의 4·6.2의 2: place 실패는 HTTP 응답을 바꾸지 않는다 (200),
    # 통화 ENDED·PLACE_FAILED, 요약 알림 "결과: 연습 통화를 걸지 못했어요."
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    container.telephony.place_should_fail(True)
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["approval"]["status"] == "ALLOWED"
    assert body["approval"]["result_code"] == "OK"
    row = call_row(container, call_id)
    assert row["status"] == "ENDED", row
    assert row["end_reason"] == "PLACE_FAILED"
    assert as_utc(row["placed_at"]) == clock.now()  # 걸기 시작은 했다 → 하루 5통에 셈 (W-4)
    assert row["ended_at"] is not None
    assert row["provider_ref"] is None
    # 알림: 걸었어요(3단계 커밋) 뒤에 걸기 실패 요약
    assert notices(client, conv_id) == [NOTICE_PLACED.format(name="정비소"), PLACE_FAILED_SUMMARY]
    assert row["summary"] == PLACE_FAILED_SUMMARY
    summary_msg = [m for m in history(client, conv_id) if m["role"] == "notice"][-1]
    assert row["summary_message_id"] == summary_msg["id"]
    assert summary_msg["ai_generated"] is False
    # 끝났으니 진행 중이 아니다: 다음 통화는 걸 수 있다
    container.telephony.place_should_fail(False)
    _, second_id, second_call = requested_call(client, fake_llm, container, callee_name="세탁소")
    assert decide(client, second_id, "ONCE").status_code == 200
    assert call_row(container, second_call)["status"] == "IN_PROGRESS"


def test_ac27_2_failed_place_counts_toward_the_daily_limit(client, fake_llm, container, clock):
    # spec 3.2 표·W-4: placed_at이 있는 ENDED(PLACE_FAILED 포함)는 하루 5통에 센다
    for _ in range(4):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now())
    _, first_id, _ = requested_call(client, fake_llm, container)
    conv_id, second_id, second_call = requested_call(
        client, fake_llm, container, callee_name="세탁소"
    )
    container.telephony.place_should_fail(True)
    assert decide(client, first_id, "ONCE").status_code == 200  # 5통째, 걸기 실패
    container.telephony.place_should_fail(False)
    assert_blocked(
        client, container, conv_id, second_id, second_call, "CALL_DAILY_LIMIT", name="세탁소"
    )


# --- AC27-4 (9c) 승인 때 다시 검사 --------------------------------------------------


def test_ac27_4_request_at_1950_approved_at_2000_is_blocked(client, fake_llm, container, clock):
    # spec 16장 9c: 요청은 19:50에, 시계를 20:00으로 옮겨 허용 → BLOCKED, CALL_OUTSIDE_HOURS
    clock.set(kst(19, 50))
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    clock.set(kst(20, 0))
    assert_blocked(client, container, conv_id, approval_id, call_id, "CALL_OUTSIDE_HOURS")
    assert pending(client) == []


def test_ac27_4_request_at_1950_approved_at_195959_is_placed(client, fake_llm, container, clock):
    clock.set(kst(19, 50))
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    clock.set(kst(19, 59, 59))
    assert decide(client, approval_id, "ONCE").status_code == 200
    assert places(container) == [call_id]


def test_ac27_4_daily_limit_reached_after_request_blocks_approval(
    client, fake_llm, container, clock
):
    # 요청 때는 4통, 허용 때는 5통 → BLOCKED, CALL_DAILY_LIMIT
    for _ in range(4):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now())
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now())
    assert_blocked(client, container, conv_id, approval_id, call_id, "CALL_DAILY_LIMIT")


def test_ac27_4_sixth_call_of_the_day_is_never_placed(client, fake_llm, container, clock):
    # 오늘 4통 + 요청 셋: 첫 허용이 5통째, 끝난 뒤 둘째 허용은 CALL_DAILY_LIMIT
    for _ in range(4):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now())
    _, a_id, a_call = requested_call(client, fake_llm, container)
    conv_b, b_id, b_call = requested_call(client, fake_llm, container, callee_name="세탁소")
    assert decide(client, a_id, "ONCE").status_code == 200
    with container.engine.begin() as conn:  # 통화를 끝낸다 (끝내기 API는 10b)
        conn.execute(text("UPDATE calls SET status = 'ENDED' WHERE id = :id"), {"id": a_call})
    assert_blocked(client, container, conv_b, b_id, b_call, "CALL_DAILY_LIMIT", name="세탁소")
    with container.engine.connect() as conn:
        placed = conn.execute(
            text("SELECT COUNT(*) FROM calls WHERE placed_at IS NOT NULL AND user_id = 'alice'")
        ).scalar_one()
    assert placed == 5
    assert places(container) == [a_call]


@pytest.mark.parametrize("status", ACTIVE)
def test_ac27_4_active_call_after_request_blocks_approval(
    client, fake_llm, container, clock, status
):
    # 요청 뒤 진행 중 통화가 생기면 허용은 BLOCKED + CALL_IN_PROGRESS (W-5, 10.4 #8)
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    seed_call(container, clock, status, placed_at=clock.now())
    assert_blocked(client, container, conv_id, approval_id, call_id, "CALL_IN_PROGRESS")


def test_ac27_4_approving_a_second_request_while_first_is_in_progress_is_blocked(
    client, fake_llm, container
):
    # 공개 API만: 두 요청, 첫째 허용(진행 중) → 둘째 허용은 BLOCKED + CALL_IN_PROGRESS
    _, a_id, a_call = requested_call(client, fake_llm, container)
    conv_b, b_id, b_call = requested_call(client, fake_llm, container, callee_name="세탁소")
    assert decide(client, a_id, "ONCE").status_code == 200
    assert_blocked(client, container, conv_b, b_id, b_call, "CALL_IN_PROGRESS", name="세탁소")
    assert places(container) == [a_call]
    assert call_row(container, a_call)["status"] == "IN_PROGRESS"


def test_ac27_4_other_users_active_call_does_not_block_approval(client, fake_llm, container, clock):
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    seed_call(container, clock, CallStatus.IN_PROGRESS, user="bob", placed_at=clock.now())
    assert decide(client, approval_id, "ONCE").status_code == 200
    assert places(container) == [call_id]


def test_ac27_4_approval_recheck_runs_in_spec_order(client, fake_llm, container, clock):
    # 3.4 순서 6 → 7 → 8: 진행 중 + 5통 + 20:00 이면 CALL_IN_PROGRESS
    clock.set(kst(19, 50))
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    for _ in range(5):
        seed_call(container, clock, CallStatus.ENDED, placed_at=clock.now())
    seed_call(container, clock, CallStatus.IN_PROGRESS, placed_at=clock.now())
    clock.set(kst(20, 10))  # 만료(30분) 전
    assert_blocked(client, container, conv_id, approval_id, call_id, "CALL_IN_PROGRESS")


@pytest.mark.parametrize(
    ("column", "value", "code"),
    [
        ("callee_number", "119", "CALL_EMERGENCY_NUMBER"),
        ("callee_number", "0601234567", "CALL_INVALID_NUMBER"),
        ("task", "계좌 송금 확인", "CALL_FORBIDDEN_PURPOSE"),
    ],
)
def test_ac27_4_approval_rechecks_number_and_purpose_from_the_stored_call(
    client, fake_llm, container, column, value, code
):
    # spec 6.1 3-2: 저장된 통화 행으로 3.4의 1, 3~8을 다시 돈다 (행을 직접 바꿔 재현)
    conv_id, approval_id, call_id = requested_call(client, fake_llm, container)
    with container.engine.begin() as conn:
        conn.execute(
            text(f"UPDATE calls SET {column} = :v WHERE id = :id"),  # noqa: S608 (고정 칼럼)
            {"v": value, "id": call_id},
        )
    assert_blocked(client, container, conv_id, approval_id, call_id, code)


def test_ac27_4_blocked_approval_activity_record_keeps_the_rule_code(
    client, fake_llm, container, clock
):
    clock.set(kst(19, 50))
    _, approval_id, _ = requested_call(client, fake_llm, container)
    clock.set(kst(20, 0))
    assert decide(client, approval_id, "ONCE").status_code == 200
    approved = [r for r in activity_rows(container) if r["request_id"] == approval_id]
    assert approved, activity_rows(container)
    assert approved[-1]["tool_name"] == "request_call"
    assert approved[-1]["result_code"] == "CALL_OUTSIDE_HOURS"
    assert approved[-1]["state"] != "APPLIED"


# --- AC27-8 (9c) 요청과 승인 사이에 스위치를 끔 ----------------------------------------


@pytest.fixture
def two_apps(db, fake_llm, clock):
    """같은 DB를 쓰는 앱 둘: 스위치 켬(요청)과 끔(허용). spec 16장 9c "끈 설정의 서비스로 허용"."""
    from fastapi.testclient import TestClient

    apps = {}
    for name, enabled in (("on", True), ("off", False)):
        s = Settings(_env_file=None, database_url=db, llm_provider="fake", calling_enabled=enabled)
        apps[name] = create_app(settings=s, llm=fake_llm, clock=clock)
    with TestClient(apps["on"]) as on, TestClient(apps["off"]) as off:
        yield (on, apps["on"].state.container), (off, apps["off"].state.container)
    for a in apps.values():
        a.state.container.engine.dispose()


def test_ac27_8_switch_turned_off_between_request_and_approval_blocks_placing(two_apps, fake_llm):
    (on, on_c), (off, off_c) = two_apps
    conv_id, approval_id, call_id = requested_call(on, fake_llm, on_c)
    # 끈 서비스에서도 카드는 보인다 (요청은 이미 있다)
    (item,) = pending(off)
    assert item["kind"] == "CALL" and item["call"]["status"] == "REQUESTED"
    assert_blocked(off, off_c, conv_id, approval_id, call_id, "CALLING_DISABLED")
    assert places(on_c) == [] and places(off_c) == []


def test_ac27_8_switch_off_is_checked_first_at_approval(two_apps, fake_llm, clock):
    # 3.4 순서 1이 먼저: 꺼짐 + 진행 중 + 20:00 → CALLING_DISABLED
    (on, on_c), (off, off_c) = two_apps
    clock.set(kst(19, 50))
    conv_id, approval_id, call_id = requested_call(on, fake_llm, on_c)
    seed_call(on_c, clock, CallStatus.IN_PROGRESS, placed_at=clock.now())
    clock.set(kst(20, 10))
    assert_blocked(off, off_c, conv_id, approval_id, call_id, "CALLING_DISABLED")
    assert places(on_c) == [] and places(off_c) == []


def test_ac27_8_switch_on_service_places_the_same_kind_of_request(two_apps, fake_llm):
    # 대조: 켠 서비스로 허용하면 걸린다
    (on, on_c), _ = two_apps
    _, approval_id, call_id = requested_call(on, fake_llm, on_c)
    assert decide(on, approval_id, "ONCE").status_code == 200
    assert places(on_c) == [call_id]


# --- 걸기는 사용자의 "한 번 허용" 뒤에만, 번호는 모델·기록에 가지 않음 ---------------------


def test_ac27_1_nothing_is_placed_without_a_once_approval(client, fake_llm, container, clock):
    # 요청, CONVERSATION, 남의 결정, 거부, 만료, 사용자 없는 턴, 서비스 직접 place 모두 0번
    _, a_id, a_call = requested_call(client, fake_llm, container)  # 요청만
    decide(client, a_id, "CONVERSATION")
    decide(client, a_id, "ONCE", "bob")
    _, b_id, b_call = requested_call(client, fake_llm, container, callee_name="세탁소")
    decide(client, b_id, "DENY")
    _, c_id, c_call = requested_call(client, fake_llm, container, callee_name="꽃집")
    conv_id = create_conversation(client)
    fake_llm.queue(tool_response(tool_call("request_call", **CALL_ARGS)), "못 걸어요.")
    container.chat.send("alice", conv_id, "전화해 줘", origin=TurnOrigin.UNATTENDED)
    # 6.2의 1: DIALING이 아니면 place는 아무것도 하지 않는다
    for call_id in (a_call, b_call, c_call):
        container.calls.place("alice", call_id)
    clock.advance(minutes=30)
    decide(client, c_id, "ONCE")
    assert places(container) == []
    assert container.telephony.calls == []
    assert all(c["placed_at"] is None for c in calls(container))
    assert {c["status"] for c in calls(container)} <= {"REQUESTED", "DENIED"}
    # 마지막으로 남은 a를 사용자가 한 번 허용하면 그때 한 번
    clock.advance(minutes=-30)
    assert decide(client, a_id, "ONCE").status_code == 200
    assert places(container) == [a_call]


def test_ac27_1_number_never_reaches_model_notices_activity_or_logs_after_placing(
    client, fake_llm, container, clock, caplog
):
    # POL-62: 번호는 통화 기록에만. 결정·걸기·걸기 실패·막힘을 거친 뒤에도
    # LLM 입력 전체, 대화 메시지(알림), 승인 요청 행, 활동 기록(행·API), 로그에 번호가 없다
    caplog.set_level(logging.DEBUG)
    word = "정비소에 전화해 줘"  # 사용자 말에는 번호를 넣지 않아 LLM 입력 전체를 볼 수 있게
    conv_a, a_id, a_call = requested_call(client, fake_llm, container, content=word)
    conv_b, b_id, _ = requested_call(client, fake_llm, container, content=word)
    conv_c, c_id, _ = requested_call(client, fake_llm, container, content=word)
    conv_d, d_id, _ = requested_call(client, fake_llm, container, content=word)
    assert decide(client, a_id, "ONCE").status_code == 200  # 걸림
    assert decide(client, b_id, "ONCE").status_code == 200  # 진행 중이라 막힘
    with container.engine.begin() as conn:
        conn.execute(text("UPDATE calls SET status = 'ENDED' WHERE id = :id"), {"id": a_call})
    container.telephony.place_should_fail(True)
    assert decide(client, c_id, "ONCE").status_code == 200  # 걸기 실패 요약
    assert decide(client, d_id, "DENY").status_code == 200
    # 결정 뒤 같은 대화에서 한 턴 더 (알림이 맥락에 들어가도 번호는 없어야 함)
    fake_llm.queue("알겠어요.")
    assert (
        client.post(
            f"/v1/conversations/{conv_c}/messages", json={"content": "어떻게 됐어?"}, headers=h()
        ).status_code
        == 201
    )

    for i, call in enumerate(fake_llm.calls):
        # 모델이 직접 쓴 도구 인자(assistant tool_calls)만 빼고: 사용자 말, 도구 결과, 비서 글, 알림
        seen = [(m.role, m.content) for m in call.messages]
        assert not has_number(text_of(seen)), (i, seen)
        assert not has_number(call.system), i
    for conv in (conv_a, conv_b, conv_c, conv_d):
        assert not has_number(text_of(history(client, conv))), conv
    with container.engine.connect() as conn:
        rows = conn.execute(text("SELECT * FROM approval_requests")).mappings().all()
    assert not has_number(text_of([dict(r) for r in rows]))
    assert not has_number(text_of(activity_rows(container)))
    resp = client.get("/v1/activities", headers=h())
    assert resp.status_code == 200, resp.text
    assert not has_number(resp.text)
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert not has_number(logs), logs
    for secret in ("정비소", CALL_ARGS["task"]):  # spec 13장: 상대 이름·용건도 로그에 없다
        assert secret not in logs, (secret, logs)
    # 통화 행에는 정리된 번호가 있다 (유일한 곳)
    assert {c["callee_number"] for c in calls(container)} == {"01012345678"}
