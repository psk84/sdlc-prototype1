"""S16 승인 영역 화면 (KAN-36 `AC16-10`)과 결정 버튼, 알림 표시 (KAN-42 spec 5.3, KAN-36 SQ-4).

spec `docs/specs/KAN-36/spec.md` 5.1·5.2·5.4, 8장 `AC16-10`(마지막 화면 PR). 실패 경로(404·409·503),
요청 중 버튼 잠금, 사용자 바꾸기 뒤 늦은 응답도 본다. CI `ui`에서만 돈다.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    USER_ID,
    api_create_conversation,
    api_todos,
    enter_user_id,
    message_input,
    open_with_stored_id,
    send_button,
    start_new_conversation,
    todos,
    tool_call,
)
from tests.ui.kan42_helpers import (
    APPROVALS_URL,
    DECISION_URL,
    TEXT_APPROVAL_ALREADY_DECIDED,
    TEXT_APPROVAL_NOT_FOUND,
    TEXT_LLM_UNAVAILABLE,
    TEXT_SEND_IN_PROGRESS,
    approval_area,
    approval_rows,
    ask_delete,
    choice,
    decide_via_api,
    error_route,
    pending_approvals,
    seed_todo,
    send_via_api,
    wait_until,
)

pytestmark = pytest.mark.ui


def _notices(page: Page):
    return page.locator("#message-list .message.notice")


# ---- AC16-10 ----


def test_ac16_10_pending_request_shown_outside_chat_with_three_choices(page: Page, live_server):
    ask_delete(live_server, "보고서")  # 요청 시각 2026-12-12 12:00 KST
    open_with_stored_id(page, live_server.url)

    area = approval_area(page)
    expect(area).to_be_visible()
    expect(page.locator(".chat #approval-area, .todos #approval-area")).to_have_count(0)  # 대화 밖
    rows = approval_rows(page)
    expect(rows).to_have_count(1)
    row = rows.first
    expect(row.locator(".approval-what")).to_have_text(
        "할 일 지우기 · 보고서"
    )  # 무엇을, 어떤 할 일에
    expect(row.locator(".approval-time")).to_have_text(  # 언제 (요청, 만료 24시간)
        "요청 2026-12-12 12:00 · 2026-12-13 12:00까지"
    )
    expect(choice(page, "ONCE")).to_have_text("한 번 허용")
    expect(choice(page, "CONVERSATION")).to_have_text("이 대화 동안 허용")
    expect(choice(page, "DENY")).to_have_text("거부")
    expect(row.locator("button")).to_have_count(3)


def test_ac16_10_no_pending_request_hides_area(page: Page, live_server):
    enter_user_id(page, live_server.url)
    expect(page.locator("#user-id-label")).to_have_text(USER_ID)
    page.wait_for_load_state("networkidle")
    expect(approval_area(page)).to_be_hidden()
    expect(approval_rows(page)).to_have_count(0)


def test_ac16_10_request_made_on_screen_appears_after_answer(page: Page, live_server):
    todo_id = seed_todo(live_server, "견적서")
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    expect(approval_area(page)).to_be_hidden()
    live_server.fake_llm.queue(tool_call("delete_todo", {"todo_id": todo_id}), "승인이 필요해요.")
    message_input(page).fill("견적서 지워줘")
    send_button(page).click()
    expect(approval_rows(page)).to_have_count(1)
    expect(approval_rows(page).first).to_contain_text("할 일 지우기 · 견적서")
    expect(todos(page)).to_have_count(1)  # 승인 전에는 지워지지 않는다


def test_ac16_10_title_html_is_shown_as_text(page: Page, live_server):
    title = "<b>굵게</b><img src=x onerror=alert(1)>"
    ask_delete(live_server, title)
    open_with_stored_id(page, live_server.url)
    expect(approval_rows(page).first).to_contain_text(title)
    expect(approval_area(page).locator("b")).to_have_count(0)
    expect(approval_area(page).locator("img")).to_have_count(0)


# ---- 결정 (KAN-36 spec 5.2, SQ-4) ----


def test_ac16_2_approve_once_runs_delete_and_appends_notice_to_open_conversation(
    page: Page, live_server
):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)  # 그 대화가 열린다
    expect(page.locator("#message-list li.message")).to_have_count(2)
    expect(todos(page)).to_have_count(1)
    llm_calls = len(live_server.fake_llm.calls)

    choice(page, "ONCE").click()

    expect(approval_rows(page)).to_have_count(0)
    expect(approval_area(page)).to_be_hidden()
    expect(_notices(page)).to_have_count(1)
    expect(_notices(page)).to_contain_text('할 일 "보고서"을(를) 지웠어요.')
    expect(page.locator("#message-list li.message").last).to_have_attribute("data-role", "notice")
    expect(todos(page)).to_have_count(0)  # 할 일 영역도 다시 읽는다
    assert api_todos(live_server.url) == []
    assert len(live_server.fake_llm.calls) == llm_calls  # LLM 호출 없음 (AC16-2)


def test_ac16_3_deny_keeps_todo_and_appends_deny_notice(page: Page, live_server):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    choice(page, "DENY").click()
    expect(approval_rows(page)).to_have_count(0)
    expect(_notices(page)).to_have_count(1)
    expect(_notices(page)).to_contain_text('할 일 "보고서" 지우기를 거부했어요.')
    expect(todos(page)).to_have_count(1)


def test_ac16_4_conversation_scope_choice_is_sent(page: Page, live_server):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    with page.expect_request(DECISION_URL) as request:
        choice(page, "CONVERSATION").click()
    assert request.value.post_data_json == {"choice": "CONVERSATION"}
    expect(_notices(page)).to_have_count(1)


def test_ac16_10_notice_not_appended_when_another_conversation_is_open(page: Page, live_server):
    conv_a, _ = ask_delete(live_server, "보고서")
    conv_b = api_create_conversation(live_server.url)
    send_via_api(live_server, conv_b, "다른 대화예요.")  # 가장 최근 대화 → 화면이 B를 연다
    open_with_stored_id(page, live_server.url)
    conversations = page.locator("#conversation-list li.conversation")
    expect(conversations.first).to_have_attribute("data-id", conv_b)
    expect(conversations.first).to_have_attribute("aria-current", "true")
    order_before = conversations.evaluate_all("items => items.map(i => i.dataset.id)")

    choice(page, "ONCE").click()
    expect(approval_rows(page)).to_have_count(0)
    page.wait_for_timeout(300)
    expect(_notices(page)).to_have_count(0)
    # 대화 목록은 다시 읽지 않는다 (SQ-4)
    assert conversations.evaluate_all("items => items.map(i => i.dataset.id)") == order_before

    page.locator(f'#conversation-list li.conversation[data-id="{conv_a}"]').click()
    expect(_notices(page)).to_have_count(1)  # 그 대화를 열면 서버에서 읽어 보인다


# ---- 실패 경로 ----


def test_ac16_5_already_decided_shows_text_and_reloads_list(page: Page, live_server):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)
    decide_via_api(
        live_server, pending_approvals(live_server)[0]["id"], "DENY"
    )  # 다른 곳에서 먼저 결정

    choice(page, "ONCE").click()
    expect(page.locator("#approval-notice")).to_have_text(TEXT_APPROVAL_ALREADY_DECIDED)
    expect(approval_rows(page)).to_have_count(0)
    expect(approval_area(page)).to_be_visible()  # 문구가 보이도록 영역은 남는다
    expect(page.locator("#notice")).to_be_hidden()
    expect(todos(page)).to_have_count(1)


def test_ac16_5_expired_request_shows_already_decided_text(page: Page, live_server):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)
    live_server.clock.advance(hours=24)
    choice(page, "ONCE").click()
    expect(page.locator("#approval-notice")).to_have_text(TEXT_APPROVAL_ALREADY_DECIDED)
    expect(approval_rows(page)).to_have_count(0)
    expect(todos(page)).to_have_count(1)


def test_ac16_5_not_found_shows_text_and_reloads_list(page: Page, live_server):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    page.route(DECISION_URL, error_route(404, "APPROVAL_NOT_FOUND"))
    with page.expect_response(APPROVALS_URL):  # 목록을 다시 읽는다
        choice(page, "ONCE").click()
    expect(page.locator("#approval-notice")).to_have_text(TEXT_APPROVAL_NOT_FOUND)
    expect(approval_rows(page)).to_have_count(1)  # 서버에는 아직 결정 전


@pytest.mark.parametrize(
    ("status", "code", "text"),
    [
        (409, "SEND_IN_PROGRESS", TEXT_SEND_IN_PROGRESS),
        (503, "LLM_UNAVAILABLE", TEXT_LLM_UNAVAILABLE),
    ],
)
def test_ac16_10_other_failure_keeps_request_and_unlocks_buttons(
    page: Page, live_server, status: int, code: str, text: str
):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    page.route(DECISION_URL, error_route(status, code))
    choice(page, "DENY").click()
    expect(page.locator("#approval-notice")).to_have_text(text)
    expect(approval_rows(page)).to_have_count(1)
    for value in ("ONCE", "CONVERSATION", "DENY"):
        expect(choice(page, value)).to_be_enabled()
    expect(_notices(page)).to_have_count(0)

    page.unroute(DECISION_URL)  # 다시 결정할 수 있다 (W-4)
    choice(page, "DENY").click()
    expect(approval_rows(page)).to_have_count(0)
    expect(page.locator("#approval-notice")).to_be_hidden()
    expect(_notices(page)).to_have_count(1)


def test_ac16_10_buttons_locked_while_deciding(page: Page, live_server):
    ask_delete(live_server, "보고서")
    ask_delete(live_server, "회의록")
    open_with_stored_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(2)

    held: list[Route] = []
    page.route(DECISION_URL, lambda route: held.append(route))
    choice(page, "ONCE", row=0).click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 결정 요청")
    buttons = approval_rows(page).locator("button")
    expect(buttons).to_have_count(6)
    for i in range(6):
        expect(buttons.nth(i)).to_be_disabled()  # 두 줄 모두

    held[0].continue_()
    expect(approval_rows(page)).to_have_count(1)
    for value in ("ONCE", "CONVERSATION", "DENY"):
        expect(choice(page, value)).to_be_enabled()
    assert len(held) == 1  # 잠긴 동안 다른 결정 요청은 없었다


def test_ac16_10_list_failure_shows_text_in_area(page: Page, live_server):
    page.route(APPROVALS_URL, error_route(500, "INTERNAL_ERROR"))
    open_with_stored_id(page, live_server.url)
    expect(approval_area(page)).to_be_visible()
    expect(page.locator("#approval-notice")).to_have_text(
        "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
    )
    expect(page.locator("#notice")).to_be_hidden()
    expect(page.locator("#todo-notice")).to_be_hidden()


# ---- 늦은 응답 (I-21) ----


def test_ac16_10_late_list_response_after_user_switch_is_dropped(page: Page, live_server):
    ask_delete(live_server, "앨리스 할 일")
    held: list[Route] = []

    def hold_first(route: Route) -> None:
        if not held:
            held.append(route)
        else:
            route.continue_()

    page.route(APPROVALS_URL, hold_first)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="붙잡은 목록 요청")

    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    page.get_by_label("사용자 ID", exact=True).fill("bob")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(page.locator("#user-id-label")).to_have_text("bob")

    held[0].continue_()  # alice 목록이 늦게 온다
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(approval_rows(page)).to_have_count(0)
    expect(approval_area(page)).to_be_hidden()
    expect(page.locator("body")).not_to_contain_text("앨리스 할 일")


def test_ac16_10_stale_list_response_does_not_bring_back_decided_request(page: Page, live_server):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)

    # 다음 목록 요청(메시지 전송 뒤)을 붙잡아 결정 전 내용을 받아 둔 뒤, 결정하고, 늦게 놓는다.
    held: list[Route] = []
    page.route(APPROVALS_URL, lambda route: held.append(route) if not held else route.continue_())
    live_server.fake_llm.queue("네")
    message_input(page).fill("안녕")
    send_button(page).click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 목록 요청")
    stale = held[0].fetch()  # 아직 결정 전: 1개

    choice(page, "ONCE").click()
    expect(_notices(page)).to_have_count(1)
    expect(approval_rows(page)).to_have_count(0)

    held[0].fulfill(response=stale)
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(approval_rows(page)).to_have_count(0)  # 결정 뒤 다시 읽은 목록이 이긴다


def test_ac16_10_notice_survives_message_load_that_started_before_decision(page: Page, live_server):
    # Review R-7: 대화를 고른 뒤 메시지 목록 응답이 오기 전에 결정하면, 결정 전 내용의 늦은 응답이
    # 붙여 둔 알림을 덮지 않아야 한다 (KAN-42 spec 5.3, KAN-36 SQ-4).
    conv_a, _ = ask_delete(live_server, "보고서")
    conv_b = api_create_conversation(live_server.url)
    send_via_api(live_server, conv_b, "다른 대화예요.")  # 화면은 B를 먼저 연다
    open_with_stored_id(page, live_server.url)
    conversations = page.locator("#conversation-list li.conversation")
    expect(conversations.first).to_have_attribute("aria-current", "true")
    expect(approval_rows(page)).to_have_count(1)

    held: list[Route] = []
    messages_url = re.compile(rf"/v1/conversations/{conv_a}/messages$")
    page.route(messages_url, lambda route: held.append(route))
    page.locator(f'#conversation-list li.conversation[data-id="{conv_a}"]').click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 메시지 목록 요청")
    stale = held[0].fetch()  # 결정 전 내용: 사용자 메시지와 비서 답변 2개

    choice(page, "ONCE").click()
    expect(_notices(page)).to_have_count(1)

    held[0].fulfill(response=stale)
    held[0].request.response()
    page.wait_for_timeout(300)
    messages = page.locator("#message-list li.message")
    expect(messages).to_have_count(3)
    expect(_notices(page)).to_have_count(1)
    expect(_notices(page)).to_contain_text('할 일 "보고서"을(를) 지웠어요.')
    expect(messages.last).to_have_attribute("data-role", "notice")
