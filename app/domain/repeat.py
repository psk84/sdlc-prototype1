"""반복 규칙 검사와 맞는 날 계산 (KAN-28 spec 3.2, POL-33, POL-34). 표준 라이브러리만 쓴다."""

from __future__ import annotations

from datetime import date, timedelta

from app.domain.models import Repeat, RepeatKind, Weekday

_ORDER = list(Weekday)  # 인덱스 + 1 = date.isoweekday()
_LABELS = {
    Weekday.MON: "월",
    Weekday.TUE: "화",
    Weekday.WED: "수",
    Weekday.THU: "목",
    Weekday.FRI: "금",
    Weekday.SAT: "토",
    Weekday.SUN: "일",
}


class RepeatError(ValueError):
    """틀린 반복 규칙 (spec 3.2). 서비스가 INVALID_REPEAT로 바꾼다."""


def _weekday(value: object) -> Weekday:
    if not isinstance(value, str) or value not in Weekday.__members__:
        raise RepeatError(f"unknown weekday: {value!r}")
    return Weekday(value)


def parse_repeat(value: object) -> Repeat | None:
    """도구 인자 `{"kind": ..., "weekdays": [...]}`를 규칙으로. None → None, 틀리면 RepeatError.

    대소문자는 그대로 비교한다(소문자는 틀린 규칙). 모르는 키는 무시한다.
    """
    if value is None:
        return None
    if not isinstance(value, dict):
        raise RepeatError("repeat must be an object")
    kind = value.get("kind")
    if not isinstance(kind, str) or kind not in RepeatKind.__members__:
        raise RepeatError(f"unknown kind: {kind!r}")
    raw = value.get("weekdays")
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise RepeatError("weekdays must be a list")
    days = [_weekday(v) for v in raw]
    if len(set(days)) != len(days):
        raise RepeatError("duplicate weekdays")
    if kind == RepeatKind.DAILY:
        if days:
            raise RepeatError("DAILY takes no weekdays")
        return Repeat(RepeatKind.DAILY)
    if not 1 <= len(days) <= 7:
        raise RepeatError("WEEKLY needs 1 to 7 weekdays")
    return Repeat(RepeatKind.WEEKLY, tuple(sorted(days, key=_ORDER.index)))


def matches(repeat: Repeat, day: date) -> bool:
    if repeat.kind is RepeatKind.DAILY:
        return True
    return _ORDER[day.isoweekday() - 1] in repeat.weekdays


def first_on_or_after(repeat: Repeat, day: date) -> date:
    """day를 포함해 처음 맞는 날. 규칙이 맞으면 7일 안에 반드시 있다."""
    for offset in range(7):
        candidate = day + timedelta(days=offset)
        if matches(repeat, candidate):
            return candidate
    raise RepeatError("repeat matches no day")  # parse_repeat을 거친 규칙에는 생기지 않는다


def next_due(repeat: Repeat, completed_due: date, today: date) -> date:
    """다음 회차 기한 (POL-34).

    완료한 회차 기한보다 뒤인 첫 맞는 날. 그 날이 오늘보다 이르면 오늘 이후(포함) 첫 맞는 날.
    """
    candidate = first_on_or_after(repeat, completed_due + timedelta(days=1))
    if candidate < today:
        return first_on_or_after(repeat, today)
    return candidate


def label(repeat: Repeat) -> str:
    """ "매일", "매주 월·목" (화면 표시와 같은 문자열, spec 6.3)."""
    if repeat.kind is RepeatKind.DAILY:
        return "매일"
    return "매주 " + "·".join(_LABELS[d] for d in repeat.weekdays)


def to_dict(repeat: Repeat | None) -> dict[str, object] | None:
    """도구 결과·API 응답 형식 `{"kind", "weekdays"}` (spec 4.1, 5장). DAILY면 weekdays는 []."""
    if repeat is None:
        return None
    return {"kind": repeat.kind.value, "weekdays": [d.value for d in repeat.weekdays]}


def to_storage(repeat: Repeat | None) -> str | None:
    """저장 형식 (spec 7장): None, "DAILY", "WEEKLY:MON,THU"."""
    if repeat is None:
        return None
    if repeat.kind is RepeatKind.DAILY:
        return "DAILY"
    return "WEEKLY:" + ",".join(d.value for d in repeat.weekdays)


def from_storage(value: str | None) -> Repeat | None:
    """저장 값을 규칙으로. 알 수 없는 값은 ValueError(데이터 오류)."""
    if value is None:
        return None
    if value == "DAILY":
        return Repeat(RepeatKind.DAILY)
    kind, sep, days = value.partition(":")
    if kind != "WEEKLY" or not sep or not days:
        raise ValueError(f"unknown repeat_rule: {value!r}")
    try:
        repeat = parse_repeat({"kind": "WEEKLY", "weekdays": days.split(",")})
    except RepeatError as exc:
        raise ValueError(f"unknown repeat_rule: {value!r}") from exc
    if repeat is None or to_storage(repeat) != value:
        raise ValueError(f"unknown repeat_rule: {value!r}")
    return repeat
