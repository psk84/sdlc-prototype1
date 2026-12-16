"""AC26-7 대화를 고른 직후 보내기의 기준 목록 (KAN-55 spec 6.1·6.4, KAN-48 리뷰 R-7). Dev, CI `ui`.

KAN-54 PR 11b에서 구현한다(KAN-54 spec 8.11). 메시지 목록 첫 응답 전에 보내면 화면이
그 대화의 기준 목록을 한 번 읽고 보낸다. 끊긴 뒤 확인 읽기가 그 대화의 예전 같은 문장을
이번 저장으로 보지 않는다.

메시지 목록 요청은 `MessageReads`로 대화 id별 차례대로 붙잡거나 오류로 바꾼다. 스트림은 `status`
하나 뒤 끊는다(done 없음).
"""

from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    TEXT_LLM_UNAVAILABLE,
    api,
    api_create_conversation,
    message_input,
    messages,
    notice,
    open_with_stored_id,
    send_button,
    type_and_send,
)
from tests.ui.kan42_helpers import error_route
from tests.ui.stream_helpers import STREAM_URL, sse

pytestmark = pytest.mark.ui

MESSAGES_LIST = re.compile(r"/v1/conversations/([^/?]+)/messages$")
CONVERSATIONS_LIST = re.compile(r"/v1/conversations\?")
TEXT_INTERNAL = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TEXT_CONVERSATION_NOT_FOUND = "대화를 찾을 수 없어요. 목록을 새로 고쳤어요."


class MessageReads:
    """`GET .../messages`를 대화 id별 n번째 요청마다 `plan`대로 다룬다.

    plan 값: "hold"(붙잡아 `held`에 둠), 핸들러 함수(그것으로 응답), 없으면 서버로 보냄.
    """

    def __init__(self, page: Page, conversation_id: str, plan: list) -> None:
        self.conversation_id = conversation_id
        self.plan = plan
        self.count = 0
        self.held: list[Route] = []
        page.route(MESSAGES_LIST, self._handle)

    def _handle(self, route: Route) -> None:
        match = MESSAGES_LIST.search(route.request.url)
        if route.request.method != "GET" or match is None or match[1] != self.conversation_id:
            route.continue_()
            return
        action = self.plan[self.count] if self.count < len(self.plan) else None
        self.count += 1
        if action == "hold":
            self.held.append(route)
        elif action is not None:
            action(route)
        else:
            route.continue_()

    def wait_held(self, page: Page, n: int) -> None:
        for _ in range(100):
            if len(self.held) >= n:
                return
            page.wait_for_timeout(100)
        raise AssertionError(f"붙잡은 요청이 {n}개가 되지 않았다 ({len(self.held)}개)")


class CutStreams:
    """스트림 POST를 세고 `status` 하나 뒤 끊는다."""

    def __init__(self, page: Page) -> None:
        self.count = 0
        page.route(STREAM_URL, self._handle)

    def _handle(self, route: Route) -> None:
        self.count += 1
        route.fulfill(
            status=200,
            headers={"Content-Type": "text/event-stream; charset=utf-8"},
            body=sse(("status", {"seq": 1, "phase": "thinking"})).encode("utf-8"),
        )


def _conversation_with_old_hello(live_server, title: str = "대화 X") -> str:
    """예전 "안녕"과 그 답이 있는 대화."""
    conversation_id = api_create_conversation(live_server.url, title)
    live_server.fake_llm.queue("예전 답")
    with api(live_server.url) as client:
        r = client.post(f"/v1/conversations/{conversation_id}/messages", json={"content": "안녕"})
    assert r.status_code == 201, r.text
    return conversation_id


def test_ac26_7_old_same_text_is_not_taken_as_saved(page: Page, live_server):
    x = _conversation_with_old_hello(live_server)
    page.clock.install()
    reads = MessageReads(page, x, ["hold"])  # 대화를 고를 때의 첫 목록 요청을 붙잡음
    streams = CutStreams(page)
    open_with_stored_id(page, live_server.url)
    reads.wait_held(page, 1)
    type_and_send(page, "안녕")

    expect(page.locator("#avatar")).to_have_attribute("data-state", "checking")
    page.clock.run_for(66_000)
    expect(notice(page)).to_have_text(TEXT_LLM_UNAVAILABLE)
    expect(message_input(page)).to_have_value("안녕")
    expect(send_button(page)).to_be_enabled()
    assert streams.count == 1
    assert reads.count >= 3  # 붙잡은 첫 요청, 기준 읽기, 확인 읽기
    reads.held[0].continue_()
    expect(messages(page)).to_have_count(2)  # 예전 두 메시지뿐


def test_ac26_7_no_extra_read_when_list_loaded(page: Page, live_server):
    x = _conversation_with_old_hello(live_server)
    reads = MessageReads(page, x, [])
    open_with_stored_id(page, live_server.url)
    expect(messages(page)).to_have_count(2)
    before = reads.count
    live_server.fake_llm.queue("새 답")
    type_and_send(page, "다른 말")
    expect(messages(page)).to_have_count(4)
    expect(message_input(page)).to_have_value("")
    page.wait_for_timeout(300)
    assert reads.count == before


def test_ac26_7_baseline_read_failure_keeps_input(page: Page, live_server):
    x = _conversation_with_old_hello(live_server)
    reads = MessageReads(page, x, ["hold", error_route(500, "INTERNAL_ERROR")])
    streams = CutStreams(page)
    open_with_stored_id(page, live_server.url)
    reads.wait_held(page, 1)
    type_and_send(page, "안녕")

    expect(notice(page)).to_have_text(TEXT_INTERNAL)
    expect(message_input(page)).to_have_value("안녕")
    expect(send_button(page)).to_be_enabled()
    expect(page.locator("#stream-list li.draft")).to_have_count(0)
    assert streams.count == 0
    reads.held[0].continue_()


def test_ac26_7_baseline_read_404_forgets_conversation(page: Page, live_server):
    x = _conversation_with_old_hello(live_server)
    reads = MessageReads(page, x, ["hold", error_route(404, "CONVERSATION_NOT_FOUND")])
    streams = CutStreams(page)
    open_with_stored_id(page, live_server.url)
    reads.wait_held(page, 1)
    row = page.locator(f'#conversation-list li.conversation[data-id="{x}"]')
    expect(row).to_have_count(1)

    def without_x(route: Route) -> None:
        # 그새 지워진 대화처럼: 다시 읽은 목록에 X가 없다
        response = route.fetch()
        body = response.json()
        body["items"] = [c for c in body["items"] if c["id"] != x]
        route.fulfill(response=response, body=json.dumps(body))

    page.route(CONVERSATIONS_LIST, without_x)
    type_and_send(page, "안녕")

    expect(notice(page)).to_have_text(TEXT_CONVERSATION_NOT_FOUND)
    expect(row).to_have_count(0)
    expect(message_input(page)).to_have_value("안녕")
    expect(send_button(page)).to_be_enabled()
    assert streams.count == 0
    reads.held[0].continue_()


def test_baseline_read_dropped_when_other_conversation_chosen(page: Page, live_server):
    # KAN-55 spec 6.4 (가): 기준 읽기 중 다른 대화를 고르면 보내지 않고 입력은 그대로
    x = _conversation_with_old_hello(live_server)
    live_server.clock.advance(seconds=1)
    y = api_create_conversation(live_server.url, "대화 Y")  # 목록 첫 줄, 처음 열림
    reads = MessageReads(page, x, ["hold", "hold"])
    streams = CutStreams(page)
    open_with_stored_id(page, live_server.url)
    current = page.locator('#conversation-list li.conversation[aria-current="true"]')
    expect(current).to_have_attribute("data-id", y)

    page.locator(f'#conversation-list li.conversation[data-id="{x}"]').click()
    reads.wait_held(page, 1)
    type_and_send(page, "안녕")
    reads.wait_held(page, 2)  # 기준 읽기
    page.locator(f'#conversation-list li.conversation[data-id="{y}"]').click()
    expect(current).to_have_attribute("data-id", y)
    reads.held[1].continue_()

    expect(send_button(page)).to_be_enabled()
    expect(message_input(page)).to_have_value("안녕")
    expect(notice(page)).to_be_hidden()
    page.wait_for_timeout(300)
    assert streams.count == 0
    expect(page.locator("#chat-title")).to_have_text("대화 Y")
    reads.held[0].continue_()
