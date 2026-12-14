"""S14 AI 사용 고지 (KAN-43): 첫 화면·상단 바 고지, AI 답변 표시, 알림 모양, 이용 안내.

spec `docs/specs/KAN-42/spec.md` 5.1~5.3, 8장 `AC14-1`~`AC14-4`. Dev가 쓴 화면 테스트이고 CI `ui`
작업에서만 돈다(로컬 브라우저 없음, I-20).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    enter_user_id,
    id_dialog,
    open_with_stored_id,
    show_view,
)
from tests.ui.kan42_helpers import (
    activity_dialog,
    ai_notice,
    ask_delete,
    decide_via_api,
    guide_dialog,
    pending_approvals,
    send_via_api,
)

pytestmark = pytest.mark.ui

NOTICE_TEXT = "답변은 AI가 만들어요"
GUIDE_TITLES = [
    "AI가 하는 일",
    "AI가 하지 않는 일",
    "저장하는 데이터",
    "하루 한도",
    "승인이 필요한 일",
]


def _tab(page: Page, name: str):
    return page.get_by_role("tab", name=name, exact=True)


# ---- AC14-1 ----


def test_ac14_1_id_dialog_shows_ai_notice_and_guide_opener(page: Page, live_server):
    page.goto(live_server.url + "/")
    dialog = id_dialog(page)
    expect(dialog).to_be_visible()
    intro = dialog.locator("[data-testid=ai-notice-intro]")
    expect(intro).to_be_visible()
    expect(intro).to_contain_text(NOTICE_TEXT)
    opener = dialog.locator("#open-guide-from-intro")
    expect(opener).to_be_visible()
    expect(opener).to_have_text("이용 안내")


def test_ac14_1_guide_opens_over_id_dialog_and_returns_to_it(page: Page, live_server):
    page.goto(live_server.url + "/")
    page.locator("#open-guide-from-intro").click()
    expect(guide_dialog(page)).to_be_visible()
    expect(guide_dialog(page).locator("section")).to_have_count(5)

    page.keyboard.press("Escape")
    expect(guide_dialog(page)).to_be_hidden()
    expect(id_dialog(page)).to_be_visible()  # ID 없이 닫히지 않는다

    page.locator("#open-guide-from-intro").click()
    page.get_by_role("button", name="이용 안내 닫기").click()
    expect(guide_dialog(page)).to_be_hidden()

    # 안내를 본 뒤에도 ID를 넣고 시작할 수 있다
    page.get_by_label("사용자 ID", exact=True).fill("alice")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(id_dialog(page)).to_be_hidden()
    expect(ai_notice(page)).to_be_visible()


# ---- AC14-2 ----


def test_ac14_2_topbar_notice_stays_in_every_view_and_cannot_be_closed(page: Page, live_server):
    conversation_id = api_create_conversation(live_server.url)
    send_via_api(live_server, conversation_id, "안녕하세요")
    enter_user_id(page, live_server.url)

    notice = ai_notice(page)
    expect(notice).to_be_visible()
    expect(notice).to_have_text(NOTICE_TEXT)
    expect(page.locator(".topbar [data-testid=ai-notice]")).to_have_count(1)
    expect(notice.locator("button")).to_have_count(0)  # 닫기 버튼 없음

    # 대화 보기
    page.locator("#conversation-list li.conversation").first.click()
    expect(page.locator("#message-list li.message")).to_have_count(2)
    expect(notice).to_be_visible()

    # 할 일 보기: 보기 탭으로 들어가고(KAN-48 spec 14.1), 할 일 탭을 바꿔도
    show_view(page, "할 일")
    expect(notice).to_be_visible()
    for name in ("다가오는 일", "DONE", "전체", "OPEN"):
        _tab(page, name).click()
        expect(_tab(page, name)).to_have_attribute("aria-selected", "true")
        expect(notice).to_be_visible()

    # 알림과 기록 보기(활동 기록)에 있어도 상단 바 고지가 보이고 그 위에 있다 (W-4)
    show_view(page, "알림과 기록")
    expect(activity_dialog(page)).to_be_visible()
    expect(notice).to_be_visible()
    box = notice.bounding_box()
    dialog_box = activity_dialog(page).bounding_box()
    assert box and dialog_box and box["y"] + box["height"] <= dialog_box["y"], (box, dialog_box)

    # 이용 안내를 열어도 (활동 기록은 대화 상자가 아니라 "한 번에 하나만" 기대는 지움, spec 14.1)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    expect(notice).to_be_visible()


def test_ac14_2_notice_after_reload_with_stored_id(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    expect(ai_notice(page)).to_have_text(NOTICE_TEXT)
    page.reload()
    expect(ai_notice(page)).to_be_visible()


# ---- AC14-3 ----


def test_ac14_3_assistant_answer_has_ai_badge_and_notice_message_looks_different(
    page: Page, live_server
):
    conversation_id, _ = ask_delete(live_server, "보고서")
    approval = pending_approvals(live_server)[0]
    decide_via_api(live_server, approval["id"], "ONCE")
    open_with_stored_id(page, live_server.url)  # 시작하면 가장 최근 대화를 연다

    items = page.locator("#message-list li.message")
    expect(items).to_have_count(3)  # 사용자, 비서, 알림
    user = page.locator("#message-list .message.user")
    assistant = page.locator("#message-list .message.assistant")
    notice = page.locator("#message-list .message.notice")

    expect(assistant).to_have_count(1)
    badge = assistant.locator("[data-testid=ai-badge]")
    expect(badge).to_have_count(1)
    expect(badge).to_have_text("AI 답변")
    expect(assistant).to_contain_text("승인이 필요해요")

    expect(notice).to_have_count(1)
    expect(notice).to_have_attribute("data-role", "notice")
    expect(notice).to_contain_text("알림")
    expect(notice).to_contain_text('할 일 "보고서"을(를) 지웠어요.')
    expect(notice.locator("[data-testid=ai-badge]")).to_have_count(0)
    expect(user.locator("[data-testid=ai-badge]")).to_have_count(0)

    # 알림은 비서 답변과 다른 모양이다(가운데, 다른 배경)
    notice_bg = notice.evaluate("n => getComputedStyle(n).backgroundColor")
    assistant_bg = assistant.evaluate("n => getComputedStyle(n).backgroundColor")
    assert notice_bg != assistant_bg
    assert notice.evaluate("n => getComputedStyle(n).alignSelf") == "center"
    assert conversation_id


def test_ac14_3_new_answer_sent_on_screen_gets_badge(page: Page, live_server):
    enter_user_id(page, live_server.url)
    live_server.fake_llm.queue("반가워요")
    page.get_by_label("메시지", exact=True).fill("안녕")
    page.get_by_role("button", name="보내기", exact=True).click()
    expect(page.locator(".message.assistant [data-testid=ai-badge]")).to_have_count(1)
    expect(page.locator(".message.assistant .message-text")).to_have_text("반가워요")
    expect(page.locator(".message.user [data-testid=ai-badge]")).to_have_count(0)


# ---- AC14-4 ----


def test_ac14_4_guide_shows_five_parts(page: Page, live_server):
    enter_user_id(page, live_server.url)
    page.locator("#open-guide").click()
    dialog = guide_dialog(page)
    expect(dialog).to_be_visible()
    sections = dialog.locator("section")
    expect(sections).to_have_count(5)
    expect(sections.locator("h3")).to_have_text(GUIDE_TITLES)
    expect(sections.nth(0)).to_contain_text("할 일")  # 하는 일: 대화로 할 일 관리
    expect(sections.nth(1)).to_contain_text("승인 없이 대화에서 할 일을 지우지 않아요")
    expect(sections.nth(2)).to_contain_text("활동 기록")
    expect(sections.nth(2)).to_contain_text("90일")
    expect(sections.nth(3)).to_contain_text("100개")
    expect(sections.nth(4)).to_contain_text("할 일을 지우려면 승인이 필요해요")
    expect(sections.nth(4)).to_contain_text("24시간")

    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    page.locator("#open-guide").click()
    page.get_by_role("button", name="이용 안내 닫기").click()
    expect(dialog).to_be_hidden()


def test_ac14_4_change_user_closes_open_guide(page: Page, live_server):
    enter_user_id(page, live_server.url)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    expect(id_dialog(page)).to_be_visible()
    expect(guide_dialog(page)).to_be_hidden()  # W-5
