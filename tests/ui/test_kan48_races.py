"""KAN-48 spec 10.2 경합. 6a 몫: W-22 초안 묶임, (라) done이 대화를 바꾼 뒤 도착.
6b-1 몫: 해볼 만한 일 (가) 응답 역순(`ideaSeq`), (라) 대화를 바꾼 뒤 도착.
Dev가 쓴 화면 테스트, CI `ui`에서만 돈다. 폴링 경합((가) 알림, (나), (다))은 6b-2.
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
    notice,
    open_with_stored_id,
    type_and_send,
)
from tests.ui.kan42_helpers import send_via_api, wait_until
from tests.ui.kan48_6b_helpers import IDEAS_URL, fulfill_json, idea_chips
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


# ---- 해볼 만한 일 (spec 6.2, 10.2) ----


def test_race_d_ideas_after_switch_not_drawn(page: Page, live_server):
    """(라) 빈 대화의 해볼 만한 일 응답이 메시지 있는 대화로 옮긴 뒤 오면 그리지 않는다."""
    full = api_create_conversation(live_server.url, "메시지 있음")
    send_via_api(live_server, full, "답이에요", content="안녕")
    api_create_conversation(live_server.url, "빈 대화")  # 더 최근이라 처음 열림
    held = []
    page.route(IDEAS_URL, lambda route: held.append(route) if not held else route.continue_())
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#chat-title")).to_have_text("빈 대화")
    expect(page.locator("#chat-empty")).to_be_visible()
    wait_until(lambda: len(held) == 1, page, what="첫 해볼 만한 일 요청")
    _open(page, "메시지 있음")
    expect(messages(page)).to_have_count(2)
    with page.expect_response(lambda r: "/v1/ideas" in r.url):
        held[0].continue_()
    page.wait_for_timeout(300)
    expect(page.locator("#chat-empty")).to_be_hidden()
    expect(idea_chips(page)).to_have_count(0)

    _open(page, "빈 대화")  # 다시 비면 다시 읽어 그린다 (W-11)
    expect(idea_chips(page)).to_have_count(3)


def test_race_a_ideas_out_of_order(page: Page, live_server):
    """(가) 해볼 만한 일 요청 둘의 응답이 거꾸로 오면 마지막 요청의 응답만 그린다."""
    api_create_conversation(live_server.url, "빈 대화 하나")
    live_server.clock.advance(minutes=1)
    api_create_conversation(live_server.url, "빈 대화 둘")  # 처음 열림
    later = {"items": [{"id": "review", "title": "나중 응답", "prompt": "남은 할 일 뭐 있어?"}]}
    held = []

    def route(r) -> None:
        if not held:
            held.append(r)
        else:
            fulfill_json(later)(r)

    page.route(IDEAS_URL, route)
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#chat-title")).to_have_text("빈 대화 둘")
    wait_until(lambda: len(held) == 1, page, what="첫 해볼 만한 일 요청")
    _open(page, "빈 대화 하나")
    expect(idea_chips(page)).to_have_text(["나중 응답"])  # 받은 만큼 그린다 (6.2)
    with page.expect_response(lambda r: "/v1/ideas" in r.url):
        held[0].continue_()
    page.wait_for_timeout(300)
    expect(idea_chips(page)).to_have_text(["나중 응답"])


def test_race_a_ideas_same_conversation_only_last_response(page: Page, live_server):
    """(가) 같은 빈 대화에서 요청 둘(보내기 실패로 빈 대화가 다시 보여 다시 읽음)의 응답이 거꾸로
    와도 마지막 요청의 응답만 그린다. 대화가 같아 그릴 때의 대화 비교로는 걸러지지 않으므로
    `ideaSeq`만 이 경우를 막는다 (6.2, Review R-2)."""
    api_create_conversation(live_server.url, "빈 대화")
    page.route(
        "**/v1/conversations/*/messages/stream",
        fulfill_json({"error": {"code": "DAILY_LIMIT_EXCEEDED", "message": "x"}}, 429),
    )
    held = []
    page.route(IDEAS_URL, lambda route: held.append(route))
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#chat-title")).to_have_text("빈 대화")
    wait_until(lambda: len(held) == 1, page, what="첫 해볼 만한 일 요청")
    type_and_send(page, "보낼 문장")
    expect(notice(page)).to_be_visible()
    wait_until(lambda: len(held) == 2, page, what="둘째 해볼 만한 일 요청")
    first, last = held
    earlier = {"items": [{"id": "today", "title": "먼저 요청", "prompt": "오늘 할 일 알려줘"}]}
    later = {"items": [{"id": "review", "title": "나중 요청", "prompt": "남은 할 일 뭐 있어?"}]}
    fulfill_json(later)(last)
    expect(idea_chips(page)).to_have_text(["나중 요청"])
    with page.expect_response(lambda r: "/v1/ideas" in r.url):
        fulfill_json(earlier)(first)
    page.wait_for_timeout(300)
    expect(idea_chips(page)).to_have_text(["나중 요청"])
