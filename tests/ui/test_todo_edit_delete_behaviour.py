"""KAN-13 spec 6장 중 AC9 밖의 화면 동작 (Dev). AC9는 QA 인수 테스트가 본다.

할 일은 서버 서비스로 직접 넣고, 오류는 Playwright `page.route`로 만든다.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import USER_ID, api_todos, enter_user_id, id_dialog, show_view, todos

pytestmark = pytest.mark.ui

TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
TODO_LIST_URL = re.compile(r"/v1/todos(\?.*)?$")  # 목록 GET만 (PATCH·DELETE 경로 제외)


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
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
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
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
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
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)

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
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("")
    row.locator('button[data-action="save"]').click()
    expect(page.locator("#todo-notice")).to_be_visible()
    page.get_by_role("tab", name="전체", exact=True).click()
    expect(page.locator("#todo-notice")).to_be_hidden()
    expect(todos(page)).to_have_count(1)


def _error(status: int, code: str):
    def handler(route: Route) -> None:
        route.fulfill(
            status=status,
            content_type="application/json",
            body=f'{{"error": {{"code": "{code}", "message": "x"}}}}',
        )

    return handler


# ---- Review (KAN-13 PR 2): spec 6.1 중 테스트가 없던 동작 ----


def test_server_400_shows_invalid_request_and_keeps_input(page: Page, live_server):
    _seed(live_server, "고칠 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    page.route("**/v1/todos/*", _error(400, "INVALID_REQUEST"))
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("서버가 거절할 제목")
    row.locator('button[data-action="save"]').click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INVALID_REQUEST)
    expect(row.locator('input[name="title"]')).to_have_value("서버가 거절할 제목")
    expect(row.locator('button[data-action="save"]')).to_be_enabled()


def test_unauthorized_on_delete_resets_user(page: Page, live_server):
    _seed(live_server, "지울 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    page.route("**/v1/todos/*", _error(401, "UNAUTHORIZED"))
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="delete"]').click()
    row.locator('button[data-action="confirm-delete"]').click()
    expect(id_dialog(page)).to_be_visible()
    assert page.evaluate("localStorage.getItem('aibo.userId')") is None
    expect(todos(page)).to_have_count(0)


def test_row_buttons_disabled_while_request_pending(page: Page, live_server):
    _seed(live_server, "기다릴 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    pending: list[Route] = []

    # PATCH만 붙잡는다. 저장 뒤 다시 읽는 GET /v1/todos/briefing도 이 경로에 걸린다
    # (KAN-28 Review R-10).
    def hold_patch(route: Route) -> None:
        if route.request.method == "PATCH":
            pending.append(route)
        else:
            route.continue_()

    page.route("**/v1/todos/*", hold_patch)
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("바뀐 일")
    row.locator('button[data-action="save"]').click()
    expect(row.locator('button[data-action="save"]')).to_be_disabled()
    expect(row.locator('button[data-action="cancel"]')).to_be_disabled()
    assert len(pending) == 1
    pending[0].continue_()
    expect(todos(page).first).to_contain_text("바뀐 일")
    expect(page.locator('#todo-list input[name="title"]')).to_have_count(0)
    # 요약까지 다시 읽은 뒤 풀린다.
    expect(row.locator('button[data-action="edit"]')).to_be_enabled()


def test_reload_failure_after_save_leaves_row_usable(page: Page, live_server):
    """R-5: 고치기 성공 뒤 목록 다시 조회가 실패해도 줄이 막힌 고치기 상태로 남지 않는다."""
    _seed(live_server, "고칠 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(todos(page)).to_have_count(1)
    page.route(TODO_LIST_URL, _error(500, "INTERNAL_ERROR"))
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("고친 일")
    row.locator('button[data-action="save"]').click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(page.locator("#notice")).to_be_hidden()
    expect(page.locator('#todo-list input[name="title"]')).to_have_count(0)
    expect(row.locator('button[data-action="edit"]')).to_be_enabled()
    expect(row.locator('button[data-action="delete"]')).to_be_enabled()
    assert api_todos(live_server.url)[0]["title"] == "고친 일"


def test_reload_failure_after_delete_removes_row(page: Page, live_server):
    """R-5: 지우기 성공 뒤 목록 다시 조회가 실패해도 지운 줄은 사라지고 남은 줄은 쓸 수 있다."""
    _seed(live_server, "지울 일", "남길 일")
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    expect(todos(page)).to_have_count(2)
    ids = {t["title"]: t["id"] for t in api_todos(live_server.url)}
    page.route(TODO_LIST_URL, _error(500, "INTERNAL_ERROR"))
    row = page.locator(f'#todo-list li.todo[data-id="{ids["지울 일"]}"]')
    row.locator('button[data-action="delete"]').click()
    row.locator('button[data-action="confirm-delete"]').click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(page.locator("#notice")).to_be_hidden()
    expect(todos(page)).to_have_count(1)
    kept = page.locator(f'#todo-list li.todo[data-id="{ids["남길 일"]}"]')
    expect(kept.locator('button[data-action="edit"]')).to_be_enabled()
    assert [t["title"] for t in api_todos(live_server.url)] == ["남길 일"]


def test_partial_due_date_is_rejected_not_cleared(page: Page, live_server):
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        container.todo_service.add(uow, USER_ID, "기한 있는 일", "2026-12-20")
        uow.commit()
    enter_user_id(page, live_server.url)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    sent = []
    page.on("request", lambda r: sent.append(r) if _patch_or_delete(r) else None)
    row = page.locator("#todo-list li.todo").first
    row.locator('button[data-action="edit"]').click()
    due = row.locator('input[name="due_date"]')
    due.focus()
    page.keyboard.press("Backspace")  # 한 칸(월/일/연)만 지워 덜 입력된 날짜를 만든다
    assert due.evaluate("el => el.validity.badInput") is True
    row.locator('button[data-action="save"]').click()
    expect(page.locator("#todo-notice")).to_be_visible()
    expect(row.locator('input[name="due_date"]')).to_be_visible()
    assert sent == []
    assert api_todos(live_server.url)[0]["due_date"] == "2026-12-20"
