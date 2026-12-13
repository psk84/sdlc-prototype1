"""같은 사용자의 동시 전송 409 화면 (KAN-23 spec 4.7, POL-39, POL-23).

다른 탭이 답을 기다리는 상황을 서버 DB의 전송 표시로 만든다(FixedClock 기준 만료 전).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from playwright.sync_api import Page, expect

from app.adapters.outbound.persistence.orm import SendLeaseRow
from tests.ui.ac6_helpers import (
    USER_ID,
    message_input,
    messages,
    notice,
    open_with_stored_id,
    send_button,
    start_new_conversation,
    type_and_send,
)

pytestmark = pytest.mark.ui

TEXT_SEND_IN_PROGRESS = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."


def test_send_in_progress_shows_policy_text_and_keeps_input(page: Page, live_server):
    container = live_server.app.state.container
    open_with_stored_id(page, live_server.url)
    start_new_conversation(page)
    with container.uow_factory(write=True) as uow:
        uow.session.add(
            SendLeaseRow(
                user_id=USER_ID,
                lease_id="other-tab",
                expires_at=live_server.clock.now() + timedelta(seconds=60),
            )
        )
        uow.commit()

    type_and_send(page, "다른 탭에서 보내는 중")
    expect(notice(page)).to_have_text(TEXT_SEND_IN_PROGRESS)
    expect(message_input(page)).to_have_value("다른 탭에서 보내는 중")
    expect(messages(page)).to_have_count(0)
    expect(send_button(page)).to_be_enabled()
    assert live_server.fake_llm.calls == []

    live_server.clock.advance(seconds=60)  # 표시가 만료되면 다시 보낼 수 있다
    send_button(page).click()
    expect(messages(page)).to_have_count(2)
    expect(notice(page)).to_be_hidden()
