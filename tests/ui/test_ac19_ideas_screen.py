"""AC19-3 해볼 만한 일 화면 (KAN-48 spec 6장, 9장 `#chat-empty`·칩, 14장).

Dev 화면 테스트, CI `ui`에서만 돈다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    conversations,
    message_input,
    messages,
    notice,
    open_with_stored_id,
    send_button,
    type_and_send,
)
from tests.ui.kan42_helpers import send_via_api
from tests.ui.kan48_6b_helpers import IDEAS_URL, api_ideas, fulfill_json, idea_chips

pytestmark = pytest.mark.ui

GREETING = "무엇을 도와드릴까요?"


def test_ac19_3_three_chips_on_empty(page: Page, live_server):
    expected = api_ideas(live_server.url)
    open_with_stored_id(page, live_server.url)  # 대화가 하나도 없음 (W-12)
    expect(page.locator("#chat-empty")).to_be_visible()
    expect(page.locator("#chat-empty h2")).to_have_text(GREETING)
    group = page.get_by_role("group", name="해볼 만한 일")
    expect(group).to_be_visible()
    expect(idea_chips(page)).to_have_text([i["title"] for i in expected])
    ids = [idea_chips(page).nth(n).get_attribute("data-idea-id") for n in range(3)]
    assert ids == [i["id"] for i in expected]


def test_ac19_3_tap_fills_without_sending(page: Page, live_server):
    expected = api_ideas(live_server.url)
    sent: list[str] = []
    page.on("request", lambda r: sent.append(r.url) if "/messages/stream" in r.url else None)
    open_with_stored_id(page, live_server.url)
    message_input(page).fill("쓰던 글")
    idea_chips(page).nth(1).click()
    expect(message_input(page)).to_have_value(expected[1]["prompt"])  # 쓰던 글도 바꿈 (6.3)
    expect(message_input(page)).to_be_focused()
    length = len(expected[1]["prompt"])
    assert page.evaluate("() => document.activeElement.selectionStart") == length
    expect(page.locator("#char-count")).to_have_text(f"{length} / 4,000")
    expect(send_button(page)).to_be_enabled()
    page.wait_for_timeout(300)
    assert sent == []  # 보내지 않는다 (AC19-3)
    expect(messages(page)).to_have_count(0)


def test_ac19_3_keyboard_fills(page: Page, live_server):
    expected = api_ideas(live_server.url)
    open_with_stored_id(page, live_server.url)
    expect(idea_chips(page)).to_have_count(3)
    for _ in range(60):
        page.keyboard.press("Tab")
        if page.evaluate("() => document.activeElement?.matches('button.idea-chip') ?? false"):
            break
    else:
        pytest.fail("Tab으로 칩에 닿지 못함")
    style = page.evaluate("() => getComputedStyle(document.activeElement).outlineStyle")
    assert style == "solid"
    page.keyboard.press("Enter")
    expect(message_input(page)).to_have_value(expected[0]["prompt"])
    idea_chips(page).nth(2).focus()
    page.keyboard.press("Space")
    expect(message_input(page)).to_have_value(expected[2]["prompt"])
    expect(messages(page)).to_have_count(0)


def test_ac19_3_hidden_when_messages(page: Page, live_server):
    conversation_id = api_create_conversation(live_server.url, "이야기")
    send_via_api(live_server, conversation_id, "답이에요", content="안녕")
    open_with_stored_id(page, live_server.url)
    expect(messages(page)).to_have_count(2)
    expect(page.locator("#chat-empty")).to_be_hidden()
    expect(idea_chips(page)).to_have_count(0)

    # 빈 새 대화에서는 보이고, 보낸 뒤에는 숨는다
    page.locator("#new-conversation").click()
    expect(conversations(page)).to_have_count(2)
    expect(idea_chips(page)).to_have_count(3)
    live_server.fake_llm.queue("두 번째 답")
    type_and_send(page, "보낸 문장")
    expect(messages(page)).to_have_count(2)
    expect(page.locator("#chat-empty")).to_be_hidden()


def test_ac19_3_failure_hides_chips(page: Page, live_server):
    page.route(IDEAS_URL, fulfill_json({"error": {"code": "INTERNAL_ERROR", "message": "x"}}, 500))
    with page.expect_response(lambda r: "/v1/ideas" in r.url):
        open_with_stored_id(page, live_server.url)
    expect(page.locator("#chat-empty h2")).to_have_text(GREETING)
    expect(page.locator("#idea-chips")).to_be_hidden()
    expect(idea_chips(page)).to_have_count(0)
    expect(notice(page)).to_be_hidden()  # 오류 문구 없음 (W-11)


def test_chips_hidden_while_sending_and_back_after_error(page: Page, live_server):
    """5.7: 보내는 동안 칩을 숨긴다. 보내기가 실패해 대화가 그대로 비면 다시 보이고 다시 읽는다

    (W-11)."""
    page.route(
        "**/v1/conversations/*/messages/stream",
        fulfill_json({"error": {"code": "DAILY_LIMIT_EXCEEDED", "message": "x"}}, 429),
    )
    open_with_stored_id(page, live_server.url)
    expect(idea_chips(page)).to_have_count(3)
    with page.expect_request(lambda r: "/v1/ideas" in r.url):  # 다시 보이면 다시 읽는다
        type_and_send(page, "보낼 문장")
    expect(notice(page)).to_be_visible()
    expect(idea_chips(page)).to_have_count(3)
    expect(message_input(page)).to_have_value("보낼 문장")
