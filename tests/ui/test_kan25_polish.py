"""KAN-25: 화면의 할 일 고치기·지우기 다듬기 (spec `docs/specs/KAN-25/spec.md` 3장 AC25-1~AC25-8).

spec이 AC25를 ui 테스트에 바로 매핑하므로 Dev가 쓴 테스트다. 할 일은 서버 서비스로 직접 넣고,
느린 응답·실패는 Playwright `page.route`로 만든다(실제 sleep 없이 응답을 붙잡았다가 놓는다).
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import USER_ID, enter_user_id, show_view, todos

pytestmark = pytest.mark.ui

TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TODO_LIST_URL = re.compile(r"/v1/todos(\?.*)?$")  # 목록 GET만 (PATCH·DELETE 경로 제외)


def _seed(live_server, *titles: str) -> list[str]:
    """할 일을 순서대로 넣고 id를 돌려준다. 순서를 정하려고 사이마다 시계를 1초 움직인다(I-15)."""
    container = live_server.app.state.container
    ids = []
    with container.uow_factory() as uow:
        for title in titles:
            ids.append(container.todo_service.add(uow, USER_ID, title, None).id)
            live_server.clock.advance(seconds=1)
        uow.commit()
    return ids


def _error(status: int, code: str):
    def handler(route: Route) -> None:
        route.fulfill(
            status=status,
            content_type="application/json",
            body=f'{{"error": {{"code": "{code}", "message": "x"}}}}',
        )

    return handler


def _todo_notice(page: Page):
    return page.locator("#todo-notice")


def _tab(page: Page, name: str):
    return page.get_by_role("tab", name=name, exact=True)


# ---- AC25-1, AC25-2 (R-7): 목록 조회 실패는 #todo-notice ----


def test_ac25_1_initial_list_failure_shows_todo_notice(page: Page, live_server):
    page.route(TODO_LIST_URL, _error(500, "INTERNAL_ERROR"))
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(_todo_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(page.locator("#notice")).to_be_hidden()


def test_ac25_2_tab_change_failure_then_success(page: Page, live_server):
    _seed(live_server, "탭 바꿀 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(todos(page)).to_have_count(1)
    page.route(TODO_LIST_URL, _error(500, "INTERNAL_ERROR"))
    _tab(page, "전체").click()
    expect(_todo_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(page.locator("#notice")).to_be_hidden()
    page.unroute(TODO_LIST_URL)
    _tab(page, "OPEN").click()
    expect(todos(page)).to_have_count(1)
    expect(_todo_notice(page)).to_be_hidden()


# ---- AC25-3, AC25-4 (R-9): 요청 중 버튼·탭 막기 ----


def _row(page: Page, todo_id: str):
    return page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')


def _hold(page: Page, method: str) -> list[Route]:
    """`method` 요청(할 일 하나 경로)을 붙잡아 둔다. 테스트가 직접 놓는다."""
    held: list[Route] = []

    def handler(route: Route) -> None:
        if route.request.method == method:
            held.append(route)
        else:
            route.continue_()

    page.route("**/v1/todos/*", handler)
    return held


def test_ac25_3_other_rows_and_tabs_blocked_while_saving(page: Page, live_server):
    a_id, b_id = _seed(live_server, "줄 A", "줄 B")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(todos(page)).to_have_count(2)
    held = _hold(page, "PATCH")
    a, b = _row(page, a_id), _row(page, b_id)
    a.locator('button[data-action="edit"]').click()
    a.locator('input[name="title"]').fill("줄 A 고침")
    a.locator('button[data-action="save"]').click()
    expect(b.locator('button[data-action="edit"]')).to_be_disabled()
    expect(b.locator('button[data-action="delete"]')).to_be_disabled()
    for name in ("OPEN", "DONE", "전체"):
        expect(_tab(page, name)).to_be_disabled()
    expect(a.locator('input[name="title"]')).to_be_enabled()  # 입력칸은 막지 않는다 (W-1)
    assert len(held) == 1
    held[0].continue_()
    expect(a).to_contain_text("줄 A 고침")
    expect(b.locator('button[data-action="edit"]')).to_be_enabled()
    for name in ("OPEN", "DONE", "전체"):
        expect(_tab(page, name)).to_be_enabled()
    b.locator('button[data-action="edit"]').click()
    expect(b.locator('input[name="title"]')).to_have_value("줄 B")


def test_ac25_4_tab_click_ignored_while_delete_pending_then_failure(page: Page, live_server):
    [todo_id] = _seed(live_server, "지울 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    held = _hold(page, "DELETE")
    row = _row(page, todo_id)
    row.locator('button[data-action="delete"]').click()
    row.locator('button[data-action="confirm-delete"]').click()
    all_tab = _tab(page, "전체")
    expect(all_tab).to_be_disabled()
    all_tab.click(force=True)  # 막힌 탭을 눌러도 바뀌지 않는다
    all_tab.dispatch_event("click")
    expect(_tab(page, "OPEN")).to_have_attribute("aria-selected", "true")
    assert len(held) == 1
    _error(500, "INTERNAL_ERROR")(held[0])
    expect(_todo_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(_tab(page, "OPEN")).to_have_attribute("aria-selected", "true")
    expect(row.locator('button[data-action="confirm-delete"]')).to_be_enabled()
    expect(row.locator('button[data-action="confirm-delete"]')).to_be_focused()  # 실패 초점 (R-10)
    expect(row.locator('button[data-action="cancel-delete"]')).to_be_enabled()
    expect(all_tab).to_be_enabled()


# ---- AC25-5 ~ AC25-8 (R-10): 키보드와 초점 ----


def _record_writes(page: Page) -> list:
    sent: list = []
    page.on(
        "request",
        lambda r: (
            sent.append(r) if r.method in ("PATCH", "DELETE") and "/v1/todos/" in r.url else None
        ),
    )
    return sent


def _api_titles(live_server) -> list[str]:
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        return [t.title for t in container.todo_service.list(uow, USER_ID, None)]


def test_ac25_5_enter_saves_and_focuses_edit_button(page: Page, live_server):
    [todo_id] = _seed(live_server, "엔터로 고칠 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    row = _row(page, todo_id)
    row.locator('button[data-action="edit"]').click()
    title = row.locator('input[name="title"]')
    expect(title).to_be_focused()
    title.fill("엔터로 고친 일")
    title.press("Enter")
    expect(row.locator(".title")).to_have_text("엔터로 고친 일")
    expect(row.locator('button[data-action="edit"]')).to_be_focused()
    assert _api_titles(live_server) == ["엔터로 고친 일"]


def test_ac25_6_escape_cancels_edit_without_request(page: Page, live_server):
    [todo_id] = _seed(live_server, "그대로 둘 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    sent = _record_writes(page)
    row = _row(page, todo_id)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("버릴 입력")
    row.locator('input[name="title"]').press("Escape")
    expect(page.locator('#todo-list input[name="title"]')).to_have_count(0)
    expect(row.locator(".title")).to_have_text("그대로 둘 일")
    expect(row.locator('button[data-action="edit"]')).to_be_focused()
    assert sent == []


def test_ac25_7_escape_cancels_delete_confirm_without_request(page: Page, live_server):
    [todo_id] = _seed(live_server, "남길 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    sent = _record_writes(page)
    row = _row(page, todo_id)
    row.locator('button[data-action="delete"]').click()
    confirm = row.locator('button[data-action="confirm-delete"]')
    expect(confirm).to_be_focused()
    page.keyboard.press("Escape")
    expect(confirm).to_have_count(0)
    expect(row.locator('button[data-action="edit"]')).to_be_focused()
    assert sent == []
    assert _api_titles(live_server) == ["남길 일"]


def _delete(page: Page, todo_id: str) -> None:
    row = _row(page, todo_id)
    row.locator('button[data-action="delete"]').click()
    row.locator('button[data-action="confirm-delete"]').click()
    expect(row).to_have_count(0)


def test_ac25_8_focus_after_delete_next_previous_then_list(page: Page, live_server):
    first, middle, last = _seed(live_server, "첫째", "가운데", "마지막")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(todos(page)).to_have_count(3)
    _delete(page, middle)  # 다음 줄로
    expect(_row(page, last).locator('button[data-action="edit"]')).to_be_focused()
    _delete(page, last)  # 다음 줄이 없으면 이전 줄로 (W-3)
    expect(_row(page, first).locator('button[data-action="edit"]')).to_be_focused()
    _delete(page, first)  # 남은 줄이 없으면 목록으로
    expect(page.locator("#todo-list")).to_be_focused()
    assert _api_titles(live_server) == []


def test_save_failure_focuses_title_input(page: Page, live_server):
    """R-10 표 "실패(입력값 유지)": 고치기 실패 뒤 초점은 그 줄 제목 칸."""
    [todo_id] = _seed(live_server, "실패할 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    page.route("**/v1/todos/*", _error(500, "INTERNAL_ERROR"))
    row = _row(page, todo_id)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("저장 안 될 제목")
    row.locator('button[data-action="save"]').click()
    expect(_todo_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(row.locator('input[name="title"]')).to_be_focused()
    expect(row.locator('input[name="title"]')).to_have_value("저장 안 될 제목")
