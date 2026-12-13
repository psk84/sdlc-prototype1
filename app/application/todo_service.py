"""할 일 추가, 조회, 완료 (KAN-7, KAN-8), 수정·삭제 (KAN-13)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date

from app.application.ids import new_id
from app.application.ports import Clock, UnitOfWork
from app.domain.errors import InvalidRequestError, TodoNotFoundError
from app.domain.models import TODO_TITLE_MAX, Todo, TodoStatus

# date.fromisoformat은 20261213, 2026-W50-1 같은 형식도 받으므로
# spec 6장의 YYYY-MM-DD만 먼저 거른다 (R-8).
_DUE_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# update()에서 "보내지 않음"과 "null을 보냄"을 구분한다 (KAN-13 spec 4.2).
UNSET: object = object()


class TodoValidationError(InvalidRequestError):
    def __init__(self, tool_code: str, message: str) -> None:
        self.tool_code = tool_code
        super().__init__(message)


def parse_status(value: str | None) -> TodoStatus | None:
    if value is None:
        return None
    try:
        return TodoStatus(value)
    except ValueError as exc:
        raise TodoValidationError("INVALID_STATUS", "status는 OPEN 또는 DONE이에요.") from exc


def _parse_title(title: object) -> str:
    if not isinstance(title, str) or not title.strip():
        raise TodoValidationError("INVALID_TITLE", "할 일 제목이 비어 있어요.")
    clean = title.strip()
    if len(clean) > TODO_TITLE_MAX:
        raise TodoValidationError(
            "TITLE_TOO_LONG", f"할 일 제목은 {TODO_TITLE_MAX}자까지 쓸 수 있어요."
        )
    return clean


def _parse_due(due: object) -> date | None:
    if due is None:
        return None
    if not isinstance(due, str) or not _DUE_DATE_PATTERN.fullmatch(due):
        raise TodoValidationError("INVALID_DUE_DATE", "마감일은 YYYY-MM-DD 형식이어야 해요.")
    try:
        return date.fromisoformat(due)
    except ValueError as exc:
        raise TodoValidationError(
            "INVALID_DUE_DATE", "마감일은 YYYY-MM-DD 형식이어야 해요."
        ) from exc


class TodoService:
    """UnitOfWork 안에서 동작한다. 메시지 전송과 같은 트랜잭션을 쓰기 위해서다."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    @property
    def clock(self) -> Clock:
        return self._clock

    def add(self, uow: UnitOfWork, user_id: str, title: object, due_date: object) -> Todo:
        todo = Todo(
            id=new_id(),
            user_id=user_id,
            title=_parse_title(title),
            status=TodoStatus.OPEN,
            due_date=_parse_due(due_date),
            created_at=self._clock.now(),
        )
        uow.todos.add(todo)
        return todo

    def list(self, uow: UnitOfWork, user_id: str, status: TodoStatus | None) -> Sequence[Todo]:
        return uow.todos.list(user_id, status)

    def complete(self, uow: UnitOfWork, user_id: str, todo_id: object) -> Todo:
        if not isinstance(todo_id, str):
            raise TodoNotFoundError()
        todo = uow.todos.get(todo_id, user_id)
        if todo is None:
            raise TodoNotFoundError()
        if todo.status is TodoStatus.DONE:
            return todo  # 멱등: completed_at을 바꾸지 않는다 (AC3-3)
        todo.status = TodoStatus.DONE
        todo.completed_at = self._clock.now()
        uow.todos.save(todo)
        return todo

    def update(
        self,
        uow: UnitOfWork,
        user_id: str,
        todo_id: object,
        title: object = UNSET,
        due_date: object = UNSET,
    ) -> Todo:
        """제목·기한만 바꾼다 (POL-25). 검증이 찾기보다 먼저다 (spec 4.2)."""
        if title is UNSET and due_date is UNSET:
            raise TodoValidationError("NO_CHANGES", "바꿀 내용이 없어요.")
        new_title = _parse_title(title) if title is not UNSET else None
        new_due = _parse_due(due_date) if due_date is not UNSET else None
        todo = self._find(uow, user_id, todo_id)
        if new_title is not None:
            todo.title = new_title
        if due_date is not UNSET:
            todo.due_date = new_due
        uow.todos.save(todo)
        return todo

    def delete(self, uow: UnitOfWork, user_id: str, todo_id: object) -> Todo:
        """영구 삭제하고 지우기 전 값을 돌려준다 (POL-26)."""
        todo = self._find(uow, user_id, todo_id)
        uow.todos.delete(todo.id, user_id)
        return todo

    def _find(self, uow: UnitOfWork, user_id: str, todo_id: object) -> Todo:
        if not isinstance(todo_id, str):
            raise TodoNotFoundError()
        todo = uow.todos.get(todo_id, user_id)
        if todo is None:
            raise TodoNotFoundError()
        return todo
