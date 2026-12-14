"""KAN-28 PR 3: 화면의 "오늘" 요약, 다가오는 일 탭, 반복 표시.

spec `docs/specs/KAN-28/spec.md` 6장.

Dev가 쓴 동작 테스트다. AC13 인수 테스트는 QA가 `tests/ui/test_ac13_*.py`로 따로 쓴다.
할 일은 서버 서비스로 직접 넣고(CLAUDE.md "가짜 어댑터 사용법"), 오늘은 2026-12-13(일) KST로 옮긴다.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import USER_ID, enter_user_id, show_view, todos

pytestmark = pytest.mark.ui

TODAY_NOW = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)  # 2026-12-13 10:00 KST (일요일)
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
MON_THU = {"kind": "WEEKLY", "weekdays": ["THU", "MON"]}


def _seed(live_server, title: str, due: str | None, repeat: dict | None = None) -> str:
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, USER_ID, title, due, repeat)
        uow.commit()
    live_server.clock.advance(seconds=1)
    return todo.id


def _count(page: Page, group: str):
    return page.locator(f'#todo-summary [data-group="{group}"] strong')


def _tab(page: Page, name: str):
    return page.get_by_role("tab", name=name, exact=True)


def _row(page: Page, todo_id: str):
    return page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')


def test_summary_counts_and_overdue_alert(page: Page, live_server):
    live_server.clock.set(TODAY_NOW)
    _seed(live_server, "지난 일", "2026-12-10")
    _seed(live_server, "오늘 일", "2026-12-13")
    _seed(live_server, "다음 주 일", "2026-12-16")
    _seed(live_server, "기한 없는 일", None)
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(page.locator("#todo-summary")).to_be_visible()
    expect(_count(page, "overdue")).to_have_text("1")
    expect(_count(page, "due_today")).to_have_text("1")
    expect(_count(page, "rest")).to_have_text("2")
    expect(page.locator('#todo-summary [data-group="overdue"]')).to_have_class("alert")
    expect(page.locator("#todo-summary")).to_have_attribute("aria-label", "오늘 요약")
    expect(page.get_by_role("group", name="오늘 요약")).to_be_visible()  # Review R-12


def test_empty_user_has_zero_summary_and_upcoming_empty_text(page: Page, live_server):
    live_server.clock.set(TODAY_NOW)
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    for group in ("overdue", "due_today", "rest"):
        expect(_count(page, group)).to_have_text("0")
    expect(page.locator('#todo-summary [data-group="overdue"]')).not_to_have_class("alert")
    expect(page.locator("#todo-empty")).to_have_text("할 일이 없어요.")
    _tab(page, "다가오는 일").click()
    expect(page.locator("#todo-empty")).to_have_text("7일 안에 마감인 할 일이 없어요.")
    expect(page.locator("#todo-empty")).to_be_visible()
    _tab(page, "전체").click()
    expect(page.locator("#todo-empty")).to_have_text("할 일이 없어요.")


def test_tab_order_and_upcoming_list_in_server_order(page: Page, live_server):
    live_server.clock.set(TODAY_NOW)
    late = _seed(live_server, "목요일 일", "2026-12-17")
    past = _seed(live_server, "지난 일", "2026-12-10")
    today = _seed(live_server, "오늘 일", "2026-12-13")
    _seed(live_server, "먼 일", "2026-12-25")
    _seed(live_server, "기한 없는 일", None)
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    names = page.locator(".tabs [role=tab]").all_text_contents()
    assert names == ["OPEN", "다가오는 일", "DONE", "전체"]
    _tab(page, "다가오는 일").click()
    expect(_tab(page, "다가오는 일")).to_have_attribute("aria-selected", "true")
    expect(todos(page)).to_have_count(3)
    ids = [todos(page).nth(i).get_attribute("data-id") for i in range(3)]
    assert ids == [past, today, late]
    expect(page.locator("#todo-list li.todo.overdue")).to_have_count(1)
    expect(_row(page, past)).to_have_class("todo overdue")


def test_overdue_class_on_open_tab_and_not_on_done(page: Page, live_server):
    live_server.clock.set(TODAY_NOW)
    past = _seed(live_server, "지난 일", "2026-12-10")
    done = _seed(live_server, "끝낸 지난 일", "2026-12-11")
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        container.todo_service.complete(uow, USER_ID, done)
        uow.commit()
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(_row(page, past)).to_have_class("todo overdue")
    _tab(page, "전체").click()
    expect(todos(page)).to_have_count(2)
    expect(page.locator("#todo-list li.todo.overdue")).to_have_count(1)
    expect(_row(page, done)).to_have_class("todo done")


def test_repeat_label_and_no_repeat_field_in_edit_form(page: Page, live_server):
    live_server.clock.set(TODAY_NOW)
    weekly = _seed(live_server, "주간 보고", "2026-12-14", MON_THU)
    daily = _seed(live_server, "물 마시기", None, {"kind": "DAILY"})
    plain = _seed(live_server, "보통 일", None)
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(_row(page, weekly).locator(".repeat")).to_have_text("반복 · 매주 월·목")
    expect(_row(page, daily).locator(".repeat")).to_have_text("반복 · 매일")
    expect(_row(page, plain).locator(".repeat")).to_have_count(0)
    _row(page, weekly).locator('button[data-action="edit"]').click()
    inputs = _row(page, weekly).locator("input")
    expect(inputs).to_have_count(2)  # 제목, 기한뿐 (spec 6.3)


def test_clearing_due_of_repeat_todo_shows_notice_without_request(page: Page, live_server):
    live_server.clock.set(TODAY_NOW)
    weekly = _seed(live_server, "주간 보고", "2026-12-14", {"kind": "WEEKLY", "weekdays": ["MON"]})
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    patches: list[str] = []
    page.on("request", lambda r: patches.append(r.url) if r.method == "PATCH" else None)
    row = _row(page, weekly)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="due_date"]').fill("")
    row.locator('button[data-action="save"]').click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INVALID_REQUEST)
    expect(row.locator('input[name="title"]')).to_have_value("주간 보고")
    assert patches == []


def test_summary_refreshes_after_delete_and_edit(page: Page, live_server):
    live_server.clock.set(TODAY_NOW)
    past = _seed(live_server, "지난 일", "2026-12-10")
    other = _seed(live_server, "다른 일", None)
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(_count(page, "overdue")).to_have_text("1")
    row = _row(page, past)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="due_date"]').fill("2026-12-13")
    row.locator('button[data-action="save"]').click()
    expect(_count(page, "overdue")).to_have_text("0")
    expect(_count(page, "due_today")).to_have_text("1")
    expect(page.locator('#todo-summary [data-group="overdue"]')).not_to_have_class("alert")
    expect(page.locator("#todo-list li.todo.overdue")).to_have_count(0)
    other_row = _row(page, other)
    other_row.locator('button[data-action="delete"]').click()
    other_row.locator('button[data-action="confirm-delete"]').click()
    expect(_count(page, "rest")).to_have_text("0")


def test_summary_failure_shows_todo_notice(page: Page, live_server):
    page.route(
        "**/v1/todos/briefing",
        lambda route: route.fulfill(
            status=500,
            content_type="application/json",
            body='{"error": {"code": "INTERNAL_ERROR", "message": "x"}}',
        ),
    )
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(page.locator("#notice")).to_be_hidden()


def test_late_summary_keeps_edit_input_and_marks_overdue_in_place(page: Page, live_server):
    """Review R-9: 요약 응답이 고치기 중에 늦게 와도 입력값·초점이 남고 기한 지남 표시만 붙는다."""
    live_server.clock.set(TODAY_NOW)
    past = _seed(live_server, "지난 일", "2026-12-10")
    held: list[Route] = []
    page.route("**/v1/todos/briefing", lambda route: held.append(route))
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    row = _row(page, past)
    expect(row).to_be_visible()
    expect(row).not_to_have_class(re.compile(r"\boverdue\b"))  # 브리핑 today를 아직 모른다
    row.locator('button[data-action="edit"]').click()
    title = row.locator('input[name="title"]')
    title.fill("고치는 중")
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(50)
    assert len(held) == 1
    held[0].continue_()
    expect(_count(page, "overdue")).to_have_text("1")
    expect(row).to_have_class(re.compile(r"\boverdue\b"))
    expect(title).to_have_value("고치는 중")
    expect(title).to_be_focused()
