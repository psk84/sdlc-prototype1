"""알림 한도 잠금을 부르는 곳과 차례 (KAN-55 spec 5.3.2, `AC26-4`). SQLite.

잠금 자체(PostgreSQL 권고 잠금)는 `test_todo_repository.py`가 본다. 여기서는 저장소 메서드
부르는 차례만 기록한다: 잠금은 세기(`list`)와 할 일 행 쓰기(`add`·`save`)보다 먼저다.
"""

from __future__ import annotations

from datetime import date

import pytest

from app.adapters.outbound.persistence.repositories import SqlTodoRepository
from app.domain.models import Repeat, RepeatKind
from tests.api.test_harness_flow import new_conversation, send, tool
from tests.conftest import headers

AT = "2026-12-13T09:00:00+09:00"


@pytest.fixture
def calls(monkeypatch) -> list[str]:
    """SqlTodoRepository의 잠금·세기·쓰기 호출을 차례대로 적는다."""
    seen: list[str] = []
    for name in ("lock_reminder_quota", "list", "add", "save"):
        original = getattr(SqlTodoRepository, name)

        def spy(self, *args, _name=name, _original=original, **kwargs):
            seen.append(_name)
            return _original(self, *args, **kwargs)

        monkeypatch.setattr(SqlTodoRepository, name, spy)
    return seen


def _add(container, title="보고서", **kw):
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, "alice", title, None, **kw)
        uow.commit()
    return todo


def _patch(client, todo_id, body):
    return client.patch(f"/v1/todos/{todo_id}", headers=headers("alice"), json=body)


def test_ac26_4_api_reminder_locks_before_counting_and_writing(client, container, calls):
    todo = _add(container)
    calls.clear()
    assert _patch(client, todo.id, {"remind_at": AT}).status_code == 200
    assert calls[0] == "lock_reminder_quota"
    assert calls.count("lock_reminder_quota") == 1
    assert calls.index("lock_reminder_quota") < calls.index("list") < calls.index("save")


def test_ac26_4_changes_that_add_no_reminder_do_not_lock(client, container, calls):
    todo = _add(container, remind_in_minutes=30)  # 만들 때 알림 → 잠금 한 번
    assert calls.count("lock_reminder_quota") == 1
    calls.clear()
    assert _patch(client, todo.id, {"title": "고침"}).status_code == 200
    assert _patch(client, todo.id, {"remind_at": None}).status_code == 200
    _add(container, title="알림 없음")
    assert "lock_reminder_quota" not in calls


def test_ac26_4_completing_repeat_with_reminder_locks_before_saving(container, calls):
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(
            uow, "alice", "운동", "2026-12-12", {"kind": "DAILY"}, remind_at=AT
        )
        plain = container.todo_service.add(uow, "alice", "반복만", None, {"kind": "DAILY"})
        uow.commit()
    assert todo.repeat == Repeat(RepeatKind.DAILY) and todo.due_date == date(2026, 12, 12)
    calls.clear()
    with container.uow_factory(write=True) as uow:
        result = container.todo_service.complete(uow, "alice", todo.id)
        uow.commit()
    assert result.next is not None and result.next.remind_at is not None
    assert calls.index("lock_reminder_quota") < calls.index("save")
    calls.clear()
    with container.uow_factory(write=True) as uow:
        container.todo_service.complete(uow, "alice", plain.id)  # 알림 없는 반복
        uow.commit()
    assert "lock_reminder_quota" not in calls


def test_ac26_4_chat_apply_locks_once_before_writing(client, fake_llm, calls):
    cid = new_conversation(client)
    fake_llm.queue(tool("add_todo", title="보고서", remind_in_minutes=30), "정했어요.")
    calls.clear()
    assert send(client, cid).status_code == 201
    # 루프의 세기는 StagedTodos(잠금 없음, 읽기는 짧은 세션의 list)라 잠금은 적용 단계 한 번
    assert calls.count("lock_reminder_quota") == 1
    assert calls.index("lock_reminder_quota") < calls.index("add")


def test_ac26_4_chat_apply_without_reminder_does_not_lock(client, fake_llm, calls):
    cid = new_conversation(client)
    fake_llm.queue(tool("add_todo", title="보고서"), "추가했어요.")
    calls.clear()
    assert send(client, cid).status_code == 201
    assert "add" in calls and "lock_reminder_quota" not in calls
