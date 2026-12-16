"""KAN-56 통화 승인 카드와 통화 창 (PR 12a, `AC27-1`·`2`·`4`·`5` 화면).

spec `docs/specs/KAN-56/spec.md` 9.1(카드), 9.2(통화 창), 9.4(상태별 표시), 9.5(다시 읽기),
9.6(경합 꼴), 9.7(선택자), 9.8(문구). CI `ui`에서만 돈다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.call_helpers import (
    AT_EIGHT,
    BEFORE_EIGHT,
    HANGUP_URL,
    TAKEOVER_URL,
    ask_call,
    call_card,
    call_choice,
    call_panel,
    card_field,
    telephony,
)
from tests.ui.kan42_helpers import approval_rows, error_route, pending_approvals, wait_until

pytestmark = pytest.mark.ui

TEXT_OUTSIDE_HOURS = "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: 정비소"


# ---- 9.1 카드 (AC27-1) ----


def test_ac27_1_call_card_shows_fields_badge_and_two_choices(page: Page, live_server_calling):
    _, approval = ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)

    card = call_card(page)
    expect(card).to_have_count(1)
    expect(card.locator(".call-practice-badge")).to_have_text("연습 통화")
    expect(card_field(page, "phone")).to_have_text("010-1234-5678")
    expect(card_field(page, "callee")).to_have_text("정비소")
    expect(card_field(page, "purpose")).to_have_text("문의 · 수리 끝났는지 묻기")
    expect(card_field(page, "share")).to_have_text("차량 번호: 12가3456")
    expect(card_field(page, "caller")).to_have_text("비워 둠 (고객님으로 불러요)")
    expect(card_field(page, "opening")).to_have_text(approval["call"]["opening"])
    expect(card_field(page, "estimate")).to_have_text("약 3분 · 0원")
    expect(card.locator("dl.call-card dt")).to_have_text(
        [
            "상대 번호",
            "상대 이름",
            "용건",
            "말해도 되는 정보",
            "상대에게 말할 내 이름",
            "첫 문장",
            "예상 시간·비용",
        ]
    )
    expect(card.locator("button")).to_have_count(2)
    expect(call_choice(page, "ONCE")).to_have_text("한 번 허용")
    expect(call_choice(page, "DENY")).to_have_text("거부")
    expect(card.locator('[data-choice="CONVERSATION"]')).to_have_count(0)


def test_ac27_1_card_with_caller_name_and_no_share(page: Page, live_server_calling):
    ask_call(live_server_calling, share=[], caller_name="김민수")
    open_with_stored_id(page, live_server_calling.url)

    expect(card_field(page, "share")).to_have_text("없음")
    expect(card_field(page, "caller")).to_have_text("김민수")


def test_ac27_1_tool_approval_rows_keep_three_choices(page: Page, live_server_calling):
    # 기존 승인(할 일 지우기)은 응답의 choices 셋 그대로 (spec 5.1)
    from tests.ui.kan42_helpers import ask_delete

    ask_delete(live_server_calling, "보고서")
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)

    expect(approval_rows(page)).to_have_count(2)
    tool_row = page.locator("#approval-area li.approval-row:not([data-kind])")
    expect(tool_row.locator("button")).to_have_text(["한 번 허용", "이 대화 동안 허용", "거부"])
    expect(tool_row.locator(".call-practice-badge")).to_have_count(0)


def test_ac27_2_deny_removes_card_and_places_nothing(page: Page, live_server_calling):
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)

    call_choice(page, "DENY").click()
    expect(call_card(page)).to_have_count(0)
    expect(page.locator("#approval-notice")).to_be_hidden()
    assert pending_approvals(live_server_calling) == []
    assert telephony(live_server_calling).calls == []


# ---- 막힌 허용 (AC27-4) ----


def test_ac27_4_blocked_allow_shows_notice_in_approval_area(page: Page, live_server_calling):
    live_server_calling.clock.set(BEFORE_EIGHT)
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    expect(call_card(page)).to_have_count(1)

    live_server_calling.clock.set(AT_EIGHT)
    call_choice(page, "ONCE").click()

    notice = page.locator("#approval-notice")
    expect(notice).to_be_visible()
    expect(notice).to_have_text(TEXT_OUTSIDE_HOURS)
    expect(call_card(page)).to_have_count(0)
    assert telephony(live_server_calling).calls == []


# ---- 9.2·9.4 통화 창과 버튼 (AC27-2·AC27-5) ----

TEXT_IN_PROGRESS = "통화 중 (AI 비서가 말하고 있어요)"
TEXT_TAKEN_OVER = "사용자가 받음 (연습 통화라 실제로 연결되지는 않아요)"


def _allow(page: Page, live_server) -> dict:
    """카드에서 "한 번 허용"을 누르고 통화 창이 뜰 때까지 기다린다. 통화 한 건(API)을 돌려준다."""
    _, approval = ask_call(live_server)
    open_with_stored_id(page, live_server.url)
    call_choice(page, "ONCE").click()
    expect(call_panel(page)).to_be_visible()
    return approval["call"]


def _buttons(page: Page):
    return page.locator("#call-hangup"), page.locator("#call-takeover"), page.locator("#call-close")


def test_ac27_2_allow_opens_call_window(page: Page, live_server_calling):
    _allow(page, live_server_calling)

    expect(page.locator("#call-title")).to_have_text("정비소에게 거는 통화")
    expect(page.locator("#call-practice")).to_have_text("연습 통화 · 실제로 전화가 걸리지 않아요")
    expect(page.locator("#call-status")).to_have_text(TEXT_IN_PROGRESS)
    expect(page.locator("#call-status")).to_have_attribute("role", "status")
    hangup, takeover, close = _buttons(page)
    expect(hangup).to_have_text("끊기")
    expect(hangup).to_be_enabled()
    expect(takeover).to_have_text("내가 받기")
    expect(takeover).to_be_enabled()
    expect(close).to_be_hidden()
    expect(call_card(page)).to_have_count(0)
    assert [kind for kind, _ in telephony(live_server_calling).calls] == ["place"]


def test_no_call_window_before_any_call(page: Page, live_server_calling):
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    expect(call_card(page)).to_have_count(1)
    expect(call_panel(page)).to_be_hidden()


def test_ac27_5_hangup_ends_call_and_shows_close(page: Page, live_server_calling):
    _allow(page, live_server_calling)
    hangup, takeover, close = _buttons(page)

    hangup.click()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    expect(hangup).to_be_hidden()
    expect(takeover).to_be_hidden()
    expect(close).to_be_visible()
    expect(close).to_have_text("닫기")

    close.click()
    expect(call_panel(page)).to_be_hidden()


def test_ac27_5_takeover_shows_taken_over_and_keeps_hangup(page: Page, live_server_calling):
    _allow(page, live_server_calling)
    hangup, takeover, close = _buttons(page)

    takeover.click()
    expect(page.locator("#call-status")).to_have_text(TEXT_TAKEN_OVER)
    expect(takeover).to_be_hidden()
    expect(hangup).to_be_visible()
    expect(hangup).to_be_enabled()
    expect(close).to_be_hidden()

    hangup.click()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")


def test_buttons_locked_while_request_runs_and_one_request_only(page: Page, live_server_calling):
    # 9.2 callBusy, 9.6 (다): 첫 요청 중 두 버튼이 막혀 한 번만 간다
    _allow(page, live_server_calling)
    hangup, takeover, _ = _buttons(page)
    held: list[Route] = []
    page.route(HANGUP_URL, lambda route: held.append(route))
    page.route(TAKEOVER_URL, lambda route: held.append(route))

    hangup.click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 끊기 요청")
    expect(hangup).to_be_disabled()
    expect(takeover).to_be_disabled()
    hangup.click(force=True)
    takeover.click(force=True)
    page.wait_for_timeout(200)
    held[0].continue_()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    assert len(held) == 1  # 막힌 동안 다른 요청은 없었다


def test_hangup_409_shows_already_ended_text(page: Page, live_server_calling):
    # 9.6 (다): 서버가 이미 끝났다고 하면 에러 대신 "이미 끝난 통화예요."
    _allow(page, live_server_calling)
    page.route(HANGUP_URL, error_route(409, "CALL_ALREADY_ENDED"))
    page.locator("#call-hangup").click()
    expect(page.locator("#call-notice")).to_have_text("이미 끝난 통화예요.")
    expect(page.locator("#call-notice")).to_have_attribute("role", "alert")


def test_takeover_503_keeps_state_and_unlocks_buttons(page: Page, live_server_calling):
    _allow(page, live_server_calling)
    page.route(TAKEOVER_URL, error_route(503, "CALL_CONTROL_FAILED"))
    hangup, takeover, _ = _buttons(page)

    takeover.click()
    expect(page.locator("#call-notice")).to_have_text(
        "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요."
    )
    expect(page.locator("#call-status")).to_have_text(TEXT_IN_PROGRESS)
    expect(takeover).to_be_enabled()
    expect(hangup).to_be_enabled()
