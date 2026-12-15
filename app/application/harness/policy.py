"""도구 정책 판단 (KAN-23 spec 5.2, KAN-36 spec 4.2, POL-37·42·45, DH-2).

도구마다 기본 판단(허용 / 거절 / 묻기)을 판단표에서 찾고, 턴의 출처·오염·대화 범위 허용으로
바꾼다. 등록 안 된 도구와 표에 없는 도구는 거절한다(새 도구는 표에 넣어야 쓸 수 있다).
"""

from __future__ import annotations

from collections.abc import Mapping

from app.application.harness.loop import ToolContext, TurnOrigin
from app.application.harness.registry import Decision, Risk, ToolDefinition

DECISIONS: dict[str, Decision] = {
    "list_todos": Decision.ALLOW,  # READ
    "add_todo": Decision.ALLOW,  # WRITE
    "complete_todo": Decision.ALLOW,  # WRITE
    "update_todo": Decision.ALLOW,  # WRITE
    "delete_todo": Decision.ASK,  # IRREVERSIBLE (Q-15, KAN-36 spec 4.2)
    "get_briefing": Decision.ALLOW,  # READ (KAN-28)
    "list_upcoming": Decision.ALLOW,  # READ (KAN-28)
    "request_call": Decision.ASK,  # IRREVERSIBLE, 사용자 턴만 (KAN-56 spec 4.2, POL-55·56)
}

_WRITE_RISKS = (Risk.WRITE, Risk.IRREVERSIBLE)


class PolicyGate:
    def __init__(self, decisions: Mapping[str, Decision] | None = None) -> None:
        self._decisions = dict(DECISIONS if decisions is None else decisions)

    def decide(self, definition: ToolDefinition | None, ctx: ToolContext) -> Decision:
        """판단 2차 순서 1~5 (KAN-36 spec 4.2), 규칙 0은 1 다음 (KAN-56 spec 4.2)."""
        if definition is None or definition.name not in self._decisions:
            return Decision.DENY  # 1
        if definition.user_turn_only and ctx.origin is TurnOrigin.UNATTENDED:
            return Decision.DENY  # 0: 사용자가 직접 요청한 턴만 (POL-55). 승인 요청도 없다
        base = self._decisions[definition.name]
        writes = definition.risk in _WRITE_RISKS
        if base is not Decision.DENY and writes and ctx.origin is TurnOrigin.UNATTENDED:
            return Decision.ASK  # 2
        if base is Decision.ALLOW and writes and ctx.tainted:
            return Decision.ASK  # 3
        if (
            base is Decision.ASK
            and not definition.user_turn_only  # 통화는 늘 묻는다 (KAN-56 spec 4.2)
            and definition.name in ctx.grants
            and ctx.origin is TurnOrigin.USER
            and not ctx.tainted
        ):
            return Decision.GRANTED  # 4 (W-5, W-6)
        return base  # 5
