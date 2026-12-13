"""KAN-28 PR 1 인수 테스트 공용 준비 도우미 (S10, S11).

할 일은 CLAUDE.md "가짜 어댑터 사용법"의 "할 일 직접 넣기"(QA HR-4)대로
`container.uow_factory()` + `container.todo_service.add/complete`로 넣는다.
오늘은 spec 10장 기본값 2026-12-13 10:00 KST(= 01:00 UTC)로 옮긴다.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.adapters.outbound.clock import FixedClock

# spec 10장: 별도 표시가 없으면 FixedClock 2026-12-13 10:00 KST
TODAY_NOW = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)
TODAY = "2026-12-13"
UNTIL = "2026-12-19"  # today + 6일 (POL-32, spec 3.1)


def set_today(clock: FixedClock) -> None:
    clock.set(TODAY_NOW)


def seed(
    container,
    clock: FixedClock,
    title: str,
    due_date: str | None,
    *,
    user: str = "alice",
    done: bool = False,
) -> str:
    """할 일 하나를 넣고 id를 돌려준다.

    만든 순서가 분명하도록 넣을 때마다 시계를 1초 옮긴다(QA HR-5).
    """
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, due_date)
        if done:
            container.todo_service.complete(uow, user, todo.id)
        uow.commit()
    clock.advance(seconds=1)
    return todo.id
