"""연습 통화 어댑터 (KAN-56 spec 7.2, POL-65). 실제 전화망에 닿지 않고 LLM도 부르지 않는다.

9c: 걸기 뼈대(각본 이름을 표식에 담음), 비용 어림(늘 0원), 끊기·이어받기(아무것도 안 함).
각본의 줄(`events`)은 10a에서 더한다.

테스트(spec 16.2): `queue("long_talk")`로 다음 `place`의 각본을 정하고(비면 용건으로 고름),
`place_should_fail(True)`로 걸기를 실패시키고, `calls`로 포트 호출을 본다
(예: `[("place", call_id), ("hang_up", ref)]`).
"""

from __future__ import annotations

import threading
from collections import deque
from datetime import datetime

from app.application.ports import CallBrief, CallEvent, TelephonyError

# 용건별 기본 각본 (spec 7.2 표). declines_ai·long_talk는 큐로만
DEFAULT_SCRIPTS = {
    "INQUIRY": "answer",
    "RESERVATION": "counter_offer",
    "CONFIRMATION": "asks_private",
}
SCRIPTS = frozenset({*DEFAULT_SCRIPTS.values(), "declines_ai", "long_talk"})


class PracticeTelephony:
    mode = "PRACTICE"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self._queue: deque[str] = deque()
        self._fail = False
        self._lock = threading.Lock()

    def queue(self, *scripts: str) -> None:
        unknown = [s for s in scripts if s not in SCRIPTS]
        if unknown:
            raise ValueError(f"모르는 각본: {unknown}")
        with self._lock:
            self._queue.extend(scripts)

    def place_should_fail(self, fail: bool = True) -> None:
        self._fail = fail

    def place(self, brief: CallBrief, now: datetime) -> str:
        """표식 `practice:{각본}:{call_id}`. 각본이 표식에 있어 어느 파드든 같은 각본을 읽는다."""
        with self._lock:
            self.calls.append(("place", brief.call_id))
            if self._fail:
                raise TelephonyError("practice place failed")
            script = self._queue.popleft() if self._queue else DEFAULT_SCRIPTS[brief.purpose]
        return f"practice:{script}:{brief.call_id}"

    def estimate_cost_won(self, minutes: int) -> int:
        return 0

    def events(
        self, ref: str, brief: CallBrief, started_at: datetime, after_seq: int, now: datetime
    ) -> list[CallEvent]:
        return []  # 각본은 10a

    def hang_up(self, ref: str, now: datetime) -> None:
        self.calls.append(("hang_up", ref))

    def take_over(self, ref: str, now: datetime) -> None:
        self.calls.append(("take_over", ref))
