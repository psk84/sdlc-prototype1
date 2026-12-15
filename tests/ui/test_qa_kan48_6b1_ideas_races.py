"""QA 인수 테스트: KAN-48 PR 6b-1 해볼 만한 일 응답 순서 경합 (qa 4장 I-21·I-30).

기준: spec `docs/specs/KAN-48/spec.md` 6.2("`ideaSeq`로 마지막 요청의 응답만", "그릴 때 위 조건을
다시 본다"), 10.2 (가) 같은 목록 요청 둘의 응답 역순, (라) 대화 전환 직후. KAN-47 spec 8.3
(가)·(라).
사용자 바꾸기 직후(3.6 W-4, 5.3-10과 같은 "전환")도 본다. 응답은 `page.route`로 붙잡았다가
테스트가 고른 순서로 놓는다. 애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from app.application.ports import LlmResponse
from tests.ui.ac6_helpers import (
    api,
    api_create_conversation,
    messages,
    open_with_stored_id,
    start_new_conversation,
)
from tests.ui.kan42_helpers import send_via_api
from tests.ui.qa_kan42_helpers import change_user, wait_until
from tests.ui.qa_kan48_6b_helpers import (
    IDEAS_A,
    IDEAS_B,
    IDEAS_GLOB,
    chat_empty,
    chips,
    fulfill_ideas,
)
from tests.ui.qa_kan48_stream_helpers import input_box, select_conversation, send_btn

pytestmark = pytest.mark.ui


def _hold(page: Page) -> list:
    held: list = []
    page.route(IDEAS_GLOB, lambda route: held.append(route))
    return held


def _expect_titles(page: Page, items: list[dict]) -> None:
    expect(chat_empty(page)).to_be_visible()
    expect(chips(page)).to_have_count(len(items))
    for i, item in enumerate(items):
        expect(chips(page).nth(i)).to_have_text(item["title"])
        expect(chips(page).nth(i)).to_have_attribute("data-idea-id", item["id"])


def _expect_no_chips(page: Page) -> None:
    expect(chips(page).first).to_be_hidden()


def _two_empty_conversations(live_server) -> tuple[str, str]:
    older = api_create_conversation(live_server.url, "빈 대화 하나")
    live_server.clock.advance(seconds=1)
    newer = api_create_conversation(live_server.url, "빈 대화 둘")
    live_server.clock.advance(seconds=1)
    return older, newer


@pytest.mark.parametrize("release", ["newer_first", "older_first"])
def test_race_a_ideas_two_requests_only_last_response_is_drawn(page: Page, live_server, release):
    """10.2 (가): 빈 대화 둘을 차례로 열어 요청 둘을 붙잡고 어느 순서로 놓아도 마지막 요청(B)만
    그린다."""
    older, newer = _two_empty_conversations(live_server)
    held = _hold(page)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="첫 해볼 만한 일 요청")
    current = page.locator('#conversation-list li.conversation[aria-current="true"]')
    expect(current).to_have_count(1)
    select_conversation(page, older if current.get_attribute("data-id") == newer else newer)
    wait_until(lambda: len(held) == 2, page, what="둘째 해볼 만한 일 요청")

    first, last = held
    if release == "newer_first":
        fulfill_ideas(last, IDEAS_B)
        _expect_titles(page, IDEAS_B)
        fulfill_ideas(first, IDEAS_A)
    else:
        fulfill_ideas(first, IDEAS_A)
        page.wait_for_timeout(300)
        _expect_no_chips(page)
        fulfill_ideas(last, IDEAS_B)
    page.wait_for_timeout(500)
    _expect_titles(page, IDEAS_B)


def test_race_d_ideas_after_switch_to_conversation_with_messages_not_drawn(page: Page, live_server):
    """10.2 (라): 빈 대화의 응답이 메시지 있는 대화로 옮긴 뒤 오면 그리지 않는다. 돌아오면 다시
    읽어 그린다."""
    full = api_create_conversation(live_server.url, "메시지 있음")
    send_via_api(live_server, full, LlmResponse(text="반가워요"), content="안녕")
    live_server.clock.advance(seconds=1)
    empty = api_create_conversation(live_server.url, "빈 대화")
    live_server.clock.advance(seconds=1)
    held = _hold(page)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="빈 대화의 해볼 만한 일 요청")

    select_conversation(page, full)
    expect(messages(page)).to_have_count(2)
    fulfill_ideas(held[0], IDEAS_A)
    page.wait_for_timeout(500)
    expect(chat_empty(page)).to_be_hidden()
    _expect_no_chips(page)
    expect(messages(page)).to_have_count(2)

    page.unroute(IDEAS_GLOB)
    page.route(IDEAS_GLOB, lambda route: fulfill_ideas(route, IDEAS_B))
    select_conversation(page, empty)
    _expect_titles(page, IDEAS_B)


def test_race_d_ideas_after_message_appeared_not_drawn(page: Page, live_server):
    """6.2 "그새 메시지가 생겼으면 그리지 않는다": 응답을 붙잡은 동안 보내 메시지가 생기면 늦은
    응답은 버린다."""
    api_create_conversation(live_server.url, "빈 대화")
    held = _hold(page)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="해볼 만한 일 요청")

    live_server.fake_llm.queue(LlmResponse(text="좋아요"))
    input_box(page).fill("오늘 할 일 알려 줘")
    send_btn(page).click()
    expect(messages(page)).to_have_count(2)
    fulfill_ideas(held[0], IDEAS_A)
    page.wait_for_timeout(500)
    expect(chat_empty(page)).to_be_hidden()
    _expect_no_chips(page)
    expect(messages(page)).to_have_count(2)


@pytest.mark.parametrize("release", ["old_user_first", "new_user_first"])
def test_race_user_switch_old_users_ideas_never_drawn(page: Page, live_server, release):
    """사용자를 바꾼 뒤 이전 사용자의 늦은 응답은 그리지 않는다. 새 사용자의 응답(B)만 보인다."""
    held: list = []
    page.route(IDEAS_GLOB, lambda route: held.append(route))
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="alice 요청")
    assert held[0].request.headers.get("x-user-id") == "alice"

    change_user(page, "bob")
    wait_until(lambda: len(held) == 2, page, what="bob 요청")
    assert held[1].request.headers.get("x-user-id") == "bob"

    alice, bob = held
    if release == "old_user_first":
        fulfill_ideas(alice, IDEAS_A)
        page.wait_for_timeout(300)
        _expect_no_chips(page)
        fulfill_ideas(bob, IDEAS_B)
    else:
        fulfill_ideas(bob, IDEAS_B)
        _expect_titles(page, IDEAS_B)
        fulfill_ideas(alice, IDEAS_A)
    page.wait_for_timeout(500)
    _expect_titles(page, IDEAS_B)


def test_race_user_switch_to_user_with_messages_old_ideas_not_drawn(page: Page, live_server):
    """새 사용자의 첫 대화에 메시지가 있으면 이전 사용자의 늦은 응답으로 빈 대화 칩을 그리지
    않는다."""
    with api(live_server.url, "bob") as c:
        r = c.post("/v1/conversations", json={"title": "bob 대화"})
        assert r.status_code == 201, r.text
        cid = r.json()["id"]
        live_server.fake_llm.queue(LlmResponse(text="안녕하세요"))
        r = c.post(f"/v1/conversations/{cid}/messages", json={"content": "안녕"})
        assert r.status_code == 201, r.text
    live_server.clock.advance(seconds=1)

    held = _hold(page)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="alice 요청")
    change_user(page, "bob")
    expect(messages(page)).to_have_count(2)
    fulfill_ideas(held[0], IDEAS_A)
    page.wait_for_timeout(500)
    expect(chat_empty(page)).to_be_hidden()
    _expect_no_chips(page)
    assert len(held) == 1, "메시지 있는 대화만 연 bob이 해볼 만한 일을 읽었다"


def test_race_d_first_screen_response_after_new_conversation_still_shows_chips(
    page: Page, live_server
):
    """`AC19-3` "빈 대화를 열면 해볼 만한 일 3개", 10.1 새 대화 → 해볼 만한 일, 10.2 (라).

    대화가 없는 첫 화면의 응답이 새 대화를 연 뒤에 오면 (라)로 버릴 수 있다. 그래도 새 빈 대화는
    10.1대로 다시 읽으므로 결국 칩 3개가 보여야 한다(어느 응답이든). 결함 D-6b1-1: 칩이 끝내 없다.
    """
    held: list = []
    later: list = []

    def handler(route) -> None:
        if not held:
            held.append(route)  # 첫 화면 요청만 붙잡는다
        else:
            later.append(route.request.url)
            fulfill_ideas(route, IDEAS_B)

    page.route(IDEAS_GLOB, handler)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="첫 화면 요청")
    start_new_conversation(page)
    page.wait_for_timeout(300)
    fulfill_ideas(held[0], IDEAS_A)
    expect(chat_empty(page)).to_be_visible()
    expect(chips(page)).to_have_count(3)
