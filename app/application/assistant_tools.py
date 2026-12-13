"""LLM에 주는 도구 7개와 실행기 (KAN-4 spec 6.2·6.3, KAN-13 spec 4.3, KAN-28 spec 4장)."""

from __future__ import annotations

import json
from typing import Any

from app.application.briefing_service import Briefing, BriefingGroup, BriefingService
from app.application.harness.loop import ToolContext
from app.application.harness.staging import StagedUnitOfWork
from app.application.ports import ToolCall, ToolSpec, UnitOfWork
from app.application.todo_service import UNSET, TodoService, TodoValidationError, parse_status
from app.domain.errors import TodoNotFoundError
from app.domain.models import Todo

# 도구 결과 상한 (하네스 설계 DH-7). KAN-23 PR 2의 레지스트리가 붙이기 전까지
# list_upcoming 실행기에서 직접 자른다 (KAN-28 spec 4.3).
TOOL_RESULT_ITEMS_MAX = 50

_NO_INPUT: dict[str, Any] = {"type": "object", "properties": {}}

TOOL_SPECS: list[ToolSpec] = [
    ToolSpec(
        name="add_todo",
        description="사용자의 할 일을 하나 추가한다.",
        input_schema={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "할 일 제목 (1~200자)"},
                "due_date": {
                    "type": "string",
                    "description": "마감일, YYYY-MM-DD. 없으면 생략",
                },
            },
            "required": ["title"],
        },
    ),
    ToolSpec(
        name="list_todos",
        description="사용자의 할 일 목록을 만든 순서대로 돌려준다.",
        input_schema={
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["OPEN", "DONE"],
                    "description": "상태로 거르기. 없으면 전체",
                }
            },
        },
    ),
    ToolSpec(
        name="complete_todo",
        description="할 일 하나를 완료로 바꾼다. 이미 완료면 그대로 둔다.",
        input_schema={
            "type": "object",
            "properties": {"todo_id": {"type": "string", "description": "할 일 id"}},
            "required": ["todo_id"],
        },
    ),
    ToolSpec(
        name="update_todo",
        description=(
            "할 일의 제목이나 마감일을 바꾼다. 바꿀 것만 넣는다. "
            "마감일을 없애려면 due_date에 null을 넣는다. 완료 처리는 complete_todo로 한다."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "todo_id": {"type": "string", "description": "할 일 id"},
                "title": {"type": "string", "description": "새 제목 (1~200자)"},
                "due_date": {
                    "type": ["string", "null"],
                    "description": "새 마감일, YYYY-MM-DD. 없애려면 null",
                },
            },
            "required": ["todo_id"],
        },
    ),
    ToolSpec(
        name="delete_todo",
        description=(
            "할 일 하나를 영구히 지운다. 사용자가 그 할 일을 지우라고 분명히 말했을 때만 쓴다."
        ),
        input_schema={
            "type": "object",
            "properties": {"todo_id": {"type": "string", "description": "할 일 id"}},
            "required": ["todo_id"],
        },
    ),
    ToolSpec(
        name="get_briefing",
        description=(
            "오늘(한국 시간) 할 일 브리핑을 돌려준다. 기한 지남, 오늘 마감, 남은 일로 나눈다. "
            "사용자가 오늘 할 일이나 급한 일을 물을 때 쓴다."
        ),
        input_schema=_NO_INPUT,
    ),
    ToolSpec(
        name="list_upcoming",
        description=(
            "기한이 지났거나 오늘부터 7일 안(오늘 포함)에 마감인 열린 할 일을 기한 순으로 "
            "돌려준다. 이번 주 마감, 다가오는 일을 물을 때 쓴다."
        ),
        input_schema=_NO_INPUT,
    ),
]


def todo_to_dict(todo: Todo) -> dict[str, Any]:
    return {
        "id": todo.id,
        "title": todo.title,
        "status": todo.status.value,
        "due_date": todo.due_date.isoformat() if todo.due_date else None,
        "created_at": todo.created_at.isoformat(),
        "completed_at": todo.completed_at.isoformat() if todo.completed_at else None,
        "repeat": None,  # 반복 규칙은 KAN-28 PR 2에서 채운다 (spec 4.1)
    }


def _group_to_dict(group: BriefingGroup) -> dict[str, Any]:
    return {
        "count": group.count,
        "items": [todo_to_dict(t) for t in group.items],
        "more": group.more,
    }


def briefing_to_dict(briefing: Briefing) -> dict[str, Any]:
    return {
        "today": briefing.today.isoformat(),
        "overdue": _group_to_dict(briefing.overdue),
        "due_today": _group_to_dict(briefing.due_today),
        "rest": {"count": briefing.rest_count},
    }


class AssistantTools:
    def __init__(self, todo_service: TodoService, briefing: BriefingService | None = None) -> None:
        self._todos = todo_service
        self._briefing = briefing or BriefingService(todo_service.clock)

    def execute(self, uow: UnitOfWork, user_id: str, call: ToolCall) -> str:
        """도구 결과를 JSON 문자열로 돌려준다. 입력 오류는 예외가 아니라 {"error": 코드} 결과다."""
        args = call.arguments if isinstance(call.arguments, dict) else {}
        try:
            if call.name == "add_todo":
                todo = self._todos.add(uow, user_id, args.get("title"), args.get("due_date"))
                result: dict[str, Any] = {"todo": todo_to_dict(todo)}
            elif call.name == "list_todos":
                status = parse_status(args.get("status"))
                items = self._todos.list(uow, user_id, status)
                result = {"items": [todo_to_dict(t) for t in items]}
            elif call.name == "complete_todo":
                todo = self._todos.complete(uow, user_id, args.get("todo_id"))
                result = {"todo": todo_to_dict(todo)}
            elif call.name == "update_todo":
                # 키가 있으면 값이 null이어도 넘긴다 (due_date: null = 기한 지우기).
                todo = self._todos.update(
                    uow,
                    user_id,
                    args.get("todo_id"),
                    title=args.get("title", UNSET),
                    due_date=args.get("due_date", UNSET),
                )
                result = {"todo": todo_to_dict(todo)}
            elif call.name == "delete_todo":
                todo = self._todos.delete(uow, user_id, args.get("todo_id"))
                result = {"deleted": todo_to_dict(todo)}
            elif call.name == "get_briefing":
                result = briefing_to_dict(self._briefing.briefing(uow, user_id))
            elif call.name == "list_upcoming":
                upcoming = self._briefing.upcoming(uow, user_id)
                shown = upcoming.items[:TOOL_RESULT_ITEMS_MAX]
                result = {
                    "today": upcoming.today.isoformat(),
                    "until": upcoming.until.isoformat(),
                    "items": [todo_to_dict(t) for t in shown],
                    "truncated": len(shown) < len(upcoming.items),
                    "total": len(upcoming.items),
                }
            else:
                result = {"error": "UNKNOWN_TOOL", "message": "알 수 없는 도구예요."}
        except TodoValidationError as exc:
            result = {"error": exc.tool_code, "message": exc.message}
        except TodoNotFoundError as exc:
            result = {"error": exc.code, "message": exc.message}
        return json.dumps(result, ensure_ascii=False)


class AssistantToolsExecutor:
    """PR 1의 루프 실행기: `AssistantTools.execute`를 감싼다 (KAN-23 spec 4.3).

    PR 2에서 레지스트리 실행기(spec 5.4)로 바뀐다.
    """

    def __init__(self, tools: AssistantTools) -> None:
        self._tools = tools

    def specs(self) -> list[ToolSpec]:
        return TOOL_SPECS

    def execute(self, call: ToolCall, ctx: ToolContext) -> str:
        """도구 하나의 변경을 한 묶음으로 모은다 (spec 4.3)."""
        uow = ctx.uow
        assert isinstance(uow, StagedUnitOfWork)
        uow.begin_group(call.id, call.name)
        try:
            return self._tools.execute(uow, ctx.user_id, call)
        finally:
            uow.end_group()
