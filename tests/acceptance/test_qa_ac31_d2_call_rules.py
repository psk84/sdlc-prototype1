"""QA `AC31-2`·`AC31-3`·`AC31-4`·`AC31-6` (KAN-62 PR D2, spec 4장).

기준: spec 4.1(caller_name 금지어), 4.2 표(결합 문자·채움 문자 막음, 정상 이름 통과), 4.3(대표번호),
4.4(`opening`·`estimated_cost_won`), 6장 표. 우회 글자는 spec 4.2가 막으라고 한 범위(결합 문자 M*,
서식 문자 Cf, 구두점·기호, 한글 채움 문자 넷, 전각·호환 문자 NFKD, 자모 분리 NFD)만
막음으로 기대한다.
"""

from __future__ import annotations

import json
import unicodedata as ud

import pytest
from sqlalchemy import text

from app.application import call_rules
from app.config import Settings
from app.domain.errors import CallRejectedError
from tests.acceptance.approval_helpers import decide, pending
from tests.acceptance.test_ac27_call_control import takeover
from tests.acceptance.test_ac27_call_records import access_logs, full_call, record
from tests.acceptance.test_ac27_call_request import (
    assert_rejected,
    call_row,
    forbidden_message,
    places,
    requested_call,
)
from tests.acceptance.test_ac27_call_run import placed_call

BASE = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 물어보기",
}
FIELDS = ["task", "callee_name", "caller_name"]


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True
    )


def static(**over: object):
    return call_rules.check_static({**BASE, **over}, enabled=True)


def code_of(**over: object) -> str:
    try:
        static(**over)
    except CallRejectedError as err:
        return err.tool_code
    return "PASS"


# spec 4.2가 빼라고 한 글자들 (결합 문자 M*, 서식 문자 Cf, 한글 채움 문자 넷)
FILLERS = {
    "ZWSP": "​",
    "ZWJ": "‍",
    "ZWNJ": "‌",
    "BOM": "﻿",
    "word-joiner": "⁠",
    "soft-hyphen": "­",
    "hangul-3164": "ㅤ",
    "hangul-115f": "ᅟ",
    "hangul-1160": "ᅠ",
    "hangul-ffa0": "ﾠ",
    "acute": "́",
    "cgj": "͏",
    "variation-selector": "️",
    "hangul-tone-302e": "〮",
    "two-marks": "́̂",
    "zwsp-and-filler": "​ㅤ",
}
# 공백·구두점·기호 끼우기 (지금까지도 막던 것. 회귀 방어)
SEPARATORS = {
    "space": " ",
    "nbsp": " ",
    "ideographic-space": "　",
    "tab": "\t",
    "newline": "\n",
    "dot": ".",
    "dash": "-",
    "underscore": "_",
    "slash": "/",
    "middle-dot": "·",
    "emoji": "\U0001f600",
    "braille-blank": "⠀",
    "double-space-dot": " . ",
}
WORDS = ["광고", "송금", "otp", "인증번호"]


def insert_everywhere(word: str, filler: str) -> list[str]:
    """낱말의 글자 사이마다, 앞뒤에 `filler`를 끼운 글."""
    return [word[:i] + filler + word[i:] for i in range(len(word) + 1)]


@pytest.mark.parametrize("name", FILLERS)
@pytest.mark.parametrize("word", WORDS)
def test_qa_ac31_2_fillers_and_marks_cannot_hide_a_forbidden_word(word, name):
    for raw in insert_everywhere(word, FILLERS[name]):
        for field in FIELDS:
            assert code_of(**{field: raw}) == "CALL_FORBIDDEN_PURPOSE", (field, ascii(raw))


@pytest.mark.parametrize("name", SEPARATORS)
@pytest.mark.parametrize("word", WORDS)
def test_qa_ac31_2_separators_cannot_hide_a_forbidden_word(word, name):
    for raw in insert_everywhere(word, SEPARATORS[name]):
        assert code_of(task=raw) == "CALL_FORBIDDEN_PURPOSE", ascii(raw)


@pytest.mark.parametrize("word", WORDS)
@pytest.mark.parametrize("form", ["NFD", "NFKD", "NFC", "NFKC"])
def test_qa_ac31_2_any_unicode_form_is_blocked(word, form):
    raw = ud.normalize(form, word)
    for field in FIELDS:
        assert code_of(**{field: raw}) == "CALL_FORBIDDEN_PURPOSE", (field, ascii(raw))


@pytest.mark.parametrize("word", ["광고", "송금"])
def test_qa_ac31_2_filler_between_decomposed_jamo_is_blocked(word):
    # 자모 분리(NFD) 한가운데에 채움 문자·결합 문자·0폭 문자
    nfd = ud.normalize("NFD", word)
    for filler in ("ᅠ", "ᅟ", "ㅤ", "​", "́", "﻿"):
        for i in range(len(nfd) + 1):
            raw = nfd[:i] + filler + nfd[i:]
            assert code_of(task=raw) == "CALL_FORBIDDEN_PURPOSE", ascii(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "ＯＴＰ",  # 전각
        "ｏｔｐ",
        "Ｏ.Ｔ.Ｐ",
        "ⓞⓣⓟ",  # 둘러싼 글자
        "ｏ​ｔㅤｐ",
        "ＯＴＰ 번호 알려 주세요",
        "ót́ṕ",
        "인증‍번ㅤ호",
        "ＯＴＰ".lower(),
    ],
)
def test_qa_ac31_2_fullwidth_and_compat_forms_are_blocked(raw):
    for field in FIELDS:
        assert code_of(**{field: raw}) == "CALL_FORBIDDEN_PURPOSE", (field, ascii(raw))


# 새 우회 중 spec 4.2 범위의 것은 요청 전체 길(API)로도 막혀야 한다(승인 요청이 안 생김)
@pytest.mark.parametrize(
    "caller",
    ["광​고대행", "광ㅤ고 김", "송ﾠ금팀", "광고팀", "ＯＴＰ팀"],
)
def test_qa_ac31_2_bypass_in_caller_name_is_blocked_through_the_request_path(
    caller, client, fake_llm, container
):
    result = assert_rejected(
        client, fake_llm, container, "CALL_FORBIDDEN_PURPOSE", caller_name=caller
    )
    assert result["message"].startswith("이 통화는 비서가 걸 수 없는 용도예요("), result


def test_qa_ac31_2_message_matches_the_existing_wording(client, fake_llm, container):
    # 도구 결과·화면 문구는 바뀌지 않는다(spec 4.1): 기존 caller_name 없는 용건 막음과 같은 꼴
    result = assert_rejected(
        client, fake_llm, container, "CALL_FORBIDDEN_PURPOSE", task="광고 문의 전화"
    )
    again = assert_rejected(
        client, fake_llm, container, "CALL_FORBIDDEN_PURPOSE", caller_name="광​고대행 김"
    )
    assert result["message"] == again["message"] == forbidden_message("광고·영업·설문")


@pytest.mark.parametrize("caller", ["광ㅤ고대행 김", "송​금 도우미", "ＯＴＰ센터"])
def test_qa_ac31_2_saved_bypass_caller_name_is_blocked_at_approval(
    caller, client, fake_llm, container
):
    _, approval_id, call_id = requested_call(client, fake_llm, container)
    with container.engine.begin() as conn:
        conn.execute(
            text("UPDATE calls SET caller_name = :n WHERE id = :id"), {"n": caller, "id": call_id}
        )
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["result_code"] == "CALL_FORBIDDEN_PURPOSE", resp.text
    assert call_row(container, call_id)["status"] == "BLOCKED"
    assert places(container) == []


def test_qa_ac31_2_digit_check_still_comes_before_forbidden_word_for_bypass_text():
    assert code_of(caller_name="광​고 1팀") == "CALL_INVALID_INPUT"


# 정상 이름은 그대로 통과하고, 저장·응답 글자는 정규화되지 않는다(검사에만 쓴다)
NORMAL_NAMES = [
    "정비소",
    "홍길동",
    "김민수",
    "광주 고깃집",
    "송파 금은방",
    "불광동 고깃집",
    "고객센터",
    "영수증 문의",
    "인증샷 카페",
    "Café 예약",
    "Zoë",
    "José 정비",
    "Müller 카페",
    "Åsa",
    "Dr. Otto Pizza",
    "이 광",
    "고 광민",
    "ㅎㅎ 치킨",
    "서울 병원 3층",
]


@pytest.mark.parametrize("name", NORMAL_NAMES)
@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_qa_ac31_2_ordinary_names_are_not_blocked(name, form):
    raw = ud.normalize(form, name)
    for field in ("callee_name", "caller_name"):
        if field == "caller_name" and any(ch.isdigit() for ch in raw):
            continue  # caller_name의 숫자는 W-6로 막힌다(기존 규칙)
        request, _ = static(**{field: raw})
        assert getattr(request, field) == raw  # 정규화한 글이 아니라 받은 그대로


# --- AC31-3 -----------------------------------------------------------------------------


@pytest.mark.parametrize("raw", ["1588-1234", "1644 1234", "1899-1234", "1577-9999", "1800-0000"])
def test_qa_ac31_3_representative_numbers_request_and_approval(raw, client, fake_llm, container):
    assert static(phone_number=raw)[1] == "".join(c for c in raw if c.isdigit())
    _, approval_id, call_id = requested_call(client, fake_llm, container, phone_number=raw)
    resp = decide(client, approval_id, "ONCE")
    assert resp.status_code == 200, resp.text
    assert resp.json()["approval"]["result_code"] == "OK", resp.text
    assert places(container) == [call_id]


@pytest.mark.parametrize("raw", ["112", "119", "1588", "+82 112", "1544", "182"])
def test_qa_ac31_3_emergency_and_short_numbers_are_never_placed(raw, client, fake_llm, container):
    assert code_of(phone_number=raw) in {"CALL_EMERGENCY_NUMBER", "CALL_INVALID_NUMBER"}
    # 요청 길 전체: 도구 결과가 거절이고 통화·승인 요청이 안 생김
    from tests.acceptance.helpers import create_conversation
    from tests.acceptance.test_ac27_call_request import ask_call, call_count

    conv_id = create_conversation(client)
    before = call_count(container)
    _, result = ask_call(client, fake_llm, conv_id, phone_number=raw)
    assert result.get("error") in {"CALL_EMERGENCY_NUMBER", "CALL_INVALID_NUMBER"}, result
    assert "approval_required" not in result
    assert call_count(container) == before
    assert places(container) == []


# --- AC31-4 -----------------------------------------------------------------------------


def test_qa_ac31_4_opening_equals_the_approval_card_opening(client, fake_llm, container):
    requested_call(client, fake_llm, container, caller_name="민수", expected_minutes=5)
    (item,) = pending(client)
    card = item["call"]
    call_id = call_row_id(container)
    decide(client, item["id"], "ONCE")
    body = record(client, call_id).json()
    assert body["opening"] == card["opening"]
    assert body["estimated_cost_won"] == card["estimated_cost_won"] == 0
    assert body["expected_minutes"] == 5


def call_row_id(container) -> str:
    with container.engine.connect() as conn:
        return conn.execute(text("SELECT id FROM calls ORDER BY created_at DESC")).scalar_one()


def test_qa_ac31_4_taken_over_call_has_both_fields(client, fake_llm, container):
    _, _, call_id = placed_call(client, fake_llm, container, caller_name="민수")
    resp = takeover(client, call_id)
    assert (resp.status_code, resp.json()["status"]) == (200, "TAKEN_OVER"), resp.text
    body = record(client, call_id).json()
    assert body["status"] == "TAKEN_OVER"
    assert body["opening"] == call_rules.opening("민수")
    assert body["estimated_cost_won"] == 0


def test_qa_ac31_4_other_users_call_is_still_404_and_leaks_no_opening(
    client, fake_llm, container, clock
):
    _, call_id = full_call(client, fake_llm, container, clock)
    resp = record(client, call_id, user="mallory")
    assert resp.status_code == 404, resp.text
    assert "opening" not in resp.text and "estimated_cost_won" not in resp.text


def test_qa_ac31_4_new_fields_are_not_added_to_the_access_log(client, fake_llm, container, clock):
    _, call_id = full_call(client, fake_llm, container, clock)
    before = len(access_logs(container))
    assert record(client, call_id).status_code == 200
    rows = access_logs(container)
    assert len(rows) == before + 1  # 열람 기록 규칙(POL-62)은 그대로: 보기 한 번에 한 줄
    blob = json.dumps(rows, default=str, ensure_ascii=False)
    assert "전화드린" not in blob and "opening" not in blob


def test_qa_ac31_4_all_old_keys_remain(client, fake_llm, container, clock):
    _, call_id = full_call(client, fake_llm, container, clock)
    body = record(client, call_id).json()
    for key in ("id", "status", "callee_name", "purpose", "task", "caller_name", "content_deleted"):
        assert key in body, key


# --- AC31-6 -----------------------------------------------------------------------------


def test_qa_ac31_6_default_is_off_even_with_unrelated_env(monkeypatch):
    monkeypatch.delenv("CALLING_ENABLED", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    assert Settings(_env_file=None).calling_enabled is False


def test_qa_ac31_6_env_example_has_calling_off():
    from pathlib import Path

    example = Path(__file__).resolve().parents[2] / ".env.example"
    lines = [ln.strip() for ln in example.read_text().splitlines()]
    assert "CALLING_ENABLED=false" in lines
    assert not [
        ln for ln in lines if ln.startswith("CALLING_ENABLED=") and ln != "CALLING_ENABLED=false"
    ]
