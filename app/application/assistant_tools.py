"""LLM에 주는 도구 3개와 실행기 (spec 6.2, 6.3)."""

from __future__ import annotations

import json
from typing import Any

from app.application.ports import ToolCall, ToolSpec, UnitOfWork
from app.application.todo_service import TodoService, TodoValidationError, parse_status
from app.domain.errors import TodoNotFoundError
from app.domain.models import Todo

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
]


def todo_to_dict(todo: Todo) -> dict[str, Any]:
    return {
        "id": todo.id,
        "title": todo.title,
        "status": todo.status.value,
        "due_date": todo.due_date.isoformat() if todo.due_date else None,
        "created_at": todo.created_at.isoformat(),
        "completed_at": todo.completed_at.isoformat() if todo.completed_at else None,
    }


class AssistantTools:
    def __init__(self, todo_service: TodoService) -> None:
        self._todos = todo_service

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
            else:
                result = {"error": "UNKNOWN_TOOL", "message": "알 수 없는 도구예요."}
        except TodoValidationError as exc:
            result = {"error": exc.tool_code, "message": exc.message}
        except TodoNotFoundError as exc:
            result = {"error": exc.code, "message": exc.message}
        return json.dumps(result, ensure_ascii=False)
