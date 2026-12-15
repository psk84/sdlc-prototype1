"""KAN-48 PR 6b 화면 테스트 도우미: 해볼 만한 일, 할 일 줄 알림, 알림과 기록 보기의 알림 칸.

준비 데이터는 공개 API로 만든다. 알림 시각은 서버 시계(`live_server.clock`,
기본 2026-12-12 12:00 KST) 기준이고, 알림을 보내려면 시계를 옮긴 뒤
`send_due(live_server)`로 확인 작업 한 번을 직접 부른다
(pytest에서는 확인 작업 스레드가 꺼져 있다, `REMINDER_CHECK_INTERVAL_SECONDS=0`).
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Locator, Page, expect

from tests.ui.ac6_helpers import USER_ID, api

IDEAS_URL = "**/v1/ideas"
REMINDERS_URL = "**/v1/reminders*"
REMINDERS_PATH = re.compile(r"/v1/reminders(\?.*)?$")
POLL_MS = 10_000  # spec 7.4 REMINDER_POLL_MS (SQ-3)
# 브라우저 시계. 화면은 시각 계산에 브라우저 시계를 쓰지 않는다 (spec 13장)
PAGE_T0 = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)

# spec 11장 REMINDER_TEXTS
TEXT_UPCOMING = "다가오는 알림"
TEXT_RECENT = "최근 알림"
TEXT_UPCOMING_EMPTY = "다가오는 알림이 없어요"
TEXT_RECENT_EMPTY = "지난 하루 동안 보낸 알림이 없어요"
TEXT_NEW = "새 알림"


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


def reminder_body(now: str, upcoming: list | None = None, fired: list | None = None) -> dict:
    """GET /v1/reminders 응답 몸통 (KAN-47 spec 5.3)."""
    return {"now": now, "upcoming": upcoming or [], "fired": fired or []}


def since_of(url: str) -> str | None:
    """요청 URL의 since 값(디코드한 것). 없으면 None."""
    values = parse_qs(urlsplit(url).query).get("since")
    return values[0] if values else None


class ReminderRequests:
    """화면이 보낸 GET /v1/reminders 요청과 끝난 수를 모은다."""

    def __init__(self, page: Page) -> None:
        self.requests: list = []
        self.finished = 0
        page.on("request", self._start)
        page.on("requestfinished", self._finish)
        page.on("requestfailed", self._finish)

    def _start(self, r) -> None:
        if REMINDERS_PATH.search(r.url):
            self.requests.append(r)

    def _finish(self, r) -> None:
        if REMINDERS_PATH.search(r.url):
            self.finished += 1

    @property
    def urls(self) -> list[str]:
        return [r.url for r in self.requests]

    def settled(self) -> bool:
        return self.finished >= len(self.requests)


def pause_page_clock(page: Page) -> None:
    """화면을 열기 전에 브라우저 시계를 멈춘다. 폴링 다음 회차는 `next_poll`로만 돈다."""
    page.clock.install(time=PAGE_T0)
    page.clock.pause_at(PAGE_T0 + timedelta(seconds=1))


def wait_settled(page: Page, reqs: ReminderRequests, count: int) -> None:
    """알림 요청이 count개 나갔고 모두 끝났고 화면이 처리할 틈을 준다."""
    for _ in range(200):
        if len(reqs.requests) >= count and reqs.settled():
            page.wait_for_timeout(150)
            return
        page.wait_for_timeout(25)
    raise AssertionError(f"알림 요청 {count}개가 끝나지 않았다 (보낸 것 {len(reqs.requests)}개)")


def next_poll(page: Page, reqs: ReminderRequests) -> str:
    """멈춘 시계를 10초씩 움직여 폴링 한 회차를 돌리고 끝날 때까지 기다린다.

    그 회차의 요청 URL을 돌려준다.
    """
    before = len(reqs.requests)
    for _ in range(10):
        page.clock.run_for(POLL_MS)
        page.wait_for_timeout(100)
        if len(reqs.requests) > before:
            wait_settled(page, reqs, before + 1)
            return reqs.urls[before]
    raise AssertionError("폴링 회차가 돌지 않았다")


def records_tab(page: Page) -> Locator:
    return page.locator("#tab-records")


def open_records(page: Page) -> None:
    """배지가 있으면 탭 이름이 바뀌므로 id로 누른다 (spec 3.6)."""
    records_tab(page).click()
    expect(records_tab(page)).to_have_attribute("aria-selected", "true")


def records_badge(page: Page) -> Locator:
    return page.locator("[data-testid=records-badge]")


def set_visibility(page: Page, state: str) -> None:
    """브라우저 탭이 숨음·보임으로 바뀐 것처럼 visibilityState를 바꾸고 이벤트를 보낸다 (W-15)."""
    page.evaluate(
        """(state) => {
            const value = { value: state, configurable: true };
            Object.defineProperty(document, "visibilityState", value);
            document.dispatchEvent(new Event("visibilitychange"));
        }""",
        state,
    )
