"""spec 3장 중 AC6 밖의 화면 동작 (Review R-1, R-4, KAN-10).

QA 인수 테스트(`test_ac6_*.py`)는 AC6만 본다. 여기서는 spec 3.1~3.4가 정한 나머지 동작을 확인한다.
INTERNAL_ERROR(500)는 서버 서비스를 바꿔치기해서 만들고,
네트워크 오류·401·404는 Playwright `page.route`로 만든다.
기대 문구는 정책서 8장 "화면 문구"에서 그대로 옮겼다.
"""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    api_todos,
    conversations,
    enter_user_id,
    id_dialog,
    message_input,
    messages,
    notice,
    open_with_stored_id,
    send_button,
    show_view,
    start_new_conversation,
    todos,
    tool_call,
    type_and_send,
)

pytestmark = pytest.mark.ui

TEXT_UNAUTHORIZED = "사용자 ID를 확인해 주세요. 영문, 숫자, -, _ 로 64자까지 쓸 수 있어요."
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
TEXT_NOT_FOUND = "대화를 찾을 수 없어요. 목록을 새로 고쳤어요."
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
NO_SELECTION_TITLE = "대화를 고르거나 새로 시작하세요"


def _error(status: int, code: str):
    body = json.dumps({"error": {"code": code, "message": "server text"}})

    def handler(route: Route) -> None:
        route.fulfill(status=status, content_type="application/json", body=body)

    return handler


def _is_list_request(request) -> bool:
    return request.method == "GET" and "/v1/conversations?" in request.url


def _selected(page: Page):
    return page.locator('#conversation-list li.conversation[aria-current="true"]')


# ---- spec 3.3 에러 표시 ----


def test_internal_error_shows_policy_text_and_keeps_input(page: Page, live_server, monkeypatch):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    # KAN-48 6a: 화면은 스트리밍 경로로 보낸다. 작업자가 부르는 run이 실패하면 error INTERNAL_ERROR.
    monkeypatch.setattr(live_server.app.state.container.chat, "run", boom)
    type_and_send(page, "남겨 둘 문장")

    expect(notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(message_input(page)).to_have_value("남겨 둘 문장")
    expect(messages(page)).to_have_count(0)
    expect(send_button(page)).to_be_enabled()


def test_network_error_shows_internal_text_and_keeps_input(page: Page, live_server):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    page.route("**/v1/conversations/*/messages/stream", lambda route: route.abort())

    type_and_send(page, "네트워크 문장")

    expect(notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(message_input(page)).to_have_value("네트워크 문장")
    expect(messages(page)).to_have_count(0)
    expect(send_button(page)).to_be_enabled()


def test_unauthorized_forgets_id_and_reopens_dialog(page: Page, live_server):
    page.route("**/v1/todos**", _error(401, "UNAUTHORIZED"))
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()
    page.get_by_label("사용자 ID", exact=True).fill("alice")
    page.get_by_role("button", name="시작하기", exact=True).click()

    expect(page.locator("#user-id-error")).to_have_text(TEXT_UNAUTHORIZED)
    expect(id_dialog(page)).to_be_visible()
    expect(page.locator("#user-id-label")).to_have_text("")
    assert page.evaluate("() => localStorage.getItem('aibo.userId')") is None


def test_not_found_when_opening_conversation_refreshes_list_and_clears_selection(
    page: Page, live_server
):
    gone_id = api_create_conversation(live_server.url, "없어질 대화")
    live_server.clock.advance(minutes=1)
    api_create_conversation(live_server.url, "최근 대화")
    open_with_stored_id(page, live_server.url)
    expect(conversations(page)).to_have_count(2)
    expect(_selected(page)).to_have_count(1)

    page.route(f"**/v1/conversations/{gone_id}/messages", _error(404, "CONVERSATION_NOT_FOUND"))
    with page.expect_request(_is_list_request):
        conversations(page).nth(1).click()

    expect(notice(page)).to_have_text(TEXT_NOT_FOUND)
    expect(_selected(page)).to_have_count(0)
    expect(page.locator("#chat-title")).to_have_text(NO_SELECTION_TITLE)


def test_not_found_when_sending_refreshes_list_clears_selection_and_keeps_input(
    page: Page, live_server
):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    page.route("**/v1/conversations/*/messages/stream", _error(404, "CONVERSATION_NOT_FOUND"))

    with page.expect_request(_is_list_request):
        type_and_send(page, "보낼 문장")

    expect(notice(page)).to_have_text(TEXT_NOT_FOUND)
    expect(_selected(page)).to_have_count(0)
    expect(page.locator("#chat-title")).to_have_text(NO_SELECTION_TITLE)
    expect(message_input(page)).to_have_value("보낼 문장")


# ---- spec 3 입력창: 4,000자 카운터, Enter·Shift+Enter ----


def test_char_counter_blocks_over_4000_and_shift_enter_adds_line(page: Page, live_server):
    sent: list[str] = []
    page.on("request", lambda r: sent.append(r.url) if r.method == "POST" else None)
    enter_user_id(page, live_server.url)

    message_input(page).fill("가" * 4000)
    expect(page.locator("#char-count")).to_have_text("4,000 / 4,000")
    expect(send_button(page)).to_be_enabled()

    message_input(page).fill("가" * 4001)
    expect(page.locator("#char-count")).to_have_text("4,001 / 4,000")
    expect(send_button(page)).to_be_disabled()
    message_input(page).press("Enter")
    expect(notice(page)).to_have_text(TEXT_INVALID_REQUEST)
    expect(message_input(page)).to_have_value("가" * 4001)

    message_input(page).fill("첫 줄")
    message_input(page).press("Shift+Enter")
    message_input(page).press_sequentially("둘째 줄")
    expect(message_input(page)).to_have_value("첫 줄\n둘째 줄")
    assert sent == []
    assert live_server.fake_llm.calls == []


# ---- spec 3 대화 목록: 한국 시간, 20개씩 더 보기, 제목은 글자 그대로 (POL-22) ----


def test_conversation_list_shows_kst_time_pages_by_20_and_titles_as_text(page: Page, live_server):
    html_title = "<b>태그 제목</b>"
    api_create_conversation(live_server.url, html_title)  # 03:00Z = 한국 12:00
    for i in range(20):
        live_server.clock.advance(minutes=1)
        api_create_conversation(live_server.url, f"대화 {i}")

    open_with_stored_id(page, live_server.url)
    expect(conversations(page)).to_have_count(20)
    expect(conversations(page).first.locator(".title")).to_have_text("대화 19")
    expect(conversations(page).first.locator(".time")).to_have_text("12-12 12:20")

    more = page.get_by_role("button", name="더 보기", exact=True)
    more.click()
    expect(conversations(page)).to_have_count(21)
    expect(more).to_be_hidden()
    last = conversations(page).last
    expect(last.locator(".title")).to_have_text(html_title)
    expect(last.locator(".time")).to_have_text("12-12 12:00")

    last.click()
    expect(page.locator("#chat-title")).to_have_text(html_title)
    expect(page.locator("#conversation-list b, #chat-title b")).to_have_count(0)


# ---- spec 3.1 ID 바꾸기, 화면의 ID 형식 검사 ----


def test_change_user_clears_screen_and_checks_id_format(page: Page, live_server):
    enter_user_id(page, live_server.url)
    live_server.fake_llm.queue("안녕하세요")
    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)

    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    expect(id_dialog(page)).to_be_visible()
    expect(conversations(page)).to_have_count(0)
    expect(messages(page)).to_have_count(0)
    assert page.evaluate("() => localStorage.getItem('aibo.userId')") is None

    page.get_by_label("사용자 ID", exact=True).fill("나쁜 ID")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(page.locator("#user-id-error")).to_have_text(TEXT_UNAUTHORIZED)
    expect(id_dialog(page)).to_be_visible()

    page.get_by_label("사용자 ID", exact=True).fill("bob")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(id_dialog(page)).to_be_hidden()
    expect(page.locator("#user-id-label")).to_have_text("bob")
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (준비만 바뀜)
    expect(page.get_by_text("할 일이 없어요.")).to_be_visible()
    expect(conversations(page)).to_have_count(0)


# ---- spec 3 할 일: 전체 탭, 기한 표시, 보기 전용 ----


def test_todo_panel_all_tab_due_date_and_row_actions(page: Page, live_server):
    enter_user_id(page, live_server.url)
    live_server.fake_llm.queue(
        tool_call("add_todo", {"title": "우유 사기", "due_date": "2026-12-13"}), "추가했어요."
    )
    type_and_send(page, "우유 사기 추가")
    expect(todos(page)).to_have_count(1)
    expect(todos(page).first.locator(".due")).to_have_text("기한 2026-12-13")

    live_server.fake_llm.queue(tool_call("add_todo", {"title": "빵 사기"}), "추가했어요.")
    type_and_send(page, "빵 사기 추가")
    expect(todos(page)).to_have_count(2)

    [bread] = [t for t in api_todos(live_server.url) if t["title"] == "빵 사기"]
    live_server.fake_llm.queue(tool_call("complete_todo", {"todo_id": bread["id"]}), "완료했어요.")
    type_and_send(page, "빵 사기 완료")
    expect(todos(page)).to_have_count(1)

    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (준비만 바뀜)
    page.get_by_role("tab", name="전체", exact=True).click()
    expect(todos(page)).to_have_count(2)
    expect(page.locator('#todo-list li.todo[data-status="DONE"]')).to_have_count(1)
    # KAN-13 spec 6.1: 보기 상태의 줄에는 고치기·지우기 버튼만 있다(완료 버튼·입력칸 없음).
    expect(page.locator("#todo-list input")).to_have_count(0)
    expect(page.locator("#todo-list button")).to_have_count(4)
    expect(page.locator('#todo-list button[data-action="edit"]')).to_have_count(2)
    expect(page.locator('#todo-list button[data-action="delete"]')).to_have_count(2)
