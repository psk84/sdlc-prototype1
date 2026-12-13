"""도구 정의와 레지스트리, 레지스트리 실행기 (KAN-23 spec 5.1·5.4, POL-37, DH-2).

도구마다 이름·설명·입력 스키마·위험 등급·실행기를 한 곳(`ToolDefinition`)에 둔다.
`RegistryExecutor`가 루프의 도구 실행기다(spec 4.3 `ToolExecutor`).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from app.application.harness.activity import ActivityRecorder
from app.application.harness.loop import ToolContext
from app.application.harness.staging import OpGroup
from app.application.ports import Clock, ToolCall, ToolSpec
from app.application.todo_service import TodoValidationError
from app.domain.errors import TodoNotFoundError

if TYPE_CHECKING:
    from app.application.harness.policy import PolicyGate

__all__ = [
    "UNKNOWN_TOOL",
    "Decision",
    "RegistryExecutor",
    "Risk",
    "ToolContext",
    "ToolDefinition",
    "ToolRegistry",
]


class Risk(StrEnum):
    READ = "READ"
    WRITE = "WRITE"
    IRREVERSIBLE = "IRREVERSIBLE"


class Decision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    ASK = "ASK"


ToolResult = dict[str, Any]


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    risk: Risk
    # 입력 오류는 TodoValidationError·TodoNotFoundError로 내면 실행기가 {"error": 코드}로 바꾼다.
    run: Callable[[ToolContext, dict[str, Any]], ToolResult]
    result_cap: int | None = None  # 목록 결과의 "items" 최대 개수 (DH-7)
    target_of: Callable[[dict[str, Any], ToolResult], str | None] | None = None

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.input_schema)


class ToolRegistry:
    def __init__(self, definitions: Iterable[ToolDefinition]) -> None:
        self._by_name: dict[str, ToolDefinition] = {}
        for definition in definitions:
            if definition.name in self._by_name:
                raise ValueError(f"duplicate tool name: {definition.name}")
            self._by_name[definition.name] = definition

    def get(self, name: str) -> ToolDefinition | None:
        return self._by_name.get(name)

    def specs(self) -> list[ToolSpec]:
        """LLM에 넘길 목록, 등록 순서."""
        return [d.spec() for d in self._by_name.values()]


UNKNOWN_TOOL: ToolResult = {"error": "UNKNOWN_TOOL", "message": "알 수 없는 도구예요."}
TOOL_DENIED: ToolResult = {"error": "TOOL_DENIED", "message": "이 도구는 쓸 수 없어요."}
DEFAULT_RESULT_CAP = 50  # DH-7, 설정 TOOL_RESULT_CAP

TOOL_NEEDS_APPROVAL: ToolResult = {
    "error": "TOOL_NEEDS_APPROVAL",
    "message": "이 도구는 사용자 승인이 있어야 쓸 수 있어요.",
}


class RegistryExecutor:
    """레지스트리 조회 → 판단 → 기록(시도) → 묶음 시작 → 실행 → 묶음 끝 → 상한 → 기록(결과)
    → JSON (spec 5.4)."""

    def __init__(
        self,
        registry: ToolRegistry,
        gate: PolicyGate,
        recorder: ActivityRecorder,
        clock: Clock,
        cap_default: int = DEFAULT_RESULT_CAP,
    ) -> None:
        self.registry = registry
        self.gate = gate
        self.recorder = recorder
        self.clock = clock
        self.cap_default = cap_default

    def specs(self) -> list[ToolSpec]:
        return self.registry.specs()

    def execute(self, call: ToolCall, ctx: ToolContext) -> str:
        definition = self.registry.get(call.name)
        decision = self.gate.decide(definition, ctx)
        record = None
        if ctx.activity is not None:
            record = self.recorder.attempt(
                ctx.activity,
                ctx.user_id,
                ctx.conversation_id,
                call.name,
                definition,
                decision,
                self.clock.now(),
            )
        group: OpGroup | None = None
        target: str | None = None
        if definition is None:
            result = UNKNOWN_TOOL  # 기존 코드 유지 (SQ-3, W-6)
        elif decision is Decision.DENY:
            result = TOOL_DENIED
        elif decision is Decision.ASK:
            result = TOOL_NEEDS_APPROVAL  # 1차에는 쓰지 않는다. 실행하지 않는다
        else:
            args = call.arguments if isinstance(call.arguments, dict) else {}
            group = ctx.uow.begin_group(call.id, call.name)  # type: ignore[attr-defined]
            try:
                result = self._run(definition, args, ctx)
            finally:
                ctx.uow.end_group()  # type: ignore[attr-defined]
            result = cap_items(result, definition.result_cap or self.cap_default)
            if definition.target_of is not None:
                target = definition.target_of(args, result)
        if record is not None:
            self.recorder.result(record, result, target, group)
        return _dumps(result)

    @staticmethod
    def _run(definition: ToolDefinition, args: dict[str, Any], ctx: ToolContext) -> ToolResult:
        """입력 오류만 결과로 바꾼다. 그 밖의 예외는 그대로 올린다(요청 실패)."""
        try:
            return definition.run(ctx, args)
        except TodoValidationError as exc:
            return {"error": exc.tool_code, "message": exc.message}
        except TodoNotFoundError as exc:
            return {"error": exc.code, "message": exc.message}


def cap_items(result: ToolResult, cap: int) -> ToolResult:
    """목록 결과(`items`)를 앞 `cap`개로 자르고 `truncated`, `total`을 붙인다 (spec 5.1, DH-7).

    도구 코드는 전체를 돌려주고 상한은 여기서만 붙인다. 목록이 아닌 결과는 그대로 둔다.
    """
    items = result.get("items")
    if not isinstance(items, list):
        return result
    return {**result, "items": items[:cap], "truncated": len(items) > cap, "total": len(items)}


def _dumps(result: ToolResult) -> str:
    return json.dumps(result, ensure_ascii=False)
