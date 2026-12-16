"""QA 인수 테스트: 11a 리뷰 R-3 고침 (KAN-54 PR 11b). `AC24-7` 주변.

기준: KAN-54 spec 8.5(`/?conversation=<id>`는 사용자 ID가 정해진 뒤 `start()`가 대화 목록을
읽은 다음 그 대화를 연다), 8.10 (라)(대화·사용자 전환 직후: 세대가 바뀐 응답은 버린다), 리뷰
`docs/review/KAN-54/review-11a.md` R-3(첫 목록을 읽는 동안 사용자를 바꾸면 앞 사용자의 질의
대화를 새 사용자로 열지 않는다).

선택자는 PR #67·#69 "QA에 넘길 것"만 쓴다. 애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다.
CI `ui`로 판정한다.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import USER_ID, api, api_create_conversation, messages
from tests.ui.kan42_helpers import send_via_api
from tests.ui.qa_kan42_helpers import change_user, wait_until
from tests.ui.qa_kan54_11b_helpers import CONVERSATION_LIST

pytestmark = pytest.mark.ui

BOB = "bob"


def _bob_conversation(live_server) -> str:
    live_server.fake_llm.queue("밥의 답")
    with api(live_server.url, BOB) as c:
        r = c.post("/v1/conversations", json={"title": "밥 대화"})
        assert r.status_code == 201, r.text
        cid = r.json()["id"]
        r = c.post(f"/v1/conversations/{cid}/messages", json={"content": "밥의 질문"})
        assert r.status_code == 201, r.text
    live_server.clock.advance(seconds=1)
    return cid


def test_r3_user_switch_during_first_list_read_does_not_open_query_conversation(
    page: Page, live_server
):
    """`/?conversation=A`(alice의 오래된 대화)로 열고 alice의 첫 대화 목록을 읽는 동안 bob으로
    바꾸면, 앞 `start()`는 A를 열지 않고 bob 화면도 A를 열지 않는다. bob은 자기 첫 대화가 열리고
    "대화를 찾을 수 없어요" 안내가 없다."""
    a = api_create_conversation(live_server.url, "오래된 대화")
    send_via_api(live_server, a, "에이 답", content="에이 질문")
    b = api_create_conversation(live_server.url, "최근 대화")
    send_via_api(live_server, b, "비 답", content="비 질문")
    bob_conv = _bob_conversation(live_server)

    held: list[Route] = []

    def hold_alice_first(route: Route) -> None:
        if (
            route.request.method == "GET"
            and route.request.headers.get("x-user-id") == USER_ID
            and not held
        ):
            held.append(route)
        else:
            route.continue_()

    page.route(CONVERSATION_LIST, hold_alice_first)
    a_reads: list[str | None] = []
    a_messages = re.compile(rf"/v1/conversations/{re.escape(a)}/messages(\?|$)")
    page.on(
        "request",
        lambda r: (
            a_reads.append(r.headers.get("x-user-id"))
            if r.method == "GET" and a_messages.search(r.url)
            else None
        ),
    )

    page.add_init_script(f"localStorage.setItem('aibo.userId', '{USER_ID}')")
    page.goto(f"{live_server.url}/?conversation={a}")
    expect(page.locator("#user-id-label")).to_contain_text(USER_ID)
    wait_until(lambda: len(held) == 1, page, what="alice의 첫 대화 목록 읽기")

    change_user(page, BOB)
    current = page.locator(
        f'#conversation-list li.conversation[data-id="{bob_conv}"][aria-current="true"]'
    )
    expect(current).to_have_count(1)
    expect(messages(page).first).to_contain_text("밥의 질문")

    held[0].continue_()
    page.wait_for_timeout(800)
    expect(current).to_have_count(1)
    expect(messages(page).first).to_contain_text("밥의 질문")
    expect(page.locator("#notice")).to_be_hidden()
    assert a_reads == [], a_reads
    expect(page.locator(f'#conversation-list li.conversation[data-id="{a}"]')).to_have_count(0)
