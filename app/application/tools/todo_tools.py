"""할 일 도구 7개 (KAN-4 spec 6.2·6.3, KAN-13 spec 4.3, KAN-28 spec 4장, KAN-23 spec 5.1·5.2).

도구마다 이름·설명·입력 스키마·위험 등급·실행기를 `ToolDefinition` 하나로 둔다.
실행기는 `TodoService`·`BriefingService`를 `ctx.uow`(루프에서는 StagedUnitOfWork)로 부른다.
"""

from __future__ import annotations

from typing import Any

from app.application.briefing_service import Briefing, BriefingGroup, BriefingService
from app.application.harness.registry import (
    DEFAULT_RESULT_CAP,
    Risk,
    ToolContext,
    ToolDefinition,
    ToolResult,
)
from app.application.time_utils import KST
from app.application.todo_service import UNSET, TodoService, parse_status
from app.domain.models import Repeat, Todo

_NO_INPUT: dict[str, Any] = {"type": "object", "properties": {}}
# 반복 규칙 입력 스키마 (KAN-28 spec 4.4). 검사는 domain/repeat.parse_repeat이 한다.
_REPEAT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["DAILY", "WEEKLY"]},
        "weekdays": {
            "type": "array",
            "items": {"type": "string", "enum": ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]},
            "uniqueItems": True,
            "maxItems": 7,
        },
    },
    "required": ["kind"],
}

# 알림 인자 (KAN-47 spec 4.1). 검사는 reminder_rules가 한다(레지스트리는 스키마를 검사하지 않는다).
_REMIND_AT_TEXT = "한국 시간이면 2026-12-15T09:00:00+09:00처럼 +09:00을 붙인다"
_REMIND_IN_SCHEMA: dict[str, Any] = {
    "type": "integer",
    "minimum": 1,
    "maximum": 525600,
    "description": (
        "지금부터 몇 분 뒤에 알릴지. '30분 뒤'처럼 말하면 이것을 쓴다. remind_at과 함께 쓰지 않는다"
    ),
}
_REMINDER_TEXT = " 알림 시각을 정하거나 끌 수 있다."

_TODO_ID_INPUT: dict[str, Any] = {
    "type": "object",
    "properties": {"todo_id": {"type": "string", "description": "할 일 id"}},
    "required": ["todo_id"],
}


def repeat_to_dict(repeat: Repeat | None) -> dict[str, Any] | None:
    """`{"kind": "WEEKLY", "weekdays": ["MON", "THU"]}`. DAILY는 빈 요일 목록 (spec 4.1)."""
    if repeat is None:
        return None
    return {"kind": repeat.kind.value, "weekdays": [d.value for d in repeat.weekdays]}


def todo_to_dict(todo: Todo) -> dict[str, Any]:
    return {
        "id": todo.id,
        "title": todo.title,
        "status": todo.status.value,
        "due_date": todo.due_date.isoformat() if todo.due_date else None,
        "created_at": todo.created_at.isoformat(),
        "completed_at": todo.completed_at.isoformat() if todo.completed_at else None,
        "repeat": repeat_to_dict(todo.repeat),
        # 알림 (KAN-47 spec 4.2): 한국 시간 ISO. 대화 id·보낸 시각은 넣지 않는다
        "remind_at": todo.remind_at.astimezone(KST).isoformat() if todo.remind_at else None,
        "reminder_state": todo.reminder_state.value if todo.reminder_state else None,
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


def _result_todo_id(_args: dict[str, Any], result: ToolResult) -> str | None:
    """대상 할 일 id: 실행 결과의 할 일(지운 할 일은 지우기 전 값)."""
    todo = result.get("todo") or result.get("deleted")
    return todo.get("id") if isinstance(todo, dict) else None


def definitions(
    todos: TodoService,
    briefing: BriefingService | None = None,
    result_cap: int = DEFAULT_RESULT_CAP,
) -> list[ToolDefinition]:
    """레지스트리에 등록할 도구. 순서가 LLM에 넘기는 순서다.

    목록 도구(`list_todos`, `list_upcoming`)의 결과 상한은 `result_cap`(설정 TOOL_RESULT_CAP)이고,
    레지스트리 실행기가 자르고 `truncated`, `total`을 붙인다(DH-7). 도구는 전체를 돌려준다.
    """
    briefing = briefing or BriefingService(todos.clock)

    def add_todo(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        todo = todos.add(
            ctx.uow,
            ctx.user_id,
            args.get("title"),
            args.get("due_date"),
            args.get("repeat"),
            remind_at=args.get("remind_at"),
            remind_in_minutes=args.get("remind_in_minutes"),
            reminder_conversation_id=ctx.conversation_id,
        )
        return {"todo": todo_to_dict(todo)}

    def list_todos(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        items = todos.list(ctx.uow, ctx.user_id, parse_status(args.get("status")))
        return {"items": [todo_to_dict(t) for t in items]}

    def complete_todo(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        done = todos.complete(ctx.uow, ctx.user_id, args.get("todo_id"))
        # 반복 할 일이면 이번에 생긴 다음 회차, 아니면 null (spec 4.4)
        return {
            "todo": todo_to_dict(done.todo),
            "next": todo_to_dict(done.next) if done.next is not None else None,
        }

    def update_todo(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        # 키가 있으면 값이 null이어도 넘긴다
        # (due_date: null = 기한 지우기, repeat: null = 반복 끄기, remind_at: null = 알림 끄기).
        # remind_in_minutes: null은 보내지 않은 것으로 본다(서비스가 거른다).
        todo = todos.update(
            ctx.uow,
            ctx.user_id,
            args.get("todo_id"),
            title=args.get("title", UNSET),
            due_date=args.get("due_date", UNSET),
            repeat=args.get("repeat", UNSET),
            remind_at=args.get("remind_at", UNSET),
            remind_in_minutes=args.get("remind_in_minutes", UNSET),
            reminder_conversation_id=ctx.conversation_id,
        )
        return {"todo": todo_to_dict(todo)}

    def delete_todo(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        return {"deleted": todo_to_dict(todos.delete(ctx.uow, ctx.user_id, args.get("todo_id")))}

    def preview_delete_todo(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        # 묻기일 때 지우지 않고 대상을 찾는다. 없으면 TODO_NOT_FOUND (KAN-36 spec 4.1, W-8)
        return {"todo": todo_to_dict(todos.get(ctx.uow, ctx.user_id, args.get("todo_id")))}

    def get_briefing(ctx: ToolContext, _args: dict[str, Any]) -> ToolResult:
        # 오늘은 시스템 프롬프트와 같은 준비 단계 날짜(ctx.today)다 (KAN-28 리뷰 R-2).
        return briefing_to_dict(briefing.briefing(ctx.uow, ctx.user_id, ctx.today))

    def list_upcoming(ctx: ToolContext, _args: dict[str, Any]) -> ToolResult:
        upcoming = briefing.upcoming(ctx.uow, ctx.user_id, ctx.today)
        return {
            "today": upcoming.today.isoformat(),
            "until": upcoming.until.isoformat(),
            "items": [todo_to_dict(t) for t in upcoming.items],
        }

    return [
        ToolDefinition(
            name="add_todo",
            description=(
                "사용자의 할 일을 하나 추가한다. 되풀이되는 일이면 repeat를 넣는다. "
                "반복 할 일은 마감일이 없으면 규칙에 맞는 가장 가까운 날로 정해진다."
                + _REMINDER_TEXT
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "할 일 제목 (1~200자)"},
                    "due_date": {
                        "type": "string",
                        "description": "마감일, YYYY-MM-DD. 없으면 생략",
                    },
                    "repeat": {
                        **_REPEAT_SCHEMA,
                        "description": "반복 규칙. 매일은 DAILY, 매주 요일은 WEEKLY와 weekdays",
                    },
                    "remind_at": {
                        "type": "string",
                        "description": f"알림 시각. {_REMIND_AT_TEXT}. 없으면 생략",
                    },
                    "remind_in_minutes": _REMIND_IN_SCHEMA,
                },
                "required": ["title"],
            },
            risk=Risk.WRITE,
            run=add_todo,
            target_of=_result_todo_id,
        ),
        ToolDefinition(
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
            risk=Risk.READ,
            run=list_todos,
            result_cap=result_cap,
        ),
        ToolDefinition(
            name="complete_todo",
            description=(
                "할 일 하나를 완료로 바꾼다. 이미 완료면 그대로 둔다. "
                "반복 할 일이면 다음 회차가 생긴다."
            ),
            input_schema=_TODO_ID_INPUT,
            risk=Risk.WRITE,
            run=complete_todo,
            target_of=_result_todo_id,
        ),
        ToolDefinition(
            name="update_todo",
            description=(
                "할 일의 제목, 마감일, 반복을 바꾼다. 바꿀 것만 넣는다. "
                "마감일을 없애려면 due_date에 null을 넣는다. "
                "반복을 그만하려면 repeat에 null을 넣는다. 완료 처리는 complete_todo로 한다."
                + _REMINDER_TEXT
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
                    "repeat": {
                        "anyOf": [_REPEAT_SCHEMA, {"type": "null"}],
                        "description": "새 반복 규칙. 반복을 그만하려면 null",
                    },
                    "remind_at": {
                        "type": ["string", "null"],
                        "description": "새 알림 시각(형식은 위와 같음). 알림을 끄려면 null",
                    },
                    "remind_in_minutes": _REMIND_IN_SCHEMA,
                },
                "required": ["todo_id"],
            },
            risk=Risk.WRITE,
            run=update_todo,
            target_of=_result_todo_id,
        ),
        ToolDefinition(
            name="delete_todo",
            description=(
                "할 일 하나를 영구히 지운다. 사용자가 그 할 일을 지우라고 분명히 말했을 때만 쓴다."
            ),
            input_schema=_TODO_ID_INPUT,
            risk=Risk.IRREVERSIBLE,
            run=delete_todo,
            target_of=_result_todo_id,
            preview=preview_delete_todo,
        ),
        ToolDefinition(
            name="get_briefing",
            description=(
                "오늘(한국 시간) 할 일 브리핑을 돌려준다. 기한 지남, 오늘 마감, 남은 일로 "
                "나눈다. 사용자가 오늘 할 일이나 급한 일을 물을 때 쓴다."
            ),
            input_schema=_NO_INPUT,
            risk=Risk.READ,
            run=get_briefing,
        ),
        ToolDefinition(
            name="list_upcoming",
            description=(
                "기한이 지났거나 오늘부터 7일 안(오늘 포함)에 마감인 열린 할 일을 기한 순으로 "
                "돌려준다. 이번 주 마감, 다가오는 일을 물을 때 쓴다."
            ),
            input_schema=_NO_INPUT,
            risk=Risk.READ,
            run=list_upcoming,
            result_cap=result_cap,
        ),
    ]
