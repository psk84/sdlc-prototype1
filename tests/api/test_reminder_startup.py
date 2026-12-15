"""앱 시작·종료 때 확인 작업 (KAN-47 spec 6.5, AC21-5 시작). lifespan은 TestClient를 열 때 돈다.

작업 스레드와 테스트 스레드가 함께 DB를 쓰므로 파일 SQLite를 쓴다(메모리 SQLite는 연결 하나를
같이 써서 동시에 트랜잭션을 열 수 없다).
"""

from __future__ import annotations

import threading
import time

from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.models import ReminderState, Role
from app.main import create_app


def _job_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "reminder-job" and t.is_alive()]


def _build(tmp_path, clock, fake_llm, interval: float):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/app.db",
        llm_provider="fake",
        reminder_check_interval_seconds=interval,
    )
    app = create_app(settings=settings, llm=fake_llm, clock=clock)
    container = app.state.container
    conv = container.conversations.create("alice", "대화")
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(
            uow, "alice", "보고서", None, remind_in_minutes=60, reminder_conversation_id=conv.id
        )
        uow.commit()
    clock.advance(hours=3)  # 서버가 꺼져 있던 동안 알림 시각이 2시간 지남
    return app, container, conv.id, todo.id


def _notices(container, conversation_id):
    with container.uow_factory() as uow:
        return [m.content for m in uow.messages.list_all(conversation_id) if m.role is Role.NOTICE]


def test_start_sends_late_reminder_right_away_and_stop_ends_job(tmp_path, clock, fake_llm):
    # 정한 시각 12-12 13:00 KST(지금 + 60분), 앱은 그 2시간 뒤에 켜진다
    app, container, conv, todo_id = _build(tmp_path, clock, fake_llm, interval=3600)
    try:
        with TestClient(app):
            deadline = time.monotonic() + 2
            while not _notices(container, conv) and time.monotonic() < deadline:
                time.sleep(0.02)
            assert _notices(container, conv) == ["늦은 알림: 보고서 (12월 12일 13:00 알림)"]
            assert len(_job_threads()) == 1
        assert _job_threads() == []
        with container.uow_factory() as uow:
            assert uow.todos.get(todo_id, "alice").reminder_state is ReminderState.SENT
    finally:
        container.engine.dispose()


def test_interval_zero_starts_no_job(tmp_path, clock, fake_llm):
    app, container, conv, todo_id = _build(tmp_path, clock, fake_llm, interval=0)
    try:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            assert _job_threads() == []
        assert _notices(container, conv) == []
        with container.uow_factory() as uow:
            assert uow.todos.get(todo_id, "alice").reminder_state is ReminderState.SCHEDULED
    finally:
        container.engine.dispose()
