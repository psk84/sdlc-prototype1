"""AC6-2: 새 대화를 만들고 메시지를 보내면 내 메시지와 비서 답변이 순서대로 보이고
그 대화가 목록 맨 위에 있다."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api_create_conversation,
    conversations,
    enter_user_id,
    messages,
    start_new_conversation,
    type_and_send,
)

pytestmark = pytest.mark.ui


def test_ac6_2_send_shows_user_then_assistant_and_conversation_moves_to_top(
    page: Page, live_server
):
    # 이미 있던 대화 (T0)
    api_create_conversation(live_server.url, "이전 대화")
    enter_user_id(page, live_server.url)
    expect(conversations(page)).to_have_count(1)

    # 화면에서 새 대화 (T0+1분)
    live_server.clock.advance(minutes=1)
    start_new_conversation(page)
    expect(conversations(page).first).to_contain_text("새 대화")

    # 화면이 모르는 사이 API로 더 새 대화가 생김 (T0+2분)
    live_server.clock.advance(minutes=1)
    api_create_conversation(live_server.url, "나중 대화")

    # 메시지 보내기 (T0+3분) → 이 대화의 last_message_at이 가장 늦다
    live_server.clock.advance(minutes=1)
    live_server.fake_llm.queue("안녕하세요")
    type_and_send(page, "안녕")

    expect(messages(page)).to_have_count(2)
    expect(messages(page).nth(0)).to_have_attribute("data-role", "user")
    expect(messages(page).nth(0)).to_contain_text("안녕")
    expect(messages(page).nth(1)).to_have_attribute("data-role", "assistant")
    expect(messages(page).nth(1)).to_contain_text("안녕하세요")

    # 목록을 다시 조회해 3개, 맨 위가 방금 보낸 대화이고 선택 상태
    expect(conversations(page)).to_have_count(3)
    expect(conversations(page).first).to_contain_text("새 대화")
    expect(conversations(page).first).to_have_attribute("aria-current", "true")
    expect(conversations(page).nth(1)).to_contain_text("나중 대화")
    expect(conversations(page).nth(2)).to_contain_text("이전 대화")
