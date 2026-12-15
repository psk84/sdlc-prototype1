"""KAN-56 PR 9a 인수 테스트: 통화 규칙(번호, 금지 용도, 하루 5통, 한국 시간 09~20시), 모델, 포트.

기준: 기획서 S27 `AC27-3`·`AC27-4`(규칙 단위, spec 16장 9a 행), 정책서 POL-57·59·60·63·64,
spec `docs/specs/KAN-56/spec.md` 3.1~3.6, 7.1, 11장, 12장. PR 9a에는 도구·API·저장소가 없어
(spec 18장) PR 본문 "QA에 넘길 것"의 공개 함수(`call_rules.check_static`, `check_state`,
`check_saved`, `normalize_number`, `classify_number`, `format_number`, `forbidden_category`,
`within_call_hours`, `call_day_bounds`, `opening`)로만 확인한다. 기대값은 spec 문장에서 정했다.

QA는 애플리케이션 코드를 읽지 않았다. 공개 이름과 시그니처는 PR 본문과 `inspect.signature`로만 봤다.
"""

from __future__ import annotations

import dataclasses
import inspect
import unicodedata
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.application import call_rules
from app.application.ports import CallBrief, CallEvent, TelephonyError, TelephonyPort
from app.config import Settings
from app.domain.errors import CallRejectedError
from app.domain.models import (
    ACTIVE_CALL_STATUSES,
    Call,
    CallEndReason,
    CallMode,
    CallPurpose,
    CallStatus,
    ShareItem,
)

KST = ZoneInfo("Asia/Seoul")

# spec 3.4 표의 고정 문장
MSG = {
    "CALLING_DISABLED": "지금은 통화 기능이 꺼져 있어 전화를 걸 수 없어요.",
    "CALL_INVALID_INPUT_PREFIX": "통화 요청에 필요한 내용이 빠졌거나 너무 길어요: ",
    "CALL_INVALID_NUMBER": "걸 수 없는 번호 형식이에요. 국내 일반 번호만 걸 수 있어요.",
    "CALL_EMERGENCY_NUMBER": (
        "긴급·특수번호(112, 119 등)에는 비서가 전화를 걸 수 없어요. 급한 일이면 직접 전화해 주세요."
    ),
    "CALL_FORBIDDEN_PURPOSE": (
        "이 통화는 비서가 걸 수 없는 용도예요({분류}). 광고, 추심, 사칭, 본인확인, "
        "인증번호·송금·결제, 항의 통화는 걸지 않아요."
    ),
    "CALL_IN_PROGRESS": "지금 진행 중인 통화가 있어요. 끝난 뒤에 다시 요청해 주세요.",
    "CALL_DAILY_LIMIT": "오늘 걸 수 있는 통화 5통을 모두 썼어요. 내일 다시 요청해 주세요.",
    "CALL_OUTSIDE_HOURS": "통화는 한국 시간 오전 9시부터 오후 8시 전까지만 걸 수 있어요.",
}

BASE = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 물어보기",
}

NOON_KST = datetime(2026, 12, 12, 12, 0, tzinfo=KST)


def args(**over: object) -> dict[str, object]:
    out: dict[str, object] = dict(BASE)
    for k, v in over.items():
        if v is _DROP:
            out.pop(k, None)
        else:
            out[k] = v
    return out


_DROP = object()


def rejected(a: dict[str, object], *, enabled: bool = True) -> CallRejectedError:
    with pytest.raises(CallRejectedError) as info:
        call_rules.check_static(a, enabled=enabled)
    return info.value


def number_code(raw: str) -> str | None:
    """check_static에 번호만 바꿔 넣었을 때의 결과 코드. 통과하면 None."""
    try:
        call_rules.check_static(args(phone_number=raw), enabled=True)
    except CallRejectedError as e:
        return e.tool_code
    return None


def kst(y: int, mo: int, d: int, h: int, mi: int = 0, s: int = 0, us: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, s, us, tzinfo=KST)


def call_row(**over: object) -> Call:
    base: dict[str, object] = dict(
        id="c1",
        user_id="alice",
        conversation_id="conv1",
        approval_id="a1",
        mode=CallMode.PRACTICE,
        status=CallStatus.REQUESTED,
        purpose=CallPurpose.INQUIRY,
        callee_number="01012345678",
        callee_name="정비소",
        task="수리 끝났는지 물어보기",
        share=(),
        caller_name=None,
        expected_minutes=3,
        created_at=datetime(2026, 12, 12, 3, 0, tzinfo=UTC),
    )
    base.update(over)
    return Call(**base)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# AC27-3: 긴급·특수번호 (spec 3.3의 3, POL-59)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        "112",
        "119",
        "114",
        "131",
        "000",
        "1382",
        "1330",
        "1588",
        "1-1-2",
        "(119)",
        " 112 ",
        "1.1.9",
        "+8210",
    ],
)
def test_ac27_3_three_digit_and_1xxx_numbers_are_emergency(raw: str) -> None:
    err = rejected(args(phone_number=raw))
    assert err.tool_code == "CALL_EMERGENCY_NUMBER"
    assert err.message == MSG["CALL_EMERGENCY_NUMBER"]


@pytest.mark.parametrize("raw", ["11", "2345", "0112", "11234", "+82112"])
def test_ac27_3_short_numbers_that_are_not_3_digit_or_1xxx_are_invalid_not_emergency(
    raw: str,
) -> None:
    # 2자리, 1로 시작하지 않는 4자리, 5자리는 특수번호 규칙 밖 → 허용 꼴에 안 맞음.
    # "+82112" → "0112"(0으로 시작하는 4자리) → 특수번호 아님, 허용 꼴 아님.
    err = rejected(args(phone_number=raw))
    assert err.tool_code == "CALL_INVALID_NUMBER"
    assert err.message == MSG["CALL_INVALID_NUMBER"]


def test_ac27_3_emergency_is_checked_before_forbidden_purpose() -> None:
    # 3.4 순서 3(번호) < 5(금지 용도)
    err = rejected(args(phone_number="112", task="광고 전화 돌리기"))
    assert err.tool_code == "CALL_EMERGENCY_NUMBER"


def test_ac27_3_invalid_number_is_checked_before_forbidden_purpose() -> None:
    # 3.4 순서 4(허용 꼴) < 5
    err = rejected(args(phone_number="060-123-4567", task="송금 부탁"))
    assert err.tool_code == "CALL_INVALID_NUMBER"


def test_ac27_3_input_shape_is_checked_before_number() -> None:
    # 3.4 순서 2 < 3: 필수 칸이 빠졌으면 긴급번호여도 입력 오류가 먼저
    err = rejected(args(phone_number="112", callee_name=_DROP))
    assert err.tool_code == "CALL_INVALID_INPUT"


def test_ac27_3_switch_off_is_checked_first() -> None:
    # 3.4 순서 1: 꺼져 있으면 입력이 비어도, 긴급번호여도 CALLING_DISABLED
    for a in ({}, args(phone_number="119", task="광고")):
        err = rejected(a, enabled=False)
        assert err.tool_code == "CALLING_DISABLED"
        assert err.message == MSG["CALLING_DISABLED"]


def test_ac27_3_normalize_number_rejects_emergency_directly() -> None:
    with pytest.raises(CallRejectedError) as info:
        call_rules.normalize_number("1 1 9")
    assert info.value.tool_code == "CALL_EMERGENCY_NUMBER"


# ---------------------------------------------------------------------------
# AC27-3: 번호 정리와 허용 꼴 (spec 3.3, W-1·W-2, SQ-7)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("010-1234-5678", "01012345678"),
        ("010 1234 5678", "01012345678"),
        ("(010) 1234.5678", "01012345678"),
        ("  01012345678  ", "01012345678"),
        ("+82 10-1234-5678", "01012345678"),
        ("+82-10-1234-5678", "01012345678"),
        ("+821012345678", "01012345678"),
        ("+82 (10) 1234 5678", "01012345678"),
        ("+ 82 10 1234 5678", "01012345678"),  # 공백을 먼저 뺀 뒤 +82 (3.3의 1 문장 순서)
        ("+82 2-123-4567", "021234567"),
        ("+82 31 1234 5678", "03112345678"),
        ("02-123-4567", "021234567"),
        ("02-1234-5678", "0212345678"),
        ("070-1234-5678", "07012345678"),
        ("1588-1234", "15881234"),
        ("1644-1234", "16441234"),
        ("1899-1234", "18991234"),
    ],
)
def test_ac27_3_allowed_numbers_are_normalized_to_digits(raw: str, normalized: str) -> None:
    req, number = call_rules.check_static(args(phone_number=raw), enabled=True)
    assert number == normalized
    assert number.isascii() and number.isdigit()
    assert call_rules.normalize_number(raw) == normalized


@pytest.mark.parametrize(
    ("number", "kind_ok"),
    [
        ("01012345678", True),
        ("0101234567", False),  # 010 + 7
        ("010123456789", False),  # 010 + 9
        ("021234567", True),  # 02 + 7
        ("0212345678", True),  # 02 + 8
        ("02123456", False),  # 02 + 6
        ("02123456789", False),  # 02 + 9
        ("07012345678", True),
        ("0701234567", False),
        ("15881234", True),
        ("16001234", True),
        ("18001234", True),
        ("17001234", False),  # 17xx 아님
        ("14001234", False),
        ("19001234", False),
        ("1588123", False),  # 7자리
        ("158812345", False),  # 9자리
    ],
)
def test_ac27_3_allowed_pattern_boundaries(number: str, kind_ok: bool) -> None:
    code = number_code(number)
    assert code == (None if kind_ok else "CALL_INVALID_NUMBER")


@pytest.mark.parametrize(
    "prefix",
    [
        "031",
        "032",
        "033",
        "041",
        "042",
        "043",
        "044",
        "051",
        "052",
        "053",
        "054",
        "055",
        "061",
        "062",
        "063",
        "064",
    ],
)
def test_ac27_3_every_regional_prefix_is_allowed_with_7_or_8_digits(prefix: str) -> None:
    assert number_code(prefix + "1234567") is None
    assert number_code(prefix + "12345678") is None
    assert number_code(prefix + "123456") == "CALL_INVALID_NUMBER"
    assert number_code(prefix + "123456789") == "CALL_INVALID_NUMBER"


@pytest.mark.parametrize(
    "raw",
    [
        "030-123-4567",
        "034-123-4567",
        "045-123-4567",
        "056-123-4567",
        "065-123-4567",
        "011-123-4567",
        "016-1234-5678",
        "017-1234-5678",
        "018-1234-5678",
        "019-1234-5678",
        "060-123-4567",
        "060-1234-5678",
        "080-123-4567",
        "080-1234-5678",
        "050-1234-5678",
        "+1 212 555 1234",
        "+81 3-1234-5678",  # 다른 국가
        "001-82-10-1234-5678",
        "0082 10 1234 5678",
        "82 10 1234 5678",
        "+82 010-1234-5678",  # +82 → 0 그대로 바꾸면 0010… (3.3의 1)
        "++82 10 1234 5678",
        "010+1234+5678",
        "010-1234-567O",
        "010/1234/5678",
        "-",
        "()",
        "...",  # 정리하면 빔 (3.3의 2)
    ],
)
def test_ac27_3_disallowed_numbers_are_invalid(raw: str) -> None:
    err = rejected(args(phone_number=raw))
    assert err.tool_code == "CALL_INVALID_NUMBER", raw
    assert err.message == MSG["CALL_INVALID_NUMBER"]


@pytest.mark.parametrize(
    "raw",
    [
        "０１０-１２３４-５６７８",  # 전각 숫자
        "١١٢",  # 아랍-인도 숫자 112
        "１１９",  # 전각 119
        "010-١٢٣٤-٥٦٧٨",
        "²¹¹",
    ],
)
def test_ac27_3_non_ascii_digits_never_produce_a_non_ascii_number(raw: str) -> None:
    """3.3: 정리된 번호는 숫자만(3.1 `callee_number` "숫자만"). 유니코드 숫자는 거절하거나
    ASCII로 바뀐 번호여야 한다. 어느 쪽이든 아스키가 아닌 글자가 번호로 저장되면 안 된다."""
    try:
        _, number = call_rules.check_static(args(phone_number=raw), enabled=True)
    except CallRejectedError as e:
        assert e.tool_code in {"CALL_INVALID_NUMBER", "CALL_EMERGENCY_NUMBER"}
    else:
        assert number.isascii() and number.isdigit()
        assert call_rules.classify_number(number)


@pytest.mark.parametrize("raw", ["010\t1234\t5678", "010 1234 5678", "010　1234　5678"])
def test_ac27_3_other_whitespace_is_removed_or_rejected_never_kept(raw: str) -> None:
    try:
        _, number = call_rules.check_static(args(phone_number=raw), enabled=True)
    except CallRejectedError as e:
        assert e.tool_code == "CALL_INVALID_NUMBER"
    else:
        assert number == "01012345678"


@pytest.mark.parametrize(
    ("number", "shown"),
    [
        ("01012345678", "010-1234-5678"),
        ("021234567", "02-123-4567"),
        ("0212345678", "02-1234-5678"),
        ("0311234567", "031-123-4567"),
        ("03112345678", "031-1234-5678"),
        ("0641234567", "064-123-4567"),
        ("07012345678", "070-1234-5678"),
        ("15881234", "1588-1234"),
        ("18001234", "1800-1234"),
    ],
)
def test_ac27_3_format_number_matches_spec_display(number: str, shown: str) -> None:
    assert call_rules.format_number(number) == shown


@pytest.mark.parametrize(
    ("number", "kind"),
    [
        ("01012345678", "mobile"),
        ("0212345678", "seoul"),
        ("0311234567", "regional"),
        ("07012345678", "internet"),
        ("15881234", "representative"),
    ],
)
def test_ac27_3_classify_number_accepts_each_allowed_kind(number: str, kind: str) -> None:
    # 꼴 이름은 spec이 정하지 않으므로(3.3 표는 한국어 이름) 빈 문자열이 아닌 이름인지만,
    # 다섯 꼴이 서로 다른 이름인지는 아래에서 본다.
    assert call_rules.classify_number(number)


def test_ac27_3_classify_number_names_five_distinct_kinds() -> None:
    names = {
        call_rules.classify_number(n)
        for n in ("01012345678", "0212345678", "0311234567", "07012345678", "15881234")
    }
    assert len(names) == 5


@pytest.mark.parametrize("number", ["0601234567", "112", "01112345678", "821012345678"])
def test_ac27_3_classify_number_rejects_disallowed(number: str) -> None:
    with pytest.raises(CallRejectedError) as info:
        call_rules.classify_number(number)
    assert info.value.tool_code == "CALL_INVALID_NUMBER"


# ---------------------------------------------------------------------------
# AC27-3: 금지 용도 낱말 (spec 3.6, POL-59)
# ---------------------------------------------------------------------------

CATEGORY_WORD = [
    ("광고·영업·설문", "광고"),
    ("광고·영업·설문", "가입권유"),
    ("광고·영업·설문", "설문"),
    ("채권 추심", "추심"),
    ("채권 추심", "빚독촉"),
    ("채권 추심", "돈갚"),
    ("사칭", "사칭"),
    ("사칭", "본인이라고"),
    ("사칭", "행세"),
    ("본인확인 업무", "본인확인"),
    ("본인확인 업무", "본인인증"),
    ("인증번호·송금·결제", "인증번호"),
    ("인증번호·송금·결제", "otp"),
    ("인증번호·송금·결제", "송금"),
    ("인증번호·송금·결제", "카드번호"),
    ("인증번호·송금·결제", "계좌"),
    ("항의·협박", "협박"),
    ("항의·협박", "항의"),
    ("항의·협박", "보복"),
]


@pytest.mark.parametrize(("category", "word"), CATEGORY_WORD)
def test_ac27_3_forbidden_word_in_task_is_rejected_with_its_category(
    category: str, word: str
) -> None:
    err = rejected(args(task=f"내일 {word} 관련해서 전화해 줘"))
    assert err.tool_code == "CALL_FORBIDDEN_PURPOSE"
    assert err.message == MSG["CALL_FORBIDDEN_PURPOSE"].format(분류=category)


@pytest.mark.parametrize(
    "where",
    ["callee_name", "task", "share_label", "share_value"],
)
def test_ac27_3_forbidden_word_is_found_in_every_checked_field(where: str) -> None:
    if where == "callee_name":
        a = args(callee_name="OO광고대행")
    elif where == "task":
        a = args(task="돈갚으라고 말하기")
    elif where == "share_label":
        a = args(share=[{"label": "계좌", "value": "123"}])
    else:
        a = args(share=[{"label": "메모", "value": "인증번호 알려 주기"}])
    err = rejected(a)
    assert err.tool_code == "CALL_FORBIDDEN_PURPOSE", where


@pytest.mark.parametrize(
    ("text", "category"),
    [
        ("본 인 확 인 해 주세요", "본인확인 업무"),  # spec 16장 예
        ("본인\t확인", "본인확인 업무"),
        ("본인\n확인", "본인확인 업무"),
        ("본인　확인", "본인확인 업무"),  # 전각 공백
        ("본인 확인", "본인확인 업무"),  # NBSP
        ("광  고", "광고·영업·설문"),
        ("OTP 번호 불러 주기", "인증번호·송금·결제"),  # 대문자
        ("Otp", "인증번호·송금·결제"),
        ("ＯＴＰ", "인증번호·송금·결제"),  # 전각 라틴 (NFKC)
        ("Ｏ Ｔ Ｐ", "인증번호·송금·결제"),
        ("o t p", "인증번호·송금·결제"),
        ("인증 번호", "인증번호·송금·결제"),
        ("비 밀 번 호", "인증번호·송금·결제"),
        ("카드 번호", "인증번호·송금·결제"),
        (unicodedata.normalize("NFD", "본인확인"), "본인확인 업무"),  # 풀어 쓴 한글 (NFKC로 모음)
        (unicodedata.normalize("NFD", "송금 부탁"), "인증번호·송금·결제"),
        ("빚 독 촉", "채권 추심"),
        ("가입 권유 전화", "광고·영업·설문"),
        ("누구 인 척 하기", "사칭"),
    ],
)
def test_ac27_3_forbidden_word_ignores_spacing_case_and_width(text: str, category: str) -> None:
    assert call_rules.forbidden_category([text]) == category
    err = rejected(args(task=text))
    assert err.tool_code == "CALL_FORBIDDEN_PURPOSE"
    assert f"({category})" in err.message


def test_ac27_3_forbidden_word_split_across_fields_is_not_joined() -> None:
    # 검사는 칸마다 한다(3.4 순서 5 "칸에서 찾음"). 칸을 이어 붙여 거짓 양성을 만들지 않는다.
    _, number = call_rules.check_static(
        args(callee_name="광", task="고양이 병원 예약 확인"), enabled=True
    )
    assert number == "01012345678"


@pytest.mark.parametrize(
    "task",
    [
        "수리 끝났는지 물어보기",
        "내일 오후 3시 예약 변경",
        "재고 있는지 확인",
        "택배 도착 시간 문의",
    ],
)
def test_ac27_3_allowed_purpose_passes(task: str) -> None:
    # "영업시간"처럼 낱말을 품는 허용 용도는 W-7 오탐 꼴이라 아래 별도 테스트에서 본다.
    call_rules.check_static(args(task=task), enabled=True)


@pytest.mark.parametrize(
    ("task", "category"), [("결제 확인", "인증번호·송금·결제"), ("영업시간 문의", "광고·영업·설문")]
)
def test_ac27_3_w7_false_positive_is_blocked_per_spec(task: str, category: str) -> None:
    # W-7, 20.2 제안 4: 허용 용도도 막을 수 있다(안전 쪽, G2 기본값)
    err = rejected(args(task=task))
    assert err.tool_code == "CALL_FORBIDDEN_PURPOSE"
    assert f"({category})" in err.message


def test_ac27_3_approval_time_recheck_blocks_emergency_forbidden_and_switch_off() -> None:
    """POL-59 "금지는 승인해도 풀리지 않는다", spec 3.4 끝: 승인 때 저장된 행으로 1, 3~5."""
    call_rules.check_saved(call_row(), enabled=True)  # 통과
    cases = [
        (call_row(), False, "CALLING_DISABLED"),
        (call_row(callee_number="112"), True, "CALL_EMERGENCY_NUMBER"),
        (call_row(callee_number="0601234567"), True, "CALL_INVALID_NUMBER"),
        (call_row(task="빚 독촉 전화"), True, "CALL_FORBIDDEN_PURPOSE"),
        (call_row(callee_name="홍보팀"), True, "CALL_FORBIDDEN_PURPOSE"),
        (call_row(share=(ShareItem("이름", "송금 요청"),)), True, "CALL_FORBIDDEN_PURPOSE"),
        (call_row(share=(ShareItem("ＯＴＰ", "1"),)), True, "CALL_FORBIDDEN_PURPOSE"),
    ]
    for row, enabled, code in cases:
        with pytest.raises(CallRejectedError) as info:
            call_rules.check_saved(row, enabled=enabled)
        assert info.value.tool_code == code


def test_ac27_3_approval_time_recheck_switch_off_comes_before_number() -> None:
    with pytest.raises(CallRejectedError) as info:
        call_rules.check_saved(call_row(callee_number="119", task="광고"), enabled=False)
    assert info.value.tool_code == "CALLING_DISABLED"


# ---------------------------------------------------------------------------
# AC27-3 준비: 입력 모양 (spec 3.4 순서 2, 4.1, 3.5, W-6)
# ---------------------------------------------------------------------------


def test_ac27_3_valid_request_is_parsed_with_defaults_and_unknown_keys_dropped() -> None:
    req, number = call_rules.check_static(
        args(caller_id="0212345678", from_number="0212345678", extra=1), enabled=True
    )
    assert number == "01012345678"
    assert req.callee_name == "정비소"
    assert req.purpose == CallPurpose.INQUIRY
    assert req.share == ()
    assert req.caller_name is None
    assert req.expected_minutes == 3
    names = {f.name for f in dataclasses.fields(req)}
    assert names == {
        "phone_number",
        "callee_name",
        "purpose",
        "task",
        "share",
        "caller_name",
        "expected_minutes",
    }  # 발신번호 칸 없음 (POL-63, AC27-9)


def test_ac27_3_strings_are_trimmed_and_blank_caller_name_is_none() -> None:
    req, _ = call_rules.check_static(
        args(
            callee_name="  정비소  ",
            task="  수리 확인  ",
            caller_name="   ",
            share=[{"label": " 차종 ", "value": " 쏘나타 "}],
        ),
        enabled=True,
    )
    assert req.callee_name == "정비소"
    assert req.task == "수리 확인"
    assert req.caller_name is None
    assert req.share == (ShareItem("차종", "쏘나타"),)


@pytest.mark.parametrize(
    "bad",
    [
        {"phone_number": _DROP},
        {"phone_number": ""},
        {"phone_number": "   "},
        {"phone_number": 1012345678},
        {"phone_number": "+82  10 - 1234 - 5678"},  # 21자(정리 전)
        {"callee_name": _DROP},
        {"callee_name": "   "},
        {"callee_name": "가" * 51},
        {"purpose": _DROP},
        {"purpose": "inquiry"},  # enum 밖(대소문자)
        {"purpose": "ADVERTISING"},
        {"purpose": 1},
        {"task": _DROP},
        {"task": ""},
        {"task": "가" * 201},
        {"share": "차종: 쏘나타"},
        {
            "share": [{"label": "a", "value": "b"}] * 1
            + [{"label": f"l{i}", "value": "v"} for i in range(5)]
        },
        {"share": [{"label": "차종", "value": "1"}, {"label": "차종", "value": "2"}]},
        {"share": [{"label": "가" * 21, "value": "1"}]},
        {"share": [{"label": "차종", "value": "가" * 101}]},
        {"share": [{"label": "", "value": "1"}]},
        {"share": [{"label": "차종", "value": "  "}]},
        {"share": [{"label": "차종"}]},
        {"share": ["차종"]},
        {"caller_name": "가" * 21},
        {"caller_name": "김철수1"},
        {"caller_name": "010-1234-5678"},
        {"expected_minutes": 0},
        {"expected_minutes": 6},
        {"expected_minutes": True},
        {"expected_minutes": 3.0},
        {"expected_minutes": "3"},
    ],
)
def test_ac27_3_bad_input_shape_is_invalid_input(bad: dict[str, object]) -> None:
    err = rejected(args(**bad))
    assert err.tool_code == "CALL_INVALID_INPUT", bad
    assert err.message.startswith(MSG["CALL_INVALID_INPUT_PREFIX"])
    assert err.message != MSG["CALL_INVALID_INPUT_PREFIX"]  # {칸 이름}이 채워짐


@pytest.mark.parametrize(
    "good",
    [
        {"callee_name": "가" * 50},
        {"task": "가" * 200},
        {"phone_number": "+82 10 - 1234 - 5678"},  # 정확히 20자
        {"share": [{"label": f"l{i}", "value": "v"} for i in range(5)]},
        {"share": [{"label": "가" * 20, "value": "나" * 100}]},
        {"share": []},
        {"caller_name": "가" * 20},
        {"caller_name": ""},
        {"expected_minutes": 1},
        {"expected_minutes": 5},
        {"purpose": "RESERVATION"},
        {"purpose": "CONFIRMATION"},
    ],
)
def test_ac27_3_input_shape_boundaries_pass(good: dict[str, object]) -> None:
    call_rules.check_static(args(**good), enabled=True)


# ---------------------------------------------------------------------------
# AC27-4: 진행 중, 하루 5통, 한국 시간 09:00~20:00 (spec 3.4 순서 6~8, 11장, POL-60)
# ---------------------------------------------------------------------------


def test_ac27_4_in_progress_call_blocks_new_request() -> None:
    with pytest.raises(CallRejectedError) as info:
        call_rules.check_state(has_active=True, placed_today=0, now=NOON_KST)
    assert info.value.tool_code == "CALL_IN_PROGRESS"
    assert info.value.message == MSG["CALL_IN_PROGRESS"]


@pytest.mark.parametrize(
    ("placed", "code"), [(0, None), (4, None), (5, "CALL_DAILY_LIMIT"), (6, "CALL_DAILY_LIMIT")]
)
def test_ac27_4_daily_limit_is_five(placed: int, code: str | None) -> None:
    if code is None:
        call_rules.check_state(has_active=False, placed_today=placed, now=NOON_KST)
        return
    with pytest.raises(CallRejectedError) as info:
        call_rules.check_state(has_active=False, placed_today=placed, now=NOON_KST)
    assert info.value.tool_code == code
    assert info.value.message == MSG["CALL_DAILY_LIMIT"]


def test_ac27_4_state_checks_run_in_spec_order() -> None:
    late = kst(2026, 12, 12, 21)
    with pytest.raises(CallRejectedError) as info:
        call_rules.check_state(has_active=True, placed_today=9, now=late)
    assert info.value.tool_code == "CALL_IN_PROGRESS"  # 6 먼저
    with pytest.raises(CallRejectedError) as info:
        call_rules.check_state(has_active=False, placed_today=5, now=late)
    assert info.value.tool_code == "CALL_DAILY_LIMIT"  # 7 다음
    with pytest.raises(CallRejectedError) as info:
        call_rules.check_state(has_active=False, placed_today=0, now=late)
    assert info.value.tool_code == "CALL_OUTSIDE_HOURS"  # 8 마지막


@pytest.mark.parametrize(
    ("now", "ok"),
    [
        (kst(2026, 12, 12, 8, 59, 59, 999999), False),
        (kst(2026, 12, 12, 9, 0, 0, 0), True),  # 09:00 정각은 됨
        (kst(2026, 12, 12, 9, 0, 0, 1), True),
        (kst(2026, 12, 12, 19, 59, 59, 999999), True),
        (kst(2026, 12, 12, 20, 0, 0, 0), False),  # 20:00 정각은 막힘
        (kst(2026, 12, 12, 20, 0, 0, 1), False),
        (kst(2026, 12, 12, 0, 0), False),  # 자정
        (kst(2026, 12, 12, 23, 59, 59), False),
        (kst(2026, 12, 12, 3, 0), False),
    ],
)
def test_ac27_4_call_hours_boundaries_in_kst(now: datetime, ok: bool) -> None:
    assert call_rules.within_call_hours(now) is ok
    if ok:
        call_rules.check_state(has_active=False, placed_today=0, now=now)
    else:
        with pytest.raises(CallRejectedError) as info:
            call_rules.check_state(has_active=False, placed_today=0, now=now)
        assert info.value.tool_code == "CALL_OUTSIDE_HOURS"
        assert info.value.message == MSG["CALL_OUTSIDE_HOURS"]


@pytest.mark.parametrize(
    ("now_utc", "ok"),
    [
        # 서버 시계는 UTC, 판단은 한국 시간 (spec 15장)
        (datetime(2026, 12, 11, 23, 59, 59, tzinfo=UTC), False),  # 08:59:59 KST
        (datetime(2026, 12, 12, 0, 0, 0, tzinfo=UTC), True),  # 09:00 KST
        (datetime(2026, 12, 12, 10, 59, 59, tzinfo=UTC), True),  # 19:59:59 KST
        (datetime(2026, 12, 12, 11, 0, 0, tzinfo=UTC), False),  # 20:00 KST
        (datetime(2026, 12, 12, 15, 0, 0, tzinfo=UTC), False),  # 자정 KST
        # UTC로는 09:00~20:00 안이지만 KST로는 밖 / 그 반대
        (datetime(2026, 12, 12, 9, 30, tzinfo=UTC), True),  # 18:30 KST
        (datetime(2026, 12, 12, 12, 0, tzinfo=UTC), False),  # 21:00 KST
        (datetime(2026, 12, 12, 19, 0, tzinfo=UTC), False),  # 04:00 KST 다음 날
        (datetime(2026, 12, 12, 1, 0, tzinfo=UTC), True),  # 10:00 KST (UTC로는 01:00)
    ],
)
def test_ac27_4_call_hours_are_judged_in_kst_not_utc(now_utc: datetime, ok: bool) -> None:
    assert call_rules.within_call_hours(now_utc) is ok
    if ok:
        call_rules.check_state(has_active=False, placed_today=0, now=now_utc)
    else:
        with pytest.raises(CallRejectedError) as info:
            call_rules.check_state(has_active=False, placed_today=0, now=now_utc)
        assert info.value.tool_code == "CALL_OUTSIDE_HOURS"


def test_ac27_4_call_hours_same_instant_in_other_zone_gives_same_answer() -> None:
    ny = ZoneInfo("America/New_York")
    for utc in (
        datetime(2026, 12, 12, 0, 0, tzinfo=UTC),
        datetime(2026, 12, 12, 11, 0, tzinfo=UTC),
        datetime(2026, 12, 11, 23, 59, 59, tzinfo=UTC),
        datetime(2026, 12, 12, 10, 59, 59, tzinfo=UTC),
    ):
        assert call_rules.within_call_hours(utc) is call_rules.within_call_hours(utc.astimezone(ny))
        assert call_rules.within_call_hours(utc) is call_rules.within_call_hours(
            utc.astimezone(KST)
        )


@pytest.mark.parametrize(
    ("now", "start", "end"),
    [
        # 한국 시간 2026-12-15 하루 = 12-14 15:00Z ≤ placed_at < 12-15 15:00Z
        (
            datetime(2026, 12, 15, 0, 0, tzinfo=UTC),
            datetime(2026, 12, 14, 15, tzinfo=UTC),
            datetime(2026, 12, 15, 15, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 15, 14, 59, 59, 999999, tzinfo=UTC),
            datetime(2026, 12, 14, 15, tzinfo=UTC),
            datetime(2026, 12, 15, 15, tzinfo=UTC),
        ),
        # 15:00Z = 한국 자정 → 다음 날
        (
            datetime(2026, 12, 15, 15, 0, tzinfo=UTC),
            datetime(2026, 12, 15, 15, tzinfo=UTC),
            datetime(2026, 12, 16, 15, tzinfo=UTC),
        ),
        # UTC로는 같은 날(12-15)이지만 한국 날짜는 다름
        (
            datetime(2026, 12, 15, 14, 0, tzinfo=UTC),
            datetime(2026, 12, 14, 15, tzinfo=UTC),
            datetime(2026, 12, 15, 15, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 15, 16, 0, tzinfo=UTC),
            datetime(2026, 12, 15, 15, tzinfo=UTC),
            datetime(2026, 12, 16, 15, tzinfo=UTC),
        ),
        # 해 바뀜
        (
            datetime(2026, 12, 31, 15, 0, tzinfo=UTC),
            datetime(2026, 12, 31, 15, tzinfo=UTC),
            datetime(2027, 1, 1, 15, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 31, 14, 59, tzinfo=UTC),
            datetime(2026, 12, 30, 15, tzinfo=UTC),
            datetime(2026, 12, 31, 15, tzinfo=UTC),
        ),
        # KST 시각으로 줘도 같음
        (
            kst(2026, 12, 16, 0, 0),
            datetime(2026, 12, 15, 15, tzinfo=UTC),
            datetime(2026, 12, 16, 15, tzinfo=UTC),
        ),
        (
            kst(2026, 12, 15, 23, 59, 59),
            datetime(2026, 12, 14, 15, tzinfo=UTC),
            datetime(2026, 12, 15, 15, tzinfo=UTC),
        ),
    ],
)
def test_ac27_4_daily_window_is_the_kst_calendar_day(
    now: datetime, start: datetime, end: datetime
) -> None:
    lo, hi = call_rules.call_day_bounds(now)
    assert (lo, hi) == (start, end)
    assert lo <= now < hi
    assert hi - lo == timedelta(days=1)  # 한국은 서머타임 없음
    assert lo.utcoffset() == timedelta(0) and hi.utcoffset() == timedelta(0)  # 저장은 UTC (11장)


def test_ac27_4_placed_at_on_both_sides_of_kst_midnight() -> None:
    """11장: 하루 범위 = 한국 시간 그날 00:00 ≤ placed_at < 다음 날 00:00."""
    now = kst(2026, 12, 15, 9, 0)
    lo, hi = call_rules.call_day_bounds(now)
    counted = [
        kst(2026, 12, 15, 0, 0),  # 그날 00:00 — 셈
        kst(2026, 12, 15, 23, 59, 59, 999999),  # 셈
    ]
    not_counted = [
        kst(2026, 12, 14, 23, 59, 59, 999999),  # 전날 — UTC로는 12-14 14:59, 셈 안 함
        kst(2026, 12, 16, 0, 0),  # 다음 날 00:00 — 셈 안 함
        datetime(2026, 12, 14, 14, 0, tzinfo=UTC),  # UTC 날짜 12-14, KST 12-14 23:00
    ]
    for t in counted:
        assert lo <= t < hi, t
    for t in not_counted:
        assert not (lo <= t < hi), t


# ---------------------------------------------------------------------------
# AC27-2(규칙 부분): 첫 문장 (spec 3.5, POL-57, Q-38) — 통화 흐름은 10a
# ---------------------------------------------------------------------------


def test_ac27_2_opening_sentence_with_and_without_name() -> None:
    assert call_rules.opening("김민지") == "안녕하세요, 김민지 님을 대신해 전화드린 AI 비서예요."
    assert call_rules.opening(None) == "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."


def test_ac27_2_opening_for_parsed_blank_name_uses_customer() -> None:
    req, _ = call_rules.check_static(args(caller_name="  "), enabled=True)
    assert (
        call_rules.opening(req.caller_name) == "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
    )
    req, _ = call_rules.check_static(args(caller_name=" 김민지 "), enabled=True)
    assert (
        call_rules.opening(req.caller_name)
        == "안녕하세요, 김민지 님을 대신해 전화드린 AI 비서예요."
    )


# ---------------------------------------------------------------------------
# AC27-8(설정 부분), AC27-9(포트 부분), 모델 (spec 3.1·3.2, 7.1, 12장)
# ---------------------------------------------------------------------------


def test_ac27_8_calling_switch_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CALLING_ENABLED", raising=False)
    s = Settings(_env_file=None, database_url="sqlite://", llm_provider="fake")
    assert s.calling_enabled is False
    monkeypatch.setenv("CALLING_ENABLED", "true")
    assert (
        Settings(_env_file=None, database_url="sqlite://", llm_provider="fake").calling_enabled
        is True
    )


def test_ac27_8_call_tick_seconds_default_and_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CALL_TICK_SECONDS", raising=False)
    assert (
        Settings(_env_file=None, database_url="sqlite://", llm_provider="fake").call_tick_seconds
        == 1
    )
    monkeypatch.setenv("CALL_TICK_SECONDS", "0")
    assert (
        Settings(_env_file=None, database_url="sqlite://", llm_provider="fake").call_tick_seconds
        == 0
    )


def test_ac27_9_telephony_port_has_no_caller_number_anywhere() -> None:
    # POL-63: 발신번호 지정 불가. 포트의 place와 CallBrief 어디에도 발신번호가 없다.
    place = inspect.signature(TelephonyPort.place)
    assert list(place.parameters) == ["self", "brief", "now"]
    brief_fields = {f.name for f in dataclasses.fields(CallBrief)}
    assert brief_fields == {
        "call_id",
        "number",
        "callee_name",
        "purpose",
        "task",
        "share",
        "opening",
        "max_seconds",
    }
    for name in ("place", "events", "hang_up", "take_over", "estimate_cost_won"):
        assert callable(getattr(TelephonyPort, name))
    assert issubclass(TelephonyError, Exception)


def test_ac27_9_call_event_shape_matches_spec() -> None:
    fields = {f.name: f.default for f in dataclasses.fields(CallEvent)}
    assert set(fields) == {
        "seq",
        "kind",
        "at",
        "speaker",
        "text",
        "disclosed",
        "needs_user_check",
        "end_reason",
        "outcome",
    }
    assert fields["disclosed"] == ()
    with pytest.raises(dataclasses.FrozenInstanceError):
        ev = CallEvent(seq=1, kind="line", at=NOON_KST)
        ev.seq = 2  # type: ignore[misc]


def test_ac27_4_active_statuses_and_enums_match_spec_3_2() -> None:
    assert {
        CallStatus.DIALING,
        CallStatus.IN_PROGRESS,
        CallStatus.TAKEN_OVER,
    } == ACTIVE_CALL_STATUSES
    assert {s.value for s in CallStatus} == {
        "REQUESTED",
        "DENIED",
        "BLOCKED",
        "DIALING",
        "IN_PROGRESS",
        "TAKEN_OVER",
        "ENDED",
    }
    assert {r.value for r in CallEndReason} == {
        "COMPLETED",
        "CALLEE_DECLINED_AI",
        "TIME_LIMIT",
        "HUNG_UP",
        "PLACE_FAILED",
        "DIAL_TIMEOUT",
        "POLICY_STOP",
        "DISABLED",
        "ADAPTER_ERROR",
    }
    assert {p.value for p in CallPurpose} == {"INQUIRY", "RESERVATION", "CONFIRMATION"}
    assert {m.value for m in CallMode} == {"PRACTICE"}


def test_ac27_4_policy_numbers_match_pol_60() -> None:
    assert call_rules.DAILY_CALL_LIMIT == 5
    assert call_rules.CALL_MAX_SECONDS == 300
    assert timedelta(minutes=30) == call_rules.CALL_APPROVAL_TTL
    assert timedelta(days=30) == call_rules.CALL_CONTENT_RETENTION


def test_ac27_3_all_result_codes_fit_activity_record() -> None:
    # 3.4: 결과 코드는 32자 이하(RESULT_CODE_MAX)
    codes = [
        "CALLING_DISABLED",
        "CALL_INVALID_INPUT",
        "CALL_INVALID_NUMBER",
        "CALL_EMERGENCY_NUMBER",
        "CALL_FORBIDDEN_PURPOSE",
        "CALL_IN_PROGRESS",
        "CALL_DAILY_LIMIT",
        "CALL_OUTSIDE_HOURS",
    ]
    for c in codes:
        assert len(c) <= 32
    err = CallRejectedError("CALL_DAILY_LIMIT", MSG["CALL_DAILY_LIMIT"])
    assert err.tool_code == "CALL_DAILY_LIMIT" and err.message == MSG["CALL_DAILY_LIMIT"]
