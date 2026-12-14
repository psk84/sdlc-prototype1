"""S20 새 디자인 중 PR 5c(배치와 보기) 몫 (KAN-48). Dev가 쓴 화면 테스트, CI `ui`에서만 돈다.

spec `docs/specs/KAN-48/spec.md` 3.4부터 3.6까지, 3.8, 3.10, 4장, 14장 `AC20-1`·`AC20-6` 행과
W-3(알림과 기록에 들어갈 때만 활동 기록을 다시 읽음), W-4(사용자를 바꾸면 대화 보기),
W-21(화살표로 바로 바뀜).
아바타 상태(`AC20-3`)와 스트리밍은 6a, 알림·해볼 만한 일은 6b 몫이라 여기서 보지 않는다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    conversations,
    enter_user_id,
    open_with_stored_id,
    show_view,
)
from tests.ui.kan42_helpers import (
    ACTIVITIES_URL,
    approval_area,
    ask_delete,
    seed_activities,
    seed_todo,
    send_via_api,
)

pytestmark = pytest.mark.ui

VIEWS = [("tab-chat", "대화", "view-chat"), ("tab-todos", "할 일", "view-todos"),
         ("tab-records", "알림과 기록", "view-records")]  # fmt: skip


def _tabs(page: Page):
    return page.locator("#view-nav [role=tab]")


def _expect_selected(page: Page, tab_id: str) -> None:
    for other, _, panel in VIEWS:
        selected = other == tab_id
        tab = page.locator(f"#{other}")
        expect(tab).to_have_attribute("aria-selected", "true" if selected else "false")
        expect(tab).to_have_attribute("tabindex", "0" if selected else "-1")
        if selected:
            expect(page.locator(f"#{panel}")).to_be_visible()
        else:
            expect(page.locator(f"#{panel}")).to_be_hidden()


# ---- AC20-1 ----


def test_ac20_1_chat_view_first(page: Page, live_server):
    api_create_conversation(live_server.url, "첫 대화")
    enter_user_id(page, live_server.url)

    nav = page.locator("nav#view-nav")
    expect(nav).to_have_attribute("role", "tablist")
    expect(nav).to_have_attribute("aria-label", "보기")
    expect(_tabs(page)).to_have_text([name for _, name, _ in VIEWS])
    for tab_id, _, panel in VIEWS:
        tab = page.locator(f"#{tab_id}")
        expect(tab).to_have_attribute("aria-controls", panel)
        expect(page.locator(f"#{panel}")).to_have_attribute("role", "tabpanel")
    _expect_selected(page, "tab-chat")

    expect(page.locator("header.topbar #avatar")).to_be_visible()
    expect(page.locator("header.topbar #avatar-status")).to_be_visible()
    expect(page.get_by_role("complementary", name="대화 목록")).to_be_visible()
    expect(conversations(page)).to_have_count(1)
    # 할 일 탭(.tabs) 4개는 그대로이고 보기 탭은 그 개수에 들지 않는다 (spec 3.6)
    expect(page.locator(".tabs [role=tab]")).to_have_count(4)
    # 없어진 선택자 (spec 12.2)
    expect(page.locator("#open-activity")).to_have_count(0)
    expect(page.locator("#activity-dialog")).to_have_count(0)


def test_tabs_switch_views_by_click_and_arrow_keys(page: Page, live_server):
    seed_todo(live_server, "우유 사기")
    enter_user_id(page, live_server.url)

    page.locator("#tab-todos").click()
    _expect_selected(page, "tab-todos")
    expect(page.locator("#todo-list li.todo")).to_be_visible()
    expect(page.locator("#tab-todos")).to_be_focused()  # 초점은 탭에 남는다 (spec 3.8)

    # 화살표·Home·End로 초점을 옮기면 바로 그 보기로 바뀐다 (W-21), 끝에서 처음으로 돈다
    page.keyboard.press("ArrowRight")
    _expect_selected(page, "tab-records")
    expect(page.locator("#tab-records")).to_be_focused()
    page.keyboard.press("ArrowRight")
    _expect_selected(page, "tab-chat")
    page.keyboard.press("ArrowLeft")
    _expect_selected(page, "tab-records")
    page.keyboard.press("Home")
    _expect_selected(page, "tab-chat")
    page.keyboard.press("End")
    _expect_selected(page, "tab-records")
    expect(page.locator("#tab-records")).to_be_focused()

    # Enter·Space도 바꾼다
    page.locator("#tab-todos").focus()
    page.keyboard.press("Enter")
    _expect_selected(page, "tab-todos")
    page.locator("#tab-chat").focus()
    page.keyboard.press("Space")
    _expect_selected(page, "tab-chat")


def test_approval_area_is_outside_views(page: Page, live_server):
    """승인 영역은 보기 바깥, 상단 바와 보기 탭 아래라 어느 보기에서나 보인다 (spec 3.10, 4.4)."""
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    for _, name, _ in VIEWS:
        show_view(page, name)
        expect(approval_area(page)).to_be_visible()
    nav_box = page.locator("#view-nav").bounding_box()
    area_box = approval_area(page).bounding_box()
    assert nav_box and area_box and nav_box["y"] + nav_box["height"] <= area_box["y"] + 1


# ---- W-3: 보기를 바꿔도 다시 읽지 않고, 알림과 기록에 들어갈 때만 활동 기록을 처음부터 ----


def test_records_view_rereads_activity_on_every_entry_only(page: Page, live_server):
    seed_activities(live_server, 1, target_title="첫 기록")
    open_with_stored_id(page, live_server.url)
    requests: list[str] = []
    page.on("request", lambda r: requests.append(r.url) if ACTIVITIES_URL.search(r.url) else None)

    show_view(page, "할 일")
    show_view(page, "대화")
    page.wait_for_timeout(300)
    assert requests == []

    show_view(page, "알림과 기록")
    rows = page.locator("#activity-section li.activity-row")
    expect(rows).to_have_count(1)
    expect(page.locator("#activity-section")).to_be_visible()
    assert len(requests) == 1

    seed_activities(live_server, 1, target_title="새 기록")
    show_view(page, "할 일")
    show_view(page, "알림과 기록")
    expect(rows).to_have_count(2)
    expect(rows.first).to_contain_text("새 기록")
    assert len(requests) == 2


# ---- W-4: 사용자를 바꾸면 대화 보기로 ----


def test_user_change_returns_to_chat_view(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    show_view(page, "알림과 기록")
    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    page.get_by_label("사용자 ID", exact=True).fill("bob")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(page.locator("#user-id-label")).to_have_text("bob")
    _expect_selected(page, "tab-chat")


# ---- AC20-6: 고지는 보기 바깥 상단 바에 있어 모든 보기에서 보인다 (5c 몫: 보기 셋) ----


def test_ac20_6_notices_in_every_view(page: Page, live_server):
    conversation_id = api_create_conversation(live_server.url)
    send_via_api(live_server, conversation_id, "안녕하세요")
    open_with_stored_id(page, live_server.url)
    conversations(page).first.click()
    expect(page.locator(".message.assistant [data-testid=ai-badge]")).to_be_visible()
    for _, name, _ in VIEWS:
        show_view(page, name)
        expect(page.locator("header.topbar [data-testid=ai-notice]")).to_be_visible()
