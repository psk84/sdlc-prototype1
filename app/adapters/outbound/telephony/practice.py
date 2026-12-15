"""연습 통화 어댑터 (KAN-56 spec 7.2, POL-65). 실제 전화망에 닿지 않고 LLM도 부르지 않는다.

9c: 비용 어림(늘 0원)과 끊기·이어받기(아무것도 안 함). 걸기·각본은 다음 커밋·PR(10a)에서 더한다.
테스트는 `calls`로 포트 호출을 본다(예: `[("place", call_id), ("hang_up", ref)]`, spec 16.2).
"""

from __future__ import annotations

from datetime import datetime

from app.application.ports import CallBrief, CallEvent


class PracticeTelephony:
    mode = "PRACTICE"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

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
