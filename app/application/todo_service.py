"""할 일 추가, 조회, 완료 (KAN-7, KAN-8), 수정·삭제 (KAN-13), 반복 (KAN-28 spec 3.3),
알림 시각 (KAN-47 spec 3장, POL-50·52)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from app.application.ids import new_id
from app.application.ports import Clock, UnitOfWork
from app.application.reminder_rules import (
    ReminderRuleError,
    both_given,
    carried_remind_at,
    parse_remind_at,
)
from app.application.time_utils import kst_today
from app.domain.errors import InvalidRequestError, TodoNotFoundError
from app.domain.models import TODO_TITLE_MAX, ReminderState, Repeat, Todo, TodoStatus
from app.domain.repeat import RepeatError, first_on_or_after, matches, next_due, parse_repeat

# date.fromisoformat은 20261213, 2026-W50-1 같은 형식도 받으므로
# spec 6장의 YYYY-MM-DD만 먼저 거른다 (R-8).
_DUE_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# update()에서 "보내지 않음"과 "null을 보냄"을 구분한다 (KAN-13 spec 4.2).
UNSET: object = object()


class TodoValidationError(InvalidRequestError):
    def __init__(self, tool_code: str, message: str) -> None:
        self.tool_code = tool_code
        super().__init__(message)


def _invalid_repeat() -> TodoValidationError:
    return TodoValidationError(
        "INVALID_REPEAT", "반복은 매일, 또는 매주 요일(1~7개)로만 정할 수 있어요."
    )


def _due_not_in_repeat() -> TodoValidationError:
    return TodoValidationError("DUE_DATE_NOT_IN_REPEAT", "마감일이 반복 요일과 맞지 않아요.")


def _repeat_needs_due() -> TodoValidationError:
    return TodoValidationError(
        "REPEAT_NEEDS_DUE_DATE", "반복 할 일은 마감일이 있어야 해요. 반복을 먼저 꺼 주세요."
    )


def _repeat_on_done() -> TodoValidationError:
    return TodoValidationError("REPEAT_ON_DONE", "완료한 할 일의 반복은 바꿀 수 없어요.")


def _reminder_on_done() -> TodoValidationError:
    return TodoValidationError("REMINDER_ON_DONE", "완료한 할 일에는 알림을 정할 수 없어요.")


def _rule_error(exc: ReminderRuleError) -> TodoValidationError:
    return TodoValidationError(exc.tool_code, exc.message)


def _set_reminder(todo: Todo, at: datetime | None, conversation_id: str | None) -> None:
    """알림 칸 4개를 한 덩어리로 바꾼다 (spec 3.2). at이 None이면 끄기(W-10)."""
    todo.remind_at = at
    todo.reminder_state = ReminderState.SCHEDULED if at is not None else None
    todo.reminder_conversation_id = conversation_id if at is not None else None
    todo.reminder_fired_at = None


@dataclass(frozen=True)
class CompleteResult:
    """완료한 할 일과, 반복 할 일이면 이번에 새로 생긴 다음 회차 (spec 3.3)."""

    todo: Todo
    next: Todo | None = None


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


def _parse_repeat(value: object) -> Repeat | None:
    try:
        return parse_repeat(value)
    except RepeatError as exc:
        raise _invalid_repeat() from exc


class TodoService:
    """UnitOfWork 안에서 동작한다. 메시지 전송과 같은 트랜잭션을 쓰기 위해서다."""

    def __init__(self, clock: Clock, reminder_pending_max: int = 50) -> None:
        self._clock = clock
        self._pending_max = reminder_pending_max  # REMINDER_PENDING_MAX (spec 3.4)

    @property
    def clock(self) -> Clock:
        return self._clock

    def _today(self) -> date:
        return kst_today(self._clock.now())

    def _remind_at(self, remind_at: object, remind_in_minutes: object) -> datetime:
        try:
            return parse_remind_at(self._clock.now(), remind_at, remind_in_minutes)
        except ReminderRuleError as exc:
            raise _rule_error(exc) from exc

    def _pending_full(self, uow: UnitOfWork, user_id: str, todo_id: str) -> bool:
        """이 할 일을 뺀 보내기 전(SCHEDULED) 알림이 상한 이상인가 (spec 3.4).

        세기 전에 한도 잠금을 잡는다(KAN-55 spec 5.3.2). StagedTodos 위에서도 같은 코드다.
        """
        uow.todos.lock_reminder_quota(user_id)
        pending = sum(
            1
            for t in uow.todos.list(user_id, TodoStatus.OPEN)
            if t.reminder_state is ReminderState.SCHEDULED and t.id != todo_id
        )
        return pending >= self._pending_max

    def _check_pending(self, uow: UnitOfWork, user_id: str, todo_id: str) -> None:
        if self._pending_full(uow, user_id, todo_id):
            raise TodoValidationError(
                "REMINDER_LIMIT",
                f"보내기 전 알림이 {self._pending_max}개라 더 정할 수 없어요. "
                "먼저 다른 알림을 꺼 주세요.",
            )

    def add(
        self,
        uow: UnitOfWork,
        user_id: str,
        title: object,
        due_date: object,
        repeat: object = None,
        *,
        remind_at: object = None,
        remind_in_minutes: object = None,
        reminder_conversation_id: str | None = None,
    ) -> Todo:
        """검증 순서: 제목 → 기한 형식 → 반복 규칙 → 기한·규칙 맞춤 → 알림 시각 → 알림 상한
        (KAN-28 spec 3.3, POL-33, KAN-47 spec 3.6)."""
        clean_title = _parse_title(title)
        due = _parse_due(due_date)
        rule = _parse_repeat(repeat)
        if rule is not None:
            if due is None:
                due = first_on_or_after(rule, self._today())
            elif not matches(rule, due):
                raise _due_not_in_repeat()
        at = None
        if remind_at is not None or remind_in_minutes is not None:
            at = self._remind_at(remind_at, remind_in_minutes)
        todo = Todo(
            id=new_id(),
            user_id=user_id,
            title=clean_title,
            status=TodoStatus.OPEN,
            due_date=due,
            created_at=self._clock.now(),
            repeat=rule,
        )
        if at is not None:
            self._check_pending(uow, user_id, todo.id)
            _set_reminder(todo, at, reminder_conversation_id)
        uow.todos.add(todo)
        return todo

    def list(self, uow: UnitOfWork, user_id: str, status: TodoStatus | None) -> Sequence[Todo]:
        return uow.todos.list(user_id, status)

    def complete(self, uow: UnitOfWork, user_id: str, todo_id: object) -> CompleteResult:
        """완료로 바꾸고, 반복 할 일이면 같은 트랜잭션에서 다음 회차를 추가한다 (POL-34)."""
        todo = self._find(uow, user_id, todo_id)
        if todo.status is TodoStatus.DONE:
            # 멱등: completed_at을 바꾸지 않고 다음 회차도 만들지 않는다 (AC3-3, POL-14)
            return CompleteResult(todo)
        now = self._clock.now()
        todo.status = TodoStatus.DONE
        todo.completed_at = now
        if todo.reminder_state is ReminderState.SCHEDULED:
            todo.reminder_state = ReminderState.CANCELLED  # remind_at은 그대로 (POL-52)
        if todo.repeat is not None and todo.remind_at is not None:
            # 다음 회차가 알림을 이어받으면 센다. 잠금은 행을 쓰기 전에 (KAN-55 spec 5.3.2)
            uow.todos.lock_reminder_quota(user_id)
        uow.todos.save(todo)
        if todo.repeat is None:
            return CompleteResult(todo)
        today = self._today()
        due = (
            next_due(todo.repeat, todo.due_date, today)
            if todo.due_date is not None
            else first_on_or_after(todo.repeat, today)  # 반복 할 일은 기한이 있어야 하지만 방어
        )
        upcoming = Todo(
            id=new_id(),
            user_id=todo.user_id,
            title=todo.title,
            status=TodoStatus.OPEN,
            due_date=due,
            created_at=now,
            repeat=todo.repeat,
        )
        self._carry_reminder(uow, todo, upcoming)
        uow.todos.add(upcoming)
        return CompleteResult(todo, upcoming)

    def _carry_reminder(self, uow: UnitOfWork, done: Todo, upcoming: Todo) -> None:
        """완료한 회차의 알림 간격을 다음 회차로 잇는다 (spec 3.5, AC21-6).

        완료한 회차가 SENT·MISSED여도 잇는다. 새 시각이 지났거나 상한이 차면 알림 없음(W-5).
        """
        if done.remind_at is None or done.due_date is None or upcoming.due_date is None:
            return
        at = carried_remind_at(done.remind_at, done.due_date, upcoming.due_date)
        if at <= self._clock.now() or self._pending_full(uow, upcoming.user_id, upcoming.id):
            return
        _set_reminder(upcoming, at, done.reminder_conversation_id)

    def update(
        self,
        uow: UnitOfWork,
        user_id: str,
        todo_id: object,
        title: object = UNSET,
        due_date: object = UNSET,
        repeat: object = UNSET,
        remind_at: object = UNSET,
        remind_in_minutes: object = UNSET,
        reminder_conversation_id: str | None = None,
    ) -> Todo:
        """제목·기한·반복·알림을 바꾼다 (POL-25, POL-35, POL-50, KAN-28 spec 3.3, KAN-47 3.6).

        형식 검증이 찾기보다 먼저고(KAN-13 spec 4.2), 할 일 상태가 필요한 검사만 찾기 뒤에 둔다.
        `remind_at=None`은 알림 끄기, `remind_in_minutes=None`은 보내지 않은 것과 같다.
        """
        if remind_in_minutes is None:
            remind_in_minutes = UNSET
        reminder_sent = remind_at is not UNSET or remind_in_minutes is not UNSET
        if title is UNSET and due_date is UNSET and repeat is UNSET and not reminder_sent:
            raise TodoValidationError("NO_CHANGES", "바꿀 내용이 없어요.")
        new_title = _parse_title(title) if title is not UNSET else None
        new_due = _parse_due(due_date) if due_date is not UNSET else None
        new_rule = _parse_repeat(repeat) if repeat is not UNSET else None
        if remind_at is not UNSET and remind_in_minutes is not UNSET:
            raise _rule_error(both_given())  # remind_at null(끄기)과 몇 분 뒤를 함께 줘도
        setting = reminder_sent and remind_at is not None
        new_at: datetime | None = None
        if setting:
            new_at = self._remind_at(
                None if remind_at is UNSET else remind_at,
                None if remind_in_minutes is UNSET else remind_in_minutes,
            )
        todo = self._find(uow, user_id, todo_id)
        if repeat is not UNSET and todo.status is TodoStatus.DONE:
            raise _repeat_on_done()  # SQ-1
        if setting:
            if todo.status is TodoStatus.DONE:
                raise _reminder_on_done()  # W-4. 끄기는 된다
            self._check_pending(uow, user_id, todo.id)
        rule = new_rule if repeat is not UNSET else todo.repeat
        due = new_due if due_date is not UNSET else todo.due_date
        if rule is not None:
            if due_date is UNSET and repeat is not UNSET:
                # 규칙만 바꿨고 지금 기한이 없거나 새 규칙에 안 맞으면 옮긴다 (W-2, W-3)
                if due is None or not matches(rule, due):
                    due = first_on_or_after(rule, self._today())
            elif due is None:
                raise _repeat_needs_due()
            elif not matches(rule, due):
                raise _due_not_in_repeat()
        if new_title is not None:
            todo.title = new_title
        todo.due_date = due
        todo.repeat = rule
        if reminder_sent:  # 알림은 마지막. 넷을 한 덩어리로 (spec 3.2, SQ-1)
            _set_reminder(todo, new_at, reminder_conversation_id)
        uow.todos.save(todo)
        return todo

    def delete(self, uow: UnitOfWork, user_id: str, todo_id: object) -> Todo:
        """영구 삭제하고 지우기 전 값을 돌려준다 (POL-26)."""
        todo = self._find(uow, user_id, todo_id)
        uow.todos.delete(todo.id, user_id)
        return todo

    def get(self, uow: UnitOfWork, user_id: str, todo_id: object) -> Todo:
        """할 일 하나를 읽는다. 없거나 id가 문자열이 아니면 TodoNotFoundError (KAN-36 preview)."""
        return self._find(uow, user_id, todo_id)

    def _find(self, uow: UnitOfWork, user_id: str, todo_id: object) -> Todo:
        if not isinstance(todo_id, str):
            raise TodoNotFoundError()
        todo = uow.todos.get(todo_id, user_id)
        if todo is None:
            raise TodoNotFoundError()
        return todo
