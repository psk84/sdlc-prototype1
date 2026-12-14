"""QA 화면 인수 테스트: S20 새 디자인 중 PR 5b(토큰과 모양)가 맡은 부분 (KAN-48).

기준: 기획서 `AC20-1`(위쪽에 아바타와 상태), `AC20-3`(움직임 줄이기면 아바타가 움직이지 않음),
`AC20-5`(대비, 초점), spec KAN-48 3.2(`--color-focus`), 3.7(정지 모양, 움직임 줄이기에서 다른
전환도 끔), 3.8(`:focus-visible` 고리), 12.3(5b 선택자: `#avatar`, `.orb`·`.orb-ring`·`.orb-dots`,
`#avatar-status` "준비됐어요").

5b에는 상태 바꾸기가 없다(6a). 보기 탭과 초점 순서도 5c 몫이라 여기서 보지 않는다.
애플리케이션 코드를 읽지 않고 spec 12장·PR #38 본문의 선택자만 쓴다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import open_with_stored_id

pytestmark = pytest.mark.ui

READY = "준비됐어요"  # spec 3.7 idle 상태 글자
FOCUS_RGB = "rgb(91, 63, 217)"  # spec 3.2 `--color-focus` #5B3FD9
TAB_LIMIT = 40


def test_ac20_1_avatar_and_status_on_top(page: Page, live_server) -> None:
    open_with_stored_id(page, live_server.url)
    avatar = page.locator("header.topbar #avatar")
    expect(avatar).to_be_visible()
    expect(avatar).to_have_attribute("data-state", "idle")
    status = page.locator("header.topbar #avatar-status")
    expect(status).to_have_attribute("role", "status")
    expect(status).to_have_text(READY)
    expect(status).to_be_visible()


def test_ac20_3_reduced_motion_avatar_still(page: Page, live_server) -> None:
    page.emulate_media(reduced_motion="reduce")
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#avatar .orb")).to_be_visible()
    # spec 3.7 idle 정지 모양: 고리 숨김, 점 숨김
    expect(page.locator("#avatar .orb-ring")).to_be_hidden()
    expect(page.locator("#avatar .orb-dots")).to_be_hidden()
    animated = page.evaluate(
        """() => [document.querySelector('#avatar'),
                  ...document.querySelectorAll('#avatar *')]
            .map(e => getComputedStyle(e).animationName)
            .filter(name => name !== 'none')"""
    )
    assert animated == []


def test_ac20_3_reduced_motion_turns_off_transitions(page: Page, live_server) -> None:
    """spec 3.7: 화면의 다른 전환(`--duration-fast`)도 같은 쿼리에서 끈다."""
    page.emulate_media(reduced_motion="reduce")
    open_with_stored_id(page, live_server.url)
    moving = page.evaluate(
        """() => Array.from(document.querySelectorAll('*'))
            .filter(e => getComputedStyle(e).transitionDuration
                .split(',').some(d => parseFloat(d) > 0))
            .map(e => e.id || e.className || e.tagName)"""
    )
    assert moving == []


def test_ac20_5_keyboard_focus_ring_uses_focus_token(page: Page, live_server) -> None:
    """spec 3.8 초점 모양(5b가 당겨 넣음): 3px 실선, `--color-focus`(3.3 대비 6.65)."""
    open_with_stored_id(page, live_server.url)
    for _ in range(TAB_LIMIT):
        page.keyboard.press("Tab")
        if page.evaluate("() => document.activeElement && document.activeElement.id") == (
            "change-user"
        ):
            break
    else:
        pytest.fail("Tab으로 #change-user에 닿지 못함")
    ring = page.evaluate(
        """() => { const s = getComputedStyle(document.activeElement);
                   return [s.outlineStyle, s.outlineWidth, s.outlineColor]; }"""
    )
    assert ring == ["solid", "3px", FOCUS_RGB]
