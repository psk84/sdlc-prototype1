"""QA 화면 인수 테스트: `AC20-5`의 PR 5c 몫 (KAN-48).

기준: 기획서 `AC20-5` "Given 폭 390px 화면, When 쓰면, Then 모든 기능을 쓸 수 있고,
… 키보드만으로 보내기·탭 이동·승인·알림 끄기를 할 수 있다". spec KAN-48 14장 `AC20-5`
행(390px에서 보내기·보기 셋·승인 결정·할 일 고치기, 가로 스크롤 없음 / 키보드만
Tab·화살표·Enter, 각 정지점 `outline-style` 실선), 3.4(좁은 화면 배치), 3.6(움직이는
tabindex, 화살표·Home·End로 바로 바뀜 W-21), 3.8(초점 순서, 닫힌 서랍의 대화 목록 줄은
건너뜀), 4.4(좁은 화면 승인 버튼), 16장(좁은 화면 버튼·탭 높이 44px 이상).
"알림 끄기"는 6b 몫이라 여기서 보지 않는다. 대비 4.5:1은 5b QA
(`test_qa_ac20_5b_design_tokens.py`)와 `test_qa_ac20_5c_layout.py`의 상단 바 버튼
테두리 검사가 덮는다.

애플리케이션 코드와 Dev의 새 화면 테스트를 읽지 않고 spec 12장·PR #41 본문 선택자만
쓴다. CI `ui`.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api_todos,
    conversations,
    messages,
    open_with_stored_id,
    show_view,
    type_and_send,
)
from tests.ui.kan42_helpers import ask_delete, seed_todo
from tests.ui.qa_kan42_helpers import (
    activity_dialog,
    activity_rows,
    approval_rows,
    choice_button,
    is_uncovered,
    wait_until,
)
from tests.ui.qa_kan48_helpers import (
    NARROW,
    TAP_MIN,
    VIEW_NAMES,
    WIDE,
    active_info,
    expect_only_view,
    has_horizontal_scroll,
    open_rail_if_narrow,
    press_until,
    rail,
    tab,
)

pytestmark = pytest.mark.ui


def _titles(live_server) -> list[str]:
    return [t["title"] for t in api_todos(live_server.url)]


def _row(page: Page, todo_id: str):
    return page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')


# ---- 390px에서 모든 기능 (5c 몫) ----


def test_ac20_5_narrow_390_send_views_approval_and_todo_edit_without_side_scroll(
    page: Page, live_server
):
    ask_delete(live_server, "보고서")
    edit_id = seed_todo(live_server, "고칠 일")
    page.set_viewport_size(NARROW)
    open_with_stored_id(page, live_server.url)
    assert not has_horizontal_scroll(page)

    # 대화 고르기: 서랍을 열고 고르면 닫힌다
    open_rail_if_narrow(page)
    assert not has_horizontal_scroll(page)
    conversations(page).first.click()
    expect(rail(page)).to_be_hidden()
    expect(messages(page)).to_have_count(2)

    # 보내기: 끝까지 내리면 입력 영역이 아래 고정 탭에 가리지 않는다(3.4 본문 아래 여백).
    # elementFromPoint는 화면 안 점만 보므로 먼저 문서 끝까지 내린다.
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    assert is_uncovered(page, "#send-button")
    assert is_uncovered(page, "#message-input")
    live_server.fake_llm.queue("좁은 화면에서 받은 답")
    type_and_send(page, "좁은 화면에서 보내기")
    expect(messages(page)).to_have_count(4)
    assert not has_horizontal_scroll(page)

    # 승인 결정 (보기 밖 승인 영역)
    expect(approval_rows(page)).to_have_count(1)
    choice_button(page, "ONCE").click()
    expect(approval_rows(page)).to_have_count(0)
    wait_until(lambda: "보고서" not in _titles(live_server), page, what="할 일 지움")
    assert not has_horizontal_scroll(page)

    # 할 일 고치기
    show_view(page, "할 일")
    row = _row(page, edit_id)
    expect(row).to_be_visible()
    row.locator('button[data-action="edit"]').click()
    title = row.locator('input[name="title"]')
    title.fill("고친 일")
    title.press("Enter")
    expect(_row(page, edit_id)).to_contain_text("고친 일")
    wait_until(lambda: "고친 일" in _titles(live_server), page, what="할 일 고침")
    assert not has_horizontal_scroll(page)

    # 알림과 기록 보기
    show_view(page, "알림과 기록")
    expect(activity_dialog(page)).to_be_visible()
    expect(activity_rows(page).first).to_be_visible()
    assert not has_horizontal_scroll(page)

    show_view(page, "대화")
    expect(messages(page).first).to_be_visible()
    assert not has_horizontal_scroll(page)


SMALL_TARGETS_JS = """(min) => [...document.querySelectorAll('button, [role=tab]')]
  .filter(el => {
    if (!el.getClientRects().length || getComputedStyle(el).visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  })
  .filter(el => el.getBoundingClientRect().height < min - 0.5)
  .map(el => `${el.id || el.getAttribute('data-action') || el.getAttribute('data-choice')
               || el.textContent.trim().slice(0, 20)}=${el.getBoundingClientRect().height}`)"""


def test_ac20_5_narrow_buttons_and_tabs_at_least_tap_min(page: Page, live_server):
    """16장·3.2 `--tap-min`: 390px에서 보이는 버튼과 탭의 높이는 44px 이상."""
    ask_delete(live_server, "보고서")
    seed_todo(live_server, "높이 볼 일")
    page.set_viewport_size(NARROW)
    open_with_stored_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)

    small: dict[str, list[str]] = {}
    small["대화"] = page.evaluate(SMALL_TARGETS_JS, TAP_MIN)
    open_rail_if_narrow(page)
    expect(conversations(page)).to_have_count(1)
    small["대화 목록 서랍"] = page.evaluate(SMALL_TARGETS_JS, TAP_MIN)
    conversations(page).first.click()
    expect(messages(page)).to_have_count(2)
    small["대화(열림)"] = page.evaluate(SMALL_TARGETS_JS, TAP_MIN)
    show_view(page, "할 일")
    expect(page.locator("#todo-list li.todo").first).to_be_visible()
    small["할 일"] = page.evaluate(SMALL_TARGETS_JS, TAP_MIN)
    show_view(page, "알림과 기록")
    expect(activity_rows(page).first).to_be_visible()
    small["알림과 기록"] = page.evaluate(SMALL_TARGETS_JS, TAP_MIN)

    assert {k: v for k, v in small.items() if v} == {}


# ---- 키보드만 (5c 몫: 보내기, 보기 탭, 승인) ----


def _expect_roving_tabindex(page: Page, selected: str) -> None:
    for name in VIEW_NAMES:
        expect(tab(page, name)).to_have_attribute("tabindex", "0" if name == selected else "-1")


def _arrow(page: Page, key: str, name: str) -> None:
    page.keyboard.press(key)
    expect(tab(page, name)).to_be_focused()  # 보기를 바꿔도 초점은 탭에 남는다(3.8)
    expect_only_view(page, name)  # 화살표로 옮기면 바로 그 보기(W-21)
    _expect_roving_tabindex(page, name)
    assert active_info(page)["outline"] == "solid"


@pytest.mark.parametrize("size", [WIDE, NARROW], ids=["wide", "narrow-390"])
def test_ac20_5_keyboard_only_send_switch_views_and_approve(page: Page, live_server, size):
    ask_delete(live_server, "보고서")
    page.set_viewport_size(size)
    open_with_stored_id(page, live_server.url)
    expect(approval_rows(page)).to_have_count(1)
    stops: list[dict] = []

    # 대화 고르기 (좁은 화면은 서랍 버튼을 Enter로 열어야 대화 목록 줄에 닿는다, 3.8)
    if size == NARROW:
        press_until(page, "Tab", lambda i: i["id"] == "toggle-conversations", stops=stops)
        assert not any(s["inRail"] for s in stops)  # 닫힌 서랍의 줄은 건너뛴다
        page.keyboard.press("Enter")
        expect(rail(page)).to_be_visible()
    press_until(page, "Tab", lambda i: i["inRail"], stops=stops)
    page.keyboard.press("Enter")
    expect(messages(page)).to_have_count(2)
    if size == NARROW:
        expect(rail(page)).to_be_hidden()

    # 보내기
    live_server.fake_llm.queue("키보드로 받은 답")
    press_until(page, "Tab", lambda i: i["id"] == "message-input", stops=stops)
    page.keyboard.type("keyboard only")
    press_until(page, "Tab", lambda i: i["id"] == "send-button", limit=5, stops=stops)
    page.keyboard.press("Enter")
    expect(messages(page)).to_have_count(4)
    # 보내기는 다시 읽기(afterSend)가 끝난 뒤 초점을 입력창으로 돌린다. 그 전에 Shift+Tab을
    # 시작하면 탭에 간 초점이 입력창으로 끌려와 화살표가 먹지 않는다(리뷰 R-4, CI 경합).
    # 끝난 것을 보고 시작한다.
    expect(page.locator("#message-input")).to_be_focused()

    # 보기 탭: 고른 탭 하나만 Tab 정지점, 화살표·Home·End로 바로 바뀜
    info = press_until(page, "Shift+Tab", lambda i: i["role"] == "tab", stops=stops)
    assert info["id"] == "tab-chat"
    _expect_roving_tabindex(page, "대화")
    _arrow(page, "ArrowRight", "할 일")
    _arrow(page, "ArrowRight", "알림과 기록")
    expect(activity_dialog(page)).to_be_visible()
    _arrow(page, "Home", "대화")
    _arrow(page, "End", "알림과 기록")
    _arrow(page, "ArrowLeft", "할 일")
    _arrow(page, "Home", "대화")

    # 승인: 탭 다음 정지점은 승인 영역(3.8 순서 4)
    press_until(page, "Tab", lambda i: i["choice"] == "ONCE", limit=3, stops=stops)
    page.keyboard.press("Enter")
    expect(approval_rows(page)).to_have_count(0)
    wait_until(lambda: "보고서" not in _titles(live_server), page, what="할 일 지움")
    assert all(s["outline"] == "solid" for s in stops)
