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
