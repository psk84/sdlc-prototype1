"""S20 새 디자인 중 PR 5c(배치와 보기) 몫 (KAN-48). Dev가 쓴 화면 테스트, CI `ui`에서만 돈다.

spec `docs/specs/KAN-48/spec.md` 3.4부터 3.6까지, 3.8, 3.10, 4장, 14장 `AC20-1`·`AC20-6` 행과
W-3(알림과 기록에 들어갈 때만 활동 기록을 다시 읽음), W-4(사용자를 바꾸면 대화 보기),
W-21(화살표로 바로 바뀜).
알림·해볼 만한 일은 6b 몫이라 여기서 보지 않는다. 6a는 아바타 상태(`AC20-3`)를 끝에 더했다.
6b-2는 `AC20-5` 두 테스트에 다가오는 알림 끄기를 더했다.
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
    start_new_conversation,
    type_and_send,
)
from tests.ui.kan42_helpers import (
    ACTIVITIES_URL,
    approval_area,
    ask_delete,
    seed_activities,
    seed_todo,
    send_via_api,
    wait_until,
)
from tests.ui.kan48_6b_helpers import seed_reminder, upcoming_rows
from tests.ui.stream_helpers import READ_AVATAR, RECORD_AVATAR, STREAM_URL, done, fulfill_sse, sse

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

    live_server.clock.advance(seconds=5)  # 새 기록이 더 늦게 (시계가 고정이라)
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


def test_records_view_after_user_change_never_shows_previous_users_rows(page: Page, live_server):
    """리뷰 R-3 (W-4, 4.3 "첫 응답 전", I-30 (라)).

    이전 사용자의 기록 행은 숨은 보기에 남아도, 새 사용자가 "알림과 기록"에 들어가는 순간
    (같은 작업 안, 그리기 전) 비워지고 응답 전에도 보이지 않는다.
    """
    seed_activities(live_server, 2, target_title="앨리스 기록")
    open_with_stored_id(page, live_server.url)
    show_view(page, "알림과 기록")
    rows = page.locator("#activity-section li.activity-row")
    expect(rows).to_have_count(2)

    held = []
    page.route(ACTIVITIES_URL, lambda route: held.append(route))
    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    page.get_by_label("사용자 ID", exact=True).fill("bob")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(page.locator("#user-id-label")).to_have_text("bob")
    _expect_selected(page, "tab-chat")

    # 탭 클릭의 처리기는 모두 한 작업 안에서 돈다. 클릭이 끝난 바로 그때(브라우저가 그리기 전)
    # 보기는 보이고 행은 0개, 빈 글자는 숨김(첫 응답 전)이어야 한다.
    entered = page.evaluate(
        """() => {
            document.getElementById("tab-records").click();
            return {
                hidden: document.getElementById("view-records").hidden,
                rows: document.querySelectorAll("#activity-list li.activity-row").length,
                emptyHidden: document.getElementById("activity-empty").hidden,
            };
        }"""
    )
    assert entered == {"hidden": False, "rows": 0, "emptyHidden": True}
    wait_until(lambda: len(held) == 1, page, what="bob 활동 기록 요청")
    assert held[0].request.headers.get("x-user-id") == "bob"
    expect(rows).to_have_count(0)
    expect(page.get_by_text("앨리스 기록")).to_have_count(0)

    held[0].continue_()
    expect(page.locator("[data-testid=activity-empty]")).to_be_visible()
    expect(rows).to_have_count(0)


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


# ---- 좁은 화면 (spec 3.4, 4.1, 3.5, 3.8, 16장) ----

NARROW = {"width": 390, "height": 844}


def _no_horizontal_scroll(page: Page) -> bool:
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    )


def test_ac20_1_rail_collapses_on_narrow(page: Page, live_server):
    api_create_conversation(live_server.url, "먼저 만든 대화")
    live_server.clock.advance(seconds=1)
    api_create_conversation(live_server.url, "나중 대화")
    page.set_viewport_size(NARROW)
    open_with_stored_id(page, live_server.url)

    rail = page.get_by_role("complementary", name="대화 목록")
    toggle = page.locator("#toggle-conversations")
    expect(toggle).to_be_visible()
    expect(toggle).to_have_attribute("aria-controls", "conversation-rail")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(rail).to_be_hidden()

    toggle.click()
    expect(rail).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(toggle).to_be_visible()  # 서랍이 버튼을 가리지 않는다
    page.locator("#conversation-list li.conversation").filter(has_text="먼저 만든 대화").click()
    expect(rail).to_be_hidden()  # 대화를 고르면 닫힌다
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#chat-title")).to_have_text("먼저 만든 대화")

    # Escape로 닫고 초점은 서랍 버튼으로 (spec 3.8)
    toggle.click()
    expect(rail).to_be_visible()
    page.locator("#new-conversation").focus()
    page.keyboard.press("Escape")
    expect(rail).to_be_hidden()
    expect(toggle).to_be_focused()

    # 버튼을 다시 눌러도 닫힌다
    toggle.click()
    toggle.click()
    expect(rail).to_be_hidden()
    assert _no_horizontal_scroll(page)


def test_wide_screen_shows_rail_without_toggle(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#toggle-conversations")).to_be_hidden()
    expect(page.get_by_role("complementary", name="대화 목록")).to_be_visible()


def test_narrow_layout_three_topbar_rows_and_bottom_tabs(page: Page, live_server):
    page.set_viewport_size(NARROW)
    open_with_stored_id(page, live_server.url)
    title = page.locator("header.topbar h1").bounding_box()
    notice = page.locator("[data-testid=ai-notice]").bounding_box()
    change = page.locator("#change-user").bounding_box()
    assert title and notice and change
    assert title["y"] + title["height"] <= notice["y"] + 1  # 둘째 줄: 고지
    assert notice["y"] + notice["height"] <= change["y"] + 1  # 셋째 줄: 사용자, 버튼
    assert change["x"] < NARROW["width"] / 2  # 셋째 줄 왼쪽 (테두리 대비는 단위 테스트)

    nav = page.locator("#view-nav").bounding_box()
    assert nav and abs(nav["y"] + nav["height"] - NARROW["height"]) <= 1  # 아래 고정
    for tab_id, _, _ in VIEWS:
        box = page.locator(f"#{tab_id}").bounding_box()
        assert box and box["height"] >= 44, (tab_id, box)  # --tap-min
    for name in ("할 일", "알림과 기록", "대화"):
        show_view(page, name)
        assert _no_horizontal_scroll(page), name


@pytest.mark.parametrize("viewport", [None, NARROW], ids=["wide", "narrow-390"])
def test_guide_dialog_opens_just_below_topbar(page: Page, live_server, viewport):
    """5b Review 이어받음: 이용 안내는 상단 바 아래 끝 + 8 (spec 3.5, W-24), 고지를 안 가림."""
    if viewport:
        page.set_viewport_size(viewport)
    open_with_stored_id(page, live_server.url)
    page.locator("#open-guide").click()
    dialog = page.locator("#guide-dialog")
    expect(dialog).to_be_visible()
    header = page.locator("header.topbar").bounding_box()
    box = dialog.bounding_box()
    assert header and box
    assert abs(box["y"] - (header["y"] + header["height"] + 8)) <= 1, (header, box)
    hit = page.evaluate(
        """() => { const n = document.querySelector('[data-testid=ai-notice]');
                   const r = n.getBoundingClientRect();
                   const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
                   return n === hit || n.contains(hit); }"""
    )
    assert hit, "이용 안내가 상단 바 고지를 가렸다"
    if viewport:
        nav = page.locator("#view-nav").bounding_box()
        assert nav and box["y"] + box["height"] <= nav["y"] + 1, (box, nav)  # 아래 탭을 가리지 않음


def test_skip_link_moves_focus_to_input(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    skip = page.locator("#skip-to-input")
    expect(skip).to_have_text("입력창으로 건너뛰기")
    page.keyboard.press("Tab")
    expect(skip).to_be_focused()  # 초점 순서 첫째 (spec 3.8)
    box = skip.bounding_box()
    assert box and box["y"] >= 0  # 초점을 받으면 화면 안에 보인다 (W-20)
    page.keyboard.press("Enter")
    expect(page.locator("#message-input")).to_be_focused()

    # 다른 보기에 있어도 대화 보기로 돌아가 입력창으로
    show_view(page, "할 일")
    skip.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#view-chat")).to_be_visible()
    expect(page.locator("#message-input")).to_be_focused()


# ---- AC20-4: 같은 출처 요청만 (5c 몫: 보기 셋, 보내기. 스트리밍 경로는 6a) ----


def test_ac20_4_no_external_requests(page: Page, live_server):
    urls: list[str] = []
    page.on("request", lambda r: urls.append(r.url))
    open_with_stored_id(page, live_server.url)
    for _, name, _ in VIEWS:
        show_view(page, name)
    show_view(page, "대화")
    start_new_conversation(page)
    live_server.fake_llm.queue("안녕하세요")
    type_and_send(page, "안녕")
    expect(page.locator("#message-list li.message")).to_have_count(2)
    page.locator("#open-guide").click()
    assert urls, "요청을 모으지 못했다"
    outside = [u for u in urls if not u.startswith(live_server.url + "/")]
    assert outside == []


# ---- AC20-5: 좁은 화면에서 모든 기능 (5c 몫, 6b-2에서 알림 끄기를 더함) ----


def test_ac20_5_narrow_everything_works(page: Page, live_server):
    todo_id = seed_todo(live_server, "고칠 일")
    seed_reminder(live_server, "알림 끌 일", "2026-12-12T15:00:00+09:00")
    ask_delete(live_server, "보고서")
    page.set_viewport_size(NARROW)
    open_with_stored_id(page, live_server.url)

    # 보내기
    live_server.fake_llm.queue("좁은 화면 답")
    type_and_send(page, "좁은 화면에서 보내기")
    expect(page.locator("#message-list li.message").last).to_contain_text("좁은 화면 답")
    assert _no_horizontal_scroll(page)

    # 승인 결정 (보기 바깥 승인 영역, 버튼 높이 44px 이상)
    once = approval_area(page).locator("li.approval-row [data-choice=ONCE]")
    expect(once).to_be_visible()  # bounding_box는 그리기 전이면 None (CI 흔들림, Review R-4)
    # 승인 목록은 다시 읽을 때 replaceChildren으로 바뀐다. 잡은 버튼이 그사이 떨어지면
    # bounding_box가 None이므로 다시 잡아 잰다(기대는 그대로, KAN-49 3c Review R-5)
    box = None
    for _ in range(20):
        box = once.bounding_box()
        if box:
            break
        page.wait_for_timeout(100)
    assert box and box["height"] >= 44, box
    once.click()
    expect(approval_area(page)).to_be_hidden()

    # 할 일 고치기
    show_view(page, "할 일")
    row = page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("고친 일")
    row.locator('button[data-action="save"]').click()
    expect(row).to_contain_text("고친 일")
    assert _no_horizontal_scroll(page)

    # 알림과 기록: 다가오는 알림 끄기 (6b-2)
    show_view(page, "알림과 기록")
    expect(page.locator("#activity-section li.activity-row").first).to_be_visible()
    clear = upcoming_rows(page).get_by_role("button", name="알림 끌 일 알림 끄기", exact=True)
    expect(clear).to_be_visible()
    box = clear.bounding_box()
    assert box and box["height"] >= 44, box  # --tap-min
    assert _no_horizontal_scroll(page)
    clear.click()
    expect(upcoming_rows(page)).to_have_count(0)
    expect(page.locator("[data-testid=reminders-empty]")).to_be_visible()
    assert _no_horizontal_scroll(page)


# ---- AC20-5: 키보드만으로 (5c 몫: 건너뛰기, 보기 탭, 보내기, 승인. 6b-2: 알림 끄기) ----


def _tab_until(page: Page, selector: str, limit: int = 60) -> None:
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate("(s) => document.activeElement?.matches(s) ?? false", selector):
            style = page.evaluate("() => getComputedStyle(document.activeElement).outlineStyle")
            assert style == "solid", (selector, style)
            return
    pytest.fail(f"Tab으로 {selector}에 닿지 못함")


def test_ac20_5_keyboard_only(page: Page, live_server):
    seed_todo(live_server, "키보드 할 일")
    seed_reminder(live_server, "키보드 알림", "2026-12-12T15:00:00+09:00")
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    expect(approval_area(page)).to_be_visible()

    # 건너뛰기 → 입력창 → Enter로 보내기
    _tab_until(page, "#skip-to-input")
    page.keyboard.press("Enter")
    expect(page.locator("#message-input")).to_be_focused()
    live_server.fake_llm.queue("키보드 답")
    page.keyboard.type("키보드로 보내기")
    # 보내기는 다시 읽기(대화 목록·할 일·승인) 셋이 끝난 뒤 초점을 입력창으로 돌린다. 그 전에 초점을
    # 옮기면 끌려오므로(리뷰 R-4, CI 경합) 세 응답을 받고 처리될 틈을 준 뒤 다음으로 간다.
    with (
        page.expect_response(lambda r: "/v1/conversations?" in r.url),
        page.expect_response(lambda r: "/v1/todos" in r.url),
        page.expect_response(lambda r: "/v1/approvals" in r.url),
    ):
        page.keyboard.press("Enter")
    expect(page.locator("#message-list li.message").last).to_contain_text("키보드 답")
    page.wait_for_timeout(300)
    expect(page.locator("#message-input")).to_be_focused()

    # 상단 바 버튼 다음이 보기 탭(고른 탭 하나만 정지점), 화살표로 보기 바꾸기
    page.locator("#open-guide").focus()
    _tab_until(page, "#view-nav [role=tab]", limit=1)
    expect(page.locator("#tab-chat")).to_be_focused()
    page.keyboard.press("ArrowRight")
    _expect_selected(page, "tab-todos")
    expect(page.locator("#todo-list li.todo").filter(has_text="키보드 할 일")).to_be_visible()
    page.keyboard.press("ArrowLeft")
    _expect_selected(page, "tab-chat")

    # 보기 탭 다음은 승인 영역: Tab으로 "한 번 허용"에 가서 Enter
    _tab_until(page, "[data-choice=ONCE]", limit=1)
    page.keyboard.press("Enter")
    expect(approval_area(page)).to_be_hidden()

    # 알림과 기록: End로 마지막 탭, Tab으로 다가오는 알림 "끄기"에 가서 Enter (6b-2)
    page.locator("#tab-chat").focus()
    page.keyboard.press("End")
    _expect_selected(page, "tab-records")
    # 알림 칸 앞에 아침 브리핑 칸(받기·시각·저장, KAN-54 8.1)이 있어 Tab 수가 늘었다
    _tab_until(page, "#upcoming-reminders li.reminder-row button", limit=6)
    page.keyboard.press("Enter")
    expect(upcoming_rows(page)).to_have_count(0)
    expect(page.locator("#upcoming-title")).to_be_focused()  # 줄이 없으면 목록 제목 (3.8)


# ---- AC20-3 아바타 상태 (6a) ----


def _fake_status_stream(page: Page) -> None:
    page.route(
        STREAM_URL,
        fulfill_sse(
            sse(
                ("status", {"seq": 1, "phase": "thinking"}),
                ("status", {"seq": 2, "phase": "reading"}),
                ("status", {"seq": 3, "phase": "answering"}),
                ("text", {"seq": 4, "delta": "답"}),
                done(5, "상태 보기", "답"),
            )
        ),
    )


def test_ac20_3_avatar_follows_status(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    start_new_conversation(page)
    _fake_status_stream(page)
    page.evaluate(RECORD_AVATAR)
    type_and_send(page, "상태 보기")

    expect(page.locator("#message-list li.message")).to_have_count(2)
    expect(page.locator("#avatar")).to_have_attribute("data-state", "idle")
    seen = page.evaluate(READ_AVATAR)
    assert seen["states"] == ["idle", "thinking", "reading", "answering", "idle"]
    labels = ["준비됐어요", "생각하는 중", "할 일 보는 중", "답 쓰는 중", "준비됐어요"]
    assert seen["labels"] == labels


ANIMATED = """() => [document.querySelector('#avatar'), ...document.querySelectorAll('#avatar *')]
    .map((e) => getComputedStyle(e).animationName).filter((name) => name !== 'none')"""

# 상태마다 정지 모양이 다른지: 고리·점이 보이는지, 고리 점선, 몸통 색 참조, 바깥 빛 투명도
STILL_SHAPE = """(state) => {
  const avatar = document.getElementById('avatar');
  avatar.setAttribute('data-state', state);
  const css = (sel) => getComputedStyle(avatar.querySelector(sel));
  const ring = css('.orb-ring');
  return [ring.visibility, ring.strokeDasharray, css('.orb-dots').visibility, css('.orb').fill,
          css('.orb-halo').opacity].join('|');
}"""

AVATAR_STATES = ["idle", "thinking", "reading", "writing", "approval", "answering", "checking"]


def test_ac20_3_reduced_motion_no_animation(page: Page, live_server):
    page.emulate_media(reduced_motion="reduce")
    open_with_stored_id(page, live_server.url)
    start_new_conversation(page)
    _fake_status_stream(page)
    page.evaluate(RECORD_AVATAR)
    type_and_send(page, "상태 보기")

    expect(page.locator("#message-list li.message")).to_have_count(2)
    seen = page.evaluate(READ_AVATAR)
    assert seen["states"] == ["idle", "thinking", "reading", "answering", "idle"]  # 상태는 바뀜
    assert seen["labels"][-2:] == ["답 쓰는 중", "준비됐어요"]
    shapes = {}
    for state in AVATAR_STATES:
        shapes[state] = page.evaluate(STILL_SHAPE, state)
        assert page.evaluate(ANIMATED) == [], state  # 움직임 없음
    assert len(set(shapes.values())) == len(AVATAR_STATES), shapes  # 정지 모양은 상태마다 다름


def test_ac20_3_states_move_without_reduced_motion(page: Page, live_server):
    page.emulate_media(reduced_motion="no-preference")
    open_with_stored_id(page, live_server.url)
    for state in AVATAR_STATES:
        page.evaluate(STILL_SHAPE, state)
        assert page.evaluate(ANIMATED) != [], state
