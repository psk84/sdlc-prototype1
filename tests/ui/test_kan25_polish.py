"""KAN-25: 화면의 할 일 고치기·지우기 다듬기 (spec `docs/specs/KAN-25/spec.md` 3장 AC25-1~AC25-8).

spec이 AC25를 ui 테스트에 바로 매핑하므로 Dev가 쓴 테스트다. 할 일은 서버 서비스로 직접 넣고,
느린 응답·실패는 Playwright `page.route`로 만든다(실제 sleep 없이 응답을 붙잡았다가 놓는다).
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import USER_ID, enter_user_id, todos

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
    expect(_todo_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(page.locator("#notice")).to_be_hidden()


def test_ac25_2_tab_change_failure_then_success(page: Page, live_server):
    _seed(live_server, "탭 바꿀 일")
    enter_user_id(page, live_server.url)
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
    expect(row.locator('button[data-action="cancel-delete"]')).to_be_enabled()
    expect(all_tab).to_be_enabled()
