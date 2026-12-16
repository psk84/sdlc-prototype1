"""앱 시작 때 아침 브리핑 확인 (KAN-54 spec 6.2·6.5, AC25-6 시작). lifespan은 TestClient가 돌린다.

작업 스레드와 테스트 스레드가 함께 DB를 쓰므로 파일 SQLite를 쓴다. 확인 작업 하나가 리마인더 다음
아침 브리핑을 부른다(`ReminderJob(reminders, interval, morning_briefs)`).
"""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.models import BriefResult, Role
from app.main import create_app

AT_0500 = datetime(2026, 12, 12, 20, 0, tzinfo=UTC)  # 12-13 05:00 KST
AT_1030 = datetime(2026, 12, 13, 1, 30, 5, tzinfo=UTC)  # 08:00 기준 2시간 30분 늦음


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
    clock.set(AT_0500)
    container.morning_briefs.update("alice", True, None)
    conv = container.conversations.create("alice", "대화")
    with container.uow_factory(write=True) as uow:
        container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    clock.set(AT_1030)  # 서버가 08:00을 지나 10:30에 켜진다
    return app, container, conv.id


def _notices(container, conversation_id: str) -> list[str]:
    with container.uow_factory() as uow:
        return [m.content for m in uow.messages.list_all(conversation_id) if m.role is Role.NOTICE]


def test_ac25_6_start_sends_the_late_brief_right_away(tmp_path, clock, fake_llm):
    app, container, conv = _build(tmp_path, clock, fake_llm, interval=3600)
    try:
        with TestClient(app):
            deadline = time.monotonic() + 2
            while not _notices(container, conv) and time.monotonic() < deadline:
                time.sleep(0.02)
            assert _notices(container, conv) == [
                "아침 브리핑: 오늘 할 일 1개\n기한 지남 0개\n오늘 마감 0개\n남은 일 1개"
            ]
            assert len(_job_threads()) == 1  # 리마인더와 같은 작업 하나
        assert _job_threads() == []
        with container.uow_factory() as uow:
            assert uow.morning_briefs.get("alice").last_result is BriefResult.SENT
    finally:
        container.engine.dispose()


def test_interval_zero_sends_no_brief(tmp_path, clock, fake_llm):
    app, container, conv = _build(tmp_path, clock, fake_llm, interval=0)
    try:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            assert _job_threads() == []
        assert _notices(container, conv) == []
    finally:
        container.engine.dispose()
