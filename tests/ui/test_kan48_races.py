"""KAN-48 spec 10.2 경합. 6a 몫: W-22 초안 묶임, (라) done이 대화를 바꾼 뒤 도착.
6b-1 몫: 해볼 만한 일 (가) 응답 역순(`ideaSeq`), (라) 대화를 바꾼 뒤 도착.
6b-2 몫: (가) 알림 폴링(`reminderSeq`)과 대화 목록(`conversationSeq`) 응답 역순,
대화 목록 새로 읽기가 "더 보기"를 이김(`conversationMoreSeq`),
(나) 늦게 온 메시지 목록이 붙인 답을 덮지 않음, (다) 고치는 중 새 알림,
할 일 동작 중 새 알림(Review R-1),
보내는 중 새 알림은 보내기 뒤 한 번 읽음(7.4-4).
Dev가 쓴 화면 테스트, CI `ui`에서만 돈다.
"""

from __future__ import annotations

import json
import re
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
    show_view,
    type_and_send,
)
from tests.ui.kan42_helpers import TEXT_INTERNAL_ERROR, send_via_api, wait_until
from tests.ui.kan48_6b_helpers import (
    IDEAS_URL,
    REMINDERS_URL,
    ReminderRequests,
    fulfill_json,
    idea_chips,
    next_poll,
    open_records,
    pause_page_clock,
    records_badge,
    reminder_body,
    reminder_item,
    seed_reminder,
    send_due,
    set_visibility,
    since_of,
    todo_row,
    upcoming_rows,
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


# ---- 알림 폴링과 대화 목록 (spec 7.4, 10.2) ----


def test_race_a_reminder_poll_out_of_order(page: Page, live_server):
    """(가) 알림 요청 둘의 응답이 거꾸로 오면 마지막 요청의 응답만 그린다.

    버린 응답의 now는 since에 쓰지 않는다 (`reminderSeq`).
    """
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    held = []
    later = reminder_body(
        "2026-12-12T03:00:30Z",
        upcoming=[reminder_item("later", "나중 응답", state="SCHEDULED", fired_at=None)],
    )

    def route(r) -> None:
        if not held:
            held.append(r)
        else:
            fulfill_json(later)(r)

    page.route(REMINDERS_URL, route)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="첫 알림 요청")
    set_visibility(page, "visible")  # 다시 보이면 바로 한 번 읽는다(W-15): 둘째 요청
    wait_until(lambda: len(reqs.requests) == 2 and reqs.finished >= 1, page, what="둘째 알림 응답")
    open_records(page)
    expect(upcoming_rows(page).locator(".reminder-title")).to_have_text(["나중 응답"])

    earlier = reminder_body(
        "2026-12-12T02:00:00Z",
        upcoming=[reminder_item("earlier", "먼저 응답", state="SCHEDULED", fired_at=None)],
    )
    held[0].fulfill(status=200, content_type="application/json", body=json.dumps(earlier))
    page.wait_for_timeout(300)
    expect(upcoming_rows(page).locator(".reminder-title")).to_have_text(["나중 응답"])
    url = next_poll(page, reqs)
    assert since_of(url) == "2026-12-12T02:59:30.000Z"  # 받아들인 응답의 now − 60초


def test_race_a_conversations_out_of_order(page: Page, live_server):
    """(가) 대화 목록 요청 둘의 응답이 거꾸로 오면 마지막 요청의 응답만 그린다.

    `conversationSeq`는 6b-1에 들어 있다.
    """
    held = []

    def hold_first(route) -> None:
        if not held:
            held.append((route, route.fetch()))  # 그때의 목록(빈 목록)을 받아 둔다
        else:
            route.continue_()

    page.route(re.compile(r"/v1/conversations\?"), hold_first)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="첫 대화 목록 요청")
    live_server.fake_llm.queue("첫 답")
    type_and_send(page, "첫 메시지")  # 대화를 만들고 done 뒤 대화 목록을 다시 읽는다
    expect(messages(page)).to_have_count(2)
    expect(conversations(page)).to_have_count(1)

    route, stale = held[0]
    route.fulfill(response=stale)
    page.wait_for_timeout(300)
    expect(conversations(page)).to_have_count(1)


def test_race_a_fresh_conversation_list_wins_over_more(page: Page, live_server):
    """(가) 새로 읽기가 기다리는 중에 "더 보기"를 눌러도 새로 읽기 응답을 그린다 (6b-1 Review R-3).

    더 보기는 `conversationMoreSeq`만 늘리므로 새로 읽기 응답을 버리지 않는다.
    """
    for i in range(21):
        live_server.clock.advance(minutes=1)
        api_create_conversation(live_server.url, f"대화 {i:02d}")
    held = []
    arm = {"on": False}

    def hold_fresh(route) -> None:
        if arm["on"] and "offset=0" in route.request.url and not held:
            held.append(route)  # 놓을 때 서버의 그때 목록을 받는다
        else:
            route.continue_()

    page.route(re.compile(r"/v1/conversations\?"), hold_fresh)
    open_with_stored_id(page, live_server.url)
    expect(conversations(page)).to_have_count(20)
    more = page.get_by_role("button", name="더 보기", exact=True)
    expect(more).to_be_visible()

    arm["on"] = True
    live_server.fake_llm.queue("답")
    type_and_send(page, "안녕")  # done 뒤 대화 목록을 새로 읽는다
    expect(messages(page)).to_have_count(2)
    wait_until(lambda: len(held) == 1, page, what="새로 읽기 대화 목록 요청")
    live_server.clock.advance(minutes=5)
    api_create_conversation(live_server.url, "새로 만든 대화")

    with page.expect_response(lambda r: "offset=20" in r.url):
        more.click()  # 새로 읽기가 시작된 뒤 보낸 더 보기
    expect(conversations(page)).to_have_count(22)  # 더 보기 응답은 그때의 목록에 붙는다

    held[0].continue_()
    expect(conversations(page).first.locator(".title")).to_have_text("새로 만든 대화")
    expect(conversations(page)).to_have_count(20)
    expect(more).to_be_visible()


def test_race_b_late_list_keeps_streamed_answer(page: Page, live_server):
    """(나) 새 알림으로 다시 읽던 메시지 목록이 done 뒤 늦게 와도 붙인 두 메시지가 남는다.

    기존 R-7 병합(서버 목록 뒤에 서버 목록에 없는 로컬 메시지)이 지킨다.
    """
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    conv = api_create_conversation(live_server.url, "열린 대화")
    seed_reminder(live_server, "약 먹기", "2026-12-12T12:05:00+09:00")
    held = []
    arm = {"on": False}

    def hold(route) -> None:
        if arm["on"] and route.request.method == "GET" and not held:
            held.append((route, route.fetch()))  # 알림만 있는 그때의 목록
        else:
            route.continue_()

    page.route(f"**/v1/conversations/{conv}/messages", hold)
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#chat-title")).to_have_text("열린 대화")
    # 대화를 고를 때의 메시지 목록 응답(빈 목록)을 받은 뒤에 붙잡기를 켠다.
    # 제목은 그 요청 전에 보이므로 제목만 보고 켜면 첫 요청이 붙잡혀
    # 알림이 든 목록이 먼저 그려질 수 있다 (Review R-5, CI 흔들림).
    expect(page.locator("#chat-empty")).to_be_visible()
    wait_until(lambda: len(reqs.requests) >= 1 and reqs.settled(), page, what="첫 알림 읽기")
    live_server.clock.advance(minutes=6)
    assert send_due(live_server).sent == 1
    arm["on"] = True
    next_poll(page, reqs)
    wait_until(lambda: len(held) == 1, page, what="새 알림 뒤 메시지 목록 다시 읽기")

    live_server.fake_llm.queue("보낸 뒤 답")
    type_and_send(page, "알림 받고 보냄")
    expect(messages(page)).to_have_count(2)
    route, stale = held[0]
    route.fulfill(response=stale)
    expect(messages(page)).to_have_count(3)
    page.wait_for_timeout(300)
    expect(messages(page).filter(has_text="알림: 약 먹기")).to_have_count(1)
    expect(messages(page).filter(has_text="알림 받고 보냄")).to_have_count(1)
    expect(messages(page).filter(has_text="보낸 뒤 답")).to_have_count(1)


def test_race_c_edit_survives_reminder_poll(page: Page, live_server):
    """(다) 할 일 줄을 고치는 중 새 알림이 와도 입력값을 지키고, 고치기를 끝내면 그때 읽는다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T12:05:00+09:00")
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(reqs.requests) >= 1 and reqs.settled(), page, what="첫 알림 읽기")
    show_view(page, "할 일")
    row = todo_row(page, todo_id)
    row.locator('button[data-action="edit"]').click()
    title = row.locator('input[name="title"]')
    title.fill("고치는 중")

    live_server.clock.advance(minutes=6)
    assert send_due(live_server).sent == 1
    next_poll(page, reqs)
    expect(records_badge(page)).to_have_text("1")
    page.wait_for_timeout(300)
    expect(title).to_have_value("고치는 중")
    expect(title).to_be_focused()

    row.locator('button[data-action="cancel"]').click()
    expect(row.locator(".reminder")).to_have_text("알림 보냄 12월 12일 12:05")  # 미뤄 둔 다시 읽기
    expect(row.locator('button[data-action="edit"]')).to_be_focused()


def test_race_c_deferred_reread_runs_when_failed_action_ends(page: Page, live_server):
    """(다) 7.4-5(Review R-1): 할 일 동작 중 새 알림으로 미룬 할 일 영역 다시 읽기는
    동작이 실패로 끝나도 고치는 줄이 없으면 바로 한다.
    다시 읽어 그 "끄기"가 없어지면 초점은 같은 줄 "고치기"(3.8)."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T12:05:00+09:00")
    held = []
    page.route(f"**/v1/todos/{todo_id}", lambda route: held.append(route))
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(reqs.requests) >= 1 and reqs.settled(), page, what="첫 알림 읽기")
    show_view(page, "할 일")
    row = todo_row(page, todo_id)
    row.get_by_role("button", name="약 먹기 알림 끄기", exact=True).focus()
    page.keyboard.press("Enter")
    wait_until(lambda: len(held) == 1, page, what="끄기 요청")

    live_server.clock.advance(minutes=6)
    assert send_due(live_server).sent == 1
    next_poll(page, reqs)
    expect(records_badge(page)).to_have_text("1")
    expect(row.locator(".reminder")).to_have_text("알림 12월 12일 12:05")  # 동작 중이라 미룸

    held[0].fulfill(
        status=500,
        content_type="application/json",
        body='{"error": {"code": "INTERNAL_ERROR", "message": "x"}}',
    )
    expect(row.locator(".reminder")).to_have_text("알림 보냄 12월 12일 12:05")  # 미뤄 둔 다시 읽기
    expect(row.locator('button[data-action="clear-reminder"]')).to_have_count(0)
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    expect(row.locator('button[data-action="edit"]')).to_be_enabled()
    expect(row.locator('button[data-action="edit"]')).to_be_focused()


def test_reminder_while_sending_rereads_after_send(page: Page, live_server):
    """7.4-4: 열린 대화의 새 알림이 보내는 중에 오면 미뤘다가 보내기가 끝난 뒤 한 번 읽는다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    conv = api_create_conversation(live_server.url, "열린 대화")
    gate = threading.Event()
    live_server.fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="답"), deltas=HeldDeltas([LlmDelta("text", "답")], gate)
            )
        ]
    )
    fired = [reminder_item("t1", "약 먹기", conversation_id=conv, fired_at="2026-12-12T03:00:00Z")]
    arm = {"on": False}
    page.route(
        REMINDERS_URL,
        lambda r: fulfill_json(
            reminder_body("2026-12-12T03:00:30Z", fired=fired if arm["on"] else [])
        )(r),
    )
    gets: list[str] = []
    path = f"/v1/conversations/{conv}/messages"
    page.on(
        "request",
        lambda r: gets.append(r.url) if r.method == "GET" and r.url.endswith(path) else None,
    )
    open_with_stored_id(page, live_server.url)
    expect(page.locator("#chat-title")).to_have_text("열린 대화")
    wait_until(lambda: len(reqs.requests) >= 1 and reqs.settled(), page, what="첫 알림 읽기")
    try:
        type_and_send(page, "보내는 중")
        expect(page.locator("#stream-list li.draft-assistant")).to_have_text("답")
        before = len(gets)
        arm["on"] = True
        next_poll(page, reqs)
        expect(records_badge(page)).to_have_text("1")
        page.wait_for_timeout(300)
        assert len(gets) == before  # 보내는 중에는 읽지 않는다
    finally:
        gate.set()
    expect(messages(page)).to_have_count(2)
    wait_until(lambda: len(gets) == before + 1, page, what="보내기 뒤 메시지 목록 한 번 읽기")
    page.wait_for_timeout(300)
    assert len(gets) == before + 1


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
