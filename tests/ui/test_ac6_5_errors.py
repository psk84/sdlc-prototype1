"""AC6-5: 한도 초과(429)나 비서 장애(503)면 정해진 안내 문구(POL-23)가 보이고,
503이면 입력한 문장이 남아 다시 보낼 수 있다."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from app.adapters.outbound.llm.fake import FakeStep
from tests.ui.ac6_helpers import (
    TEXT_DAILY_LIMIT,
    TEXT_LLM_UNAVAILABLE,
    api,
    api_conversations,
    api_create_conversation,
    api_messages,
    enter_user_id,
    message_input,
    messages,
    notice,
    open_with_stored_id,
    start_new_conversation,
    type_and_send,
)

pytestmark = pytest.mark.ui


def test_ac6_5_daily_limit_shows_policy_text_and_keeps_input(page: Page, live_server):
    # spec 8장: 오늘 100개를 API로 미리 보낸다 (FixedClock이라 모두 같은 날)
    conv_id = api_create_conversation(live_server.url, "한도 대화")
    with api(live_server.url) as c:
        for i in range(100):
            r = c.post(f"/v1/conversations/{conv_id}/messages", json={"content": f"메시지 {i}"})
            assert r.status_code == 201, r.text
    assert len(api_messages(live_server.url, conv_id)) == 200

    open_with_stored_id(page, live_server.url)
    expect(messages(page)).to_have_count(200)

    type_and_send(page, "백한 번째")

    expect(notice(page)).to_have_attribute("role", "alert")
    expect(notice(page)).to_contain_text(TEXT_DAILY_LIMIT)
    expect(message_input(page)).to_have_value("백한 번째")
    expect(messages(page)).to_have_count(200)
    assert len(api_messages(live_server.url, conv_id)) == 200


def test_ac6_5_llm_unavailable_shows_policy_text_keeps_input_and_resend_succeeds(
    page: Page, live_server
):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    live_server.fake_llm.extend([FakeStep(error=TimeoutError())])

    type_and_send(page, "다시 보낼 문장")

    expect(notice(page)).to_contain_text(TEXT_LLM_UNAVAILABLE)
    expect(message_input(page)).to_have_value("다시 보낼 문장")
    expect(messages(page)).to_have_count(0)
    [conv] = api_conversations(live_server.url)
    assert api_messages(live_server.url, conv["id"]) == []

    # 같은 문장을 그대로 다시 보내면 성공
    live_server.fake_llm.queue("이번엔 답할 수 있어요.")
    page.get_by_role("button", name="보내기", exact=True).click()

    expect(messages(page)).to_have_count(2)
    expect(messages(page).nth(0)).to_have_attribute("data-role", "user")
    expect(messages(page).nth(0)).to_contain_text("다시 보낼 문장")
    expect(messages(page).nth(1)).to_contain_text("이번엔 답할 수 있어요.")
    expect(message_input(page)).to_have_value("")
    stored = api_messages(live_server.url, conv["id"])
    assert [m["content"] for m in stored] == ["다시 보낼 문장", "이번엔 답할 수 있어요."]
