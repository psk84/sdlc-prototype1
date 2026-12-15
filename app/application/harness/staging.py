"""도구 효과 모아 두기 (KAN-23 spec 4.3, DH-3).

루프 동안 도구가 바꾼 할 일은 DB에 쓰지 않고 변경 묶음으로 모아 둔다.
`TodoService`는 그대로 쓰고, 저장소만 `StagedTodos`로 바꿔 끼운다.
적용 트랜잭션(spec 4.4)이 묶음을 순서대로 DB에 반영한다.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.application.ports import TodoRepository, UnitOfWorkFactory
from app.domain.models import REMINDER_FIELDS, ReminderState, Todo, TodoStatus

# 적용할 때 쓰는 필드. 바뀐 것만 UpdateOp.fields에 담는다 (필드 단위 변경).
# 알림 칸 4개는 한 덩어리: 하나라도 바뀌면 넷 모두 담는다 (KAN-47 spec 4.5 규칙 1).
UPDATABLE_FIELDS = ("title", "due_date", "status", "completed_at", "repeat", *REMINDER_FIELDS)


@dataclass
class AddOp:
    todo: Todo
    # 같은 도구 호출에서 먼저 바꾼 DB 할 일. 적용할 때 하나라도 없으면 이 추가도 건너뛴다
    # (반복 할 일의 다음 회차는 완료한 회차가 있어야 생긴다, KAN-28 spec 4.5).
    requires: tuple[tuple[str, str], ...] = ()


@dataclass
class UpdateOp:
    todo_id: str
    user_id: str
    fields: dict[str, Any]


@dataclass
class DeleteOp:
    todo_id: str
    user_id: str


Op = AddOp | UpdateOp | DeleteOp


@dataclass
class OpGroup:
    """도구 호출 하나가 만든 변경. 적용할 때 묶음 단위로 건너뛴다 (spec 4.5)."""

    call_id: str | None
    ops: list[Op] = field(default_factory=list)
    tool_name: str | None = None
    # 이 묶음에서 바꾼 DB 할 일 (todo_id, user_id). 바뀐 필드가 앞 묶음의 변경에 합쳐져도 남는다.
    touched: list[tuple[str, str]] = field(default_factory=list)


def _copy(todo: Todo) -> Todo:
    return dataclasses.replace(todo)


def _sort_key(todo: Todo) -> tuple:
    return (todo.created_at, todo.id)


class StagedTodos:
    """`TodoRepository` 구현. 읽기는 짧은 읽기 세션으로 DB를 보고, 쓰기는 모아 둔다."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self._uow = uow_factory
        self.groups: list[OpGroup] = []
        self._group: OpGroup | None = None
        self._adds: dict[str, AddOp] = {}  # 이번 요청에서 추가한 할 일
        self._updates: dict[str, UpdateOp] = {}  # DB 할 일의 바뀐 필드
        self._current: dict[str, Todo] = {}  # 바꾼 DB 할 일의 지금 값
        self._base: dict[str, Todo] = {}  # DB에서 읽은 기준값
        self._deleted: set[str] = set()

    # ---- 묶음 ----

    def begin_group(self, call_id: str | None, tool_name: str | None = None) -> OpGroup:
        self._group = OpGroup(call_id, tool_name=tool_name)
        self.groups.append(self._group)
        return self._group

    def end_group(self) -> None:
        self._group = None

    def _append(self, op: Op) -> None:
        if self._group is not None:
            self._group.ops.append(op)
        else:  # 묶음 밖의 변경은 그 하나로 묶음을 만든다
            self.groups.append(OpGroup(None, [op]))

    def _remove(self, op: Op) -> None:
        for group in self.groups:
            if op in group.ops:
                group.ops.remove(op)
                return

    # ---- TodoRepository ----

    def get(self, todo_id: str, user_id: str) -> Todo | None:
        if todo_id in self._deleted:
            return None
        if todo_id in self._adds:
            todo = self._adds[todo_id].todo
            return _copy(todo) if todo.user_id == user_id else None
        if todo_id in self._current:
            todo = self._current[todo_id]
            return _copy(todo) if todo.user_id == user_id else None
        with self._uow() as uow:
            found = uow.todos.get(todo_id, user_id)
        if found is None:
            return None
        self._base[todo_id] = _copy(found)
        return _copy(found)

    def list(self, user_id: str, status: TodoStatus | None) -> Sequence[Todo]:
        with self._uow() as uow:
            rows = list(uow.todos.list(user_id, None))
        items: list[Todo] = []
        for todo in rows:
            if todo.id in self._deleted:
                continue
            items.append(_copy(self._current.get(todo.id, todo)))
        items.extend(_copy(op.todo) for op in self._adds.values() if op.todo.user_id == user_id)
        if status is not None:
            items = [t for t in items if t.status is status]
        return sorted(items, key=_sort_key)

    def add(self, todo: Todo) -> None:
        requires = tuple(self._group.touched) if self._group is not None else ()
        op = AddOp(_copy(todo), requires)
        self._adds[todo.id] = op
        self._append(op)

    def save(self, todo: Todo) -> None:
        if todo.id in self._adds:
            op = self._adds[todo.id]
            op.todo = _copy(todo)
            # 앞 묶음이 추가한 할 일을 바꿨으면 그 추가가 적용돼야 이 묶음의 추가도 의미가 있다
            # (다음 회차를 다시 완료, R-4). 같은 묶음의 추가는 아직 DB에 없으므로 넣지 않는다.
            if (
                self._group is not None
                and not any(o is op for o in self._group.ops)
                and (todo.id, todo.user_id) not in self._group.touched
            ):
                self._group.touched.append((todo.id, todo.user_id))
            return
        previous = self._current.get(todo.id) or self._base.get(todo.id)
        if previous is None or todo.id in self._deleted:
            return  # SqlTodoRepository.save와 같다: 모르는 할 일은 무시
        changed = {
            name: getattr(todo, name)
            for name in UPDATABLE_FIELDS
            if getattr(todo, name) != getattr(previous, name)
        }
        if any(name in changed for name in REMINDER_FIELDS):
            changed.update({name: getattr(todo, name) for name in REMINDER_FIELDS})
        self._current[todo.id] = _copy(todo)
        if self._group is not None and (todo.id, todo.user_id) not in self._group.touched:
            self._group.touched.append((todo.id, todo.user_id))
        if not changed:
            return
        if todo.id in self._updates:
            self._updates[todo.id].fields.update(changed)
            return
        op = UpdateOp(todo.id, todo.user_id, changed)
        self._updates[todo.id] = op
        self._append(op)

    def delete(self, todo_id: str, user_id: str) -> bool:
        if todo_id in self._adds:
            op = self._adds[todo_id]
            if op.todo.user_id != user_id:
                return False
            del self._adds[todo_id]
            self._remove(op)  # 추가 → 지우기는 상쇄
            return True
        if self.get(todo_id, user_id) is None:
            return False
        self._deleted.add(todo_id)
        self._current.pop(todo_id, None)
        self._append(DeleteOp(todo_id, user_id))
        return True


class StagedUnitOfWork:
    """루프 안에서 도구가 쓰는 UnitOfWork. 할 일만 다루고 트랜잭션을 열지 않는다."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        self.staged = StagedTodos(uow_factory)
        self.todos: TodoRepository = self.staged

    @property
    def groups(self) -> list[OpGroup]:
        """변경이 있는 묶음만, 쌓인 순서대로."""
        return [g for g in self.staged.groups if g.ops]

    def begin_group(self, call_id: str | None, tool_name: str | None = None) -> OpGroup:
        return self.staged.begin_group(call_id, tool_name)

    def end_group(self) -> None:
        self.staged.end_group()

    @property
    def conversations(self) -> Any:
        raise RuntimeError("tools must not use conversations")

    @property
    def messages(self) -> Any:
        raise RuntimeError("tools must not use messages")

    @property
    def send_leases(self) -> Any:
        raise RuntimeError("tools must not use send_leases")

    @property
    def activities(self) -> Any:
        raise RuntimeError("tools must not use activities")

    @property
    def approvals(self) -> Any:
        raise RuntimeError("tools must not use approvals")

    @property
    def activity_reads(self) -> Any:
        raise RuntimeError("tools must not use activity_reads")

    @property
    def reminders(self) -> Any:
        raise RuntimeError("tools must not use reminders")

    @property
    def calls(self) -> Any:
        # 통화 미리 보기는 짧은 읽기 작업 단위를 따로 연다 (KAN-56 spec 4.3)
        raise RuntimeError("tools must not use calls")

    def __enter__(self) -> StagedUnitOfWork:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


# ---- 적용 (spec 4.5, DH-4) ----


def _target_exists(todos: TodoRepository, op: Op) -> bool:
    if isinstance(op, AddOp):
        return all(todos.get(todo_id, user_id) is not None for todo_id, user_id in op.requires)
    return todos.get(op.todo_id, op.user_id) is not None


def _fields_to_write(current: Todo, fields: dict[str, Any]) -> dict[str, Any]:
    """취소는 아직 예정일 때만 쓴다 (KAN-47 spec 4.5 규칙 2).

    취소를 담은 변경이나 알림 칸 없이 완료하는 변경(루프 때는 예정이 아니었음, R-1)은
    지금 값이 SCHEDULED면 시각이 바뀌었어도 CANCELLED로 쓰고 시각·대화는 지금 값을 둔다
    (3.1 SCHEDULED는 언제나 OPEN). 이미 보냈거나(SENT·MISSED) 알림이 없으면 알림 칸 4개만
    빼고 나머지(완료 상태, 완료 시각)는 쓴다.
    """
    completing = fields.get("status") is TodoStatus.DONE and "reminder_state" not in fields
    if fields.get("reminder_state") is not ReminderState.CANCELLED and not completing:
        return fields
    rest = {name: value for name, value in fields.items() if name not in REMINDER_FIELDS}
    if current.reminder_state is ReminderState.SCHEDULED:
        rest["reminder_state"] = ReminderState.CANCELLED
    return rest


def apply_groups(todos: TodoRepository, groups: Sequence[OpGroup]) -> list[OpGroup]:
    """적용 트랜잭션의 저장소에 묶음을 쌓인 순서대로 반영하고, 건너뛴 묶음을 돌려준다.

    묶음 안의 변경 중 하나라도 대상이 없으면(루프 중 화면에서 지움) 그 묶음 전체를
    건너뛴다(W-4). 대상 없음은 이 트랜잭션 안의 읽기 기준이다.
    """
    skipped: list[OpGroup] = []
    for group in groups:
        if not all(_target_exists(todos, op) for op in group.ops):
            skipped.append(group)
            continue
        for op in group.ops:
            if isinstance(op, AddOp):
                todos.add(op.todo)
            elif isinstance(op, UpdateOp):
                current = todos.get(op.todo_id, op.user_id)
                assert current is not None
                for name, value in _fields_to_write(current, op.fields).items():
                    setattr(current, name, value)  # 바뀐 필드만 쓴다
                todos.save(current)
            else:
                todos.delete(op.todo_id, op.user_id)
    return skipped
