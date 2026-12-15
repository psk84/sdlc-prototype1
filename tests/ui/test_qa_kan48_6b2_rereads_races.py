"""QA 인수 테스트: KAN-48 PR 6b-2 새 알림 뒤 다시 읽기, W-7, 경합 (qa 4장 I-21·I-30).

기준: spec `docs/specs/KAN-48/spec.md` 7.4-3·4·5(새 알림 → 대화 목록, 열린 대화의 메시지 목록(보내는
중이면 끝난 뒤 한 번), 할 일 영역(고치는 중·할 일 동작 중이면 미뤘다가 고치기가 끝나면 읽음)),
10.1 표(W-7: 보내기 `done`, 할 일 고치기·지우기, 할 일 줄 알림 끄기, 승인 결정 → 다가오는 알림.
보내기 `error` → 없음), 10.2 (가) 폴링 응답 역순·버린 응답의 `now`는 `since`에 쓰지 않음·대화 목록은
처음부터 새로 읽기가 늘 이김(2026-12-15 리드 결정, 6b-1 Review R-3), (나) 늦은 전체 목록이 붙인
메시지를 덮지 않음, (다) 편집 중 갱신, (라) 대화 전환 직후. 리드 결정(G2 위임, Dev 질문 5): 할 일
동작이 끝나면(성공·실패) 고치는 줄이 없을 때 미뤄 둔 할 일 영역 다시 읽기를 바로 한다(spec 7.4-5에
리뷰가 더할 문장).

응답은 `route.fulfill`로 정하거나 붙잡았다가 놓는다. 폴링 회차는 Dev 하네스(`pause_page_clock`,
`next_poll`)로 돌린다. 선택자는 PR #49 "QA용 선택자", KAN-25(할 일 줄 버튼), KAN-42(승인 영역),
KAN-10(대화 목록 20개씩, "더 보기")에서 가져왔다. 애플리케이션 코드와 Dev 화면 테스트는 읽지
않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Page, expect

from app.application.ports import LlmResponse
from tests.ui.ac6_helpers import (
    api,
    api_create_conversation,
    conversations,
    messages,
    open_with_stored_id,
    show_view,
)
from tests.ui.kan42_helpers import ask_delete, send_via_api
from tests.ui.kan48_6b_helpers import (
    ReminderRequests,
    next_poll,
    open_records,
    pause_page_clock,
    seed_reminder,
    send_due,
    since_of,
    wait_settled,
)
from tests.ui.qa_kan42_helpers import approval_rows, choice_button, wait_until
from tests.ui.qa_kan48_6b2_helpers import (
    CONVERSATION_LIST,
    TEXT_INTERNAL_ERROR,
    TODO_BRIEFING,
    TODO_LIST,
    ReminderFeed,
    Requests,
    badge,
    body,
    item,
    messages_path,
    minus_60,
    parse_since,
    recent_rows,
    upcoming_item,
    upcoming_row,
    upcoming_rows,
)
from tests.ui.qa_kan48_6b_helpers import add_todo, clear_button, todo_row
from tests.ui.qa_kan48_stream_helpers import (
    done,
    error,
    fulfill_body,
    input_box,
    select_conversation,
    send_btn,
    status,
)

pytestmark = pytest.mark.ui

REMINDER_LIST = re.compile(r"/v1/reminders(\?.*)?$")
NOW0 = "2026-12-12T03:00:01Z"
STREAM_GLOB = "**/v1/conversations/*/messages/stream"


def _start(page: Page, live_server, first: dict | None = None):
    """멈춘 시계로 화면을 열고 첫 알림 읽기가 끝날 때까지 기다린다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    feed = ReminderFeed(page, first if first is not None else body(NOW0))
    rec = Requests(page)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    page.wait_for_timeout(300)
    return feed, reqs, rec


def _new_reminder_poll(page: Page, feed: ReminderFeed, reqs, cid: str | None = None) -> None:
    """다음 폴링 응답에 화면이 모르는 알림 하나를 싣는다 (7.4 새 알림)."""
    n = len(feed.requests)
    feed.body = body(
        f"2026-12-12T03:0{min(n, 9)}:30Z",
        fired=[
            item(
                f"new-{n}",
                f"새 알림 {n}",
                fired_at=f"2026-12-12T03:0{min(n, 9)}:20Z",
                conversation_id=cid,
            )
        ],
    )
    next_poll(page, reqs)


def _seed_conversation(live_server, title: str, question: str, answer: str) -> str:
    cid = api_create_conversation(live_server.url, title)
    send_via_api(live_server, cid, LlmResponse(text=answer), content=question)
    return cid


# ---- 7.4-3·4·5 새 알림 뒤 다시 읽기 ----


def test_spec_7_4_3_and_5_new_reminder_rereads_conversations_and_todo_area_only_when_new(
    page: Page, live_server
):
    """7.4-3: 새 알림이 하나라도 있으면 대화 목록을 다시 읽는다. 7.4-5: 할 일 영역(목록·요약)도.
    새 알림이 없는 회차는 다시 읽지 않는다."""
    add_todo(live_server, "그냥 할 일")
    feed, reqs, rec = _start(page, live_server)

    mark = rec.mark()
    next_poll(page, reqs)
    page.wait_for_timeout(500)
    assert rec.count(CONVERSATION_LIST, since=mark) == 0
    assert rec.count(TODO_LIST, since=mark) == 0
    assert rec.count(TODO_BRIEFING, since=mark) == 0

    mark = rec.mark()
    _new_reminder_poll(page, feed, reqs)
    wait_until(lambda: rec.count(CONVERSATION_LIST, since=mark) >= 1, page, what="대화 목록")
    wait_until(lambda: rec.count(TODO_LIST, since=mark) >= 1, page, what="할 일 목록")
    wait_until(lambda: rec.count(TODO_BRIEFING, since=mark) >= 1, page, what="오늘 요약")
    fresh = rec.urls(CONVERSATION_LIST, since=mark)
    assert all(not re.search(r"[?&]offset=[1-9]", u) for u in fresh), fresh


@pytest.mark.parametrize("which", ["open", "other"])
def test_spec_7_4_4_messages_reread_only_for_open_conversation(page: Page, live_server, which):
    """7.4-4: 열린 대화가 어느 새 알림의 `conversation_id`면 그 메시지 목록을 다시 읽는다. 다른
    대화의 알림이면 열린 대화도, 그 대화도 메시지를 읽지 않는다."""
    other = _seed_conversation(live_server, "다른 대화", "다른 질문", "다른 답")
    opened = _seed_conversation(live_server, "열린 대화", "열린 질문", "열린 답")
    feed, reqs, rec = _start(page, live_server)
    select_conversation(page, opened)
    expect(messages(page)).to_have_count(2)
    page.wait_for_timeout(300)

    mark = rec.mark()
    _new_reminder_poll(page, feed, reqs, cid=opened if which == "open" else other)
    page.wait_for_timeout(800)
    if which == "open":
        assert rec.count(messages_path(opened), since=mark) == 1
    else:
        assert rec.count(messages_path(opened), since=mark) == 0
    assert rec.count(messages_path(other), since=mark) == 0


def test_spec_7_4_4_reread_deferred_while_sending_then_once_after(page: Page, live_server):
    """7.4-4: 보내는 중이면 미뤄 두고 보내기가 끝난 뒤 한 번 읽는다(경합 나·라). 서버는 보내는 중
    알림을 미루므로(W-8) 새 알림은 `route.fulfill`로 준다."""
    cid = _seed_conversation(live_server, "보낼 대화", "처음 질문", "처음 답")
    held: list = []
    page.route(STREAM_GLOB, lambda route: held.append(route))
    feed, reqs, rec = _start(page, live_server)
    select_conversation(page, cid)
    expect(messages(page)).to_have_count(2)

    input_box(page).fill("보내는 중 질문")
    send_btn(page).click()
    wait_until(lambda: len(held) == 1, page, what="스트림 요청(붙잡음)")
    mark = rec.mark()
    _new_reminder_poll(page, feed, reqs, cid=cid)
    page.wait_for_timeout(800)
    assert rec.count(messages_path(cid), since=mark) == 0, "보내는 중에 메시지 목록을 읽음"

    fulfill_body(status(1, "thinking") + done(2, "보내는 중 질문", "보낸 뒤 답"))(held[0])
    expect(messages(page)).to_have_count(4)
    wait_until(lambda: rec.count(messages_path(cid), since=mark) >= 1, page, what="미룬 다시 읽기")
    page.wait_for_timeout(1_000)
    assert rec.count(messages_path(cid), since=mark) == 1
    expect(messages(page).filter(has_text="보낸 뒤 답")).to_have_count(1)


@pytest.mark.parametrize("finish", ["escape", "save"])
def test_race_c_edit_survives_new_reminder_and_todo_area_reads_after_edit_ends(
    page: Page, live_server, finish
):
    """10.2 (다)·7.4-5: 할 일 줄을 고치는 중에 새 알림이 오면 다시 그리지 않고 입력값을 지킨다
    (POL-28). 고치기를 저장하거나 그만두면 그때 읽는다."""
    todo_id = add_todo(live_server, "고칠 할 일")
    add_todo(live_server, "다른 할 일")
    feed, reqs, rec = _start(page, live_server)
    show_view(page, "할 일")
    row = todo_row(page, todo_id)
    row.locator('button[data-action="edit"]').click()
    title = row.locator('input[name="title"]')
    title.fill("고치는 중인 제목")

    mark = rec.mark()
    _new_reminder_poll(page, feed, reqs)
    page.wait_for_timeout(800)
    assert rec.count(TODO_LIST, since=mark) == 0, "고치는 중에 할 일 목록을 다시 읽음"
    expect(title).to_have_value("고치는 중인 제목")
    expect(page.locator('#todo-list input[name="title"]')).to_have_count(1)

    if finish == "escape":
        title.press("Escape")
    else:
        row.locator('button[data-action="save"]').click()
    wait_until(lambda: rec.count(TODO_LIST, since=mark) >= 1, page, what="고치기 끝난 뒤 읽기")
    wait_until(lambda: rec.count(TODO_BRIEFING, since=mark) >= 1, page, what="오늘 요약")


@pytest.mark.parametrize(
    "outcome", ["failure", "success", "failure_cleared_elsewhere", "failure_deleted_elsewhere"]
)
def test_lead_decision_deferred_todo_reread_runs_when_todo_action_ends(
    page: Page, live_server, outcome
):
    """7.4-5(Review 정리 R-1, 리드 결정, Dev 질문 5): 할 일 동작이 진행 중이면 할 일 영역을 다시
    읽지 않고 미룬다. 동작이 끝나면(성공·실패 모두) 고치는 줄이 없으므로 바로 읽는다. 이 다시
    읽기로 그 줄 "끄기"가 없어지면 초점은 그 줄 "고치기", 줄도 없으면 3.8 "지운 뒤" 규칙(다음 줄
    "고치기"). 실패로 "끄기"가 남으면 초점은 그 "끄기"(3.8 R-1)."""
    todo_id = add_todo(live_server, "끌 알림 할 일", remind_at="2026-12-13T09:00:00+09:00")
    next_id = add_todo(live_server, "다음 할 일")
    held: list = []

    def handler(route) -> None:
        if route.request.method == "PATCH":
            held.append(route)
        else:
            route.continue_()

    page.route(f"**/v1/todos/{todo_id}", handler)
    feed, reqs, rec = _start(page, live_server)
    show_view(page, "할 일")
    clear_button(todo_row(page, todo_id)).click()
    wait_until(lambda: len(held) == 1, page, what="끄기 요청(붙잡음)")

    mark = rec.mark()
    _new_reminder_poll(page, feed, reqs)
    page.wait_for_timeout(800)
    assert rec.count(TODO_LIST, since=mark) == 0, "할 일 동작 중에 할 일 목록을 다시 읽음"

    with api(live_server.url) as c:
        if outcome == "failure_cleared_elsewhere":
            r = c.patch(f"/v1/todos/{todo_id}", json={"remind_at": None})
            assert r.status_code == 200, r.text
        elif outcome == "failure_deleted_elsewhere":
            r = c.delete(f"/v1/todos/{todo_id}")
            assert r.status_code in (200, 204), r.text

    if outcome == "success":
        held[0].continue_()
    else:
        held[0].fulfill(
            status=500,
            content_type="application/json",
            body=json.dumps({"error": {"code": "INTERNAL_ERROR", "message": "x"}}),
        )
        expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL_ERROR)
    wait_until(
        lambda: rec.count(TODO_LIST, since=mark) >= 1,
        page,
        timeout_ms=3_000,
        what="동작이 끝난 뒤 미룬 할 일 목록 다시 읽기",
    )
    wait_until(lambda: rec.count(TODO_BRIEFING, since=mark) >= 1, page, what="오늘 요약")

    row = todo_row(page, todo_id)
    if outcome == "failure":
        expect(clear_button(row)).to_be_focused()
    elif outcome == "failure_deleted_elsewhere":
        expect(row).to_have_count(0)
        expect(todo_row(page, next_id).locator('button[data-action="edit"]')).to_be_focused()
    else:
        expect(clear_button(row)).to_have_count(0)
        expect(row.locator('button[data-action="edit"]')).to_be_focused()


# ---- 10.1 W-7 다가오는 알림 다시 읽기 ----


def test_w7_send_done_rereads_upcoming_and_send_error_does_not(page: Page, live_server):
    """10.1: 보내기 `done` → 다가오는 알림(W-7, 늘). 보내기 `error` → 다시 읽는 것 없음."""
    api_create_conversation(live_server.url)
    live_server.fake_llm.queue(LlmResponse(text="답했어요"))
    _, _, rec = _start(page, live_server)

    mark = rec.mark()
    input_box(page).fill("그냥 질문")
    send_btn(page).click()
    expect(messages(page)).to_have_count(2)
    wait_until(lambda: rec.count(REMINDER_LIST, since=mark) >= 1, page, what="done 뒤 읽기")

    page.route(STREAM_GLOB, fulfill_body(status(1, "thinking") + error(2, "LLM_UNAVAILABLE")))
    page.wait_for_timeout(300)
    mark = rec.mark()
    input_box(page).fill("실패할 질문")
    send_btn(page).click()
    expect(page.locator("#notice")).not_to_be_empty()
    page.wait_for_timeout(800)
    assert rec.count(REMINDER_LIST, since=mark) == 0


@pytest.mark.parametrize("action", ["edit", "delete", "clear"])
def test_w7_todo_actions_reread_upcoming(page: Page, live_server, action):
    """10.1: 할 일 고치기·지우기(화면) → 기존 + 다가오는 알림. 할 일 줄 알림 끄기 성공 → 다가오는
    알림(6b-1 QA가 6b-2로 넘긴 위험). 끄기는 다가오는 알림 칸에서도 그 줄이 빠진다."""
    todo_id = add_todo(live_server, "동작할 일", remind_at="2026-12-13T09:00:00+09:00")
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    rec = Requests(page)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    expect(upcoming_row(page, todo_id).locator(".reminder-title")).to_have_text("동작할 일")
    show_view(page, "할 일")
    row = todo_row(page, todo_id)
    mark = rec.mark()
    if action == "edit":
        row.locator('button[data-action="edit"]').click()
        row.locator('input[name="title"]').fill("고친 할 일")
        row.locator('button[data-action="save"]').click()
    elif action == "delete":
        row.locator('button[data-action="delete"]').click()
        row.locator('button[data-action="confirm-delete"]').click()
    else:
        clear_button(row).click()
    wait_until(lambda: rec.count(REMINDER_LIST, since=mark) >= 1, page, what="다가오는 알림 읽기")
    open_records(page)
    if action == "edit":
        expect(upcoming_row(page, todo_id).locator(".reminder-title")).to_have_text("고친 할 일")
    else:
        expect(upcoming_row(page, todo_id)).to_have_count(0)


def test_w7_approval_decision_rereads_upcoming(page: Page, live_server):
    """10.1: 승인 결정 성공 → 기존(승인 목록, 할 일 영역) + 다가오는 알림."""
    ask_delete(live_server, "승인으로 지울 일")
    _, _, rec = _start(page, live_server)
    expect(approval_rows(page)).to_have_count(1)
    mark = rec.mark()
    choice_button(page, "ONCE").click()
    expect(approval_rows(page)).to_have_count(0)
    wait_until(lambda: rec.count(REMINDER_LIST, since=mark) >= 1, page, what="다가오는 알림 읽기")


# ---- 10.2 경합 ----


def test_race_a_stale_poll_response_dropped_and_its_now_not_used_for_since(page: Page, live_server):
    """10.2 (가): 다가오는 알림 요청 둘의 응답이 역순이면 마지막에 보낸 요청의 응답만 그린다.
    버린 폴링 응답의 `now`는 `since`에 쓰지 않는다. 버린 응답의 `fired`도 새 알림이 아니다."""
    todo_id = add_todo(live_server, "고쳐서 다시 읽게 할 일")
    feed, reqs, rec = _start(page, live_server, body(NOW0, upcoming=[upcoming_item("u0", "처음")]))
    show_view(page, "할 일")

    feed.hold_next()
    page.clock.run_for(10_000)
    wait_until(lambda: len(feed.held) == 1, page, what="폴링(붙잡음)")

    newer_now = "2026-12-12T03:05:00Z"
    feed.body = body(newer_now, upcoming=[upcoming_item("u-new", "나중 요청의 알림")])
    row = todo_row(page, todo_id)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("고친 제목")
    row.locator('button[data-action="save"]').click()
    wait_until(lambda: len(feed.requests) == 3, page, what="W-7 다시 읽기")
    page.wait_for_timeout(500)

    stale = body(
        "2026-12-12T03:09:00Z",
        upcoming=[upcoming_item("u-old", "버릴 응답의 알림")],
        fired=[item("x-old", "버릴 응답의 새 알림", fired_at="2026-12-12T03:08:00Z")],
    )
    feed.release(0, stale)
    page.wait_for_timeout(800)
    expect(badge(page)).to_be_hidden()
    open_records(page)
    expect(upcoming_row(page, "u-new")).to_have_count(1)
    expect(upcoming_row(page, "u-old")).to_have_count(0)
    expect(recent_rows(page)).to_have_count(0)

    url = next_poll(page, reqs)
    since = since_of(url)
    assert since is not None and parse_since(since) == minus_60(newer_now), since


def _seed_many_conversations(live_server, n: int) -> None:
    for i in range(n):
        api_create_conversation(live_server.url, f"대화 {i:02d}")
        live_server.clock.advance(seconds=1)


@pytest.mark.parametrize("held_side", ["fresh", "more"])
def test_race_a_fresh_conversation_list_always_wins_over_more(page: Page, live_server, held_side):
    """10.2 (가) 리드 결정(6b-1 Review R-3): 대화 목록은 처음부터 새로 읽기가 늘 이긴다. "더 보기"
    응답은 보낸 뒤 새로 읽기가 시작됐으면 버리고, "더 보기"는 새로 읽기 응답을 버리게 하지 않는다.
    새로 읽기는 새 알림(7.4-3)으로 시작한다. 대화 목록은 20개씩(KAN-10)."""
    _seed_many_conversations(live_server, 25)
    held: list = []
    want_hold = {"side": None}

    def handler(route) -> None:
        req = route.request
        is_more = bool(re.search(r"[?&]offset=[1-9]", req.url))
        side = "more" if is_more else "fresh"
        if req.method == "GET" and want_hold["side"] == side:
            want_hold["side"] = None
            held.append(route)
        else:
            route.continue_()

    page.route(re.compile(r"/v1/conversations(\?.*)?$"), handler)
    feed, reqs, _ = _start(page, live_server)
    expect(conversations(page)).to_have_count(20)
    more = page.locator("#more-conversations")
    expect(more).to_be_visible()
    api_create_conversation(live_server.url, "가장 새 대화")
    live_server.clock.advance(seconds=1)
    newest = conversations(page).filter(has_text="가장 새 대화")
    expect(newest).to_have_count(0)

    if held_side == "fresh":
        want_hold["side"] = "fresh"
        _new_reminder_poll(page, feed, reqs)
        wait_until(lambda: len(held) == 1, page, what="새로 읽기(붙잡음)")
        more.click()
        page.wait_for_timeout(800)
        held[0].continue_()
    else:
        want_hold["side"] = "more"
        more.click()
        wait_until(lambda: len(held) == 1, page, what="더 보기(붙잡음)")
        _new_reminder_poll(page, feed, reqs)
        expect(newest).to_have_count(1)
        held[0].continue_()
        page.wait_for_timeout(800)

    expect(newest).to_have_count(1)
    expect(conversations(page)).to_have_count(20)
    expect(more).to_be_visible()


def test_race_b_late_message_list_keeps_streamed_messages(page: Page, live_server):
    """10.2 (나): 폴링이 메시지 목록을 다시 읽는 중에 `done`이 두 메시지를 붙이면, 늦게 온 전체
    목록이 와도 붙인 메시지가 남는다."""
    cid = _seed_conversation(live_server, "늦은 목록 대화", "처음 질문", "처음 답")
    live_server.fake_llm.queue(LlmResponse(text="새로 온 답"))
    stale: list = []
    hold = {"on": False}

    def handler(route) -> None:
        if hold["on"] and route.request.method == "GET":
            hold["on"] = False
            stale.append((route, route.fetch()))
        else:
            route.continue_()

    page.route(re.compile(rf"/v1/conversations/{cid}/messages(\?.*)?$"), handler)
    feed, reqs, _ = _start(page, live_server)
    select_conversation(page, cid)
    expect(messages(page)).to_have_count(2)

    hold["on"] = True
    _new_reminder_poll(page, feed, reqs, cid=cid)
    wait_until(lambda: len(stale) == 1, page, what="메시지 목록(붙잡음)")
    input_box(page).fill("새 질문")
    send_btn(page).click()
    expect(messages(page)).to_have_count(4)

    route, response = stale[0]
    route.fulfill(response=response)
    page.wait_for_timeout(800)
    expect(messages(page)).to_have_count(4)
    expect(messages(page).filter(has_text="새 질문")).to_have_count(1)
    expect(messages(page).filter(has_text="새로 온 답")).to_have_count(1)


def test_race_d_message_reread_after_switch_is_not_drawn(page: Page, live_server):
    """10.2 (라): 열린 대화 비교는 그릴 때 한다. 새 알림이 부른 메시지 목록 응답이 다른 대화로
    옮긴 뒤 오면 그리지 않는다."""
    second = _seed_conversation(live_server, "둘째 대화", "둘째 질문", "둘째 답")
    first = _seed_conversation(live_server, "첫째 대화", "첫째 질문", "첫째 답")
    held: list = []
    hold = {"on": False}

    def handler(route) -> None:
        if hold["on"] and route.request.method == "GET":
            hold["on"] = False
            held.append(route)
        else:
            route.continue_()

    page.route(re.compile(rf"/v1/conversations/{first}/messages(\?.*)?$"), handler)
    feed, reqs, _ = _start(page, live_server)
    select_conversation(page, first)
    expect(messages(page).filter(has_text="첫째 답")).to_have_count(1)

    hold["on"] = True
    _new_reminder_poll(page, feed, reqs, cid=first)
    wait_until(lambda: len(held) == 1, page, what="첫째 대화 메시지 목록(붙잡음)")
    select_conversation(page, second)
    expect(messages(page).filter(has_text="둘째 답")).to_have_count(1)

    held[0].continue_()
    page.wait_for_timeout(800)
    expect(messages(page)).to_have_count(2)
    expect(messages(page).filter(has_text="둘째 답")).to_have_count(1)
    expect(messages(page).filter(has_text="첫째 답")).to_have_count(0)


def test_spec_7_4_4_open_conversation_shows_real_notice_after_new_reminder(page: Page, live_server):
    """7.4-4·`AC21-8` 대화 몫(정해진 회차): 실제 확인 작업이 열린 대화에 남긴 "알림: {제목}"이
    다음 폴링 뒤 메시지 목록에 보인다(새로 고침 없이)."""
    cid = _seed_conversation(live_server, "알림 대화", "질문", "답")
    seed_reminder(live_server, "물 마시기", "2026-12-12T12:01:00+09:00")
    feed_reqs = _start_real(page, live_server)
    select_conversation(page, cid)
    expect(messages(page)).to_have_count(2)
    live_server.clock.set(datetime(2026, 12, 12, 3, 1, 5, tzinfo=UTC))
    assert send_due(live_server).sent == 1
    next_poll(page, feed_reqs)
    notice = page.locator("#message-list li.message.notice").filter(has_text="알림: 물 마시기")
    expect(notice).to_have_count(1)
    expect(upcoming_rows(page)).to_have_count(0)


def _start_real(page: Page, live_server) -> ReminderRequests:
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    return reqs
