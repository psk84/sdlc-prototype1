"""KAN-48 PR 6b 화면 테스트 도우미: 해볼 만한 일, 할 일 줄 알림, 알림과 기록 보기의 알림 칸.

준비 데이터는 공개 API로 만든다. 알림 시각은 서버 시계(`live_server.clock`,
기본 2026-12-12 12:00 KST) 기준이고, 알림을 보내려면 시계를 옮긴 뒤
`send_due(live_server)`로 확인 작업 한 번을 직접 부른다
(pytest에서는 확인 작업 스레드가 꺼져 있다, `REMINDER_CHECK_INTERVAL_SECONDS=0`).
"""

from __future__ import annotations

import json

from playwright.sync_api import Locator, Page

from tests.ui.ac6_helpers import USER_ID, api

IDEAS_URL = "**/v1/ideas"
REMINDERS_URL = "**/v1/reminders*"


def api_ideas(base_url: str, user_id: str = USER_ID) -> list[dict]:
    with api(base_url, user_id) as c:
        r = c.get("/v1/ideas")
    assert r.status_code == 200, r.text
    return r.json()["items"]


def seed_reminder(live_server, title: str, remind_at: str, user_id: str = USER_ID) -> str:
    """할 일을 만들고 알림 시각(시간대 붙은 ISO)을 정한다. 할 일 id를 돌려준다."""
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user_id, title, None)
        uow.commit()
    live_server.clock.advance(seconds=1)
    with api(live_server.url, user_id) as c:
        r = c.patch(f"/v1/todos/{todo.id}", json={"remind_at": remind_at})
    assert r.status_code == 200, r.text
    return todo.id


def send_due(live_server):
    """확인 작업 한 번 (KAN-49 spec 6.1). 결과 RunResult를 돌려준다."""
    return live_server.app.state.container.reminders.run_due()


def todo_row(page: Page, todo_id: str) -> Locator:
    return page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')


def upcoming_rows(page: Page) -> Locator:
    return page.locator("#upcoming-reminders li.reminder-row")


def recent_rows(page: Page) -> Locator:
    return page.locator("#recent-reminders li.reminder-row.fired")


def idea_chips(page: Page) -> Locator:
    return page.locator("#idea-chips button.idea-chip")


def fulfill_json(body: dict, status: int = 200):
    def handler(route) -> None:
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body))

    return handler


def reminder_item(todo_id: str, title: str, **fields) -> dict:
    """GET /v1/reminders 항목(ReminderOut) 하나. 빠진 칸은 보낸 알림 기본값."""
    item = {
        "todo_id": todo_id,
        "title": title,
        "remind_at": "2026-12-12T03:00:00Z",
        "fired_at": "2026-12-12T03:00:10Z",
        "state": "SENT",
        "conversation_id": None,
        "late": False,
    }
    item.update(fields)
    return item
