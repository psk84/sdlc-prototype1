"""KAN-62 PR D2 인수 테스트: 통화 규칙 점검 (`AC31-2`, `AC31-3`, `AC31-6`).

기준: spec `docs/specs/KAN-62/spec.md` 4.1(`caller_name` 금지어), 4.2(결합 문자·채움 문자),
4.3(대표번호, 코드 바뀜 없음), 6장 `AC31-2`·`AC31-3`·`AC31-6` 행.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text

from app.application import call_rules
from app.config import Settings
from app.domain.errors import CallRejectedError
from tests.acceptance.approval_helpers import decide
from tests.acceptance.test_ac27_call_request import (
    assert_rejected,
    call_row,
    forbidden_message,
    places,
    requested_call,
)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


BASE = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 물어보기",
}


def static(**over: object):
    return call_rules.check_static({**BASE, **over}, enabled=True)


# --- AC31-2: caller_name -----------------------------------------------------------------


def test_ac31_2_caller_name_with_forbidden_word_is_blocked(client, fake_llm, container):
    # 미리 보기·도구 결과: CALL_FORBIDDEN_PURPOSE, 승인 요청·통화 안 생김
    assert_rejected(
        client,
        fake_llm,
        container,
        "CALL_FORBIDDEN_PURPOSE",
        message=forbidden_message("광고·영업·설문"),
        caller_name="광고대행 김",
    )


def test_ac31_2_caller_name_digit_check_still_comes_first():
    # 숫자 막기(W-6)가 금지어 검사보다 먼저다
    with pytest.raises(CallRejectedError) as info:
        static(caller_name="광고 1팀")
    assert info.value.tool_code == "CALL_INVALID_INPUT"


def test_ac31_2_saved_caller_name_is_rechecked_at_approval(client, fake_llm, container):
    # 저장소에 직접 금지어를 넣은 REQUESTED 통화: 승인 때 BLOCKED, 걸지 않음
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    with container.engine.begin() as conn:
        conn.execute(
            text("UPDATE calls SET caller_name = :n WHERE id = :id"),
            {"n": "광고대행 김", "id": call_id},
        )
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["result_code"] == "CALL_FORBIDDEN_PURPOSE", resp.text
    assert call_row(container, call_id)["status"] == "BLOCKED"
    assert places(container) == []


# 4.2 표의 모든 줄
BLOCKED_TEXTS = [
    ("광́고", "광고"),
    ("광͏고", "광고"),
    ("광ㅤ고", "광고"),
    ("광ᅟ고", "광고"),
    ("광ᅠ고", "광고"),
    ("송ﾠ금", "송금"),
    ("ótp", "otp"),
    ("ＯＴＰ", "otp"),
    ("인증‍번호", "인증번호"),
]
PASSED_TEXTS = [("정비소", "정비소"), ("홍길동", "홍길동"), ("Café 예약", "cafe예약")]


@pytest.mark.parametrize(("raw", "squashed"), BLOCKED_TEXTS + PASSED_TEXTS)
def test_ac31_2_combining_marks_and_fillers_squash(raw, squashed):
    assert call_rules._squash(raw) == squashed


@pytest.mark.parametrize(("raw", "squashed"), BLOCKED_TEXTS)
@pytest.mark.parametrize("field", ["task", "callee_name", "caller_name"])
def test_ac31_2_combining_marks_and_fillers_are_blocked(raw, squashed, field):
    with pytest.raises(CallRejectedError) as info:
        static(**{field: raw})
    assert info.value.tool_code == "CALL_FORBIDDEN_PURPOSE"


@pytest.mark.parametrize(("raw", "squashed"), PASSED_TEXTS)
def test_ac31_2_ordinary_names_pass(raw, squashed):
    request, number = static(caller_name=raw)
    assert request.caller_name == raw and number == "01012345678"


# --- AC31-3: 대표번호 ------------------------------------------------------------------


@pytest.mark.parametrize("raw", ["1588-1234", "1644 1234", "1899-1234"])
def test_ac31_3_representative_numbers_are_allowed(raw, client, fake_llm, container):
    # 요청 때 (정적 검사)
    assert static(phone_number=raw)[1] == "".join(c for c in raw if c.isdigit())
    # 승인 때 (다시 검사): 요청 → 허용 → 걸림
    _, approval_id, call_id = requested_call(client, fake_llm, container, phone_number=raw)
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["result_code"] == "OK", resp.text
    assert places(container) == [call_id]


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("112", "CALL_EMERGENCY_NUMBER"),
        ("119", "CALL_EMERGENCY_NUMBER"),
        ("1588", "CALL_EMERGENCY_NUMBER"),
        ("+82 112", "CALL_EMERGENCY_NUMBER"),
    ],
)
def test_ac31_3_emergency_numbers_stay_blocked(raw, code):
    # "+82 112"는 0112(4자리, 0으로 시작)라 CALL_INVALID_NUMBER다. 어느 쪽이든 안 건다
    with pytest.raises(CallRejectedError) as info:
        static(phone_number=raw)
    assert info.value.tool_code in {code, "CALL_INVALID_NUMBER"}


# --- AC31-6: 기본 꺼짐 -----------------------------------------------------------------


def test_ac31_6_calling_is_off_by_default(monkeypatch):
    monkeypatch.delenv("CALLING_ENABLED", raising=False)
    assert Settings(_env_file=None).calling_enabled is False
    example = Path(__file__).resolve().parents[2] / ".env.example"
    assert "CALLING_ENABLED=false" in example.read_text().splitlines()
