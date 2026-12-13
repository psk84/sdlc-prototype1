"""시계 어댑터. 테스트는 FixedClock(벽시계)과 VirtualMonotonic(마감용 시계)으로 시간을 고정한다."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    def __init__(self, at: datetime) -> None:
        if at.tzinfo is None:
            raise ValueError("FixedClock needs a tz-aware datetime")
        self._at = at

    def now(self) -> datetime:
        return self._at

    def set(self, at: datetime) -> None:
        self._at = at

    def advance(self, **kwargs: float) -> None:
        self._at = self._at + timedelta(**kwargs)


class VirtualMonotonic:
    """가상 단조 시계 (테스트 하네스). 실제로 기다리지 않고 advance()로만 흐른다.

    ChatService의 마감 계산(spec 5장)과 FakeLlm의 지연을 같은 시계로 묶어,
    여러 LLM 호출에 걸친 총 마감을 sleep 없이 재현한다.
    """

    def __init__(self, start: float = 1000.0) -> None:
        self._t = start

    def __call__(self) -> float:
        return self._t

    def advance(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("monotonic time cannot go back")
        self._t += seconds
