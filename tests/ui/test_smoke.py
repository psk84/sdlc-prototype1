"""Dev 스모크 테스트 (KAN-10). 실제 브라우저에서 화면이 뜨고 한 번 대화되는지만 본다.

AC6-1~AC6-7 인수 테스트(`tests/ui/test_ac6_*.py`)는 QA가 쓴다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.ui


def test_page_loads_and_one_message_round_trip_without_errors(page: Page, live_server):
    errors: list[str] = []
    api_calls: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: api_calls.append(r.url) if "/v1/" in r.url else None)

    page.goto(f"{live_server.url}/")
    expect(page.get_by_role("dialog")).to_be_visible()
    assert api_calls == []

    page.get_by_label("사용자 ID", exact=True).fill("ui-smoke")
    page.get_by_role("button", name="시작하기").click()
    expect(page.get_by_role("dialog")).to_be_hidden()
    expect(page.locator("#user-id-label")).to_have_text("ui-smoke")

    live_server.fake_llm.queue("안녕하세요")
    page.get_by_label("메시지", exact=True).fill("안녕")
    page.get_by_role("button", name="보내기").click()

    # 비서 답변 위에는 "AI 답변" 표시가 붙으므로 본문(.message-text)만 비교한다 (KAN-42 spec 5.3).
    expect(page.locator("#message-list li .message-text")).to_have_text(["안녕", "안녕하세요"])
    expect(page.locator("#message-list li.assistant [data-testid=ai-badge]")).to_have_count(1)
    expect(page.locator("#conversation-list li")).to_have_count(1)
    expect(page.locator("#message-input")).to_have_value("")
    assert errors == []


def test_narrow_screen_stacks_panels(page: Page, live_server):
    """좁은 화면: 대화 목록은 접혀 있고 `#toggle-conversations`로 연다.

    KAN-48 5c(spec 3.4, 4.1, 14.1 "기대 바뀜"): 600px에서 "대화 목록" 칸이 접혀 있어 예전의
    위치 비교(`chat.y > conversations.y`)는 할 수 없다. 접혀 있음과 서랍 버튼으로 열림을 본다.
    """
    page.set_viewport_size({"width": 600, "height": 900})
    page.add_init_script("localStorage.setItem('aibo.userId', 'ui-narrow')")
    page.goto(f"{live_server.url}/")
    conversations = page.get_by_role("complementary", name="대화 목록")
    toggle = page.locator("#toggle-conversations")
    expect(page.get_by_role("region", name="대화")).to_be_visible()
    expect(toggle).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(conversations).to_be_hidden()
    toggle.click()
    expect(conversations).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "true")
