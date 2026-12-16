"""KAN-56 통화 승인 카드와 통화 창 (PR 12a, `AC27-1`·`2`·`4`·`5` 화면).

spec `docs/specs/KAN-56/spec.md` 9.1(카드), 9.2(통화 창), 9.4(상태별 표시), 9.5(다시 읽기),
9.6(경합 꼴), 9.7(선택자), 9.8(문구). CI `ui`에서만 돈다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.call_helpers import (
    AT_EIGHT,
    BEFORE_EIGHT,
    ask_call,
    call_card,
    call_choice,
    card_field,
    telephony,
)
from tests.ui.kan42_helpers import approval_rows, pending_approvals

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
