"""QA 인수 테스트: KAN-55 후속 R-7, 대화를 고른 직후 보내기의 기준 목록 (KAN-54 PR 11b).

AC: `AC26-7`. 기획서 "Given 대화를 고른 직후 메시지 목록이 오기 전, When 보내기가 끊겨 확인 읽기가
돌면, Then 그 대화의 예전 같은 문장을 이번 답으로 잘못 보지 않는다(KAN-48 리뷰 R-7)."

기준: KAN-55 spec 6.1(동작 1~4, 테스트 표), 6.4 (가)·(나), KAN-54 spec 8.11. 끊김 뒤 확인은 KAN-48
spec 5.6(2초부터 5초마다 62초까지, 65초에 포기, 저장 확인 조건 3), 스트림 전 오류는 5.5.

스트림은 QA 하네스 `tests/ui/qa_kan48_stream_helpers.FETCH_STUB`(테스트가 쥔 스트림, KAN-48 6a QA)로
흉내 낸다. 메시지 목록 읽기(`GET …/messages`)는 실제 서버로 가고, 붙잡기·실패는 `page.route`로
만든다. 시간은 `page.clock`. 애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다. CI `ui`로 판정한다.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    USER_ID,
    api_create_conversation,
    api_messages,
    id_dialog,
    open_with_stored_id,
)
from tests.ui.kan42_helpers import send_via_api
from tests.ui.qa_kan42_helpers import change_user, wait_until
from tests.ui.qa_kan48_stream_helpers import (
    FETCH_STUB,
    HeldStream,
    avatar,
    done,
    drafts,
    input_box,
    input_read_only,
    notice,
    send_btn,
    status,
    stored_messages,
)
from tests.ui.qa_kan54_11b_helpers import (
    CONVERSATION_LIST,
    TEXT_CONVERSATION_NOT_FOUND,
    TEXT_INTERNAL_ERROR,
    TEXT_LLM_UNAVAILABLE,
    json_error,
    messages_url,
)

pytestmark = pytest.mark.ui

T0 = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
T_PAUSE = T0 + timedelta(minutes=10)
OLD_TEXT = "안녕"
BOB = "bob"


class MessageReads:
    """대화 하나의 `GET …/messages` 요청을 차례로 세고, n번째(1부터)를 고른 방법으로 다룬다.

    `hold`에 든 차례는 붙잡아 두고(`held[i]`), `fail`에 든 차례는 (상태, 코드)로 실패시킨다.
    나머지는 실제 서버로 보낸다. `users`에는 요청마다 `X-User-Id`가 쌓인다."""

    def __init__(self, page: Page, conversation_id: str, hold=(), fail=None) -> None:
        self.count = 0
        self.users: list[str | None] = []
        self.held: list[Route] = []
        self._hold = set(hold)
        self._fail = dict(fail or {})
        page.route(messages_url(conversation_id), self._handle)

    def _handle(self, route: Route) -> None:
        if route.request.method != "GET":
            route.continue_()
            return
        self.count += 1
        self.users.append(route.request.headers.get("x-user-id"))
        if self.count in self._hold:
            self.held.append(route)
        elif self.count in self._fail:
            json_error(route, *self._fail[self.count])
        else:
            route.continue_()


def _seed_two_conversations(live_server) -> tuple[str, str]:
    """X(오래됨)에 예전 "안녕" 사용자·답 메시지, Y(최근)에 다른 메시지. 화면은 Y를 먼저 연다."""
    x = api_create_conversation(live_server.url, "예전 대화")
    send_via_api(live_server, x, "예전 답", content=OLD_TEXT)
    y = api_create_conversation(live_server.url, "최근 대화")
    send_via_api(live_server, y, "와이 답", content="와이")
    return x, y


def _row(page: Page, conversation_id: str):
    return page.locator(f'#conversation-list li.conversation[data-id="{conversation_id}"]')


def _open(page: Page, live_server, *, clock: bool = False) -> HeldStream:
    page.add_init_script(FETCH_STUB)
    if clock:
        page.clock.install(time=T0)
    open_with_stored_id(page, live_server.url)
    expect(stored_messages(page)).to_have_count(2)  # 최근 대화 Y가 열림
    return HeldStream(page)


def _send(page: Page, text: str) -> None:
    input_box(page).fill(text)
    send_btn(page).click()


def _wait_stream(page: Page, s: HeldStream, *, clock: bool = False) -> None:
    for _ in range(150):
        if s.opened():
            return
        if clock:
            page.clock.run_for(20)
        page.wait_for_timeout(20)
    raise AssertionError("화면이 스트림 경로를 부르지 않았다")


def _settle(page: Page, clock: bool = False) -> None:
    page.wait_for_timeout(80)
    if clock:
        page.clock.run_for(1)


def _run_check_to_end(page: Page) -> None:
    """끊긴 뒤 확인 일정(5.6-2) 2.1초 → 5초씩 12회(62.1초) → 65.1초까지 돌린다."""
    page.clock.run_for(2_100)
    page.wait_for_timeout(200)
    for _ in range(12):
        page.clock.run_for(5_000)
        page.wait_for_timeout(200)
    page.clock.run_for(3_000)
    page.wait_for_timeout(200)


def _expect_idle(page: Page) -> None:
    expect(drafts(page)).to_have_count(0)
    expect(avatar(page)).to_have_attribute("data-state", "idle")
    assert not input_read_only(page)
    # 보내기 버튼은 빈 입력에서 잠긴다(기존 AC6-4). 글자가 있으면 다시 눌린다
    kept = input_box(page).input_value()
    if not kept:
        input_box(page).fill("다음 문장")
    expect(send_btn(page)).to_be_enabled()
    if not kept:
        input_box(page).fill("")


def _select_x_with_first_read_held(page: Page, live_server, x: str, **kw) -> MessageReads:
    reads = MessageReads(page, x, **kw)
    _row(page, x).click()
    wait_until(lambda: reads.count >= 1, page, what="X의 첫 메시지 목록 읽기")
    return reads


# ---- AC26-7 본 동작 ----


def test_ac26_7_old_same_text_is_not_taken_as_saved(page: Page, live_server):
    """6.1 테스트 1: X를 고르고 첫 `GET …/messages`가 붙잡힌 동안 예전과 같은 "안녕"을 보냄.
    스트림은 `status` 뒤 끊김. 확인 읽기는 예전 두 메시지만 돌려줌 → 65초 뒤 `LLM_UNAVAILABLE`,
    입력 그대로, 스트림 POST 1회. 보내기 전 기준 읽기(6.1-1)가 X 목록을 한 번 더 읽었다."""
    x, _ = _seed_two_conversations(live_server)
    s = _open(page, live_server, clock=True)
    page.clock.pause_at(T_PAUSE)
    reads = _select_x_with_first_read_held(page, live_server, x, hold={1})
    expect(stored_messages(page)).to_have_count(0)

    _send(page, OLD_TEXT)
    _wait_stream(page, s, clock=True)
    assert reads.count == 2, "스트림 전에 기준 읽기가 한 번 나가야 한다(6.1-1)"
    assert s.conversation_id == x
    s.push(status(1, "thinking"))
    _settle(page, clock=True)
    s.close()  # done도 error도 없이 끝남 → 끊김(KAN-48 5.3-7)
    _settle(page, clock=True)
    expect(avatar(page)).to_have_attribute("data-state", "checking")

    _run_check_to_end(page)
    assert reads.count >= 3, "끊긴 뒤 확인 읽기가 돌아야 한다"
    expect(notice(page)).to_have_text(TEXT_LLM_UNAVAILABLE)
    expect(input_box(page)).to_have_value(OLD_TEXT)
    _expect_idle(page)
    assert s.calls == 1
    assert [m["content"] for m in api_messages(live_server.url, x)] == [OLD_TEXT, "예전 답"]

    reads.held[0].continue_()  # 고를 때의 목록이 늦게 와도 화면 목록은 서버 그대로
    expect(stored_messages(page)).to_have_count(2)


def test_ac26_7_new_same_text_saved_during_check_is_still_found(page: Page, live_server):
    """6.1·KAN-48 5.6-3·4: 기준 읽기 뒤 서버에 이번 "안녕"과 답이 새로 저장되면(새 id) 확인 읽기가
    그것을 저장으로 본다(예전 메시지만 거른다). 입력 비움, 서버 목록 4개."""
    x, _ = _seed_two_conversations(live_server)
    s = _open(page, live_server, clock=True)
    page.clock.pause_at(T_PAUSE)
    reads = _select_x_with_first_read_held(page, live_server, x, hold={1})

    _send(page, OLD_TEXT)
    _wait_stream(page, s, clock=True)
    s.push(status(1, "thinking"))
    _settle(page, clock=True)
    s.close()
    _settle(page, clock=True)
    expect(avatar(page)).to_have_attribute("data-state", "checking")

    send_via_api(live_server, x, "이번 답", content=OLD_TEXT)  # 서버가 끝까지 만들어 저장한 것
    page.clock.run_for(2_100)
    expect(input_box(page)).to_have_value("")
    expect(notice(page)).to_be_hidden()
    expect(stored_messages(page)).to_have_count(4)
    expect(stored_messages(page).nth(3)).to_contain_text("이번 답")
    _expect_idle(page)
    reads.held[0].continue_()
    page.wait_for_timeout(300)
    expect(stored_messages(page)).to_have_count(4)


def test_ac26_7_baseline_read_runs_before_draft_and_stream(page: Page, live_server):
    """6.1-1: 기준 읽기는 스트림 POST **전에, 초안을 붙이기 전에** 한다. 기준 읽기가 붙잡힌 동안
    스트림 요청과 초안이 없고, 놓으면 스트림이 나간다. 기준 읽기는 화면 목록을 바꾸지 않는다
    (6.1-4)."""
    x, _ = _seed_two_conversations(live_server)
    s = _open(page, live_server)
    reads = _select_x_with_first_read_held(page, live_server, x, hold={1, 2})

    _send(page, "새 질문")
    wait_until(lambda: reads.count == 2, page, what="기준 읽기")
    page.wait_for_timeout(500)
    assert s.calls == 0
    expect(drafts(page)).to_have_count(0)
    assert reads.users == [USER_ID, USER_ID]

    reads.held[1].continue_()
    _wait_stream(page, s)
    assert s.last_body["content"] == "새 질문"
    expect(stored_messages(page)).to_have_count(0)  # 기준 읽기 응답을 화면 목록에 그리지 않음
    s.push(status(1, "answering") + done(2, "새 질문", "새 답"))
    expect(stored_messages(page)).to_have_count(2)
    reads.held[0].continue_()


def test_ac26_7_no_extra_read_when_list_loaded(page: Page, live_server):
    """6.1-2: 목록을 이미 받았으면 보내기 전 추가 읽기가 없다."""
    x, _ = _seed_two_conversations(live_server)
    s = _open(page, live_server)
    reads = MessageReads(page, x)
    _row(page, x).click()
    expect(stored_messages(page)).to_have_count(2)
    expect(stored_messages(page).first).to_contain_text(OLD_TEXT)
    before = reads.count

    _send(page, "목록 뒤 질문")
    _wait_stream(page, s)
    assert reads.count == before
    s.push(status(1, "answering") + done(2, "목록 뒤 질문", "답"))
    expect(stored_messages(page)).to_have_count(4)


def test_ac26_7_no_extra_read_when_send_creates_conversation(page: Page, live_server):
    """6.1-2: 이 보내기가 대화를 새로 만든 경우는 추가 읽기가 없다(지금과 같음)."""
    page.add_init_script(FETCH_STUB)
    reads: list[str] = []
    page.on(
        "request",
        lambda r: (
            reads.append(r.url)
            if r.method == "GET" and re.search(r"/v1/conversations/[^/?]+/messages(\?|$)", r.url)
            else None
        ),
    )
    open_with_stored_id(page, live_server.url)
    page.wait_for_timeout(500)
    s = HeldStream(page)

    _send(page, "첫 질문")
    _wait_stream(page, s)
    cid = s.conversation_id
    assert [u for u in reads if f"/conversations/{cid}/" in u] == []
    s.push(status(1, "answering") + done(2, "첫 질문", "첫 답"))
    expect(input_box(page)).to_have_value("")


# ---- 6.1-3 기준 읽기 실패 ----


def test_ac26_7_baseline_read_failure_keeps_input(page: Page, live_server):
    """6.1-3: 기준 읽기가 500 → 스트림 전 오류와 같다. 스트림 POST 없음, 입력 그대로, 알림 줄,
    보내는 상태를 푼다."""
    x, _ = _seed_two_conversations(live_server)
    s = _open(page, live_server)
    reads = _select_x_with_first_read_held(
        page, live_server, x, hold={1}, fail={2: (500, "INTERNAL_ERROR")}
    )

    _send(page, OLD_TEXT)
    wait_until(lambda: reads.count == 2, page, what="기준 읽기")
    expect(notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect(input_box(page)).to_have_value(OLD_TEXT)
    page.wait_for_timeout(500)
    assert s.calls == 0
    _expect_idle(page)
    assert [m["content"] for m in api_messages(live_server.url, x)] == [OLD_TEXT, "예전 답"]
    reads.held[0].continue_()


def test_ac26_7_baseline_read_404_forgets_conversation(page: Page, live_server):
    """6.1-3·KAN-48 5.5: 기준 읽기가 404 `CONVERSATION_NOT_FOUND`(그새 지워진 대화) → 그 대화를
    목록에서 빼고 문구, 스트림 POST 없음, 입력 그대로. 서버에 대화 지우기 API가 없어, 404 뒤 다시
    읽는 대화 목록에서 X를 빼 "지워진 대화"를 만든다."""
    x, y = _seed_two_conversations(live_server)
    s = _open(page, live_server)
    reads = MessageReads(page, x, hold={1}, fail={2: (404, "CONVERSATION_NOT_FOUND")})

    def conversations_without_x(route: Route) -> None:
        if reads.count < 2 or route.request.method != "GET":
            route.continue_()
            return
        resp = route.fetch()
        data = resp.json()
        data["items"] = [c for c in data["items"] if c["id"] != x]
        route.fulfill(response=resp, json=data)

    page.route(CONVERSATION_LIST, conversations_without_x)
    _row(page, x).click()
    wait_until(lambda: reads.count == 1, page, what="X의 첫 메시지 목록 읽기")

    _send(page, OLD_TEXT)
    expect(_row(page, x)).to_have_count(0)
    expect(notice(page)).to_have_text(TEXT_CONVERSATION_NOT_FOUND)
    expect(input_box(page)).to_have_value(OLD_TEXT)
    page.wait_for_timeout(500)
    assert s.calls == 0
    expect(_row(page, y)).to_have_count(1)
    assert not input_read_only(page)


def test_ac26_7_baseline_read_401_goes_to_user_id_dialog(page: Page, live_server):
    """6.1-3: 기준 읽기가 401 → 사용자 ID 대화 상자(기존 처리), 스트림 POST 없음."""
    x, _ = _seed_two_conversations(live_server)
    s = _open(page, live_server)
    _select_x_with_first_read_held(page, live_server, x, hold={1}, fail={2: (401, "UNAUTHORIZED")})

    _send(page, OLD_TEXT)
    expect(id_dialog(page)).to_be_visible()
    page.wait_for_timeout(500)
    assert s.calls == 0


# ---- 6.4 경합 ----


def test_ac26_7_other_conversation_chosen_during_baseline_read_stops_send(page: Page, live_server):
    """6.4 (가): 기준 읽기 중 다른 대화를 고르면 보내기를 그만둔다. POST 없음, 입력 그대로, 다시
    보낼 수 있다(보내는 상태가 남아 잠기지 않음)."""
    x, y = _seed_two_conversations(live_server)
    s = _open(page, live_server)
    reads = _select_x_with_first_read_held(page, live_server, x, hold={1, 2})

    _send(page, OLD_TEXT)
    wait_until(lambda: reads.count == 2, page, what="기준 읽기")
    _row(page, y).click()
    expect(stored_messages(page).first).to_contain_text("와이")
    reads.held[1].continue_()
    page.wait_for_timeout(700)

    assert s.calls == 0
    expect(input_box(page)).to_have_value(OLD_TEXT)
    _expect_idle(page)
    reads.held[0].continue_()

    send_btn(page).click()  # 이제 열린 Y로 보낸다
    _wait_stream(page, s)
    assert s.conversation_id == y
    s.push(status(1, "answering") + done(2, OLD_TEXT, "와이에 답"))
    expect(stored_messages(page)).to_have_count(4)


def test_ac26_7_user_switch_during_baseline_read_stops_send(page: Page, live_server):
    """6.1-4: 기준 읽기 중 사용자를 바꾸면(세대) 보내기를 그만둔다. 앞 사용자로 스트림 POST 없음."""
    x, _ = _seed_two_conversations(live_server)
    s = _open(page, live_server)
    reads = _select_x_with_first_read_held(page, live_server, x, hold={1, 2})

    _send(page, OLD_TEXT)
    wait_until(lambda: reads.count == 2, page, what="기준 읽기")
    change_user(page, BOB)
    reads.held[1].continue_()
    reads.held[0].continue_()
    page.wait_for_timeout(700)
    assert s.calls == 0
    assert [m["content"] for m in api_messages(live_server.url, x)] == [OLD_TEXT, "예전 답"]
