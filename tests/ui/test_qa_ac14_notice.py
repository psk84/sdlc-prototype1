"""QA 인수 테스트: S14 AI 사용 고지 (KAN-43).

기준: 기획서 AC14-1~AC14-4, 정책서 POL-40, spec KAN-42 5.1~5.3.

애플리케이션 코드를 읽지 않고 spec 5.5·PR #33 선택자와 화면 글자만 쓴다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    conversations,
    enter_user_id,
    id_dialog,
    messages,
    open_with_stored_id,
    show_view,
    start_new_conversation,
    type_and_send,
)
from tests.ui.kan42_helpers import ask_delete, decide_via_api, pending_approvals
from tests.ui.qa_kan42_helpers import (
    TEXT_AI_BADGE,
    TEXT_AI_NOTICE,
    TEXT_NOTICE_LABEL,
    activity_dialog,
    ai_notice,
    guide_dialog,
    guide_sections,
    is_uncovered,
    notice_deleted,
    notice_messages,
)

pytestmark = pytest.mark.ui

GUIDE_CLOSE = "이용 안내 닫기"


def _tab(page: Page, name: str):
    return page.get_by_role("tab", name=name, exact=True)


def _expect_notice_shown(page: Page) -> None:
    notice = ai_notice(page)
    expect(notice).to_be_visible()
    expect(notice).to_have_text(TEXT_AI_NOTICE)
    # 끌 수 없다: 고지 안에 닫기(버튼)가 없다
    expect(notice.locator("button")).to_have_count(0)
    assert is_uncovered(page, "[data-testid=ai-notice]"), "고지가 다른 요소에 가려졌다"


# ---- AC14-1 ----


def test_ac14_1_id_screen_shows_notice_and_guide_opener_together(page: Page, live_server):
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()

    intro = id_dialog(page).locator("[data-testid=ai-notice-intro]")
    expect(intro).to_be_visible()
    expect(intro).to_contain_text(TEXT_AI_NOTICE)
    opener = id_dialog(page).locator("#open-guide-from-intro")
    expect(opener).to_be_visible()
    expect(opener).to_have_text("이용 안내")

    # 열기가 실제로 이용 안내를 연다 (ID를 넣기 전)
    opener.click()
    expect(guide_dialog(page)).to_be_visible()
    expect(guide_sections(page)).to_have_count(5)
    page.get_by_role("button", name=GUIDE_CLOSE, exact=True).click()
    expect(guide_dialog(page)).to_be_hidden()

    # 닫으면 ID 입력으로 돌아와 시작할 수 있다
    expect(id_dialog(page)).to_be_visible()
    page.get_by_label("사용자 ID", exact=True).fill("alice")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(id_dialog(page)).to_be_hidden()
    expect(page.locator("#user-id-label")).to_contain_text("alice")


# ---- AC14-2 ----


def test_ac14_2_notice_stays_in_every_view(page: Page, live_server):
    api_create_conversation(live_server.url, "첫 대화")
    enter_user_id(page, live_server.url)
    _expect_notice_shown(page)

    # 대화 보기
    conversations(page).first.click()
    _expect_notice_shown(page)
    live_server.fake_llm.queue("안녕하세요")
    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)
    _expect_notice_shown(page)
    start_new_conversation(page)
    _expect_notice_shown(page)

    # 할 일 보기: 보기 탭으로 들어가(KAN-48 spec 14.1) 탭 네 개를 모두 지난다
    show_view(page, "할 일")
    _expect_notice_shown(page)
    for name in ("다가오는 일", "DONE", "전체", "OPEN"):
        _tab(page, name).click()
        expect(_tab(page, name)).to_have_attribute("aria-selected", "true")
        _expect_notice_shown(page)

    # 알림과 기록 보기(활동 기록): 있는 동안에도 고정 영역 고지가 보이고 가려지지 않는다(W-4)
    show_view(page, "알림과 기록")
    expect(activity_dialog(page)).to_be_visible()
    _expect_notice_shown(page)
    show_view(page, "대화")
    expect(activity_dialog(page)).to_be_hidden()
    _expect_notice_shown(page)

    # 이용 안내를 열어도 같다
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    _expect_notice_shown(page)
    page.keyboard.press("Escape")
    expect(guide_dialog(page)).to_be_hidden()


def test_ac14_2_notice_comes_back_after_reload_and_user_change(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    _expect_notice_shown(page)
    page.reload()
    expect(page.locator("#user-id-label")).to_contain_text("alice")
    _expect_notice_shown(page)

    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    page.get_by_label("사용자 ID", exact=True).fill("bob")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(id_dialog(page)).to_be_hidden()
    _expect_notice_shown(page)


# ---- AC14-3 ----


def test_ac14_3_assistant_reply_has_ai_badge_and_notice_looks_different(page: Page, live_server):
    # 비서 답변 1(승인 필요 답) + 승인 결정으로 생긴 알림 1이 저장된 대화
    conv_id, _ = ask_delete(live_server, "보고서")
    [approval] = pending_approvals(live_server)
    decide_via_api(live_server, approval["id"], "ONCE")

    enter_user_id(page, live_server.url)
    conversations(page).first.click()
    expect(page.locator("#message-list li.message")).to_have_count(3)

    user_msg = page.locator("#message-list li.message[data-role=user]")
    assistant_msg = page.locator("#message-list .message.assistant")
    notice_msg = notice_messages(page)
    expect(user_msg).to_have_count(1)
    expect(assistant_msg).to_have_count(1)
    expect(notice_msg).to_have_count(1)

    # 비서 답변: "AI 답변" 표시
    badge = assistant_msg.locator("[data-testid=ai-badge]")
    expect(badge).to_be_visible()
    expect(badge).to_have_text(TEXT_AI_BADGE)
    # 사용자 메시지: 표시 없음
    expect(user_msg.locator("[data-testid=ai-badge]")).to_have_count(0)
    # 알림: 다른 모양(.message.notice, data-role=notice, "알림" 글자), AI 답변 표시 없음
    expect(notice_msg).to_have_attribute("data-role", "notice")
    expect(notice_msg).to_contain_text(TEXT_NOTICE_LABEL)
    expect(notice_msg.locator(".message-text")).to_have_text(notice_deleted("보고서"))
    expect(notice_msg.locator("[data-testid=ai-badge]")).to_have_count(0)
    expect(page.locator("#message-list .message.notice.assistant")).to_have_count(0)
    expect(page.locator("#message-list [data-testid=ai-badge]")).to_have_count(1)


def test_ac14_3_every_new_assistant_reply_gets_badge(page: Page, live_server):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    for i, reply in enumerate(("첫 답", "둘째 답"), start=1):
        live_server.fake_llm.queue(reply)
        type_and_send(page, f"질문 {i}")
        expect(messages(page)).to_have_count(2 * i)
    assistant = page.locator("#message-list .message.assistant")
    expect(assistant).to_have_count(2)
    for i in range(2):
        expect(assistant.nth(i).locator("[data-testid=ai-badge]")).to_have_text(TEXT_AI_BADGE)
    user_badges = page.locator("#message-list li.message[data-role=user] [data-testid=ai-badge]")
    expect(user_badges).to_have_count(0)


# ---- AC14-4 ----

# 기획서 AC14-4와 spec 5.2의 다섯 부분: (제목, 그 부분에 꼭 있어야 하는 말)
GUIDE_PARTS = [
    ("AI가 하는 일", ["할 일"]),
    ("AI가 하지 않는 일", ["승인"]),
    ("저장하는 데이터", ["대화", "할 일", "활동 기록", "90일"]),
    ("하루 한도", ["100"]),
    ("승인이 필요한 일", ["대화", "지우", "한 번 허용", "이 대화 동안 허용", "거부", "24시간"]),
]


def test_ac14_4_guide_shows_five_parts_with_numbers(page: Page, live_server):
    enter_user_id(page, live_server.url)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()

    sections = guide_sections(page)
    expect(sections).to_have_count(5)
    for i, (heading, words) in enumerate(GUIDE_PARTS):
        section = sections.nth(i)
        expect(section.locator("h3")).to_contain_text(heading)
        for word in words:
            expect(section).to_contain_text(word)

    # 닫기 버튼과 Esc 둘 다 닫는다 (spec 5.2)
    page.get_by_role("button", name=GUIDE_CLOSE, exact=True).click()
    expect(guide_dialog(page)).to_be_hidden()
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    page.keyboard.press("Escape")
    expect(guide_dialog(page)).to_be_hidden()
