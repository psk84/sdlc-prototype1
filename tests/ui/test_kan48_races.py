"""KAN-48 spec 10.2 경합 중 PR 6a 몫: W-22 초안 묶임, (라) done이 대화를 바꾼 뒤 도착.
Dev가 쓴 화면 테스트, CI `ui`에서만 돈다. 폴링·해볼 만한 일 경합((가)·(나)·(다), (라) 나머지)은 6b.
"""

from __future__ import annotations

import threading

import pytest
from playwright.sync_api import Page, expect

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmDelta, LlmResponse
from tests.ui.ac6_helpers import (
    api_create_conversation,
    conversations,
    message_input,
    messages,
    open_with_stored_id,
    type_and_send,
)
from tests.ui.stream_helpers import HeldDeltas

pytestmark = pytest.mark.ui


def _two_conversations_holding_answer(page: Page, live_server) -> threading.Event:
    """대화 "가"(아래)와 "나"(위, 처음 열림). "가"를 열고, 다음 답은 조각 뒤 gate까지 멈춘다."""
    api_create_conversation(live_server.url, "가")
    live_server.clock.advance(minutes=1)
    api_create_conversation(live_server.url, "나")
    gate = threading.Event()
    live_server.fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="가의 답"),
                deltas=HeldDeltas([LlmDelta("text", "가의 답")], gate),
            )
        ]
    )
    open_with_stored_id(page, live_server.url)
    expect(conversations(page)).to_have_count(2)
    _open(page, "가")
    return gate


def _open(page: Page, title: str) -> None:
    conversations(page).filter(has_text=title).click()
    expect(page.locator("#chat-title")).to_have_text(title)


def test_drafts_stay_with_their_conversation(page: Page, live_server):
    gate = _two_conversations_holding_answer(page, live_server)
    try:
        type_and_send(page, "가에 보낸 문장")
        expect(page.locator("#stream-list li.draft-assistant")).to_have_text("가의 답")
        _open(page, "나")
        expect(page.locator("#stream-list")).to_be_hidden()
        _open(page, "가")
        expect(page.locator("#stream-list")).to_be_visible()
        expect(page.locator("#stream-list li.draft-user")).to_have_text("가에 보낸 문장")
    finally:
        gate.set()
    expect(messages(page)).to_have_count(2)
    expect(page.locator("#stream-list li.draft")).to_have_count(0)


def test_race_d_done_after_switch_not_appended(page: Page, live_server):
    gate = _two_conversations_holding_answer(page, live_server)
    try:
        type_and_send(page, "가에 보낸 문장")
        expect(page.locator("#stream-list li.draft-assistant")).to_have_text("가의 답")
        _open(page, "나")
    finally:
        with page.expect_response(lambda r: "/v1/conversations?" in r.url):  # done 뒤 다시 읽기
            gate.set()
    expect(page.locator("#avatar")).to_have_attribute("data-state", "idle")
    expect(messages(page)).to_have_count(0)  # "나"에는 붙이지 않음
    expect(message_input(page)).to_have_value("")
    _open(page, "가")
    expect(messages(page)).to_have_count(2)  # "가"를 열 때 목록 읽기로 보인다
