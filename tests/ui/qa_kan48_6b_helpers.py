"""KAN-48 PR 6b-1(할 일 줄 알림, 해볼 만한 일) QA 인수 테스트 공통 도우미.

QA는 애플리케이션 코드(`app/**`)와 화면 HTML·JS·CSS, Dev의 새 화면 테스트를 읽지 않았다.
선택자는 spec `docs/specs/KAN-48/spec.md` 6.1·7.2·12.3 표와 PR #48 본문 "QA에 넘길 것"에
적힌 것, 그리고 접근성 이름만 쓴다. 기대 문구는 spec 6.1·7.2·11장, 정책서 8장에서 옮겼다.
준비 데이터는 공개 API와 CLAUDE.md "가짜 어댑터 사용법"(할 일·알림 직접 넣기, 알림 보내기)으로
만든다.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

from playwright.sync_api import Locator, Page

from tests.ui.ac6_helpers import USER_ID, api
from tests.ui.qa_kan48_helpers import composite, contrast, parse_colors

# ---- 기대 문구 (문서에서 옮김) ----

# spec 6.1, 11장 IDEAS_GREETING / IDEAS_GROUP_LABEL
TEXT_GREETING = "무엇을 도와드릴까요?"
TEXT_IDEAS_GROUP = "해볼 만한 일"
# spec 7.2 표, 11장 REMINDER_STATE_LABELS(할 일 줄) / REMINDER_TEXTS
LABEL_SCHEDULED = "알림"
LABEL_SENT = "알림 보냄"
LABEL_MISSED = "알림 놓침"
TEXT_CLEAR = "끄기"


def clear_name(title: str) -> str:
    """spec 7.2 `aria-label` "{제목} 알림 끄기"."""
    return f"{title} 알림 끄기"


# spec 11장 GUIDE_SECTIONS 한 줄 추가(W-26)
TEXT_GUIDE_REMINDER = "할 일에 알림 시각을 정하면 그 시각에 대화로 알려 줘요."

# ---- 요청 경로 ----

IDEAS_GLOB = "**/v1/ideas"
IDEAS_PATH = re.compile(r"/v1/ideas(\?|$)")
TODO_LIST = re.compile(r"/v1/todos(\?|$)")
TODO_UPCOMING = re.compile(r"/v1/todos/upcoming(\?|$)")
TODO_BRIEFING = re.compile(r"/v1/todos/briefing(\?|$)")
POST_ANY = re.compile(r"/v1/")

# 고정 시계 2026-12-12 03:00Z = 12:00 KST (tests/ui/conftest.py DEFAULT_NOW)
T0 = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def todo_path(todo_id: str) -> re.Pattern[str]:
    return re.compile(rf"/v1/todos/{re.escape(todo_id)}(\?|$)")


# ---- 화면 요소 ----


def chat_empty(page: Page) -> Locator:
    return page.locator("#chat-empty")


def greeting(page: Page) -> Locator:
    return page.locator("#chat-empty").get_by_role("heading", name=TEXT_GREETING, exact=True)


def chips_group(page: Page) -> Locator:
    return page.locator("#idea-chips")


def chips(page: Page) -> Locator:
    return page.locator("#idea-chips button.idea-chip[data-idea-id]")


def todo_row(page: Page, todo_id: str) -> Locator:
    return page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')


def reminder(row: Locator) -> Locator:
    return row.locator(".reminder")


def clear_button(row: Locator) -> Locator:
    return row.locator('[data-action="clear-reminder"]')


def todo_tab(page: Page, index: int) -> Locator:
    """할 일 탭(KAN-28 6.2 순서: OPEN, 다가오는 일, DONE, 전체)."""
    return page.locator(".tabs [role=tab]").nth(index)


TAB_OPEN, TAB_UPCOMING, TAB_DONE, TAB_ALL = 0, 1, 2, 3


# ---- 준비 데이터 ----


def add_todo(
    live_server,
    title: str,
    due: str | None = None,
    remind_at: str | None = None,
    user: str = USER_ID,
) -> str:
    """CLAUDE.md "알림 있는 할 일 직접 넣기". 시계를 1초 옮겨 줄 순서를 정한다."""
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        kw = {} if remind_at is None else {"remind_at": remind_at}
        todo = container.todo_service.add(uow, user, title, due, **kw)
        uow.commit()
    live_server.clock.advance(seconds=1)
    return todo.id


def complete_todo(live_server, todo_id: str, user: str = USER_ID) -> None:
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        container.todo_service.complete(uow, user, todo_id)
        uow.commit()


def run_due(live_server):
    """CLAUDE.md "알림 보내기": 확인 작업 한 번."""
    return live_server.app.state.container.reminders.run_due()


def api_todo(base_url: str, todo_id: str, user: str = USER_ID) -> dict | None:
    with api(base_url, user) as c:
        r = c.get("/v1/todos")
    assert r.status_code == 200, r.text
    for item in r.json()["items"]:
        if item["id"] == todo_id:
            return item
    return None


def api_delete_todo(base_url: str, todo_id: str, user: str = USER_ID) -> None:
    with api(base_url, user) as c:
        r = c.delete(f"/v1/todos/{todo_id}")
    assert r.status_code in (200, 204), r.text


def idea(i: str, title: str, prompt: str) -> dict:
    return {"id": i, "title": title, "prompt": prompt}


IDEAS_A = [
    idea("qa-a1", "첫째 해볼 일", "첫째 문장을 채워 줘"),
    idea("qa-a2", "둘째 해볼 일", "둘째 문장을 채워 줘"),
    idea("qa-a3", "셋째 해볼 일", "셋째 문장을 채워 줘"),
]
IDEAS_B = [
    idea("qa-b1", "나중 응답 하나", "나중 하나"),
    idea("qa-b2", "나중 응답 둘", "나중 둘"),
    idea("qa-b3", "나중 응답 셋", "나중 셋"),
]


def ideas_body(items: list[dict]) -> str:
    return json.dumps({"items": items}, ensure_ascii=False)


def fulfill_ideas(route, items: list[dict]) -> None:
    route.fulfill(status=200, content_type="application/json", body=ideas_body(items))


def fulfill_error(route, status: int, code: str) -> None:
    route.fulfill(
        status=status,
        content_type="application/json",
        body=json.dumps({"error": {"code": code, "message": "x"}}),
    )


# ---- 요청 기록 ----


class Recorder:
    """페이지가 보낸 요청(메서드, URL, 몸통)을 차례로 모은다."""

    def __init__(self, page: Page) -> None:
        self.items: list[tuple[str, str, str | None]] = []
        page.on("request", lambda r: self.items.append((r.method, r.url, r.post_data)))

    def mark(self) -> int:
        return len(self.items)

    def count(self, pattern: re.Pattern[str], method: str = "GET", since: int = 0) -> int:
        return sum(1 for m, u, _ in self.items[since:] if m == method and pattern.search(u))

    def bodies(self, pattern: re.Pattern[str], method: str, since: int = 0) -> list[str | None]:
        return [b for m, u, b in self.items[since:] if m == method and pattern.search(u)]

    def urls(self, pattern: re.Pattern[str], method: str = "GET", since: int = 0) -> list[str]:
        return [u for m, u, _ in self.items[since:] if m == method and pattern.search(u)]

    def writes(self, since: int = 0) -> list[tuple[str, str]]:
        return [(m, u) for m, u, _ in self.items[since:] if m != "GET" and POST_ANY.search(u)]


# ---- 대비 (spec 3.3, WCAG 상대 휘도) ----

_COLORS_JS = """(el) => {
  const bgs = [];
  for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
    bgs.push(getComputedStyle(n).backgroundColor);
  }
  return { color: getComputedStyle(el).color, bgs };
}"""


def text_contrast(locator: Locator) -> float:
    """요소 글자색과 그 뒤에 실제로 보이는 바탕(조상 바탕색을 겹친 것)의 대비."""
    info = locator.evaluate(_COLORS_JS)
    base = (255.0, 255.0, 255.0)
    for raw in reversed(info["bgs"]):
        for c in parse_colors(raw):
            base = composite(c, base)
    fg = composite(parse_colors(info["color"])[0], base)
    return contrast(fg, base)
