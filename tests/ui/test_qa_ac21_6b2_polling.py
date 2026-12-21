"""QA 인수 테스트: KAN-48 PR 6b-2 리마인더 폴링, 새 알림, 배지 (`AC21-8`, `AC6-1`).

기준: spec `docs/specs/KAN-48/spec.md` 3.6(배지 `#records-badge`, 숫자만, `.sr-only` "새 알림 n개",
탭 이름은 "알림과 기록"으로 시작), 7.3 최근 알림(W-17, 리드 결정 2026-12-15: 새것을 위에 붙이고
최대 20개, 시간이 지났다고 빼지 않음), 7.4(10초, 응답 뒤 `setTimeout`, 첫 읽기는 `since` 없이,
`since` = 받아들인 응답의 `now` − 60초, 새 알림 = 모르는 `todo_id`+`fired_at`, `reminderSeq`,
숨으면 멈추고 보이면 바로 읽음, 사용자 바꾸면 다시 시작), 9장 표시 규칙(배지, `.is-new`), 13장
(메모리에만, 새로 고치면 사라짐, W-16), 기획서 `AC21-8`("30초 안에 대화와 알림 표시"), `AC6-1`.
`GET /v1/reminders` 모양은 KAN-47 spec 5.3(`since`의 날것 `+`는 400).

선택자는 PR #49 "QA용 선택자" 표만 쓴다. 폴링 회차는 Dev 하네스(`pause_page_clock`,
`next_poll`)로 돌리고, 응답은 실제 서버 또는 `route.fulfill`로 준다. 애플리케이션 코드와 Dev 화면
테스트는 읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import re
import time
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    USER_ID,
    api_create_conversation,
    id_dialog,
    open_with_stored_id,
    show_view,
)
from tests.ui.kan48_6b_helpers import (
    REMINDERS_PATH,
    ReminderRequests,
    next_poll,
    open_records,
    pause_page_clock,
    seed_reminder,
    send_due,
    set_visibility,
    since_of,
    wait_settled,
)
from tests.ui.qa_kan42_helpers import change_user, wait_until
from tests.ui.qa_kan48_6b2_helpers import (
    LABEL_LATE,
    LABEL_MISSED,
    LABEL_SENT,
    TAB_RECORDS,
    TEXT_NEW,
    ReminderFeed,
    badge,
    badge_label,
    badge_sr,
    body,
    ids_of,
    item,
    minus_60,
    parse_since,
    recent_new_rows,
    recent_rows,
    records_tab,
    upcoming_item,
    upcoming_rows,
)

pytestmark = pytest.mark.ui

NOW0 = "2026-12-12T03:00:01Z"


def _open(
    page: Page, live_server, first: dict | None = None
) -> tuple[ReminderFeed | None, ReminderRequests]:
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    feed = ReminderFeed(page, first) if first is not None else None
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    return feed, reqs


def _poll(page: Page, reqs: ReminderRequests, feed: ReminderFeed, payload: dict) -> str:
    feed.body = payload
    return next_poll(page, reqs)


def _expect_badge(page: Page, n: int) -> None:
    expect(badge(page)).to_be_visible()
    expect(badge(page)).to_have_text(str(n))
    expect(badge(page)).to_have_attribute("aria-hidden", "true")
    expect(badge_sr(page)).to_contain_text(badge_label(n))
    expect(records_tab(page)).to_have_accessible_name(
        re.compile(rf"^{TAB_RECORDS}.*{badge_label(n)}")
    )


def _expect_no_badge(page: Page) -> None:
    expect(badge(page)).to_be_hidden()
    expect(records_tab(page)).to_have_accessible_name(re.compile(rf"^{TAB_RECORDS}"))
    expect(records_tab(page)).not_to_have_accessible_name(re.compile(r"새 알림 [1-9]"))


def _reminder_responses(page: Page) -> list:
    out: list = []
    page.on("response", lambda r: out.append(r) if REMINDERS_PATH.search(r.url) else None)
    return out


# ---- 7.4 since와 간격 ----


def test_spec_7_4_first_read_without_since_then_accepted_now_minus_60s_url_encoded(
    page: Page, live_server
):
    """7.4: 첫 읽기는 `since` 없이. 다음부터 `since` = 앞서 받아들인 응답의 `now` − 60초. KAN-47
    5.3: 날것 `+`는 400이므로 서버가 200으로 받아야 한다(인코딩)."""
    seed_reminder(live_server, "보고서", "2026-12-13T09:00:00+09:00")
    responses = _reminder_responses(page)
    _, reqs = _open(page, live_server)
    assert since_of(reqs.urls[0]) is None, reqs.urls[0]

    for _ in range(2):
        live_server.clock.advance(seconds=7)
        before = len(reqs.urls)
        url = next_poll(page, reqs)
        wait_until(lambda n=before: len(responses) > n, page, what="폴링 응답")
        prev_now = responses[before - 1].json()["now"]
        since = since_of(url)
        assert since is not None, url
        query = url.split("?", 1)[1]
        assert "+" not in query, url
        assert parse_since(since) == minus_60(prev_now), (since, prev_now)
        assert responses[before].status == 200, (url, responses[before].status)


# I-54: 문서만 바뀐 PR #74·#77에서 두 번 흔들림("셋째 요청(붙잡음)이 시간 안에 채워지지 않았다").
# 건너뛰지 않고 표시만 한다. 원인은 KAN-69에서 고친 뒤 표시를 뗀다.
@pytest.mark.flaky
def test_spec_7_4_next_poll_10s_after_response_and_never_overlaps(page: Page, live_server):
    """7.4: 간격 10초, 응답을 받은 뒤 다음 `setTimeout`(요청이 겹치지 않음)."""
    feed, _ = _open(page, live_server, body(NOW0))
    assert len(feed.requests) == 1

    page.clock.run_for(9_000)
    page.wait_for_timeout(300)
    assert len(feed.requests) == 1, "10초 전에 다음 요청"
    page.clock.run_for(1_000)
    wait_until(lambda: len(feed.requests) == 2, page, what="10초 뒤 둘째 요청")

    feed.hold_next()
    page.clock.run_for(10_000)
    wait_until(lambda: len(feed.held) == 1, page, what="셋째 요청(붙잡음)")
    page.clock.run_for(35_000)
    page.wait_for_timeout(300)
    assert len(feed.requests) == 3, "응답 전에 다음 요청이 나감(겹침)"

    feed.release(0, body("2026-12-12T03:01:00Z"))
    page.wait_for_timeout(300)
    page.clock.run_for(9_000)
    page.wait_for_timeout(300)
    assert len(feed.requests) == 3, "응답 뒤 10초 전에 다음 요청"
    page.clock.run_for(1_000)
    wait_until(lambda: len(feed.requests) == 4, page, what="응답 10초 뒤 넷째 요청")


# ---- 7.4 새 알림 ----


def test_spec_7_4_first_read_fired_is_drawn_but_not_new(page: Page, live_server):
    """7.4: 첫 읽기의 `fired`는 "새 알림"으로 치지 않는다. 최근 알림은 그린다."""
    first = body(
        NOW0,
        upcoming=[upcoming_item("u1", "다가올 일")],
        fired=[
            item("f1", "늦게 보낸 일", fired_at="2026-12-12T02:50:00Z", late=True),
            item("f2", "보낸 일", fired_at="2026-12-12T02:40:00Z"),
            item("f3", "놓친 일", fired_at="2026-12-12T02:30:00Z", state="MISSED"),
        ],
    )
    _open(page, live_server, first)
    _expect_no_badge(page)
    open_records(page)
    expect(recent_rows(page)).to_have_count(3)
    assert ids_of(recent_rows(page)) == ["f1", "f2", "f3"]
    expect(recent_new_rows(page)).to_have_count(0)
    expect(page.locator("#recent-reminders .reminder-new")).to_have_count(0)
    labels = [LABEL_LATE, LABEL_SENT, LABEL_MISSED]
    for i, label in enumerate(labels):
        expect(recent_rows(page).nth(i).locator(".reminder-state")).to_have_text(label)
    expect(upcoming_rows(page)).to_have_count(1)


def test_spec_7_4_new_is_unknown_todo_id_and_fired_at_and_never_counted_twice(
    page: Page, live_server
):
    """7.4: 새 알림 = 화면이 모르는 것(`todo_id`와 `fired_at`으로 구분). `since` 창이 겹쳐 같은
    알림이 다시 와도 두 번 세지 않는다. 같은 할 일이 다른 `fired_at`으로 오면 새것(Dev 질문 3)."""
    a = item("a", "앞서 본 알림", fired_at="2026-12-12T02:59:30Z")
    feed, reqs = _open(page, live_server, body(NOW0, fired=[a]))
    _expect_no_badge(page)

    n1 = item("n", "반복 알림", fired_at="2026-12-12T03:00:20Z")
    _poll(page, reqs, feed, body("2026-12-12T03:00:30Z", fired=[n1, a]))
    _expect_badge(page, 1)
    _poll(page, reqs, feed, body("2026-12-12T03:00:40Z", fired=[n1, a]))
    _poll(page, reqs, feed, body("2026-12-12T03:00:50Z", fired=[n1]))
    _expect_badge(page, 1)

    n2 = item("n", "반복 알림", fired_at="2026-12-12T03:00:55Z")
    _poll(page, reqs, feed, body("2026-12-12T03:01:00Z", fired=[n2, n1]))
    _expect_badge(page, 2)

    open_records(page)
    assert ids_of(recent_rows(page)) == ["n", "n", "a"]
    expect(recent_new_rows(page)).to_have_count(2)
    assert ids_of(recent_new_rows(page)) == ["n", "n"]


def test_spec_3_6_badge_counts_new_in_other_views_with_sr_label_and_tab_name(
    page: Page, live_server
):
    """3.6·7.4-2: 지금 보기가 "알림과 기록"이 아니면 배지 수를 늘린다. 글자는 숫자만
    (`aria-hidden`), `.sr-only` "새 알림 n개", 탭 이름은 "알림과 기록"으로 시작."""
    feed, reqs = _open(page, live_server, body(NOW0))
    _expect_no_badge(page)
    fired = [
        item("b2", "둘째 새 알림", fired_at="2026-12-12T03:00:20Z"),
        item("b1", "첫째 새 알림", fired_at="2026-12-12T03:00:10Z"),
    ]
    _poll(page, reqs, feed, body("2026-12-12T03:00:30Z", fired=fired))
    _expect_badge(page, 2)

    show_view(page, "할 일")
    fired = [item("b3", "셋째 새 알림", fired_at="2026-12-12T03:00:35Z"), *fired]
    _poll(page, reqs, feed, body("2026-12-12T03:00:40Z", fired=fired))
    _expect_badge(page, 3)


def test_w16_badge_zero_on_enter_highlight_cleared_on_leave_and_gone_after_reload(
    page: Page, live_server
):
    """7.4·9장·W-16: 들어가면 배지 0, `.is-new`와 "새 알림" 글자는 떠날 때 지움. 보기 안에서
    온 새 알림은 배지를 늘리지 않는다. 새로 고치면 둘 다 사라짐(13장)."""
    feed, reqs = _open(page, live_server, body(NOW0))
    first_two = [
        item("c2", "둘째", fired_at="2026-12-12T03:00:20Z"),
        item("c1", "첫째", fired_at="2026-12-12T03:00:10Z"),
    ]
    _poll(page, reqs, feed, body("2026-12-12T03:00:30Z", fired=first_two))
    _expect_badge(page, 2)

    open_records(page)
    _expect_no_badge(page)
    expect(recent_new_rows(page)).to_have_count(2)
    for i in range(2):
        expect(recent_new_rows(page).nth(i).locator(".reminder-new")).to_have_text(TEXT_NEW)

    third = item("c3", "셋째", fired_at="2026-12-12T03:00:35Z")
    _poll(page, reqs, feed, body("2026-12-12T03:00:40Z", fired=[third, *first_two]))
    _expect_no_badge(page)
    expect(recent_new_rows(page)).to_have_count(3)
    assert ids_of(recent_new_rows(page)) == ["c3", "c2", "c1"]

    show_view(page, "대화")
    _expect_no_badge(page)
    expect(page.locator("#recent-reminders .is-new")).to_have_count(0)
    expect(page.locator("#recent-reminders .reminder-new")).to_have_count(0)
    open_records(page)
    expect(recent_rows(page)).to_have_count(3)
    expect(recent_new_rows(page)).to_have_count(0)

    page.reload()
    expect(page.locator("#user-id-label")).to_contain_text(USER_ID)
    wait_until(lambda: len(feed.requests) >= 4, page, what="새로 고친 뒤 첫 읽기")
    page.wait_for_timeout(300)
    _expect_no_badge(page)
    open_records(page)
    expect(recent_rows(page)).to_have_count(3)
    expect(recent_new_rows(page)).to_have_count(0)


def test_w17_recent_list_new_on_top_keeps_at_most_20_and_never_drops_by_age(
    page: Page, live_server
):
    """7.3 W-17(리드 결정): 새 알림을 목록 위에 붙이고 최대 20개만 두며, 시간이 지났다고 줄을
    빼지 않는다(서버의 24시간 창은 서버가 보내는 것에만)."""
    old = [
        item(f"o{i:02d}", f"지난 알림 {i:02d}", fired_at=f"2026-12-12T02:{59 - i:02d}:00Z")
        for i in range(20)
    ]
    feed, reqs = _open(page, live_server, body(NOW0, fired=old))
    open_records(page)
    expect(recent_rows(page)).to_have_count(20)

    new = [
        item("n2", "새 알림 둘", fired_at="2026-12-12T03:00:20Z"),
        item("n1", "새 알림 하나", fired_at="2026-12-12T03:00:10Z"),
    ]
    _poll(page, reqs, feed, body("2026-12-12T03:00:30Z", fired=new))
    expect(recent_rows(page)).to_have_count(20)
    want = ["n2", "n1"] + [f"o{i:02d}" for i in range(18)]
    assert ids_of(recent_rows(page)) == want
    expect(recent_new_rows(page)).to_have_count(2)

    _poll(page, reqs, feed, body("2026-12-14T09:00:00Z", fired=[]))
    page.wait_for_timeout(300)
    assert ids_of(recent_rows(page)) == want


# ---- 7.4 W-15 숨음·보임, 사용자 바꾸기 ----


def test_w15_hidden_tab_stops_polling_and_visible_reads_at_once_then_continues(
    page: Page, live_server
):
    """7.4 W-15: 브라우저 탭이 숨으면 멈추고, 다시 보이면 바로 한 번 읽고(앞서 받아들인 `now`로
    `since`) 이어 간다."""
    feed, _ = _open(page, live_server, body(NOW0))
    set_visibility(page, "hidden")
    page.clock.run_for(40_000)
    page.wait_for_timeout(300)
    assert len(feed.requests) == 1, "숨은 동안 폴링이 돌았다"

    feed.body = body("2026-12-12T03:00:50Z")
    set_visibility(page, "visible")
    wait_until(lambda: len(feed.requests) == 2, page, what="보이자마자 읽기")
    since = since_of(feed.requests[1][0])
    assert since is not None and parse_since(since) == minus_60(NOW0), since
    page.wait_for_timeout(200)

    page.clock.run_for(9_000)
    page.wait_for_timeout(300)
    assert len(feed.requests) == 2, "보인 뒤 읽기와 겹치는 요청"
    page.clock.run_for(1_000)
    wait_until(lambda: len(feed.requests) == 3, page, what="이어 가는 폴링")


def test_spec_7_4_user_switch_restarts_for_new_user_and_drops_old_users_late_response(
    page: Page, live_server
):
    """7.4: 사용자를 바꾸면 멈췄다가 새 사용자로 다시 시작(첫 읽기는 `since` 없이), 10.1 사용자
    바꾸기는 전부 처음부터. 이전 사용자의 늦은 폴링 응답은 그리지 않는다(`reminderSeq`)."""
    feed, reqs = _open(page, live_server, body(NOW0))
    _poll(page, reqs, feed, body("2026-12-12T03:00:30Z", fired=[item("a1", "앨리스 알림")]))
    _expect_badge(page, 1)

    feed.hold_next()
    page.clock.run_for(10_000)
    wait_until(lambda: len(feed.held) == 1, page, what="앨리스 폴링(붙잡음)")
    assert feed.requests[-1][1] == USER_ID
    held_at = len(feed.requests)

    feed.body = body("2026-12-12T03:01:00Z")
    change_user(page, "bob")
    wait_until(lambda: len(feed.requests) > held_at, page, what="밥의 첫 읽기")
    url, user = feed.requests[held_at]
    assert user == "bob"
    assert since_of(url) is None, url

    late = item("x1", "앨리스의 늦은 알림", fired_at="2026-12-12T03:00:55Z")
    feed.release(0, body("2026-12-12T03:01:00Z", fired=[late]))
    page.wait_for_timeout(500)
    _expect_no_badge(page)
    open_records(page)
    expect(recent_rows(page)).to_have_count(0)

    for _ in range(2):
        page.clock.run_for(10_000)
        page.wait_for_timeout(300)
    assert len(feed.requests) > held_at + 1
    assert all(u == "bob" for _, u in feed.requests[held_at:]), feed.requests[held_at:]
    assert all(since_of(r) is not None for r, _ in feed.requests[held_at + 1 :])


# ---- AC6-1 ----


def test_ac6_1_no_reminder_request_before_user_id(page: Page, live_server):
    """`AC6-1`·7.4: 사용자 ID가 정해진 뒤 시작. 첫 방문에는 ID 전에 `GET /v1/reminders`가 없다."""
    urls: list[str] = []
    page.on("request", lambda r: urls.append(r.url) if REMINDERS_PATH.search(r.url) else None)
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()
    page.wait_for_timeout(1_000)
    assert urls == []
    page.get_by_label("사용자 ID", exact=True).fill(USER_ID)
    page.get_by_role("button", name="시작하기", exact=True).click()
    wait_until(lambda: len(urls) >= 1, page, what="ID 뒤 첫 읽기")
    assert since_of(urls[0]) is None, urls[0]


# ---- AC21-8 30초 안 ----


def test_ac21_8_real_reminder_becomes_new_after_next_poll(page: Page, live_server):
    """`AC21-8`(정해진 회차): 확인 작업이 보낸 알림은 다음 폴링에서 새 알림이 되어 배지와 최근
    알림 "보냄", `.is-new`로 보인다."""
    todo_id = seed_reminder(live_server, "회의 준비", "2026-12-12T12:01:00+09:00")
    _, reqs = _open(page, live_server)
    _expect_no_badge(page)
    live_server.clock.set(datetime(2026, 12, 12, 3, 1, 5, tzinfo=UTC))
    send_due(live_server)
    next_poll(page, reqs)
    _expect_badge(page, 1)
    open_records(page)
    expect(upcoming_rows(page)).to_have_count(0)
    row = recent_new_rows(page)
    expect(row).to_have_count(1)
    expect(row).to_have_attribute("data-todo-id", todo_id)
    expect(row).to_contain_text("회의 준비")
    expect(row.locator(".reminder-state")).to_have_text(LABEL_SENT)
    expect(row.locator(".reminder-new")).to_have_text(TEXT_NEW)


def test_ac21_8_new_reminder_shows_in_open_conversation_and_badge_within_30s(
    page: Page, live_server
):
    """`AC21-8`·POL-54: 화면이 열려 있을 때 새 알림 메시지가 오면 30초 안에 열린 대화("알림:
    {제목}")와 알림 표시(배지, 최근 알림 `.is-new`)에 나타난다. 실제 시간으로 기다린다(SQ-7)."""
    cid = api_create_conversation(live_server.url, "알림 받을 대화")
    live_server.clock.advance(seconds=1)
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        todo = container.todo_service.add(
            uow,
            USER_ID,
            "약 먹기",
            None,
            remind_at="2026-12-12T12:02:00+09:00",
            reminder_conversation_id=cid,
        )
        uow.commit()
    urls: list[str] = []
    page.on("request", lambda r: urls.append(r.url) if REMINDERS_PATH.search(r.url) else None)
    open_with_stored_id(page, live_server.url)
    row = page.locator(f'#conversation-list li.conversation[data-id="{cid}"]')
    row.click()
    expect(row).to_have_attribute("aria-current", "true")
    wait_until(lambda: len(urls) >= 1, page, what="첫 읽기")
    page.wait_for_timeout(500)

    live_server.clock.set(datetime(2026, 12, 12, 3, 2, 5, tzinfo=UTC))
    assert send_due(live_server).sent == 1
    started = time.monotonic()
    notice = page.locator("#message-list li.message.notice").filter(has_text="알림: 약 먹기")
    expect(notice).to_have_count(1, timeout=30_000)
    expect(badge(page)).to_have_text("1", timeout=30_000)
    elapsed = time.monotonic() - started
    assert elapsed <= 30, elapsed

    open_records(page)
    new_row = recent_new_rows(page)
    expect(new_row).to_have_count(1)
    expect(new_row).to_have_attribute("data-todo-id", todo.id)
