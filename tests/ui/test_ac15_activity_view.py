"""S15 활동 기록 보기 화면 (KAN-44): 사람이 읽는 말, 빈 목록, 더 보기, 실패, 늦은 응답.

spec `docs/specs/KAN-42/spec.md` 5.4, 8장 `AC15-4`와 "활동 기록 늦은 응답" 행. CI `ui`에서만 돈다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    enter_user_id,
    id_dialog,
    open_with_stored_id,
    tool_call,
)
from tests.ui.kan42_helpers import (
    ACTIVITIES_URL,
    TEXT_INTERNAL_ERROR,
    activity_dialog,
    activity_rows,
    ask_delete,
    decide_via_api,
    error_route,
    pending_approvals,
    seed_activities,
    send_via_api,
    wait_until,
)

pytestmark = pytest.mark.ui

EMPTY_TEXT = "아직 비서가 도구를 쓴 기록이 없어요."


def _open(page: Page) -> None:
    # KAN-48 5c: 여는 것은 보기 탭 "알림과 기록", 닫는 것은 "대화" 탭 (spec 14.1)
    page.locator("#tab-records").click()
    expect(activity_dialog(page)).to_be_visible()


def _close(page: Page) -> None:
    page.locator("#tab-chat").click()
    expect(activity_dialog(page)).to_be_hidden()


# ---- AC15-4 ----


def test_ac15_4_rows_in_human_words_newest_first(page: Page, live_server):
    conversation_id = api_create_conversation(live_server.url)
    send_via_api(live_server, conversation_id, tool_call("list_todos", {}), "목록이에요.")
    ask_delete(live_server, "보고서", conversation_id)  # 더 나중 기록: 승인 대기
    open_with_stored_id(page, live_server.url)
    _open(page)

    rows = activity_rows(page)
    expect(rows).to_have_count(2)
    expect(rows.nth(0).locator(".activity-what")).to_have_text("할 일 지우기 · 승인 대기")
    expect(rows.nth(0).locator(".activity-detail")).to_have_text(
        "보고서 · 되돌릴 수 없음 · 2026-12-12 12:00"
    )
    expect(rows.nth(1).locator(".activity-what")).to_have_text("할 일 목록 보기 · 실행됨")
    expect(rows.nth(1).locator(".activity-detail")).to_have_text(
        "대상 없음 · 읽기 · 2026-12-12 12:00"
    )
    expect(page.locator("[data-testid=activity-empty]")).to_be_hidden()
    expect(page.locator("#activity-more")).to_be_hidden()


def test_ac15_4_empty_list_shows_empty_text(page: Page, live_server):
    enter_user_id(page, live_server.url)
    _open(page)
    empty = page.locator("[data-testid=activity-empty]")
    expect(empty).to_be_visible()
    expect(empty).to_have_text(EMPTY_TEXT)
    expect(activity_rows(page)).to_have_count(0)


def test_ac15_4_approved_execution_shows_prefix(page: Page, live_server):
    ask_delete(live_server, "보고서")
    decide_via_api(live_server, pending_approvals(live_server)[0]["id"], "ONCE")
    open_with_stored_id(page, live_server.url)
    _open(page)
    rows = activity_rows(page)
    expect(rows).to_have_count(2)
    expect(rows.nth(0).locator(".activity-what")).to_have_text(
        "할 일 지우기 · 승인으로 허용 · 실행됨"
    )
    expect(rows.nth(1).locator(".activity-what")).to_have_text("할 일 지우기 · 승인 허용")


def test_ac15_4_granted_prefix_and_unknown_tool_name_as_is(page: Page, live_server):
    seed_activities(
        live_server,
        1,
        tool_name="delete_todo",
        risk="IRREVERSIBLE",
        decision="GRANTED",
        state="APPLIED",
        target_title="우유",
    )
    seed_activities(
        live_server,
        1,
        tool_name="mystery_tool",
        risk=None,
        decision="DENY",
        result_code="UNKNOWN_TOOL",
    )
    open_with_stored_id(page, live_server.url)
    _open(page)
    rows = activity_rows(page)
    expect(rows).to_have_count(2)
    texts = rows.locator(".activity-what").all_text_contents()
    assert "할 일 지우기 · 승인 범위로 허용 · 실행됨" in texts, texts
    assert "mystery_tool · 거절됨" in texts, texts  # W-6


def test_ac15_4_title_html_is_shown_as_text(page: Page, live_server):
    seed_activities(live_server, 1, target_title="<b>굵게</b><img src=x onerror=alert(1)>")
    open_with_stored_id(page, live_server.url)
    _open(page)
    expect(activity_rows(page).first).to_contain_text("<b>굵게</b><img src=x onerror=alert(1)>")
    expect(activity_dialog(page).locator("b")).to_have_count(0)
    expect(activity_dialog(page).locator("img")).to_have_count(0)


def test_ac15_4_more_button_loads_next_page_and_reopen_starts_over(page: Page, live_server):
    seed_activities(live_server, 25)
    open_with_stored_id(page, live_server.url)
    _open(page)
    expect(activity_rows(page)).to_have_count(20)
    more = page.locator("#activity-more")
    expect(more).to_be_visible()
    more.click()
    expect(activity_rows(page)).to_have_count(25)
    expect(more).to_be_hidden()

    # 다시 열면 처음부터 다시 읽는다 (W-3)
    _close(page)
    _open(page)
    expect(activity_rows(page)).to_have_count(20)
    expect(more).to_be_visible()


def test_ac15_4_query_failure_shows_notice_in_dialog(page: Page, live_server):
    seed_activities(live_server, 2)
    open_with_stored_id(page, live_server.url)
    page.route(ACTIVITIES_URL, error_route(500, "INTERNAL_ERROR"))
    _open(page)
    expect(page.locator("#activity-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(page.locator("[data-testid=activity-empty]")).to_be_hidden()
    expect(activity_rows(page)).to_have_count(0)
    expect(page.locator("#notice")).to_be_hidden()  # 대화 알림 줄에는 보이지 않는다

    page.unroute(ACTIVITIES_URL)
    _close(page)
    _open(page)
    expect(activity_rows(page)).to_have_count(2)
    expect(page.locator("#activity-notice")).to_be_hidden()


def test_ac15_4_more_failure_keeps_rows_and_button(page: Page, live_server):
    seed_activities(live_server, 25)
    open_with_stored_id(page, live_server.url)
    _open(page)
    expect(activity_rows(page)).to_have_count(20)
    page.route(ACTIVITIES_URL, error_route(500, "INTERNAL_ERROR"))
    page.locator("#activity-more").click()
    expect(page.locator("#activity-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(activity_rows(page)).to_have_count(20)
    expect(page.locator("#activity-more")).to_be_enabled()


def test_ac15_4_unauthorized_returns_to_id_dialog(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    page.route(ACTIVITIES_URL, error_route(401, "UNAUTHORIZED"))
    page.locator("#tab-records").click()
    expect(id_dialog(page)).to_be_visible()
    expect(activity_dialog(page)).to_be_hidden()


# ---- 늦은 응답 (spec 5.4, I-21) ----


def test_ac15_4_late_response_after_user_switch_is_dropped(page: Page, live_server):
    seed_activities(live_server, 3, target_title="앨리스 일")
    open_with_stored_id(page, live_server.url)

    held: list[Route] = []

    def hold_first(route: Route) -> None:
        if not held:
            held.append(route)
        else:
            route.continue_()

    page.route(ACTIVITIES_URL, hold_first)
    _open(page)
    wait_until(lambda: len(held) == 1, page, what="붙잡은 요청")

    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    expect(activity_dialog(page)).to_be_hidden()  # W-5
    page.get_by_label("사용자 ID", exact=True).fill("bob")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(page.locator("#user-id-label")).to_have_text("bob")

    held[0].continue_()  # alice의 늦은 응답
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(activity_dialog(page)).to_be_hidden()
    expect(activity_rows(page)).to_have_count(0)

    _open(page)  # bob으로 다시 열면 bob의 기록(없음)만
    expect(page.locator("[data-testid=activity-empty]")).to_be_visible()
    expect(activity_dialog(page)).not_to_contain_text("앨리스 일")


def test_ac15_4_late_response_after_reopen_does_not_overwrite(page: Page, live_server):
    seed_activities(live_server, 1)
    open_with_stored_id(page, live_server.url)

    held: list[Route] = []
    page.route(ACTIVITIES_URL, lambda route: held.append(route))

    _open(page)  # 첫 요청 (붙잡힘)
    wait_until(lambda: len(held) == 1, page, what="첫 요청")
    first = held[0].fetch()  # 기록 1개일 때의 응답을 받아 둔다

    _close(page)
    seed_activities(live_server, 1, tool_name="add_todo", risk="WRITE", target_title="새 기록")
    _open(page)  # 두 번째 요청 (붙잡힘)
    wait_until(lambda: len(held) == 2, page, what="두 번째 요청")

    held[1].continue_()
    expect(activity_rows(page)).to_have_count(2)
    held[0].fulfill(response=first)  # 늦게 온 첫 응답
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(activity_rows(page)).to_have_count(2)
    expect(activity_dialog(page)).to_contain_text("새 기록")
