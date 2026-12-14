"""QA 화면 인수 테스트: S20 새 화면 중 PR 5c(배치와 보기)가 맡은 부분 (KAN-48).

기준: 기획서 `AC20-1`(대화 보기가 첫 화면, 위에 아바타와 상태, 옆에 대화 목록(좁으면
접힘), 보기 탭 셋), `AC20-4`(외부 글꼴·그림·스크립트 요청 없음, 스트리밍 경로는 6a),
`AC20-5`(대비 중 5b 리뷰 R-3에서 넘어온 상단 바 버튼 테두리), `AC20-6`(모든 보기에서
AI 고지, AI 답변 표시, 연습 모드 표시), spec KAN-48 3.4(배치), 3.5(이용 안내 위치 W-24),
3.6(보기 탭, W-3, W-4), 3.8(건너뛰기 링크, Escape), 3.9, 3.10, 4.1(서랍 W-19),
4.3(활동 기록, `activitySeq`), 4.4(승인 영역은 보기 밖), 9장 표시 규칙,
10.1(보기 들어갈 때만 다시 읽음), 12장 선택자.

애플리케이션 코드와 Dev의 새 화면 테스트를 읽지 않고 spec 12장·PR #41 본문 선택자만
쓴다. CI `ui` 작업으로 판정한다(로컬은 브라우저를 받을 수 없음).
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Page, Request, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    conversations,
    enter_user_id,
    messages,
    open_with_stored_id,
    show_view,
    start_new_conversation,
    type_and_send,
)
from tests.ui.kan42_helpers import ACTIVITIES_URL, ask_delete, seed_activities
from tests.ui.qa_kan42_helpers import (
    TEXT_AI_BADGE,
    TEXT_AI_NOTICE,
    activity_dialog,
    activity_rows,
    ai_notice,
    approval_rows,
    change_user,
    guide_dialog,
    is_uncovered,
    wait_until,
)
from tests.ui.qa_kan48_helpers import (
    GUIDE_CLOSE,
    NARROW,
    TEXT_PRACTICE,
    TEXT_RAIL_TOGGLE,
    TEXT_SKIP,
    VIEW_IDS,
    VIEW_NAMES,
    WIDE,
    composite,
    contrast,
    expect_only_view,
    gradient_samples,
    open_rail_if_narrow,
    parse_colors,
    practice_badge,
    rail,
    rail_toggle,
    shown_to_user,
    tab,
    view,
)

pytestmark = pytest.mark.ui

READY = "준비됐어요"  # spec 3.7 idle 상태 글자
GUIDE_GAP = 8  # spec 3.5 `bottom + 8`
TOL = 1.5  # px, 반올림 여유


def _seen_requests(page: Page) -> list[Request]:
    seen: list[Request] = []
    page.on("request", seen.append)
    return seen


# ---- AC20-1 ----


def test_ac20_1_chat_view_first_with_avatar_rail_and_three_tabs(page: Page, live_server):
    """Given 사용자 ID를 넣은 사용자, When 화면을 열면, Then 대화 보기가 첫 화면 (넓은 화면)."""
    page.set_viewport_size(WIDE)
    enter_user_id(page, live_server.url)

    # 대화 보기가 고른 탭, 나머지 두 보기는 숨김
    expect_only_view(page, "대화")

    # 위쪽(상단 바)에 아바타와 상태
    expect(page.locator("header.topbar #avatar")).to_be_visible()
    expect(page.locator("header.topbar #avatar-status")).to_have_text(READY)

    # 탭 셋: tablist "보기", 이름·순서·연결 (spec 3.6 표)
    nav = page.locator("nav#view-nav")
    expect(nav).to_be_visible()
    expect(nav).to_have_attribute("role", "tablist")
    expect(nav).to_have_attribute("aria-label", "보기")
    tabs = nav.locator("[role=tab]")
    expect(tabs).to_have_count(3)
    for i, name in enumerate(VIEW_NAMES):
        t = tabs.nth(i)
        expect(t).to_be_visible()
        expect(t).to_have_id(f"tab-{VIEW_IDS[name]}")
        expect(t).to_have_accessible_name(re.compile(rf"^{name}"))
        expect(t).to_have_attribute("data-view", VIEW_IDS[name])
        expect(t).to_have_attribute("aria-controls", f"view-{VIEW_IDS[name]}")
        expect(view(page, name)).to_have_attribute("role", "tabpanel")

    # 대화 보기 안 왼쪽에 대화 목록, 넓은 화면에서는 서랍 버튼 없음 (spec 3.4, 4.1, 9장)
    side = page.get_by_role("complementary", name="대화 목록")
    expect(side).to_be_visible()
    expect(side).to_have_id("conversation-rail")
    expect(rail_toggle(page)).to_be_hidden()
    chat = page.get_by_role("region", name="대화")
    expect(chat).to_be_visible()
    side_box, chat_box = side.bounding_box(), chat.bounding_box()
    assert side_box and chat_box
    assert side_box["x"] + side_box["width"] <= chat_box["x"] + TOL, (side_box, chat_box)
    assert side_box["y"] < chat_box["y"] + chat_box["height"]  # 같은 줄(옆)
    assert chat_box["y"] < side_box["y"] + side_box["height"]


def test_ac20_1_narrow_rail_collapsed_tabs_at_bottom_and_closes_on_pick(page: Page, live_server):
    """좁은 화면(390px): 대화 목록은 접힘, 서랍 버튼으로 열고, 대화를 고르면 닫힘 (W-19)."""
    api_create_conversation(live_server.url, title="고를 대화")
    page.set_viewport_size(NARROW)
    enter_user_id(page, live_server.url)

    expect_only_view(page, "대화")
    expect(page.locator("header.topbar #avatar")).to_be_visible()
    expect(page.locator("header.topbar #avatar-status")).to_have_text(READY)
    for name in VIEW_NAMES:
        expect(tab(page, name)).to_be_visible()

    # 보기 탭은 화면 아래 고정 (spec 3.4)
    nav = page.locator("nav#view-nav")
    assert nav.evaluate("e => getComputedStyle(e).position") == "fixed"
    nav_box = nav.bounding_box()
    assert nav_box and abs(nav_box["y"] + nav_box["height"] - NARROW["height"]) <= TOL, nav_box

    # 대화 목록은 접혀 있다
    toggle = rail_toggle(page)
    expect(toggle).to_be_visible()
    expect(toggle).to_have_accessible_name(TEXT_RAIL_TOGGLE)
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_have_attribute("aria-controls", "conversation-rail")
    expect(rail(page)).to_be_hidden()

    toggle.click()
    expect(rail(page)).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(conversations(page)).to_have_count(1)

    conversations(page).first.click()
    expect(page.locator("#chat-title")).to_have_text("고를 대화")
    expect(rail(page)).to_be_hidden()
    expect(toggle).to_have_attribute("aria-expanded", "false")


def test_spec_3_8_escape_closes_narrow_drawer_and_focus_returns_to_toggle(page: Page, live_server):
    page.set_viewport_size(NARROW)
    open_with_stored_id(page, live_server.url)
    toggle = rail_toggle(page)
    toggle.click()
    expect(rail(page)).to_be_visible()
    page.locator("#new-conversation").focus()  # 서랍 안으로 초점을 옮긴 뒤
    page.keyboard.press("Escape")
    expect(rail(page)).to_be_hidden()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()


# ---- 보기 전환 (spec 3.6, 10.1) ----


def test_spec_3_6_view_switch_rereads_only_activity_on_records_entry(page: Page, live_server):
    """W-3: 보기를 바꿔도 다시 읽지 않고, "알림과 기록"에 들어갈 때만 활동 기록을 읽는다."""
    seed_activities(live_server, 1, target_title="첫 기록")
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#todo-summary")).to_have_count(1)
    page.wait_for_load_state("networkidle")
    seen = _seen_requests(page)

    def count(pattern: str) -> int:
        return sum(
            1 for r in seen if r.method == "GET" and re.search(pattern, urlsplit(r.url).path)
        )

    show_view(page, "할 일")
    show_view(page, "대화")
    page.wait_for_timeout(300)
    assert count(r"/v1/activities$") == 0
    assert count(r"/v1/todos") == 0
    assert count(r"/v1/conversations$") == 0

    show_view(page, "알림과 기록")
    expect(activity_rows(page)).to_have_count(1)
    assert count(r"/v1/activities$") == 1

    show_view(page, "할 일")
    show_view(page, "대화")
    seed_activities(live_server, 1, target_title="둘째 기록")
    show_view(page, "알림과 기록")
    expect(activity_rows(page)).to_have_count(2)
    assert count(r"/v1/activities$") == 2
    assert count(r"/v1/todos") == 0
    assert count(r"/v1/conversations$") == 0


def test_spec_4_3_late_activity_response_after_leaving_view_is_dropped(page: Page, live_server):
    """I-30 (가)·(라): 떠났다 다시 들어간 뒤 늦게 온 첫 응답은 버린다 (4.3 `activitySeq`)."""
    seed_activities(live_server, 1, target_title="첫 기록")
    open_with_stored_id(page, live_server.url)
    held = []
    page.route(ACTIVITIES_URL, lambda route: held.append(route))

    show_view(page, "알림과 기록")
    wait_until(lambda: len(held) == 1, page, what="첫 활동 기록 요청")
    stale = held[0].fetch()  # 기록 1개일 때의 응답

    show_view(page, "대화")  # 떠남
    seed_activities(live_server, 1, target_title="둘째 기록")
    show_view(page, "알림과 기록")  # 다시 들어감
    wait_until(lambda: len(held) == 2, page, what="둘째 활동 기록 요청")
    held[1].continue_()
    expect(activity_rows(page)).to_have_count(2)

    held[0].fulfill(response=stale)  # 늦게 온 첫 응답
    page.wait_for_timeout(500)
    expect(activity_rows(page)).to_have_count(2)
    expect(activity_rows(page).filter(has_text="둘째 기록")).to_have_count(1)


def test_spec_3_6_change_user_returns_to_chat_view(page: Page, live_server):
    """W-4: 사용자를 바꾸면 대화 보기로 돌아간다."""
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")
    expect_only_view(page, "할 일")
    change_user(page, "bob")
    expect(page.locator("#user-id-label")).to_contain_text("bob")
    expect_only_view(page, "대화")


def test_spec_4_4_approval_area_outside_views_in_every_view(page: Page, live_server):
    ask_delete(live_server, "보고서")
    open_with_stored_id(page, live_server.url)
    for name in VIEW_NAMES:
        expect(page.locator(f"#view-{VIEW_IDS[name]} #approval-area")).to_have_count(0)
    for name in (*VIEW_NAMES, "대화"):
        show_view(page, name)
        expect(approval_rows(page)).to_have_count(1)
        expect(approval_rows(page).first).to_be_visible()


def test_spec_4_3_activity_section_inside_records_view(page: Page, live_server):
    """3.10: 활동 기록은 "알림과 기록" 보기 안, 대화 상자·여닫기 버튼은 없다(12.2)."""
    seed_activities(live_server, 1, target_title="기록 하나")
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#view-records #activity-section")).to_have_count(1)
    expect(activity_dialog(page)).to_be_hidden()
    for gone in ("#open-activity", "#activity-dialog", "#close-activity"):
        expect(page.locator(gone)).to_have_count(0)
    show_view(page, "알림과 기록")
    expect(activity_dialog(page)).to_be_visible()
    expect(page.locator("#activity-section #activity-list li.activity-row")).to_have_count(1)


# ---- 건너뛰기 링크 (spec 3.8, W-20, 9장) ----


@pytest.mark.parametrize("size", [WIDE, NARROW], ids=["wide", "narrow-390"])
def test_spec_3_8_skip_link_is_first_stop_and_moves_focus_to_input(page: Page, live_server, size):
    page.set_viewport_size(size)
    open_with_stored_id(page, live_server.url)
    skip = page.locator("#skip-to-input")
    expect(skip).to_have_count(1)
    expect(skip).to_have_text(TEXT_SKIP)
    assert skip.get_attribute("hidden") is None  # 9장: 화면 밖에 둠, `hidden` 아님
    assert not shown_to_user(page, "#skip-to-input")

    page.keyboard.press("Tab")
    expect(skip).to_be_focused()
    assert shown_to_user(page, "#skip-to-input")

    page.keyboard.press("Enter")
    expect(page.locator("#message-input")).to_be_focused()


# ---- 이용 안내 위치 (spec 3.5, W-24, 5b에서 넘어온 항목) ----


def _guide_top_matches_topbar(page: Page) -> None:
    header = page.locator("header.topbar").bounding_box()
    dialog = guide_dialog(page).bounding_box()
    assert header and dialog
    expected = header["y"] + header["height"] + GUIDE_GAP
    assert abs(dialog["y"] - expected) <= TOL, (dialog, header)


@pytest.mark.parametrize("size", [WIDE, NARROW], ids=["wide", "narrow-390"])
def test_spec_3_5_guide_opens_topbar_bottom_plus_8_without_covering_notice(
    page: Page, live_server, size
):
    page.set_viewport_size(size)
    open_with_stored_id(page, live_server.url)
    expect(practice_badge(page)).to_be_visible()
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    _guide_top_matches_topbar(page)

    # 상단 바 고지와 연습 모드 표시를 가리지 않는다 (3.5, 3.9)
    assert is_uncovered(page, "[data-testid=ai-notice]")
    assert is_uncovered(page, "[data-testid=practice-badge]")
    if size == NARROW:
        # 아래 고정 탭도 가리지 않는다 (3.5 `max-height`)
        nav = page.locator("nav#view-nav").bounding_box()
        dialog = guide_dialog(page).bounding_box()
        assert nav and dialog and dialog["y"] + dialog["height"] <= nav["y"] + TOL, (dialog, nav)
        for name in VIEW_NAMES:
            assert is_uncovered(page, f"#tab-{VIEW_IDS[name]}"), name


def test_spec_3_5_guide_top_is_recomputed_on_every_open(page: Page, live_server):
    """열 때마다 상단 바 아래 끝을 다시 잰다: 넓게 열고 닫은 뒤 390px로 줄여 다시 연다."""
    page.set_viewport_size(WIDE)
    open_with_stored_id(page, live_server.url)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    _guide_top_matches_topbar(page)
    wide_top = guide_dialog(page).bounding_box()["y"]
    page.get_by_role("button", name=GUIDE_CLOSE, exact=True).click()
    expect(guide_dialog(page)).to_be_hidden()

    page.set_viewport_size(NARROW)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    _guide_top_matches_topbar(page)
    assert is_uncovered(page, "[data-testid=ai-notice]")
    narrow_top = guide_dialog(page).bounding_box()["y"]
    assert narrow_top != wide_top  # 좁은 화면 상단 바는 세 줄이라 높이가 다르다(3.4)


# ---- AC20-5 상단 바 버튼 테두리 (5b 리뷰 R-3에서 넘어옴) ----


TOPBAR_BUTTONS_JS = """() => {
  const header = document.querySelector('header.topbar');
  const out = [];
  for (const b of header.querySelectorAll('button')) {
    if (!b.getClientRects().length || getComputedStyle(b).visibility === 'hidden') continue;
    const s = getComputedStyle(b);
    let el = b.parentElement, behind = null;
    while (el) {
      const cs = getComputedStyle(el);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') {
        behind = cs.backgroundImage; break;
      }
      const m = cs.backgroundColor.match(/rgba?\\(([^)]*)\\)/);
      const parts = m ? m[1].split(/[ ,\\/]+/).filter(Boolean) : [];
      if (parts.length && (parts.length < 4 || parseFloat(parts[3]) > 0)) {
        behind = cs.backgroundColor; break;
      }
      el = el.parentElement;
    }
    out.push({
      id: b.id || b.textContent.trim(),
      colors: [s.borderTopColor, s.borderRightColor, s.borderBottomColor, s.borderLeftColor],
      widths: [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth],
      styles: [s.borderTopStyle, s.borderRightStyle, s.borderBottomStyle, s.borderLeftStyle],
      fill: s.backgroundColor,
      behind: behind || 'rgb(255, 255, 255)',
    });
  }
  return out;
}"""


def test_ac20_5_topbar_button_border_contrast_on_header_at_least_3(page: Page, live_server):
    """3.3 구성 요소 경계 3.0: 상단 바 버튼 테두리 대 둘레(머리 띠 모든 점)·버튼 바탕."""
    page.set_viewport_size(WIDE)
    open_with_stored_id(page, live_server.url)
    buttons = page.evaluate(TOPBAR_BUTTONS_JS)
    ids = {b["id"] for b in buttons}
    assert {"change-user", "open-guide"} <= ids, ids

    for b in buttons:
        assert all(st != "none" for st in b["styles"]), b
        assert all(float(wd.removesuffix("px")) > 0 for wd in b["widths"]), b
        behind = gradient_samples(parse_colors(b["behind"]))
        assert behind, b
        fill = parse_colors(b["fill"])[0]
        for raw in set(b["colors"]):
            border = parse_colors(raw)[0]
            worst = min(contrast(composite(border, bg), bg) for bg in behind)
            assert worst >= 3.0, (b["id"], raw, b["behind"], round(worst, 2))
            if fill[3] == 1.0:  # 불투명한 버튼 바탕과의 경계
                inside = fill[:3]
                assert contrast(composite(border, inside), inside) >= 3.0, (b["id"], raw, b["fill"])


# ---- AC20-4 (스트리밍 경로 빼고) ----


def test_ac20_4_no_external_font_image_or_script_requests(page: Page, live_server):
    """Given 새 화면, When 보기 셋·보내기·이용 안내·서랍을 쓰면, Then 요청은 같은 출처."""
    page.set_viewport_size(WIDE)
    seen = _seen_requests(page)
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    live_server.fake_llm.queue("요청 기록 확인 답")
    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)
    for name in (*VIEW_NAMES, "대화"):
        show_view(page, name)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    page.get_by_role("button", name=GUIDE_CLOSE, exact=True).click()
    page.set_viewport_size(NARROW)
    open_rail_if_narrow(page)
    page.wait_for_load_state("networkidle")

    origin = urlsplit(live_server.url)
    assert seen, "요청 기록이 비었다"
    external = [r.url for r in seen if urlsplit(r.url)[:2] != origin[:2]]
    assert external == []
    # 시스템 글꼴만, 그림 파일 없음 (spec 3.1). 브라우저가 스스로 여는 favicon만 뺀다
    fonts_images = [
        (r.resource_type, r.url)
        for r in seen
        if r.resource_type in ("font", "image") and not urlsplit(r.url).path.endswith("favicon.ico")
    ]
    assert fonts_images == []


# ---- AC20-6 ----


@pytest.mark.parametrize("size", [WIDE, NARROW], ids=["wide", "narrow-390"])
def test_ac20_6_ai_notice_badge_and_practice_mark_in_every_view(page: Page, live_server, size):
    """Given 어느 보기(연습 모드 서버), When 보면, Then 고지·AI 표시·연습 모드가 보인다."""
    page.set_viewport_size(size)
    open_with_stored_id(page, live_server.url)
    live_server.fake_llm.queue("비서 답 하나")  # 대화 없이 보내면 대화가 생긴다(test_smoke.py)
    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)

    for name in (*VIEW_NAMES, "대화"):
        show_view(page, name)
        expect(ai_notice(page)).to_be_visible()
        expect(ai_notice(page)).to_have_text(TEXT_AI_NOTICE)
        expect(practice_badge(page)).to_be_visible()
        expect(practice_badge(page)).to_have_text(TEXT_PRACTICE)
        if name == "대화":
            badge = page.locator(".message.assistant [data-testid=ai-badge]")
            expect(badge).to_be_visible()
            expect(badge).to_have_text(TEXT_AI_BADGE)
