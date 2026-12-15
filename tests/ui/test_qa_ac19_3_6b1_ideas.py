"""QA 인수 테스트: KAN-48 PR 6b-1 빈 대화의 해볼 만한 일 (S19, KAN-47 `GET /v1/ideas`).

기준: 기획서 `AC19-3`, `AC6-1`. spec `docs/specs/KAN-48/spec.md` 6장(6.1 언제 보이나,
6.2 읽기와 그리기, 6.3 누르기와 키보드), 5.1-3·5.7(보내는 동안 칩 숨김), 9장 `#chat-empty`·칩 행,
10.1(새 대화·대화 고르기), 11장 `IDEAS_*`·`GUIDE_SECTIONS`(W-26), 16장(좁은 화면 44px),
3.3(칩 대비), W-11, W-12. KAN-47 spec 8.1.
애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from app.application.ports import LlmResponse
from tests.ui.ac6_helpers import (
    api_create_conversation,
    enter_user_id,
    id_dialog,
    messages,
    open_with_stored_id,
    start_new_conversation,
)
from tests.ui.kan42_helpers import send_via_api
from tests.ui.kan48_6b_helpers import api_ideas
from tests.ui.qa_kan42_helpers import guide_dialog, guide_sections, wait_until
from tests.ui.qa_kan48_6b_helpers import (
    IDEAS_A,
    IDEAS_GLOB,
    IDEAS_PATH,
    TEXT_GUIDE_REMINDER,
    TEXT_IDEAS_GROUP,
    Recorder,
    chat_empty,
    chips,
    chips_group,
    fulfill_error,
    fulfill_ideas,
    greeting,
    idea,
    text_contrast,
)
from tests.ui.qa_kan48_helpers import NARROW, TAP_MIN, has_horizontal_scroll
from tests.ui.qa_kan48_stream_helpers import (
    FETCH_STUB,
    HeldStream,
    error,
    input_box,
    notice,
    select_conversation,
    send_btn,
)

pytestmark = pytest.mark.ui


def _expect_no_notice(page: Page) -> None:
    box = notice(page)
    assert box.is_hidden() or box.inner_text().strip() == "", box.inner_text()


def _char_count_for(page: Page, value: str) -> str:
    """같은 값을 입력창에 직접 넣었을 때 글자 수 표시(spec 6.3 "글자 수 표시를 고치고")."""
    input_box(page).fill(value)
    return page.locator("#char-count").inner_text()


def _chips_shown(page: Page, n: int = 3) -> None:
    expect(chat_empty(page)).to_be_visible()
    expect(chips(page)).to_have_count(n)
    for i in range(n):
        expect(chips(page).nth(i)).to_be_visible()


# ---- 6.1 언제 보이나 ----


def test_ac19_3_first_screen_without_conversations_shows_greeting_and_server_ideas(
    page: Page, live_server
):
    """W-12: 대화가 하나도 없는 첫 화면에도 인사와 칩 3개. 글자는 서버 `title`, 순서 그대로."""
    server = api_ideas(live_server.url)
    assert len(server) == 3
    reqs = Recorder(page)
    open_with_stored_id(page, live_server.url)

    expect(greeting(page)).to_be_visible()
    group = page.get_by_role("group", name=TEXT_IDEAS_GROUP, exact=True)
    expect(group).to_be_visible()
    expect(chips_group(page)).to_have_attribute("role", "group")
    _chips_shown(page)
    for i, item in enumerate(server):
        chip = chips(page).nth(i)
        expect(chip).to_have_text(item["title"])
        expect(chip).to_have_attribute("data-idea-id", item["id"])
        expect(group.get_by_role("button", name=item["title"], exact=True)).to_be_visible()
    assert reqs.count(IDEAS_PATH) >= 1
    assert reqs.writes() == [], "빈 화면을 여는 것만으로 쓰기 요청이 나갔다"


def test_spec_10_1_new_conversation_opens_empty_chat_with_chips_and_rereads_ideas(
    page: Page, live_server
):
    """10.1 "새 대화 만들기 → 해볼 만한 일(빈 대화가 열림)", 6.2 "보이게 될 때마다".

    첫 화면(대화 없음)에서 새 대화를 만들어도 칩이 보인다. 메시지가 있어 숨은 뒤 새 대화를 만들면
    빈 대화가 다시 보이게 되므로 다시 읽는다. 첫 화면에서의 다시 읽기는 아래 따로 본다.
    """
    reqs = Recorder(page)
    open_with_stored_id(page, live_server.url)
    _chips_shown(page)
    start_new_conversation(page)
    _chips_shown(page)

    live_server.fake_llm.queue(LlmResponse(text="네, 알겠어요"))
    input_box(page).fill("안녕")
    send_btn(page).click()
    expect(messages(page)).to_have_count(2)
    expect(chat_empty(page)).to_be_hidden()
    before = reqs.count(IDEAS_PATH)
    start_new_conversation(page)
    wait_until(lambda: reqs.count(IDEAS_PATH) > before, page, what="새 대화 뒤 다시 읽기")
    _chips_shown(page)


def test_spec_10_1_new_conversation_from_first_screen_rereads_ideas(page: Page, live_server):
    """10.1 "새 대화 만들기 → 해볼 만한 일(빈 대화가 열림)": 대화가 없는 첫 화면에서 만들어도
    읽는다.

    결함 D-6b1-1: 첫 화면에서 이미 빈 대화 화면이 보여서 다시 읽지 않는다.
    """
    reqs = Recorder(page)
    open_with_stored_id(page, live_server.url)
    _chips_shown(page)
    first = reqs.count(IDEAS_PATH)
    start_new_conversation(page)
    wait_until(lambda: reqs.count(IDEAS_PATH) > first, page, what="새 대화 뒤 해볼 만한 일 읽기")
    _chips_shown(page)


def test_ac19_3_conversation_with_messages_shows_no_empty_chat_and_never_reads_ideas(
    page: Page, live_server
):
    """6.1: 열린 대화에 메시지가 있으면 `#chat-empty`가 보이지 않는다. 보이지 않으면 읽지도
    않는다(6.2)."""
    cid = api_create_conversation(live_server.url)
    send_via_api(live_server, cid, LlmResponse(text="반가워요"), content="안녕")
    reqs = Recorder(page)
    open_with_stored_id(page, live_server.url)
    expect(messages(page)).to_have_count(2)
    page.wait_for_timeout(500)
    expect(chat_empty(page)).to_be_hidden()
    expect(chips(page)).to_have_count(0)
    assert reqs.count(IDEAS_PATH) == 0, reqs.urls(IDEAS_PATH)

    # 빈 대화를 고르면 보이고, 메시지 있는 대화로 돌아오면 숨는다(10.1 "대화 고르기")
    live_server.clock.advance(seconds=1)
    empty_id = api_create_conversation(live_server.url, "빈 대화")
    page.reload()
    expect(
        page.locator(f'#conversation-list li.conversation[data-id="{empty_id}"]')
    ).to_be_visible()
    select_conversation(page, empty_id)
    _chips_shown(page)
    select_conversation(page, cid)
    expect(messages(page)).to_have_count(2)
    expect(chat_empty(page)).to_be_hidden()
    expect(chips(page).first).to_be_hidden()


def test_ac19_3_hidden_after_message_is_sent(page: Page, live_server):
    """6.3 끝: 보낸 뒤 메시지가 생기면 `#chat-empty`가 숨는다(실제 서버, 가짜 LLM)."""
    open_with_stored_id(page, live_server.url)
    start_new_conversation(page)
    _chips_shown(page)
    live_server.fake_llm.queue(LlmResponse(text="좋아요"))
    input_box(page).fill("할 일 알려 줘")
    send_btn(page).click()
    expect(messages(page)).to_have_count(2)
    expect(chat_empty(page)).to_be_hidden()
    expect(chips(page).first).to_be_hidden()


def test_ac6_1_no_ideas_request_and_no_empty_chat_before_user_id(page: Page, live_server):
    """6.1 "사용자 ID가 있다", `AC6-1` ID 전에는 `/v1` 요청 없음. ID를 넣은 뒤에 읽는다."""
    reqs = Recorder(page)
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()
    page.wait_for_timeout(500)
    assert reqs.count(IDEAS_PATH) == 0
    expect(chips(page)).to_have_count(0)
    page.get_by_label("사용자 ID", exact=True).fill("alice")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(id_dialog(page)).to_be_hidden()
    _chips_shown(page)
    assert reqs.count(IDEAS_PATH) >= 1


# ---- 6.3 누르기와 키보드 ----


def test_ac19_3_tap_fills_prompt_replacing_text_focus_end_and_sends_nothing(
    page: Page, live_server
):
    """6.3: 칩을 누르면 입력창 값을 `prompt`로 바꾸고, 글자 수를 고치고, 초점·커서는 입력창 끝.
    보내지 않는다."""
    server = api_ideas(live_server.url)
    open_with_stored_id(page, live_server.url)
    _chips_shown(page)
    expected_count = _char_count_for(page, server[1]["prompt"])
    input_box(page).fill("쓰던 글이 있어요")
    reqs = Recorder(page)

    chips(page).nth(1).click()
    expect(input_box(page)).to_have_value(server[1]["prompt"])
    expect(page.locator("#char-count")).to_have_text(expected_count)
    caret = page.evaluate(
        """() => { const i = document.getElementById('message-input');
                   return { focused: document.activeElement === i, s: i.selectionStart,
                            e: i.selectionEnd, n: i.value.length }; }"""
    )
    assert caret["focused"], "칩을 누른 뒤 초점이 입력창이 아니다"
    assert caret["s"] == caret["e"] == caret["n"], caret

    # 다른 칩을 누르면 다시 바꾼다
    chips(page).nth(2).click()
    expect(input_box(page)).to_have_value(server[2]["prompt"])

    page.wait_for_timeout(500)
    assert reqs.writes() == [], f"칩을 눌렀는데 쓰기 요청이 나갔다: {reqs.writes()}"
    expect(messages(page)).to_have_count(0)
    expect(page.locator("#conversation-list li.conversation")).to_have_count(0)
    expect(chat_empty(page)).to_be_visible()
    expect(chips(page)).to_have_count(3)


def test_ac19_3_keyboard_tab_reaches_chips_before_input_and_enter_space_fill(
    page: Page, live_server
):
    """6.3·3.8: 칩은 Tab 정지점이고 입력창 앞에 있다. Enter·Space로 채우고 보내지 않는다."""
    server = api_ideas(live_server.url)
    open_with_stored_id(page, live_server.url)
    _chips_shown(page)
    page.locator("#new-conversation").focus()
    reqs = Recorder(page)

    seen: list[str] = []
    for _ in range(40):
        page.keyboard.press("Tab")
        tag = page.evaluate(
            """() => { const a = document.activeElement;
                       if (a && a.matches('button.idea-chip')) return 'chip:' + a.dataset.ideaId;
                       return a ? (a.id || a.tagName) : ''; }"""
        )
        seen.append(tag)
        if tag == "message-input":
            break
    chip_stops = [t for t in seen if t.startswith("chip:")]
    assert chip_stops == [f"chip:{i['id']}" for i in server], seen
    assert seen.index(chip_stops[-1]) < seen.index("message-input"), seen

    page.keyboard.press("Shift+Tab")  # 마지막 칩
    page.keyboard.press("Shift+Tab")  # 가운데 칩
    page.keyboard.press("Enter")
    expect(input_box(page)).to_have_value(server[1]["prompt"])
    expect(input_box(page)).to_be_focused()

    page.keyboard.press("Shift+Tab")  # 입력창 → 마지막 칩
    focused = page.evaluate("() => document.activeElement.dataset.ideaId")
    assert focused == server[2]["id"]
    page.keyboard.press("Space")
    expect(input_box(page)).to_have_value(server[2]["prompt"])
    expect(input_box(page)).to_be_focused()

    page.wait_for_timeout(500)
    assert reqs.writes() == [], reqs.writes()
    expect(messages(page)).to_have_count(0)


# ---- 6.2 읽기와 그리기 ----


@pytest.mark.parametrize(
    "failure",
    ["500", "400", "404", "429", "abort", "not-json"],
)
def test_ac19_3_failure_hides_chips_keeps_greeting_without_text(page: Page, live_server, failure):
    """6.2 "실패(어떤 오류든)하면 칩 묶음을 숨기고 오류 문구는 보이지 않는다. 인사는 남는다."

    다음에 빈 대화가 보일 때 다시 읽어 성공하면 칩이 보인다(W-11).
    """
    codes = {"500": "INTERNAL_ERROR", "400": "INVALID_REQUEST", "404": "NOT_FOUND"}
    codes["429"] = "DAILY_LIMIT_EXCEEDED"

    def handler(route) -> None:
        if failure == "abort":
            route.abort()
        elif failure == "not-json":
            route.fulfill(status=200, content_type="text/html", body="<html>oops</html>")
        else:
            fulfill_error(route, int(failure), codes[failure])

    full = api_create_conversation(live_server.url, "메시지 있음")
    send_via_api(live_server, full, LlmResponse(text="반가워요"), content="안녕")
    live_server.clock.advance(seconds=1)
    empty = api_create_conversation(live_server.url, "빈 대화")
    page.route(IDEAS_GLOB, handler)
    reqs = Recorder(page)
    open_with_stored_id(page, live_server.url)
    select_conversation(page, empty)
    wait_until(lambda: reqs.count(IDEAS_PATH) >= 1, page, what="해볼 만한 일 읽기")
    expect(greeting(page)).to_be_visible()
    page.wait_for_timeout(300)
    expect(chips(page).first).to_be_hidden()
    _expect_no_notice(page)
    expect(id_dialog(page)).to_be_hidden()

    page.unroute(IDEAS_GLOB)
    select_conversation(page, full)
    expect(chat_empty(page)).to_be_hidden()
    select_conversation(page, empty)
    _chips_shown(page)
    _expect_no_notice(page)


def test_spec_6_2_401_goes_to_user_id_dialog(page: Page, live_server):
    """6.2 "401만 기존대로 사용자 ID 입력으로 간다"."""
    page.route(IDEAS_GLOB, lambda route: fulfill_error(route, 401, "UNAUTHORIZED"))
    page.add_init_script("localStorage.setItem('aibo.userId', 'alice')")
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()


def test_spec_9_no_chips_until_response_then_drawn(page: Page, live_server):
    """9장 칩 행 "아직 응답 없음"이면 칩이 없고, 응답이 오면 그 3개."""
    held: list = []
    page.route(IDEAS_GLOB, lambda route: held.append(route))
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="붙잡은 해볼 만한 일 요청")
    expect(greeting(page)).to_be_visible()
    page.wait_for_timeout(300)
    assert chips(page).count() == 0 or not chips(page).first.is_visible()
    fulfill_ideas(held[0], IDEAS_A)
    _chips_shown(page)
    for i, item in enumerate(IDEAS_A):
        expect(chips(page).nth(i)).to_have_text(item["title"])


def test_spec_6_2_draws_what_it_gets_as_plain_text(page: Page, live_server):
    """6.2 "항목이 3개가 아니어도 받은 만큼", 2.2-5·POL-22 글자 그대로(마크업이 되지 않음)."""
    items = [
        idea("qa-x1", "<b>굵게</b> & 일", "<i>기울임</i> & 문장"),
        idea("qa-x2", "둘만 와요", "둘째"),
    ]
    page.route(IDEAS_GLOB, lambda route: fulfill_ideas(route, items))
    open_with_stored_id(page, live_server.url)
    _chips_shown(page, 2)
    expect(chips(page).nth(0)).to_have_text("<b>굵게</b> & 일")
    expect(chips(page).nth(0)).to_have_attribute("data-idea-id", "qa-x1")
    assert page.locator("#idea-chips b, #idea-chips i").count() == 0
    chips(page).nth(0).click()
    expect(input_box(page)).to_have_value("<i>기울임</i> & 문장")


# ---- 5.1-3·5.7 보내는 동안 ----


def test_spec_5_7_empty_chat_hidden_while_sending_and_back_with_reread_after_error(
    page: Page, live_server
):
    """5.1-3 "칩 숨김", 9장 `#chat-empty` "보내는 중이 아님". 실패로 끝나 여전히 비었으면 다시
    보이고 다시 읽는다(W-11)."""
    page.add_init_script(FETCH_STUB)
    reqs = Recorder(page)
    open_with_stored_id(page, live_server.url)
    _chips_shown(page)  # 첫 화면 응답을 받은 뒤 새 대화를 연다(D-6b1-1 경합을 피함)
    start_new_conversation(page)
    _chips_shown(page)
    s = HeldStream(page)

    chips(page).nth(0).click()
    send_btn(page).click()
    wait_until(s.opened, page, what="스트림 열림")
    expect(chat_empty(page)).to_be_hidden()
    expect(chips(page).first).to_be_hidden()
    before = reqs.count(IDEAS_PATH)

    s.push(error(1, "LLM_UNAVAILABLE"))
    expect(notice(page)).to_contain_text("비서가 지금 답할 수 없어요")
    expect(messages(page)).to_have_count(0)
    _chips_shown(page)
    wait_until(lambda: reqs.count(IDEAS_PATH) > before, page, what="보내기 실패 뒤 다시 읽기")


# ---- 16장·3.3·W-26 ----


def test_spec_16_narrow_chips_are_tap_size_and_no_horizontal_scroll(page: Page, live_server):
    """16장·6.3: 좁은 화면(390px)에서 칩 높이 44px 이상, 가로 스크롤 없음, 누르면 채움."""
    server = api_ideas(live_server.url)
    page.set_viewport_size(NARROW)
    open_with_stored_id(page, live_server.url)
    _chips_shown(page)
    for i in range(3):
        box = chips(page).nth(i).bounding_box()
        assert box is not None and box["height"] >= TAP_MIN, (i, box)
        assert box["x"] >= 0 and box["x"] + box["width"] <= NARROW["width"], (i, box)
    assert not has_horizontal_scroll(page)
    chips(page).nth(0).click()
    expect(input_box(page)).to_have_value(server[0]["prompt"])


def test_spec_3_3_chip_and_greeting_text_contrast_at_least_4_5(page: Page, live_server):
    """3.3 `accent-strong`/`accent-soft`(칩) 8.55 등, POL-54 글자 4.5:1."""
    open_with_stored_id(page, live_server.url)
    _chips_shown(page)
    for i in range(3):
        ratio = text_contrast(chips(page).nth(i))
        assert ratio >= 4.5, (i, ratio)
    assert text_contrast(greeting(page)) >= 4.5


def test_w26_guide_has_reminder_line_and_still_five_sections(page: Page, live_server):
    """11장 `GUIDE_SECTIONS` 한 줄 추가(W-26), 12.1 섹션 수 5개 그대로."""
    enter_user_id(page, live_server.url)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    expect(guide_dialog(page)).to_contain_text(TEXT_GUIDE_REMINDER)
    expect(guide_sections(page)).to_have_count(5)
