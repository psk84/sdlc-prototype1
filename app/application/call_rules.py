"""통화 요청 규칙 (KAN-56 spec 3.3~3.6, POL-57·59·60·64). 저장소·시계 없이 입력만 본다.

검사 순서(spec 3.4): 스위치 → 입력 모양 → 번호 정리·긴급번호 → 허용 번호 꼴 → 금지 용도 낱말
(여기까지 정적 검사, `check_static`) → 진행 중 통화 → 하루 5통 → 시간대(상태 검사, `check_state`).
첫 실패에서 멈추고 `CallRejectedError(tool_code)`를 올린다.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from app.application.time_utils import KST, kst_day_bounds_utc
from app.domain.errors import CallRejectedError
from app.domain.models import Call, CallPurpose, ShareItem

CALL_TOOL = "request_call"  # 이 도구의 승인 요청이 통화 승인(종류 CALL, spec 5.1)

# 정책 숫자 (POL-56·60·62). 바꾸려면 기획 변경
DAILY_CALL_LIMIT = 5
CALL_MAX_SECONDS = 300
CALL_HOURS = (time(9, 0), time(20, 0))  # 한국 시간 [09:00, 20:00)
CALL_APPROVAL_TTL = timedelta(minutes=30)
CALL_CONTENT_RETENTION = timedelta(days=30)
DIAL_TIMEOUT = timedelta(seconds=60)
# 입력 모양 (spec 4.1)
NUMBER_MAX, CALLEE_NAME_MAX, TASK_MAX, CALLER_NAME_MAX = 20, 50, 200, 20
SHARE_MAX, SHARE_LABEL_MAX, SHARE_VALUE_MAX = 5, 20, 100
EXPECTED_MINUTES_DEFAULT, EXPECTED_MINUTES_MAX = 3, 5

MESSAGES = {
    "CALLING_DISABLED": "지금은 통화 기능이 꺼져 있어 전화를 걸 수 없어요.",
    "CALL_INVALID_INPUT": "통화 요청에 필요한 내용이 빠졌거나 너무 길어요: {field}",
    "CALL_INVALID_NUMBER": "걸 수 없는 번호 형식이에요. 국내 일반 번호만 걸 수 있어요.",
    "CALL_EMERGENCY_NUMBER": "긴급·특수번호(112, 119 등)에는 비서가 전화를 걸 수 없어요. "
    "급한 일이면 직접 전화해 주세요.",
    "CALL_FORBIDDEN_PURPOSE": "이 통화는 비서가 걸 수 없는 용도예요({category}). 광고, 추심, "
    "사칭, 본인확인, 인증번호·송금·결제, 항의 통화는 걸지 않아요.",
    "CALL_IN_PROGRESS": "지금 진행 중인 통화가 있어요. 끝난 뒤에 다시 요청해 주세요.",
    "CALL_DAILY_LIMIT": "오늘 걸 수 있는 통화 5통을 모두 썼어요. 내일 다시 요청해 주세요.",
    "CALL_OUTSIDE_HOURS": "통화는 한국 시간 오전 9시부터 오후 8시 전까지만 걸 수 있어요.",
}

# 허용 번호 꼴 (spec 3.3 표). 정리 뒤라 숫자만 남아 있다
NUMBER_PATTERNS = {
    "mobile": re.compile(r"010[0-9]{8}"),
    "seoul": re.compile(r"02[0-9]{7,8}"),
    "regional": re.compile(r"0(3[1-3]|4[1-4]|5[1-5]|6[1-4])[0-9]{7,8}"),
    "internet": re.compile(r"070[0-9]{8}"),
    "representative": re.compile(r"1[568][0-9]{6}"),
}
_STRIP = re.compile(r"[\s\-().]")

# 금지 용도 낱말 (spec 3.6, 보조 검사). 분류 순서대로 찾는다
FORBIDDEN: dict[str, tuple[str, ...]] = {
    "광고·영업·설문": ("광고", "홍보", "판촉", "영업", "가입권유", "설문"),
    "채권 추심": ("추심", "빚독촉", "독촉", "돈갚"),
    "사칭": ("사칭", "인척", "행세", "본인이라고"),
    "본인확인 업무": ("본인확인", "본인인증"),
    "인증번호·송금·결제": ("인증번호", "otp", "보안카드", "비밀번호", "송금", "이체", "계좌")
    + ("카드번호", "결제"),
    "항의·협박": ("협박", "항의", "욕설", "고소", "보복"),
}


def reject(code: str, **fmt: str) -> CallRejectedError:
    return CallRejectedError(code, MESSAGES[code].format(**fmt))


@dataclass(frozen=True)
class CallRequest:
    """입력 모양을 통과한 통화 요청 (spec 4.1). 모르는 키는 버렸다. 번호는 정리 전."""

    phone_number: str
    callee_name: str
    purpose: CallPurpose
    task: str
    share: tuple[ShareItem, ...] = ()
    caller_name: str | None = None
    expected_minutes: int = EXPECTED_MINUTES_DEFAULT


def _text(args: Mapping[str, object], key: str, low: int, high: int, field: str = "") -> str:
    value = args.get(key)
    if not isinstance(value, str) or not low <= len(value.strip()) <= high:
        raise reject("CALL_INVALID_INPUT", field=field or key)
    return value.strip()


def _share(value: object) -> tuple[ShareItem, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or len(value) > SHARE_MAX:
        raise reject("CALL_INVALID_INPUT", field="share")
    items: list[ShareItem] = []
    for item in value:
        if not isinstance(item, dict):
            raise reject("CALL_INVALID_INPUT", field="share")
        label = _text(item, "label", 1, SHARE_LABEL_MAX, "share")
        if any(i.label == label for i in items):  # label 겹치면 안 됨
            raise reject("CALL_INVALID_INPUT", field="share")
        items.append(ShareItem(label, _text(item, "value", 1, SHARE_VALUE_MAX, "share")))
    return tuple(items)


def _caller_name(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value.strip()) > CALLER_NAME_MAX:
        raise reject("CALL_INVALID_INPUT", field="caller_name")
    name = value.strip()
    if any(ch.isdigit() for ch in unicodedata.normalize("NFKC", name)):  # W-6
        raise reject("CALL_INVALID_INPUT", field="caller_name")
    return name or None


def parse_request(args: Mapping[str, object]) -> CallRequest:
    """spec 3.4 순서 2 (입력 모양). 칸은 도구 스키마 순서대로 본다."""
    phone = _text(args, "phone_number", 1, NUMBER_MAX)
    callee = _text(args, "callee_name", 1, CALLEE_NAME_MAX)
    purpose = args.get("purpose")
    if not isinstance(purpose, str) or purpose not in {p.value for p in CallPurpose}:
        raise reject("CALL_INVALID_INPUT", field="purpose")
    task = _text(args, "task", 1, TASK_MAX)
    share = _share(args.get("share"))
    caller = _caller_name(args.get("caller_name"))
    minutes = args.get("expected_minutes", EXPECTED_MINUTES_DEFAULT)
    if minutes is None:
        minutes = EXPECTED_MINUTES_DEFAULT
    if (
        isinstance(minutes, bool)
        or not isinstance(minutes, int)
        or not 1 <= minutes <= EXPECTED_MINUTES_MAX
    ):
        raise reject("CALL_INVALID_INPUT", field="expected_minutes")
    return CallRequest(phone, callee, CallPurpose(purpose), task, share, caller, minutes)


def normalize_number(raw: str) -> str:
    """spec 3.3의 1~3: 정리한 숫자 문자열. 긴급·특수번호는 허용 꼴보다 먼저 막는다."""
    number = _STRIP.sub("", raw)
    if number.startswith("+82"):
        number = "0" + number[3:]
    elif number.startswith("+"):
        raise reject("CALL_INVALID_NUMBER")
    if not re.fullmatch(r"[0-9]+", number):
        raise reject("CALL_INVALID_NUMBER")
    if len(number) == 3 or (len(number) == 4 and number.startswith("1")):
        raise reject("CALL_EMERGENCY_NUMBER")
    return number


def classify_number(number: str) -> str:
    """spec 3.3의 4: 허용 꼴 이름. 아니면 CALL_INVALID_NUMBER."""
    for kind, pattern in NUMBER_PATTERNS.items():
        if pattern.fullmatch(number):
            return kind
    raise reject("CALL_INVALID_NUMBER")


def format_number(number: str) -> str:
    """표시 형식: 010-1234-5678, 02-123-4567, 031-1234-5678, 1588-1234."""
    if NUMBER_PATTERNS["representative"].fullmatch(number):
        return f"{number[:4]}-{number[4:]}"
    head = 2 if number.startswith("02") else 3
    return f"{number[:head]}-{number[head:-4]}-{number[-4:]}"


_FILLERS = frozenset("\u115f\u1160\u3164\uffa0")  # 한글 채움 문자: 눈에 안 보이는 Lo


def _squash(text: str) -> str:
    # NFKD로 풀어 공백, 서식 문자(Cf), 구두점(P*)·기호(S*), 결합 문자(M*), 한글 채움 문자를 뺀 뒤
    # NFC로 다시 붙인다: "광-고"·"광\u0301고" → "광고" (R-1, S-2)
    kept = "".join(c for c in unicodedata.normalize("NFKD", text) if _kept(c))
    return unicodedata.normalize("NFC", kept).lower()


def _kept(c: str) -> bool:
    category = unicodedata.category(c)
    return not (c.isspace() or c in _FILLERS or category == "Cf" or category[0] in "PSM")


def forbidden_category(texts: list[str]) -> str | None:
    """금지 용도 분류(spec 3.6). NFKC·소문자 뒤 공백·서식 문자·구두점·기호를 빼고 찾는다."""
    joined = [_squash(t) for t in texts]
    for category, words in FORBIDDEN.items():
        if any(word in text for word in words for text in joined):
            return category
    return None


def _check_purpose(
    callee_name: str, task: str, share: tuple[ShareItem, ...], caller_name: str | None
) -> None:
    texts = [callee_name, task, *(t for s in share for t in (s.label, s.value))]
    if caller_name:  # H-1: 상대에게 말할 내 이름도 같은 검사
        texts.append(caller_name)
    if category := forbidden_category(texts):
        raise reject("CALL_FORBIDDEN_PURPOSE", category=category)


def check_static(args: Mapping[str, object], *, enabled: bool) -> tuple[CallRequest, str]:
    """spec 3.4 순서 1~5. 통과하면 (요청, 정리된 번호)."""
    if not enabled:
        raise reject("CALLING_DISABLED")
    request = parse_request(args)
    number = normalize_number(request.phone_number)
    classify_number(number)
    _check_purpose(request.callee_name, request.task, request.share, request.caller_name)
    return request, number


def check_saved(call: Call, *, enabled: bool) -> None:
    """승인 때(spec 6.1) 저장된 통화로 순서 1, 3~5를 다시 본다(2는 저장 때 맞음)."""
    if not enabled:
        raise reject("CALLING_DISABLED")
    classify_number(normalize_number(call.callee_number))
    _check_purpose(call.callee_name, call.task, call.share, call.caller_name)


def within_call_hours(now: datetime) -> bool:
    """한국 시간 09:00 이상 20:00 미만 (spec 11장: 20:00 정각은 막힘)."""
    start, end = CALL_HOURS
    return start <= now.astimezone(KST).time() < end


def call_day_bounds(now: datetime) -> tuple[datetime, datetime]:
    """하루 5통의 하루: 한국 시간 그날 00:00 ≤ placed_at < 다음 날 00:00 (UTC로)."""
    return kst_day_bounds_utc(now)


def check_state(*, has_active: bool, placed_today: int, now: datetime) -> None:
    """spec 3.4 순서 6~8 (저장소가 센 값과 지금 시각으로)."""
    if has_active:
        raise reject("CALL_IN_PROGRESS")
    if placed_today >= DAILY_CALL_LIMIT:
        raise reject("CALL_DAILY_LIMIT")
    if not within_call_hours(now):
        raise reject("CALL_OUTSIDE_HOURS")


def opening(caller_name: str | None) -> str:
    """첫 문장 (spec 3.5, POL-57, Q-38)."""
    name = (caller_name or "").strip()
    if name:
        return f"안녕하세요, {name} 님을 대신해 전화드린 AI 비서예요."
    return "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
