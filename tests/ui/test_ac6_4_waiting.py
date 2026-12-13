"""AC6-4: 답변을 기다리는 중에는 보내기가 막혀 있고 "답하는 중" 표시가 보인다."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse
from tests.ui.ac6_helpers import (
    api_conversations,
    api_messages,
    enter_user_id,
    message_input,
    messages,
    send_button,
    start_new_conversation,
    type_and_send,
    waiting_indicator,
)

pytestmark = pytest.mark.ui


def _queue_slow_answer(live_server, text: str = "천천히 답했어요.") -> None:
    live_server.fake_llm.extend([FakeStep(delay_s=1.5, response=LlmResponse(text=text))])


def test_ac6_4_send_blocked_and_waiting_shown_until_answer(page: Page, live_server):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    _queue_slow_answer(live_server)

    type_and_send(page, "천천히 답해줘")

    expect(send_button(page)).to_be_disabled()
    expect(waiting_indicator(page)).to_be_visible()
    expect(message_input(page)).not_to_be_editable()  # spec 3.2: 입력창 읽기 전용

    expect(messages(page)).to_have_count(2)
    expect(waiting_indicator(page)).to_be_hidden()
    message_input(page).fill("다음 문장")
    expect(send_button(page)).to_be_enabled()


def test_ac6_4_enter_while_waiting_does_not_send_again(page: Page, live_server):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    _queue_slow_answer(live_server)

    type_and_send(page, "한 번만 보내기")
    expect(waiting_indicator(page)).to_be_visible()
    message_input(page).press("Enter")

    expect(messages(page)).to_have_count(2)
    expect(waiting_indicator(page)).to_be_hidden()
    page.wait_for_timeout(500)
    [conv] = api_conversations(live_server.url)
    assert len(api_messages(live_server.url, conv["id"])) == 2
