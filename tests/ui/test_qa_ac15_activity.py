"""QA 인수 테스트: S15 활동 기록 보기 (KAN-44).

기준: 기획서 AC15-4, 정책서 POL-41, spec KAN-42 3.3·5.4·9장.

애플리케이션 코드를 읽지 않고 spec 5.5·PR #33 선택자와 화면 글자만 쓴다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    USER_ID,
    api_create_conversation,
    conversations,
    enter_user_id,
    messages,
    tool_call,
    type_and_send,
    wait_sent,
)
from tests.ui.kan42_helpers import ask_delete, seed_activities, seed_todo, send_via_api
from tests.ui.qa_kan42_helpers import (
    ACTIVITIES_URL,
    KST_NOW,
    TEXT_ACTIVITY_EMPTY,
    TEXT_INTERNAL_ERROR,
    activity_dialog,
    activity_rows,
    api_activities,
    approval_rows,
    change_user,
    choice_button,
    wait_until,
)

pytestmark = pytest.mark.ui

# KAN-48 5c: 활동 기록은 "알림과 기록" 보기 안으로 옮겼다. 여는 도우미는 `#tab-records`,
# 닫는 도우미는 `#tab-chat`을 누른다 (spec KAN-48 14.1).


def _open(page: Page) -> None:
    page.locator("#tab-records").click()
    expect(activity_dialog(page)).to_be_visible()


def _close(page: Page) -> None:
    page.locator("#tab-chat").click()
    expect(activity_dialog(page)).to_be_hidden()


def _row_ids(page: Page) -> list[str]:
    return activity_rows(page).evaluate_all("els => els.map(e => e.dataset.id)")


# ---- AC15-4: 승인 대기 1 + 실행됨 1 ----


def test_ac15_4_shows_same_records_in_human_words(page: Page, live_server):
    conv_id = api_create_conversation(live_server.url)
    # 실행됨: 대화에서 할 일 추가
    send_via_api(
        live_server,
        conv_id,
        tool_call("add_todo", {"title": "우유 사기"}),
        "추가했어요.",
        content="우유 사기 추가해줘",
    )
    # 승인 대기: 대화에서 할 일 지우기 (나중 기록)
    ask_delete(live_server, "보고서", conversation_id=conv_id)

    enter_user_id(page, live_server.url)
    _open(page)

    api_items = api_activities(live_server.url)
    assert len(api_items) == 2
    expect(activity_rows(page)).to_have_count(2)
    # AC15-1과 같은 기록, 같은 순서(최근 것부터)
    assert _row_ids(page) == [item["id"] for item in api_items]

    newest, older = activity_rows(page).nth(0), activity_rows(page).nth(1)
    expect(newest.locator(".activity-what")).to_have_text("할 일 지우기 · 승인 대기")
    expect(newest.locator(".activity-detail")).to_have_text(f"보고서 · 되돌릴 수 없음 · {KST_NOW}")
    expect(older.locator(".activity-what")).to_have_text("할 일 추가 · 실행됨")
    expect(older.locator(".activity-detail")).to_have_text(f"우유 사기 · 쓰기 · {KST_NOW}")
    expect(page.locator("[data-testid=activity-empty]")).to_be_hidden()
    expect(page.locator("#activity-more")).to_be_hidden()


def test_ac15_4_empty_list_shows_guide_text(page: Page, live_server):
    enter_user_id(page, live_server.url)
    _open(page)
    empty = page.locator("[data-testid=activity-empty]")
    expect(empty).to_be_visible()
    expect(empty).to_have_text(TEXT_ACTIVITY_EMPTY)
    expect(activity_rows(page)).to_have_count(0)
    expect(page.locator("#activity-more")).to_be_hidden()


# ---- AC15-4: 승인 뒤 결과가 바뀌어 보인다 (승인 대기 → 승인 허용 + 승인으로 허용 · 실행됨) ----


def test_ac15_4_after_allow_once_shows_approved_outcome(page: Page, live_server):
    ask_delete(live_server, "보고서")
    enter_user_id(page, live_server.url)

    _open(page)
    expect(activity_rows(page)).to_have_count(1)
    expect(activity_rows(page).first.locator(".activity-what")).to_have_text(
        "할 일 지우기 · 승인 대기"
    )
    _close(page)

    expect(approval_rows(page)).to_have_count(1)
    choice_button(page, "ONCE").click()
    expect(approval_rows(page)).to_have_count(0)

    # 열 때마다 처음부터 다시 읽는다(W-3)
    _open(page)
    expect(activity_rows(page)).to_have_count(2)
    expect(activity_rows(page).nth(0).locator(".activity-what")).to_have_text(
        "할 일 지우기 · 승인으로 허용 · 실행됨"
    )
    expect(activity_rows(page).nth(0).locator(".activity-detail")).to_contain_text("보고서")
    expect(activity_rows(page).nth(1).locator(".activity-what")).to_have_text(
        "할 일 지우기 · 승인 허용"
    )


def test_ac15_4_after_deny_shows_denied_outcome(page: Page, live_server):
    ask_delete(live_server, "보고서")
    enter_user_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)
    choice_button(page, "DENY").click()
    expect(approval_rows(page)).to_have_count(0)

    _open(page)
    expect(activity_rows(page)).to_have_count(1)
    expect(activity_rows(page).first.locator(".activity-what")).to_have_text(
        "할 일 지우기 · 승인 거부"
    )


def test_ac15_4_conversation_scope_shows_scope_prefix(page: Page, live_server):
    """ "이 대화 동안 허용" 뒤 같은 대화의 다음 삭제는 "승인 범위로 허용"으로 보인다.

    spec 5.4, POL-43.
    """
    second_id = seed_todo(live_server, "회의록")
    ask_delete(live_server, "보고서")
    enter_user_id(page, live_server.url)
    conversations(page).first.click()
    choice_button(page, "CONVERSATION").click()
    expect(approval_rows(page)).to_have_count(0)

    live_server.clock.advance(seconds=1)
    live_server.fake_llm.queue(tool_call("delete_todo", {"todo_id": second_id}), "지웠어요.")
    type_and_send(page, "회의록 지워줘")
    # 준비 바뀜(KAN-59): 알림 "지웠어요."로 먼저 통과해 스트림 끝(chat ③) 전에 기록을 열지 않게
    wait_sent(page, "회의록 지워줘")
    expect(messages(page).last).to_contain_text("지웠어요.")

    _open(page)
    expect(activity_rows(page).first.locator(".activity-what")).to_have_text(
        "할 일 지우기 · 승인 범위로 허용 · 실행됨"
    )
    expect(activity_rows(page).first.locator(".activity-detail")).to_contain_text("회의록")


# ---- AC15-4: 20개 넘는 기록 이어 보기 (AC15-2와 같은 기록) ----


def test_ac15_4_more_button_continues_with_older_records(page: Page, live_server):
    ids = seed_activities(live_server, 25)  # 앞이 오래됨
    enter_user_id(page, live_server.url)
    _open(page)

    expect(activity_rows(page)).to_have_count(20)
    newest_first = list(reversed(ids))
    assert _row_ids(page) == newest_first[:20]
    expect(activity_rows(page).first.locator(".activity-what")).to_have_text(
        "할 일 목록 보기 · 실행됨"
    )
    detail = activity_rows(page).first.locator(".activity-detail")
    expect(detail).to_contain_text("대상 없음 · 읽기 · ")

    more = page.locator("#activity-more")
    expect(more).to_be_visible()
    more.click()
    expect(activity_rows(page)).to_have_count(25)
    assert _row_ids(page) == newest_first
    expect(more).to_be_hidden()


# ---- AC15-4: 표에 없는 도구, HTML 제목, 다른 사용자 ----


def test_ac15_4_unknown_tool_name_and_html_title_shown_as_text(page: Page, live_server):
    seed_activities(live_server, 1, tool_name="mystery_tool", risk=None, target_title="<b>굵게</b>")
    seed_activities(live_server, 2, user="bob", target_title="밥의 기록")
    enter_user_id(page, live_server.url)
    _open(page)

    expect(activity_rows(page)).to_have_count(1)  # 내 기록만
    row = activity_rows(page).first
    expect(row.locator(".activity-what")).to_have_text("mystery_tool · 실행됨")  # W-6
    expect(row.locator(".activity-detail")).to_contain_text("<b>굵게</b>")
    expect(activity_dialog(page).locator("b")).to_have_count(0)
    expect(activity_dialog(page)).not_to_contain_text("밥의 기록")


# ---- 조회 실패 문구 ----


def test_ac15_4_load_failure_shows_error_text_in_dialog(page: Page, live_server):
    enter_user_id(page, live_server.url)

    def fail(route: Route) -> None:
        route.fulfill(
            status=500,
            content_type="application/json",
            body='{"error": {"code": "INTERNAL_ERROR", "message": "x"}}',
        )

    page.route(ACTIVITIES_URL, fail)
    _open(page)
    expect(page.locator("#activity-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(activity_rows(page)).to_have_count(0)


# ---- 늦은 응답 (spec 8장 "활동 기록 늦은 응답", W-5, I-21) ----


def test_ac15_4_late_response_of_previous_user_is_not_shown(page: Page, live_server):
    seed_activities(live_server, 3, target_title="앨리스 기록")
    enter_user_id(page, live_server.url)

    held: list[Route] = []

    def hold_alice(route: Route) -> None:
        if route.request.headers.get("x-user-id") == USER_ID and not held:
            held.append(route)
        else:
            route.continue_()

    page.route(ACTIVITIES_URL, hold_alice)
    _open(page)
    wait_until(lambda: len(held) == 1, page, what="alice 활동 기록 요청")

    change_user(page, "bob")
    expect(activity_dialog(page)).to_be_hidden()  # W-5

    # KAN-48 6b(spec 14.1): 10초 폴링 응답이 걸리지 않게 URL 경로도 본다.
    with page.expect_response(
        lambda r: (
            ACTIVITIES_URL.search(r.url) is not None
            and r.request.headers.get("x-user-id") == USER_ID
        )
    ):
        held[0].continue_()
    page.wait_for_timeout(300)

    expect(activity_dialog(page)).to_be_hidden()
    expect(page.get_by_text("앨리스 기록")).to_have_count(0)

    _open(page)
    expect(page.locator("[data-testid=activity-empty]")).to_be_visible()
    expect(activity_rows(page)).to_have_count(0)
    expect(page.get_by_text("앨리스 기록")).to_have_count(0)
