"""AC6-7: 저장된 ID가 있으면 새로 고쳐도 내 대화 목록이 다시 보인다."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    USER_ID,
    api,
    api_create_conversation,
    conversations,
    enter_user_id,
    id_dialog,
    messages,
    start_new_conversation,
)

pytestmark = pytest.mark.ui


def test_ac6_7_reload_with_stored_id_shows_conversation_list_without_dialog(
    page: Page, live_server
):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    live_server.clock.advance(minutes=1)
    start_new_conversation(page)
    expect(conversations(page)).to_have_count(2)

    page.reload()

    expect(conversations(page)).to_have_count(2)
    expect(id_dialog(page)).to_be_hidden()
    expect(page.locator("#user-id-label")).to_contain_text(USER_ID)


def test_ac6_7_reload_selects_first_conversation_and_shows_its_history(page: Page, live_server):
    older = api_create_conversation(live_server.url, "오래된 대화")
    live_server.clock.advance(minutes=1)
    newer = api_create_conversation(live_server.url, "최근 대화")
    live_server.fake_llm.queue("최근 대화의 답")
    with api(live_server.url) as c:
        r = c.post(f"/v1/conversations/{newer}/messages", json={"content": "최근 대화의 질문"})
        assert r.status_code == 201, r.text
    assert older != newer

    enter_user_id(page, live_server.url)
    page.reload()

    # spec 3.2: 대화가 있으면 첫 대화를 선택하고 이력을 불러온다
    expect(conversations(page)).to_have_count(2)
    expect(conversations(page).first).to_contain_text("최근 대화")
    expect(conversations(page).first).to_have_attribute("aria-current", "true")
    expect(messages(page)).to_have_count(2)
    expect(messages(page).nth(0)).to_contain_text("최근 대화의 질문")
    expect(id_dialog(page)).to_be_hidden()
