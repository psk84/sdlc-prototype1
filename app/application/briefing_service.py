"""오늘 브리핑과 다가오는 일 (KAN-28 spec 3.1, POL-29·30·32).

`OPEN` 할 일 목록을 저장소에서 읽어 애플리케이션 계층에서 나눈다. 새 SQL 쿼리가 없어서
루프 안에서는 모아 둔 변경(StagedTodos) 위에서도 같은 코드로 돈다(spec 4.5).
할 일을 바꾸지 않는다(POL-30).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from app.application.ports import Clock, UnitOfWork
from app.application.time_utils import kst_today
from app.domain.models import Todo, TodoStatus

BRIEFING_TITLES_MAX = 10  # 묶음마다 보여 줄 제목 수 (POL-30, Q-13)
UPCOMING_DAYS = 7  # 오늘 포함 7일 (POL-32, Q-9)


@dataclass(frozen=True)
class BriefingGroup:
    count: int
    items: list[Todo]
    more: int


@dataclass(frozen=True)
class Briefing:
    today: date
    overdue: BriefingGroup
    due_today: BriefingGroup
    rest_count: int


@dataclass(frozen=True)
class Upcoming:
    today: date
    until: date
    items: list[Todo]


def _due_order(todo: Todo) -> tuple:
    # 기한 오름차순, 같으면 만든 시각, 같으면 id (spec 3.1). 기한이 있는 할 일만 들어온다.
    return (todo.due_date, todo.created_at, todo.id)


def _group(todos: Sequence[Todo]) -> BriefingGroup:
    ordered = sorted(todos, key=_due_order)
    items = ordered[:BRIEFING_TITLES_MAX]
    return BriefingGroup(count=len(ordered), items=items, more=len(ordered) - len(items))


class BriefingService:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def today(self) -> date:
        return kst_today(self._clock.now())

    def briefing(self, uow: UnitOfWork, user_id: str, today: date | None = None) -> Briefing:
        """today를 주면 그 날짜 기준(도구는 준비 단계 날짜를 넘긴다). 없으면 지금 KST 날짜."""
        today = today or self.today()
        overdue: list[Todo] = []
        due_today: list[Todo] = []
        rest = 0
        for todo in uow.todos.list(user_id, TodoStatus.OPEN):
            if todo.due_date is None or todo.due_date > today:
                rest += 1
            elif todo.due_date < today:
                overdue.append(todo)
            else:
                due_today.append(todo)
        return Briefing(today, _group(overdue), _group(due_today), rest)

    def upcoming(self, uow: UnitOfWork, user_id: str, today: date | None = None) -> Upcoming:
        today = today or self.today()
        until = today + timedelta(days=UPCOMING_DAYS - 1)
        items = [
            t
            for t in uow.todos.list(user_id, TodoStatus.OPEN)
            if t.due_date is not None and t.due_date <= until
        ]
        return Upcoming(today, until, sorted(items, key=_due_order))
