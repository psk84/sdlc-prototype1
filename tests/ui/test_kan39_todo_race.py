"""KAN-39 (KAN-28 리뷰 R-14): 할 일 목록 응답이 순서가 바뀌어 와도 마지막 요청 결과만 보인다.

spec `docs/specs/KAN-42/spec.md` 6장. 같은 탭(OPEN)의 요청 두 개를 붙잡아 두고, 두 번째 응답을 먼저,
첫 응답(할 일을 더하기 전 내용)을 나중에 놓는다. 화면은 두 번째 응답 내용이어야 한다. CI만 돈다.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import USER_ID, enter_user_id, show_view, todos

pytestmark = pytest.mark.ui

TODO_LIST_URL = re.compile(r"/v1/todos(\?.*)?$")  # 목록 GET만


def _add(live_server, title: str) -> None:
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        container.todo_service.add(uow, USER_ID, title, None)
        uow.commit()
    live_server.clock.advance(seconds=1)


def _tab(page: Page, name: str):
    return page.get_by_role("tab", name=name, exact=True)


def test_r14_late_older_open_response_is_ignored(page: Page, live_server):
    _add(live_server, "먼저 있던 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(todos(page)).to_have_count(1)

    held: list[Route] = []

    def hold_open(route: Route) -> None:
        if route.request.method == "GET" and "status=OPEN" in route.request.url:
            held.append(route)
        else:
            route.continue_()

    page.route(TODO_LIST_URL, hold_open)

    _tab(page, "전체").click()
    expect(todos(page)).to_have_count(1)
    _tab(page, "OPEN").click()  # 첫 OPEN 요청 (붙잡힘)
    _wait_for(lambda: len(held) == 1, page)
    first = held[0].fetch()  # 할 일을 더하기 전 내용(1개)을 지금 받아 둔다

    _add(live_server, "나중에 더한 일")
    _tab(page, "전체").click()
    expect(todos(page)).to_have_count(2)
    _tab(page, "OPEN").click()  # 두 번째 OPEN 요청 (붙잡힘)
    _wait_for(lambda: len(held) == 2, page)

    held[1].continue_()  # 두 번째 응답 먼저: 2개
    expect(todos(page)).to_have_count(2)

    held[0].fulfill(response=first)  # 늦게 온 첫 응답: 1개였던 목록
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(todos(page)).to_have_count(2)
    expect(page.locator("#todo-list")).to_contain_text("나중에 더한 일")


def _wait_for(cond, page: Page, timeout_ms: int = 5000) -> None:
    waited = 0
    while not cond():
        if waited >= timeout_ms:
            raise AssertionError("붙잡은 요청 수가 기대와 다르다")
        page.wait_for_timeout(50)
        waited += 50
