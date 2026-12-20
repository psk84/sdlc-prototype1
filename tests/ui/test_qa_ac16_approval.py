"""QA 인수 테스트: S16 승인 요청 처리의 화면 쪽 (KAN-36).

기준: 기획서 AC16-10과 AC16-2·3·4·5·9의 "화면에서" 결정, 정책서 POL-42~44, 정책서 8장 화면 문구,
spec KAN-36 4.7(알림 문구)·SQ-4, spec KAN-42 5.3. 애플리케이션 코드를 읽지 않고 PR #33
"QA용 선택자 목록"과 화면 글자만 쓴다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import threading

import pytest
from playwright.sync_api import Page, Route, expect

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from tests.ui.ac6_helpers import (
    USER_ID,
    api_create_conversation,
    api_todos,
    conversations,
    enter_user_id,
    messages,
    start_new_conversation,
    tool_call,
    type_and_send,
    wait_sent,
    waiting_indicator,
)
from tests.ui.kan42_helpers import ask_delete, decide_via_api, pending_approvals, seed_todo
from tests.ui.qa_kan42_helpers import (
    APPROVAL_LIST_URL,
    CHOICE_LABELS,
    KST_NOW,
    TEXT_AI_BADGE,
    TEXT_APPROVAL_ALREADY_DECIDED,
    TEXT_SEND_IN_PROGRESS,
    approval_area,
    approval_rows,
    change_user,
    choice_button,
    notice_deleted,
    notice_denied,
    notice_messages,
    todo_rows_titled,
    wait_until,
)

pytestmark = pytest.mark.ui

ASSISTANT_ASKS = "지우려면 승인이 필요해요. 승인 영역에서 골라 주세요."


def _todo_titles(live_server) -> list[str]:
    return [t["title"] for t in api_todos(live_server.url)]


def _expect_notice(page: Page, text: str) -> None:
    notice = notice_messages(page)
    expect(notice).to_have_count(1)
    expect(notice.locator(".message-text")).to_have_text(text)
    expect(notice.locator("[data-testid=ai-badge]")).to_have_count(0)  # AI 답변 표시 아님


# ---- AC16-10 ----


def test_ac16_10_open_screen_shows_pending_request_outside_conversation(page: Page, live_server):
    ask_delete(live_server, "보고서")
    [approval] = pending_approvals(live_server)

    enter_user_id(page, live_server.url)
    area = approval_area(page)
    expect(area).to_be_visible()
    # 대화 밖: 메시지 목록 안에 있지 않다
    expect(page.locator("#message-list #approval-area")).to_have_count(0)
    expect(page.locator("#message-list li.approval-row")).to_have_count(0)

    expect(approval_rows(page)).to_have_count(1)
    row = approval_rows(page).first
    expect(row).to_have_attribute("data-id", approval["id"])
    # 무엇을(도구), 어떤 할 일에(제목), 언제(요청 시각, 한국 시간)
    expect(row.locator(".approval-what")).to_contain_text("할 일 지우기")
    expect(row.locator(".approval-what")).to_contain_text("보고서")
    expect(row.locator(".approval-time")).to_contain_text(KST_NOW)
    # 세 가지 선택지 (POL-43)
    for value, label in CHOICE_LABELS.items():
        button = choice_button(page, value)
        expect(button).to_be_visible()
        expect(button).to_be_enabled()
        expect(button).to_have_text(label)
    expect(row.locator("[data-choice]")).to_have_count(3)


def test_ac16_10_each_pending_request_has_its_own_row(page: Page, live_server):
    conv_id, _ = ask_delete(live_server, "보고서")
    ask_delete(live_server, "회의록", conversation_id=conv_id)
    ids = {a["id"] for a in pending_approvals(live_server)}
    assert len(ids) == 2

    enter_user_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(2)
    shown = set(approval_rows(page).evaluate_all("els => els.map(e => e.dataset.id)"))
    assert shown == ids
    expect(approval_area(page)).to_contain_text("보고서")
    expect(approval_area(page)).to_contain_text("회의록")
    for i in range(2):
        expect(approval_rows(page).nth(i).locator("[data-choice]")).to_have_count(3)


def test_ac16_10_request_made_in_conversation_on_screen_appears_in_area(page: Page, live_server):
    todo_id = seed_todo(live_server, "보고서")
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    expect(approval_rows(page)).to_have_count(0)

    live_server.fake_llm.queue(tool_call("delete_todo", {"todo_id": todo_id}), ASSISTANT_ASKS)
    type_and_send(page, "보고서 지워줘")
    expect(messages(page)).to_have_count(2)
    expect(messages(page).last).to_contain_text(ASSISTANT_ASKS)

    # 할 일은 아직 그대로이고, 승인 영역에 요청이 보인다
    expect(todo_rows_titled(page, "보고서")).to_have_count(1)
    expect(approval_rows(page)).to_have_count(1)
    expect(approval_rows(page).first.locator(".approval-what")).to_contain_text("보고서")


# ---- AC16-2 화면에서 "한 번 허용" (전체 흐름) ----


def test_ac16_2_allow_once_on_screen_deletes_and_shows_notice(page: Page, live_server):
    todo_id = seed_todo(live_server, "보고서")
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    live_server.fake_llm.queue(tool_call("delete_todo", {"todo_id": todo_id}), ASSISTANT_ASKS)
    type_and_send(page, "보고서 지워줘")
    expect(messages(page)).to_have_count(2)
    expect(todo_rows_titled(page, "보고서")).to_have_count(1)
    # 영역이 바로 갱신되는지는 AC16-10 테스트가 본다. 여기서는 흐름만 보려고 필요하면 다시 연다
    if approval_rows(page).count() == 0:
        page.reload()
        conversations(page).first.click()
    expect(approval_rows(page)).to_have_count(1)

    live_server.clock.advance(seconds=1)
    choice_button(page, "ONCE").click()

    # 줄이 사라지고, 할 일이 없어지고, 열린 대화에 알림이 붙는다(AI 답변 표시 없음)
    expect(approval_rows(page)).to_have_count(0)
    expect(todo_rows_titled(page, "보고서")).to_have_count(0)
    _expect_notice(page, notice_deleted("보고서"))
    expect(messages(page)).to_have_count(3)
    expect(messages(page).last).to_have_attribute("data-role", "notice")
    # 비서 답변의 AI 표시는 그대로 하나
    expect(page.locator("#message-list [data-testid=ai-badge]")).to_have_text([TEXT_AI_BADGE])

    assert "보고서" not in _todo_titles(live_server)
    assert pending_approvals(live_server) == []

    # 다시 열어도 알림은 대화에 남아 있다(서버에 저장)
    page.reload()
    conversations(page).first.click()
    _expect_notice(page, notice_deleted("보고서"))
    expect(approval_rows(page)).to_have_count(0)


def test_ac16_2_notice_is_added_only_to_its_own_open_conversation(page: Page, live_server):
    ask_delete(live_server, "보고서")
    live_server.clock.advance(seconds=1)
    api_create_conversation(live_server.url, "다른 대화")

    enter_user_id(page, live_server.url)
    # 다른 대화(B)를 연 채로 허용 → B에는 알림이 붙지 않는다 (spec 5.3, KAN-36 SQ-4)
    conversations(page).filter(has_text="다른 대화").click()
    expect(messages(page)).to_have_count(0)
    choice_button(page, "ONCE").click()
    expect(approval_rows(page)).to_have_count(0)
    expect(todo_rows_titled(page, "보고서")).to_have_count(0)
    page.wait_for_timeout(300)
    expect(notice_messages(page)).to_have_count(0)
    expect(messages(page)).to_have_count(0)

    # 요청이 생긴 대화(A)를 열면 알림이 있다
    conversations(page).filter(has_not_text="다른 대화").click()
    _expect_notice(page, notice_deleted("보고서"))


# ---- AC16-3 화면에서 "거부" ----


def test_ac16_3_deny_on_screen_keeps_todo_and_shows_notice(page: Page, live_server):
    ask_delete(live_server, "보고서")
    enter_user_id(page, live_server.url)
    conversations(page).first.click()
    expect(approval_rows(page)).to_have_count(1)

    choice_button(page, "DENY").click()

    expect(approval_rows(page)).to_have_count(0)
    expect(todo_rows_titled(page, "보고서")).to_have_count(1)
    _expect_notice(page, notice_denied("보고서"))
    assert "보고서" in _todo_titles(live_server)
    assert pending_approvals(live_server) == []


# ---- AC16-4 화면에서 "이 대화 동안 허용" ----


def test_ac16_4_allow_for_conversation_on_screen_skips_next_request(page: Page, live_server):
    second_id = seed_todo(live_server, "회의록")
    ask_delete(live_server, "보고서")
    enter_user_id(page, live_server.url)
    conversations(page).first.click()

    choice_button(page, "CONVERSATION").click()
    expect(approval_rows(page)).to_have_count(0)
    expect(todo_rows_titled(page, "보고서")).to_have_count(0)
    _expect_notice(page, notice_deleted("보고서"))

    # 같은 대화의 다음 삭제는 승인 요청 없이 실행된다
    live_server.clock.advance(seconds=1)
    live_server.fake_llm.queue(tool_call("delete_todo", {"todo_id": second_id}), "지웠어요.")
    type_and_send(page, "회의록 지워줘")
    # 준비 바뀜(KAN-59): 알림으로 먼저 통과하지 않게 보낸 메시지 저장을 기다린다
    wait_sent(page, "회의록 지워줘")
    expect(messages(page).last).to_contain_text("지웠어요.")
    expect(todo_rows_titled(page, "회의록")).to_have_count(0)
    expect(approval_rows(page)).to_have_count(0)
    assert _todo_titles(live_server) == []
    assert pending_approvals(live_server) == []


# ---- AC16-5 만료된 요청을 화면에서 결정 ----


def test_ac16_5_expired_request_shows_text_and_refreshes_list(page: Page, live_server):
    ask_delete(live_server, "보고서")
    enter_user_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)

    live_server.clock.advance(hours=24, seconds=1)  # 24시간 지남 (POL-43)
    choice_button(page, "ONCE").click()

    expect(page.locator("#approval-notice")).to_have_text(TEXT_APPROVAL_ALREADY_DECIDED)
    expect(approval_rows(page)).to_have_count(0)  # 목록을 새로 고쳤다
    expect(todo_rows_titled(page, "보고서")).to_have_count(1)
    assert "보고서" in _todo_titles(live_server)


def test_ac16_5_request_decided_elsewhere_shows_text_and_refreshes_list(page: Page, live_server):
    ask_delete(live_server, "보고서")
    [approval] = pending_approvals(live_server)
    enter_user_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)

    # 다른 탭(API)에서 먼저 거부
    decide_via_api(live_server, approval["id"], "DENY")
    choice_button(page, "ONCE").click()

    expect(page.locator("#approval-notice")).to_have_text(TEXT_APPROVAL_ALREADY_DECIDED)
    expect(approval_rows(page)).to_have_count(0)
    assert "보고서" in _todo_titles(live_server)


# ---- AC16-9 답하는 중에 화면에서 결정 ----


def test_ac16_9_decide_while_answer_pending_shows_text_and_keeps_request(page: Page, live_server):
    ask_delete(live_server, "보고서")
    enter_user_id(page, live_server.url)
    conversations(page).first.click()
    expect(approval_rows(page)).to_have_count(1)

    gate = threading.Event()
    live_server.fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="늦은 답"))])
    try:
        type_and_send(page, "안녕")
        expect(waiting_indicator(page)).to_be_visible()

        choice_button(page, "ONCE").click()
        expect(page.locator("#approval-notice")).to_have_text(TEXT_SEND_IN_PROGRESS)
        expect(approval_rows(page)).to_have_count(1)  # 요청이 남는다
        assert "보고서" in _todo_titles(live_server)
        assert len(pending_approvals(live_server)) == 1
    finally:
        gate.set()

    expect(messages(page).last).to_contain_text("늦은 답")
    # 답이 온 뒤에는 같은 요청을 다시 결정할 수 있다
    choice_button(page, "ONCE").click()
    expect(approval_rows(page)).to_have_count(0)
    expect(todo_rows_titled(page, "보고서")).to_have_count(0)
    _expect_notice(page, notice_deleted("보고서"))


# ---- AC16-10 늦은 응답: 바꾼 사용자 화면에 이전 사용자 요청이 보이지 않는다 (I-21) ----


def test_ac16_10_late_list_of_previous_user_is_not_shown(page: Page, live_server):
    ask_delete(live_server, "보고서")

    held: list[Route] = []

    def hold_alice(route: Route) -> None:
        if (
            route.request.method == "GET"
            and route.request.headers.get("x-user-id") == USER_ID
            and not held
        ):
            held.append(route)
        else:
            route.continue_()

    page.route(APPROVAL_LIST_URL, hold_alice)
    enter_user_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="alice 승인 목록 요청")

    change_user(page, "bob")
    # KAN-48 6b(spec 14.1): 10초 폴링 응답이 걸리지 않게 URL 경로도 본다.
    with page.expect_response(
        lambda r: (
            APPROVAL_LIST_URL.search(r.url) is not None
            and r.request.headers.get("x-user-id") == USER_ID
        )
    ):
        held[0].continue_()
    page.wait_for_timeout(300)

    expect(approval_rows(page)).to_have_count(0)
    expect(page.get_by_text("보고서")).to_have_count(0)
