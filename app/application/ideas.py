"""해볼 만한 일 제안 (KAN-47 spec 7장, POL-53, Q-22).

`OPEN` 할 일 목록과 오늘(KST) 날짜만으로 규칙 표에서 정확히 3개를 고른다. LLM을 부르지 않고
문장은 고정이라 할 일 제목·개수·날짜가 들어가지 않는다(7.4). 할 일·메시지·활동 기록을 바꾸지
않고 하루 한도에 세지 않는다(7.3). 새 SQL 없이 `uow.todos.list`만 읽는다(9.2).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from app.application.ports import Clock, UnitOfWork
from app.application.time_utils import kst_today
from app.domain.models import ReminderState, Todo, TodoStatus

IDEA_COUNT = 3
SOON_DAYS = 6  # 오늘 다음 날부터 6일 (다가오는 일 7일 중 지남·오늘 제외, 7.1)


@dataclass(frozen=True)
class Idea:
    id: str
    title: str  # 카드 제목
    prompt: str  # 누르면 입력창에 채울 문장


# 7.4 문장 표 (고정). prompt의 "견적서 보내기"·"주간 보고"·"운동하기"는 고정 예시다(W-15).
IDEAS: dict[str, Idea] = {
    i.id: i
    for i in (
        Idea(
            "overdue", "기한 지난 일 정리하기", "기한이 지난 할 일을 보여 주고 정리하는 걸 도와줘"
        ),
        Idea("today", "오늘 브리핑 받기", "오늘 뭐 해야 해?"),
        Idea("soon", "이번 주 다가오는 일 보기", "이번 주에 마감인 거 뭐 있어?"),
        Idea("remind", "알림 정하기", "가장 급한 할 일에 내일 오전 9시 알림을 정해줘"),
        Idea("set_due", "기한 정하기", "기한이 없는 할 일을 보여 주고 기한을 정하게 도와줘"),
        Idea("review", "남은 할 일 보기", "남은 할 일 뭐 있어?"),
        Idea("add_todo", "할 일 추가하기", "내일까지 견적서 보내기 추가해줘"),
        Idea("add_repeat", "반복 할 일 만들기", "매주 월요일 주간 보고 추가해줘"),
        Idea("first_reminder", "알림 정하기", "운동하기 할 일을 만들고 내일 오전 7시에 알려줘"),
    )
}
STARTER = ("add_todo", "add_repeat", "first_reminder")  # OPEN 할 일이 없을 때 (AC19-2, W-14)
FILLERS = ("add_todo", "add_repeat")  # 3개가 안 될 때 차례로 채움 (7.2 ③)


def pick_ids(open_todos: Sequence[Todo], today: date) -> list[str]:
    """7.2 고르는 순서. 같은 할 일 상태와 같은 날짜면 언제나 같은 결과다(무작위·시각 없음)."""
    if not open_todos:
        return list(STARTER)
    dues = [t.due_date for t in open_todos]
    soon_until = today + timedelta(days=SOON_DAYS)
    rules = (  # 순위 1부터 6까지 (7.2 조건 표)
        ("overdue", any(d is not None and d < today for d in dues)),
        ("today", any(d == today for d in dues)),
        ("soon", any(d is not None and today < d <= soon_until for d in dues)),
        ("remind", all(t.reminder_state is not ReminderState.SCHEDULED for t in open_todos)),
        ("set_due", any(d is None for d in dues)),
        ("review", True),
    )
    picked = [idea_id for idea_id, ok in rules if ok][:IDEA_COUNT]
    for idea_id in FILLERS:
        if len(picked) < IDEA_COUNT and idea_id not in picked:
            picked.append(idea_id)
    return picked


class IdeaService:
    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    def suggest(self, uow: UnitOfWork, user_id: str) -> list[Idea]:
        todos = uow.todos.list(user_id, TodoStatus.OPEN)
        return [IDEAS[i] for i in pick_ids(todos, kst_today(self._clock.now()))]
