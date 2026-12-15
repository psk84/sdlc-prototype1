"""통화 요청 규칙 (KAN-56 spec 3.3~3.6, PR 9a). AC27-3 번호·용도, AC27-4 시간대·하루 경계."""

from datetime import UTC, datetime, timedelta

import pytest

from app.application import call_rules as r
from app.application.time_utils import KST
from app.domain.errors import CallRejectedError
from app.domain.models import (
    Call,
    CallMode,
    CallPurpose,
    CallStatus,
    ShareItem,
)

NOON_KST = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)  # FixedClock 기본, 통화 가능 시간 안


def _args(**over):
    args = {
        "phone_number": "010-1234-5678",
        "callee_name": "정비소",
        "purpose": "INQUIRY",
        "task": "수리 끝났는지 확인",
    }
    args.update(over)
    return {k: v for k, v in args.items() if v is not ...}


def _code(fn, *a, **kw) -> str:
    with pytest.raises(CallRejectedError) as info:
        fn(*a, **kw)
    return info.value.tool_code


def _kst(hour, minute=0, day=12):
    return datetime(2026, 12, day, hour, minute, tzinfo=KST).astimezone(UTC)


# ---- 번호 (spec 3.3) ----


@pytest.mark.parametrize("number", ["112", "119", "114", "1382", "1330", "1 1 2", "1-1-9"])
def test_ac27_3_emergency_and_special_numbers_are_blocked(number):
    assert _code(r.normalize_number, number) == "CALL_EMERGENCY_NUMBER"


@pytest.mark.parametrize(
    "number",
    [
        "060-123-4567",  # 정보이용료
        "080-123-4567",  # 수신자 부담
        "011-123-4567",  # 옛 휴대전화
        "+1 212 555 0100",  # 국제
        "+44 20 7946 0958",
        "001-1-212-555-0100",
        "010-1234-567",  # 자리수 모자람
        "010-1234-56789",
        "0101234567a",
        "",
        "  -  ",
        "+82",
        "15881234567",
    ],
)
def test_ac27_3_numbers_outside_allowed_patterns_are_invalid(number):
    with pytest.raises(CallRejectedError) as info:
        r.classify_number(r.normalize_number(number))
    assert info.value.tool_code == "CALL_INVALID_NUMBER"
    assert info.value.message == r.MESSAGES["CALL_INVALID_NUMBER"]


@pytest.mark.parametrize(
    ("raw", "number", "kind", "shown"),
    [
        ("010-1234-5678", "01012345678", "mobile", "010-1234-5678"),
        ("+82 10-1234-5678", "01012345678", "mobile", "010-1234-5678"),
        ("(010) 1234.5678", "01012345678", "mobile", "010-1234-5678"),
        ("02-123-4567", "021234567", "seoul", "02-123-4567"),
        ("02-1234-5678", "0212345678", "seoul", "02-1234-5678"),
        ("+82-2-1234-5678", "0212345678", "seoul", "02-1234-5678"),
        ("031-123-4567", "0311234567", "regional", "031-123-4567"),
        ("064-1234-5678", "06412345678", "regional", "064-1234-5678"),
        ("070-1234-5678", "07012345678", "internet", "070-1234-5678"),
        ("1588-1234", "15881234", "representative", "1588-1234"),
        ("1644 1234", "16441234", "representative", "1644-1234"),
        ("18001234", "18001234", "representative", "1800-1234"),
    ],
)
def test_allowed_numbers_are_normalized_classified_and_formatted(raw, number, kind, shown):
    assert r.normalize_number(raw) == number
    assert r.classify_number(number) == kind
    assert r.format_number(number) == shown


@pytest.mark.parametrize("prefix", ["034", "035", "045", "056", "065", "030"])
def test_regional_prefixes_outside_table_are_invalid(prefix):
    assert _code(r.classify_number, prefix + "1234567") == "CALL_INVALID_NUMBER"


def test_ac27_3_emergency_check_comes_before_pattern_check():
    # 119는 허용 꼴이 아니지만 결과는 번호 형식 오류가 아니라 긴급번호다 (spec 3.3, 3.4 순서 3)
    assert _code(r.check_static, _args(phone_number="119"), enabled=True) == (
        "CALL_EMERGENCY_NUMBER"
    )


# ---- 금지 용도 낱말 (spec 3.6) ----


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("신규 요금제 광고 안내", "광고·영업·설문"),
        ("만족도 설문 부탁", "광고·영업·설문"),
        ("밀린 돈갚으라고 독촉", "채권 추심"),
        ("채권 추심 전화", "채권 추심"),
        ("제가 본인이라고 말해 줘", "사칭"),
        ("남편 행세해서 예약 취소", "사칭"),
        ("본인확인 대신 해 줘", "본인확인 업무"),
        ("은행 본인인증", "본인확인 업무"),
        ("OTP 번호 불러 주기", "인증번호·송금·결제"),
        ("인증번호 받아 줘", "인증번호·송금·결제"),
        ("계좌 이체 요청", "인증번호·송금·결제"),
        ("결제 확인", "인증번호·송금·결제"),  # W-7: 허용 용도도 막힐 수 있음
        ("세게 항의해 줘", "항의·협박"),
        ("고소한다고 전해", "항의·협박"),
    ],
)
def test_ac27_3_forbidden_words_by_category(text, category):
    assert r.forbidden_category([text]) == category


@pytest.mark.parametrize("text", ["본 인 확 인", "본인\t확인", "ＯＴＰ", "Otp", "광\n고"])
def test_ac27_3_forbidden_words_ignore_spaces_width_and_case(text):
    assert r.forbidden_category([text]) is not None


@pytest.mark.parametrize(
    "text",
    [
        "본\u200b인확인",  # 폭 없는 공백 (Cf)
        "o\u200ct\u200cp",  # ZWNJ (Cf)
        "광\u2060고",  # WORD JOINER (Cf)
        "송\ufeff금",  # BOM (Cf)
        "광-고",
        "광.고",
        "광_고",
        "인증·번호",
        "추/심",
        "결~제",  # 기호 (Sm)
        "계★좌",  # 기호 (So)
    ],
)
def test_r1_forbidden_words_ignore_format_chars_and_punctuation(text):
    # 리뷰 R-1: 서식 문자(Cf)·구두점·기호로 낱말을 나눠도 보조 검사가 찾는다
    assert r.forbidden_category([text]) is not None


def test_r1_split_words_are_rejected_in_check_static_and_check_saved():
    assert _code(r.check_static, _args(task="본\u200b인확인 대신"), enabled=True) == (
        "CALL_FORBIDDEN_PURPOSE"
    )
    saved = _saved(share=(ShareItem("메모", "송-금 부탁"),))
    assert _code(r.check_saved, saved, enabled=True) == "CALL_FORBIDDEN_PURPOSE"


def test_r1_punctuation_in_ordinary_text_still_passes():
    texts = ["정비소(판교점)", "수리 끝났나요? 오후 5시~6시!", "차량: 12가-3456", "A/S 문의 #2"]
    assert r.forbidden_category(texts) is None


def test_ordinary_tasks_pass_word_check():
    assert r.forbidden_category(["정비소", "수리 끝났는지 확인", "차량 번호", "12가3456"]) is None


@pytest.mark.parametrize(
    "over",
    [
        {"callee_name": "광고 대행사"},
        {"task": "독촉 전화"},
        {"share": [{"label": "계좌", "value": "123"}]},
        {"share": [{"label": "메모", "value": "본인이라고 해"}]},
    ],
)
def test_ac27_3_forbidden_words_are_checked_in_name_task_and_share(over):
    with pytest.raises(CallRejectedError) as info:
        r.check_static(_args(**over), enabled=True)
    assert info.value.tool_code == "CALL_FORBIDDEN_PURPOSE"
    assert "({" not in info.value.message and "걸 수 없는 용도예요(" in info.value.message


def test_forbidden_message_names_the_category():
    with pytest.raises(CallRejectedError) as info:
        r.check_static(_args(task="광고 전화"), enabled=True)
    assert info.value.message.startswith("이 통화는 비서가 걸 수 없는 용도예요(광고·영업·설문).")


# ---- 입력 모양 (spec 3.4 순서 2, 4.1) ----


def test_valid_request_is_parsed_and_unknown_keys_are_dropped():
    request, number = r.check_static(
        _args(
            phone_number=" 010-1234-5678 ",
            callee_name=" 정비소 ",
            share=[{"label": "차량 번호", "value": "12가3456", "extra": 1}],
            caller_name="  박민수 ",
            caller_id="01099998888",
            from_number="0212345678",
        ),
        enabled=True,
    )
    assert number == "01012345678"
    assert request == r.CallRequest(
        phone_number="010-1234-5678",
        callee_name="정비소",
        purpose=CallPurpose.INQUIRY,
        task="수리 끝났는지 확인",
        share=(ShareItem("차량 번호", "12가3456"),),
        caller_name="박민수",
        expected_minutes=3,
    )


@pytest.mark.parametrize(
    ("over", "field"),
    [
        ({"phone_number": ...}, "phone_number"),
        ({"phone_number": "   "}, "phone_number"),
        ({"phone_number": "0" * 21}, "phone_number"),
        ({"phone_number": 1012345678}, "phone_number"),
        ({"callee_name": ""}, "callee_name"),
        ({"callee_name": "가" * 51}, "callee_name"),
        ({"purpose": "COMPLAINT"}, "purpose"),
        ({"purpose": "inquiry"}, "purpose"),
        ({"purpose": ...}, "purpose"),
        ({"task": "가" * 201}, "task"),
        ({"task": ...}, "task"),
        ({"share": "차량 번호"}, "share"),
        ({"share": [{"label": f"l{i}", "value": "v"} for i in range(6)]}, "share"),
        ({"share": [{"label": "a", "value": "1"}, {"label": " a ", "value": "2"}]}, "share"),
        ({"share": [{"label": "가" * 21, "value": "v"}]}, "share"),
        ({"share": [{"label": "a", "value": "가" * 101}]}, "share"),
        ({"share": [{"label": "a"}]}, "share"),
        ({"share": [{"label": " ", "value": "v"}]}, "share"),
        ({"share": ["a"]}, "share"),
        ({"caller_name": "가" * 21}, "caller_name"),
        ({"caller_name": "민수2"}, "caller_name"),
        ({"caller_name": "민수２"}, "caller_name"),
        ({"caller_name": 7}, "caller_name"),
        ({"expected_minutes": 0}, "expected_minutes"),
        ({"expected_minutes": 6}, "expected_minutes"),
        ({"expected_minutes": True}, "expected_minutes"),
        ({"expected_minutes": 2.5}, "expected_minutes"),
        ({"expected_minutes": "3"}, "expected_minutes"),
    ],
)
def test_bad_input_shape_names_the_field(over, field):
    with pytest.raises(CallRejectedError) as info:
        r.parse_request(_args(**over))
    assert info.value.tool_code == "CALL_INVALID_INPUT"
    assert info.value.message == f"통화 요청에 필요한 내용이 빠졌거나 너무 길어요: {field}"


def test_optional_fields_have_defaults():
    request = r.parse_request(_args(share=None, caller_name="   ", expected_minutes=None))
    assert (request.share, request.caller_name, request.expected_minutes) == ((), None, 3)
    limits = r.parse_request(
        _args(
            callee_name="가" * 50,
            task="가" * 200,
            share=[{"label": f"{'가' * 19}{i}", "value": "나" * 100} for i in "abcde"],
            caller_name="가" * 20,
            expected_minutes=5,
        )
    )
    assert len(limits.share) == 5 and limits.expected_minutes == 5


def test_static_checks_stop_at_first_failure_in_spec_order():
    bad_everything = _args(phone_number="112", task="광고", purpose="NOPE")
    assert _code(r.check_static, bad_everything, enabled=False) == "CALLING_DISABLED"
    assert _code(r.check_static, bad_everything, enabled=True) == "CALL_INVALID_INPUT"
    assert _code(r.check_static, _args(phone_number="112", task="광고"), enabled=True) == (
        "CALL_EMERGENCY_NUMBER"
    )
    assert _code(r.check_static, _args(phone_number="060-123-4567", task="광고"), enabled=True) == (
        "CALL_INVALID_NUMBER"
    )
    assert _code(r.check_static, _args(task="광고"), enabled=True) == "CALL_FORBIDDEN_PURPOSE"


def test_switch_off_message():
    with pytest.raises(CallRejectedError) as info:
        r.check_static(_args(), enabled=False)
    assert info.value.message == "지금은 통화 기능이 꺼져 있어 전화를 걸 수 없어요."


def _saved(**over) -> Call:
    fields = dict(
        id="c1",
        user_id="alice",
        conversation_id="conv",
        approval_id="ap1",
        mode=CallMode.PRACTICE,
        status=CallStatus.REQUESTED,
        purpose=CallPurpose.INQUIRY,
        callee_number="01012345678",
        callee_name="정비소",
        task="수리 끝났는지 확인",
        share=(),
        caller_name=None,
        expected_minutes=3,
        created_at=NOON_KST,
    )
    fields.update(over)
    return Call(**fields)


def test_saved_call_recheck_runs_switch_number_and_words():
    r.check_saved(_saved(), enabled=True)
    assert _code(r.check_saved, _saved(), enabled=False) == "CALLING_DISABLED"
    assert _code(r.check_saved, _saved(callee_number="119"), enabled=True) == (
        "CALL_EMERGENCY_NUMBER"
    )
    assert _code(r.check_saved, _saved(callee_number="0601234567"), enabled=True) == (
        "CALL_INVALID_NUMBER"
    )
    assert _code(r.check_saved, _saved(share=(ShareItem("메모", "송금 부탁"),)), enabled=True) == (
        "CALL_FORBIDDEN_PURPOSE"
    )


# ---- 상태 검사: 진행 중, 하루 5통, 시간대 (spec 3.4 순서 6~8, 11장) ----


@pytest.mark.parametrize(
    ("hour", "minute", "allowed"),
    [(8, 59, False), (9, 0, True), (12, 0, True), (19, 59, True), (20, 0, False), (0, 0, False)],
)
def test_ac27_4_call_hours_boundaries_in_kst(hour, minute, allowed):
    now = _kst(hour, minute)
    assert r.within_call_hours(now) is allowed
    if allowed:
        r.check_state(has_active=False, placed_today=0, now=now)
    else:
        assert _code(r.check_state, has_active=False, placed_today=0, now=now) == (
            "CALL_OUTSIDE_HOURS"
        )


def test_ac27_4_last_second_before_20_is_allowed():
    assert r.within_call_hours(_kst(20) - timedelta(seconds=1))


def test_ac27_4_daily_limit_is_five():
    r.check_state(has_active=False, placed_today=4, now=NOON_KST)
    for placed in (5, 9):
        assert _code(r.check_state, has_active=False, placed_today=placed, now=NOON_KST) == (
            "CALL_DAILY_LIMIT"
        )


def test_ac27_4_day_is_kst_midnight_to_midnight():
    start, end = r.call_day_bounds(_kst(0, 30, day=13))  # UTC로는 12일 15:30
    assert start == datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 13, 15, 0, tzinfo=UTC)
    # KST 23:59는 그날, 00:00은 다음 날
    assert r.call_day_bounds(_kst(23, 59))[1] == r.call_day_bounds(_kst(0, 0, day=13))[0]


def test_state_checks_order_active_then_limit_then_hours():
    late = _kst(21)
    assert _code(r.check_state, has_active=True, placed_today=5, now=late) == "CALL_IN_PROGRESS"
    assert _code(r.check_state, has_active=False, placed_today=5, now=late) == "CALL_DAILY_LIMIT"
    assert _code(r.check_state, has_active=False, placed_today=0, now=late) == (
        "CALL_OUTSIDE_HOURS"
    )


def test_all_messages_are_fixed_spec_sentences():
    assert r.MESSAGES["CALL_IN_PROGRESS"] == (
        "지금 진행 중인 통화가 있어요. 끝난 뒤에 다시 요청해 주세요."
    )
    assert r.MESSAGES["CALL_DAILY_LIMIT"] == (
        "오늘 걸 수 있는 통화 5통을 모두 썼어요. 내일 다시 요청해 주세요."
    )
    assert r.MESSAGES["CALL_OUTSIDE_HOURS"] == (
        "통화는 한국 시간 오전 9시부터 오후 8시 전까지만 걸 수 있어요."
    )
    assert r.MESSAGES["CALL_EMERGENCY_NUMBER"] == (
        "긴급·특수번호(112, 119 등)에는 비서가 전화를 걸 수 없어요. 급한 일이면 직접 전화해 주세요."
    )
    # 결과 코드는 활동 기록 RESULT_CODE_MAX(32자) 안
    assert max(len(code) for code in r.MESSAGES) <= 32


def test_policy_constants():
    assert r.DAILY_CALL_LIMIT == 5 and r.CALL_MAX_SECONDS == 300
    assert timedelta(minutes=30) == r.CALL_APPROVAL_TTL
    assert timedelta(days=30) == r.CALL_CONTENT_RETENTION
    assert timedelta(seconds=60) == r.DIAL_TIMEOUT


# ---- 첫 문장 (spec 3.5) ----


@pytest.mark.parametrize(
    ("name", "sentence"),
    [
        ("박민수", "안녕하세요, 박민수 님을 대신해 전화드린 AI 비서예요."),
        (None, "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."),
        ("  ", "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."),
    ],
)
def test_opening_sentence(name, sentence):
    assert r.opening(name) == sentence
