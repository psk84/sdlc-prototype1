"""도구 정의와 레지스트리, 레지스트리 실행기 (KAN-23 spec 5.1·5.4, KAN-36 spec 4.1·4.3, POL-37·42).

도구마다 이름·설명·입력 스키마·위험 등급·실행기를 한 곳(`ToolDefinition`)에 둔다.
`RegistryExecutor`가 루프의 도구 실행기다(spec 4.3 `ToolExecutor`). "묻기"면 실행하지 않고
승인 요청 초안을 모은다. 승인 상태를 바꾸는 코드는 여기에 없다(`ApprovalService.decide`뿐).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from app.application.call_rules import CALL_APPROVAL_TTL
from app.application.call_service import CallCard
from app.application.harness.activity import (
    RESULT_APPROVAL_LIMIT,
    RESULT_APPROVAL_PENDING,
    ActivityRecorder,
)
from app.application.harness.approvals import (
    DEFAULT_PENDING_MAX,
    ApprovalDraft,
    input_too_long,
)
from app.application.harness.loop import ToolContext
from app.application.harness.staging import OpGroup
from app.application.ids import new_id
from app.application.ports import Clock, ProgressPhase, ToolCall, ToolSpec
from app.application.todo_service import TodoValidationError
from app.domain.errors import CallRejectedError, TodoNotFoundError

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
    GRANTED = "GRANTED"  # "이 대화 동안 허용"으로 묻지 않고 실행 (KAN-36 spec 4.2 순서 4)
    APPROVED = "APPROVED"  # 승인 API로 허용해서 실행. 판단표는 내지 않는다 (spec 4.5)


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
    external_content: bool = False  # 결과가 외부 자료인가 (POL-45, Q-21)
    # 묻기일 때 실행 대신 입력을 검증하고 대상을 찾는다. 결과는 {"todo": {...}},
    # {"call": CallCard}(통화, KAN-56 spec 4.3) 또는 오류.
    preview: Callable[[ToolContext, dict[str, Any]], ToolResult] | None = None
    # 사용자 없는 턴이면 거절하고, "이 대화 동안 허용"을 쓰지 않는다 (KAN-56 spec 4.2, POL-55)
    user_turn_only: bool = False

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

APPROVAL_LIMIT: ToolResult = {
    "error": RESULT_APPROVAL_LIMIT,
    "message": (
        "승인을 기다리는 요청이 너무 많아 지금은 할 수 없어요. "
        "먼저 승인 영역의 요청을 처리해 주세요."
    ),
}
APPROVAL_REQUIRED_MESSAGE = (
    "사용자 승인이 있어야 실행돼요. 사용자에게 화면의 승인 영역에서 결정해 달라고 알려 주세요. "
    "승인했다고 말하지 마세요."
)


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
        pending_max: int = DEFAULT_PENDING_MAX,
    ) -> None:
        self.registry = registry
        self.gate = gate
        self.recorder = recorder
        self.clock = clock
        self.cap_default = cap_default
        self.pending_max = pending_max

    def specs(self) -> list[ToolSpec]:
        return self.registry.specs()

    def execute(self, call: ToolCall, ctx: ToolContext) -> str:
        definition = self.registry.get(call.name)
        decision = self.gate.decide(definition, ctx)
        if ctx.progress is not None and definition is not None and decision is not Decision.DENY:
            ctx.progress.status(_phase(definition, decision))  # 도구마다 한 번 (KAN-50 spec 5.3)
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
        args = call.arguments if isinstance(call.arguments, dict) else {}
        if definition is None:
            result = UNKNOWN_TOOL  # 기존 코드 유지 (SQ-3, W-6)
        elif decision is Decision.DENY:
            result = TOOL_DENIED
        elif decision is Decision.ASK:
            result, todo = self._ask(definition, args, ctx, record)
            if record is not None:
                self._record_ask(record, result, todo)
            return _dumps(result)
        else:
            result, group, target = self._execute(definition, call.id, args, ctx)
            if definition.external_content:
                ctx.tainted = True  # POL-45: 이 뒤의 쓰기 도구는 묻는다
        if record is not None:
            self.recorder.result(record, result, target, group)
        return _dumps(result)

    def execute_approved(
        self, tool_name: str, tool_input: dict[str, Any], ctx: ToolContext
    ) -> tuple[ToolResult, OpGroup | None, str | None]:
        """사람이 허용한 승인 요청을 실행한다 (spec 4.5 2단계). 판단을 건너뛴다."""
        definition = self.registry.get(tool_name)
        if definition is None:
            return UNKNOWN_TOOL, None, None
        return self._execute(definition, None, tool_input, ctx)

    def _execute(
        self,
        definition: ToolDefinition,
        call_id: str | None,
        args: dict[str, Any],
        ctx: ToolContext,
    ) -> tuple[ToolResult, OpGroup, str | None]:
        group = ctx.uow.begin_group(call_id, definition.name)  # type: ignore[attr-defined]
        try:
            result = self._run(definition, args, ctx)
        finally:
            ctx.uow.end_group()  # type: ignore[attr-defined]
        result = cap_items(result, definition.result_cap or self.cap_default)
        target = definition.target_of(args, result) if definition.target_of else None
        return result, group, target

    def _record_ask(self, record: Any, result: ToolResult, todo: dict[str, Any] | None) -> None:
        if result.get("error"):
            if result["error"] == RESULT_APPROVAL_LIMIT:
                record.decision = Decision.DENY.value  # 대기가 차서 거절 (POL-43, spec 3.3)
            self.recorder.result(record, result)
            return
        target = todo.get("id") if todo else None
        self.recorder.result(record, {"todo": todo} if todo else {}, target)
        if result.get("kind") == "CALL":
            record.target_title = result.get("title")  # 상대 이름, 번호는 없다 (SQ-8)
        record.result_code = RESULT_APPROVAL_PENDING

    def _ask(
        self, definition: ToolDefinition, args: dict[str, Any], ctx: ToolContext, record: Any
    ) -> tuple[ToolResult, dict[str, Any] | None]:
        """묻기 (spec 4.3): 실행하지 않고 초안을 만든다. 결과와 대상 할 일을 돌려준다."""
        if ctx.pending_count + len(ctx.approvals) >= self.pending_max:
            return APPROVAL_LIMIT, None  # 1. 대기 상한 (POL-43)
        title: str | None = None
        target: str | None = None
        todo: dict[str, Any] | None = None
        card: CallCard | None = None
        if definition.preview is not None:
            found = self._run(definition, args, ctx, preview=True)
            if found.get("error"):
                return found, None  # W-8: 대상이 없으면 초안 없이 오류를 LLM에 준다
            if isinstance(found.get("call"), CallCard):
                card = found["call"]
                title = card.callee_name
            elif isinstance(found.get("todo"), dict):
                todo = found["todo"]
                target = todo.get("id") if isinstance(todo.get("id"), str) else None
                title = todo.get("title") if isinstance(todo.get("title"), str) else None
        # 통화는 번호를 승인 요청에 두지 않는다. 입력은 통화 id뿐 (KAN-56 spec 4.3, POL-62)
        tool_input = {"call_id": card.call_id} if card is not None else args
        if input_too_long(tool_input):
            return APPROVAL_LIMIT, None  # 3. 입력 JSON이 4000자를 넘으면 1번과 같은 거절 (W-1)
        draft = ApprovalDraft(
            id=new_id(),
            activity_id=record.id if record is not None else new_id(),
            tool_name=definition.name,
            tool_input=tool_input,
            target_todo_id=target,
            target_title=title,
            ttl=CALL_APPROVAL_TTL if card is not None else None,
            call=card,
        )
        ctx.approvals.append(draft)
        result = {
            "approval_required": True,
            "approval_id": draft.id,
            "title": title,
            "message": APPROVAL_REQUIRED_MESSAGE,
        }
        if card is not None:
            result["kind"] = "CALL"  # 번호는 넣지 않는다 (spec 4.3의 4)
        return result, todo

    @staticmethod
    def _run(
        definition: ToolDefinition, args: dict[str, Any], ctx: ToolContext, preview: bool = False
    ) -> ToolResult:
        """입력 오류만 결과로 바꾼다. 그 밖의 예외는 그대로 올린다(요청 실패)."""
        run = definition.preview if preview and definition.preview else definition.run
        try:
            return run(ctx, args)
        except TodoValidationError as exc:
            return {"error": exc.tool_code, "message": exc.message}
        except TodoNotFoundError as exc:
            return {"error": exc.code, "message": exc.message}
        except CallRejectedError as exc:  # HTTP 400이 아니라 도구 결과 (KAN-56 spec 4.3, 9a S-1)
            return {"error": exc.tool_code, "message": exc.message}


def _phase(definition: ToolDefinition, decision: Decision) -> ProgressPhase:
    """모르는 도구와 DENY는 부르지 않는다 (W-2). 이름·입력·결과는 넣지 않는다 (POL-49)."""
    if decision is Decision.ASK:
        return ProgressPhase.APPROVAL
    return ProgressPhase.READING if definition.risk is Risk.READ else ProgressPhase.WRITING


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
