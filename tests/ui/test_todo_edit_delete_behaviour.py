"""KAN-13 spec 6장 중 AC9 밖의 화면 동작 (Dev). AC9는 QA 인수 테스트가 본다.

할 일은 서버 서비스로 직접 넣고, 오류는 Playwright `page.route`로 만든다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import USER_ID, api_todos, enter_user_id, todos

pytestmark = pytest.mark.ui

TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."


def _seed(live_server, *titles: str) -> None:
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        for title in titles:
            container.todo_service.add(uow, USER_ID, title, None)
        uow.commit()


def _patch_or_delete(request) -> bool:
    return request.method in ("PATCH", "DELETE") and "/v1/todos/" in request.url


def test_save_without_changes_sends_no_request(page: Page, live_server):
    _seed(live_server, "그대로 둘 일")
    enter_user_id(page, live_server.url)
    sent = []
    page.on("request", lambda r: sent.append(r) if _patch_or_delete(r) else None)
    # 고치기 상태에서는 제목이 입력칸 value라 텍스트로 찾을 수 없다. 순서로 찾는다.
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("  그대로 둘 일  ")
    row.locator('button[data-action="save"]').click()
    expect(page.locator('#todo-list input[name="title"]')).to_have_count(0)
    expect(row.locator('button[data-action="edit"]')).to_be_visible()
    assert sent == []


def test_editing_another_row_discards_previous_input(page: Page, live_server):
    _seed(live_server, "첫째 일", "둘째 일")
    enter_user_id(page, live_server.url)
    expect(todos(page)).to_have_count(2)
    # 같은 시각에 만든 할 일은 순서가 정해져 있지 않다. data-id로 찾는다.
    ids = {t["title"]: t["id"] for t in api_todos(live_server.url)}
    first = page.locator(f'#todo-list li.todo[data-id="{ids["첫째 일"]}"]')
    second = page.locator(f'#todo-list li.todo[data-id="{ids["둘째 일"]}"]')
    first.locator('button[data-action="edit"]').click()
    first.locator('input[name="title"]').fill("버릴 입력")
    second.locator('button[data-action="edit"]').click()
    expect(page.locator('#todo-list input[name="title"]')).to_have_count(1)
    expect(first).to_contain_text("첫째 일")
    expect(second.locator('input[name="title"]')).to_have_value("둘째 일")


def test_server_error_keeps_edit_state_and_input(page: Page, live_server):
    _seed(live_server, "고칠 일")
    enter_user_id(page, live_server.url)

    def fail(route: Route) -> None:
        route.fulfill(
            status=500,
            content_type="application/json",
            body='{"error": {"code": "INTERNAL_ERROR", "message": "x"}}',
        )

    page.route("**/v1/todos/*", fail)
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("새 제목")
    row.locator('button[data-action="save"]').click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(row.locator('input[name="title"]')).to_have_value("새 제목")
    expect(row.locator('button[data-action="save"]')).to_be_enabled()
    expect(page.locator("#notice")).to_be_hidden()
    assert api_todos(live_server.url)[0]["title"] == "고칠 일"


def test_tab_change_clears_todo_notice(page: Page, live_server):
    _seed(live_server, "알림 지울 일")
    enter_user_id(page, live_server.url)
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("")
    row.locator('button[data-action="save"]').click()
    expect(page.locator("#todo-notice")).to_be_visible()
    page.get_by_role("tab", name="전체", exact=True).click()
    expect(page.locator("#todo-notice")).to_be_hidden()
    expect(todos(page)).to_have_count(1)
