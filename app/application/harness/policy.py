"""도구 정책 판단 (KAN-23 spec 5.2, POL-37, DH-2).

도구마다 판단(허용 / 거절 / 묻기)을 판단표에서 찾는다. 등록 안 된 도구와 표에 없는 도구는
거절한다(새 도구는 표에 넣어야 쓸 수 있다). "묻기"는 승인 기능(H-2)이 생길 때까지 쓰지 않는다.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.application.harness.loop import ToolContext
from app.application.harness.registry import Decision, ToolDefinition

DECISIONS: dict[str, Decision] = {
    "list_todos": Decision.ALLOW,  # READ
    "add_todo": Decision.ALLOW,  # WRITE
    "complete_todo": Decision.ALLOW,  # WRITE
    "update_todo": Decision.ALLOW,  # WRITE
    "delete_todo": Decision.ALLOW,  # IRREVERSIBLE (DH-2: 묻기는 H-2와 함께 다시 정한다)
    "get_briefing": Decision.ALLOW,  # READ (KAN-28)
    "list_upcoming": Decision.ALLOW,  # READ (KAN-28)
}


class PolicyGate:
    def __init__(self, decisions: Mapping[str, Decision] | None = None) -> None:
        self._decisions = dict(DECISIONS if decisions is None else decisions)

    def decide(self, definition: ToolDefinition | None, ctx: ToolContext) -> Decision:
        if definition is None:
            return Decision.DENY
        return self._decisions.get(definition.name, Decision.DENY)
