"""KAN-48 PR 6b-2(알림과 기록 보기의 알림 칸과 폴링) QA 인수 테스트 공통 도우미.

QA는 애플리케이션 코드(`app/**`)와 화면 HTML·JS·CSS, Dev의 새 화면 테스트를 읽지 않았다.
선택자는 spec `docs/specs/KAN-48/spec.md` 3.6·7.3·12.3과 PR #49 본문 "QA용 선택자" 표에 적힌
것과 접근성 이름만 쓴다. 기대 문구는 spec 7.3·11장, 정책서 8장에서 옮겼다. 폴링 회차는 Dev가
넘긴 하네스 `tests/ui/kan48_6b_helpers.py`(`pause_page_clock`, `next_poll`, `ReminderRequests`)로
돌린다. `GET /v1/reminders` 응답 모양은 KAN-47 spec 5.3.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from playwright.sync_api import Locator, Page, Route

from tests.ui.kan48_6b_helpers import REMINDERS_PATH, REMINDERS_URL

# ---- 기대 문구 (문서에서 옮김) ----

# spec 7.3, 11장 REMINDER_TEXTS
TEXT_SECTION = "알림"
TEXT_UPCOMING = "다가오는 알림"
TEXT_RECENT = "최근 알림"
TEXT_UPCOMING_EMPTY = "다가오는 알림이 없어요"
TEXT_RECENT_EMPTY = "지난 하루 동안 보낸 알림이 없어요"
TEXT_NEW = "새 알림"
TEXT_CLEAR = "끄기"
# spec 7.3 최근 알림 상태 글자 표, 11장 REMINDER_STATE_LABELS(최근 알림)
LABEL_SENT = "보냄"
LABEL_LATE = "늦은 알림"
LABEL_MISSED = "놓침"
# spec 3.6 탭 이름, 11장 VIEW_LABELS
TAB_RECORDS = "알림과 기록"
# 정책서 8장 화면 문구
TEXT_TODO_NOT_FOUND = "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요."
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."


def clear_name(title: str) -> str:
    """spec 7.3 버튼 "끄기"의 `aria-label` "{제목} 알림 끄기"."""
    return f"{title} 알림 끄기"


def badge_label(n: int) -> str:
    """spec 3.6·11장 "새 알림 {n}개"."""
    return f"{TEXT_NEW} {n}개"


# ---- 요청 경로 ----

CONVERSATION_LIST = re.compile(r"/v1/conversations(\?.*)?$")
TODO_LIST = re.compile(r"/v1/todos(\?.*)?$")
TODO_BRIEFING = re.compile(r"/v1/todos/briefing(\?.*)?$")


def messages_path(conversation_id: str) -> re.Pattern[str]:
    return re.compile(rf"/v1/conversations/{re.escape(conversation_id)}/messages(\?.*)?$")


# ---- 화면 요소 (PR #49 "QA용 선택자") ----


def section(page: Page) -> Locator:
    return page.locator("#reminder-section")


def upcoming_rows(page: Page) -> Locator:
    return page.locator("#upcoming-reminders li.reminder-row[data-todo-id]")


def upcoming_row(page: Page, todo_id: str) -> Locator:
    return page.locator(f'#upcoming-reminders li.reminder-row[data-todo-id="{todo_id}"]')


def recent_rows(page: Page) -> Locator:
    return page.locator("#recent-reminders li.reminder-row.fired[data-todo-id]")


def recent_new_rows(page: Page) -> Locator:
    return page.locator("#recent-reminders li.reminder-row.fired.is-new")


def upcoming_empty(page: Page) -> Locator:
    return page.locator("[data-testid=reminders-empty]")


def recent_empty(page: Page) -> Locator:
    return page.locator("[data-testid=recent-reminders-empty]")


def reminder_notice(page: Page) -> Locator:
    return page.locator("#reminder-notice")


def badge(page: Page) -> Locator:
    return page.locator("#records-badge")


def badge_sr(page: Page) -> Locator:
    return page.locator("#records-badge-label")


def records_tab(page: Page) -> Locator:
    return page.locator("#tab-records")


def clear_in(row: Locator) -> Locator:
    return row.get_by_role("button", name=TEXT_CLEAR)


def ids_of(rows: Locator) -> list[str]:
    return rows.evaluate_all("(els) => els.map((e) => e.dataset.todoId)")


def active_label(page: Page) -> dict:
    """지금 초점 요소의 id, aria-label, 계산된 outline-style."""
    return page.evaluate(
        """() => {
            const el = document.activeElement;
            if (!el || el === document.body) return {body: true};
            return {
                body: false,
                id: el.id || '',
                label: el.getAttribute('aria-label') || '',
                text: (el.textContent || '').trim(),
                outline: getComputedStyle(el).outlineStyle,
            };
        }"""
    )


# ---- GET /v1/reminders 몸통 (KAN-47 spec 5.3) ----


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def item(
    todo_id: str,
    title: str,
    *,
    remind_at: str = "2026-12-12T02:00:00Z",
    fired_at: str | None = "2026-12-12T02:00:10Z",
    state: str = "SENT",
    conversation_id: str | None = None,
    late: bool = False,
) -> dict:
    return {
        "todo_id": todo_id,
        "title": title,
        "remind_at": remind_at,
        "fired_at": fired_at,
        "state": state,
        "conversation_id": conversation_id,
        "late": late,
    }


def upcoming_item(todo_id: str, title: str, remind_at: str = "2026-12-13T00:00:00Z") -> dict:
    return item(todo_id, title, remind_at=remind_at, fired_at=None, state="SCHEDULED")


def body(now: str, upcoming: list | None = None, fired: list | None = None) -> dict:
    return {"now": now, "upcoming": upcoming or [], "fired": fired or []}


def fulfill(route: Route, payload: dict, status: int = 200) -> None:
    route.fulfill(
        status=status, content_type="application/json", body=json.dumps(payload, ensure_ascii=False)
    )


def error_payload(code: str) -> dict:
    return {"error": {"code": code, "message": "x"}}


class ReminderFeed:
    """`GET /v1/reminders` 응답을 테스트가 정한다.

    `body`를 바꾸면 다음 요청부터 그 몸통을 준다. `hold_next()` 뒤 첫 요청은 붙잡아 두고
    `release(i, 몸통)`으로 놓는다. `fail_next(status, code)`는 다음 한 요청을 실패로 준다.
    `requests`에는 (URL, 사용자 헤더)가 차례로 쌓인다.
    """

    def __init__(self, page: Page, first: dict) -> None:
        self.body = first
        self.requests: list[tuple[str, str | None]] = []
        self.held: list[Route] = []
        self._hold = 0
        self._fail: list[tuple[int, str]] = []
        page.route(REMINDERS_URL, self._handle)

    def _handle(self, route: Route) -> None:
        req = route.request
        self.requests.append((req.url, req.headers.get("x-user-id")))
        if self._hold:
            self._hold -= 1
            self.held.append(route)
            return
        if self._fail:
            status, code = self._fail.pop(0)
            fulfill(route, error_payload(code), status)
            return
        fulfill(route, self.body)

    def hold_next(self, n: int = 1) -> None:
        self._hold += n

    def fail_next(self, status: int = 500, code: str = "INTERNAL_ERROR") -> None:
        self._fail.append((status, code))

    def release(self, index: int, payload: dict) -> None:
        fulfill(self.held[index], payload)


class Requests:
    """페이지가 보낸 요청(메서드, URL, 사용자 헤더)을 차례로 모은다."""

    def __init__(self, page: Page) -> None:
        self.items: list[tuple[str, str, str | None]] = []
        page.on(
            "request",
            lambda r: self.items.append((r.method, r.url, r.headers.get("x-user-id"))),
        )

    def mark(self) -> int:
        return len(self.items)

    def count(self, pattern: re.Pattern[str], method: str = "GET", since: int = 0) -> int:
        return sum(1 for m, u, _ in self.items[since:] if m == method and pattern.search(u))

    def urls(self, pattern: re.Pattern[str], method: str = "GET", since: int = 0) -> list[str]:
        return [u for m, u, _ in self.items[since:] if m == method and pattern.search(u)]

    def reminder_reads(self, since: int = 0) -> list[tuple[str, str | None]]:
        return [(u, h) for m, u, h in self.items[since:] if m == "GET" and REMINDERS_PATH.search(u)]


def parse_since(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def minus_60(now: str) -> datetime:
    return parse_since(now) - timedelta(seconds=60)
