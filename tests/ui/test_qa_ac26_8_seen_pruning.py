"""QA 인수 테스트: KAN-55 후속 본 알림 모음 정리 (KAN-54 PR 11b).

AC: `AC26-8`. 기획서 "Given 화면을 오래 열어 둠, When 본 알림이 쌓이면, Then 본 알림 모음은 더 다시
오지 않을 오래된 것을 지워 끝없이 늘지 않고, 같은 알림을 새것으로 다시 세지 않는다(KAN-48 6b-2 리뷰
R-2)."

기준: KAN-55 spec 6.2(동작 1~5: 받아들인 응답마다 새 알림을 다 센 **뒤에**
`firedMs < Date.parse(data.now) − 120000`인 항목을 지움, 지운 항목이 다시 오면 새것, 정리는 개수를
다시 세지 않음), 6.4 (다)·(라). 폴링 규칙은 KAN-48 spec 7.4(첫 읽기는 새것으로 안 셈, `since` =
받아들인 응답의 `now` − 60초, 탭이 다시 보이면 바로 읽기 W-15, 차례 검사로 버린 응답), 10.1
(할 일 고치기 → 다가오는 알림 다시 읽기, W-7).

모음 크기는 화면 밖에서 보이지 않으므로(spec 6.2 "화면에 시험용 고리를 두지 않는다") 배지 수로
"다시 세지 않음"과 "지운 것은 다시 오면 새것"을 본다. 폴링 회차는 하네스
`tests/ui/kan48_6b_helpers.py`(`pause_page_clock`, `next_poll`), 가짜 응답은 QA 도우미
`ReminderFeed`(KAN-48 6b-2 QA). 애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다. CI `ui`로
판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import open_with_stored_id, show_view
from tests.ui.kan48_6b_helpers import (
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
from tests.ui.qa_kan42_helpers import wait_until
from tests.ui.qa_kan48_6b2_helpers import (
    ReminderFeed,
    badge,
    body,
    ids_of,
    item,
    minus_60,
    parse_since,
    recent_new_rows,
    recent_rows,
)
from tests.ui.qa_kan48_6b_helpers import add_todo, todo_row

pytestmark = pytest.mark.ui

NOW0 = "2026-12-12T03:00:01Z"


def _open_fake(page: Page, live_server, first: dict) -> tuple[ReminderFeed, ReminderRequests]:
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    feed = ReminderFeed(page, first)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    return feed, reqs


def _poll(page: Page, reqs: ReminderRequests, feed: ReminderFeed, payload: dict) -> str:
    feed.body = payload
    return next_poll(page, reqs)


def _expect_badge(page: Page, n: int) -> None:
    expect(badge(page)).to_be_visible()
    expect(badge(page)).to_have_text(str(n))


def test_ac26_8_long_session_with_real_server_counts_each_reminder_once(page: Page, live_server):
    """6.2 테스트 표 3행(QA판): 실제 서버로 알림 셋을 시간차로 보내고 서버 시계를 폴링마다 10초씩
    옮기며 40회 돈다. 각 알림은 `since` 창이 겹쳐 여러 번 다시 오고, 창을 벗어난 뒤 화면이 지운다.
    배지 = 3(같은 알림을 두 번 세지 않음), 최근 알림 3줄(서로 다른 할 일)."""
    a = seed_reminder(live_server, "첫째 알림", "2026-12-12T12:01:00+09:00")
    b = seed_reminder(live_server, "둘째 알림", "2026-12-12T12:03:00+09:00")
    c = seed_reminder(live_server, "셋째 알림", "2026-12-12T12:05:00+09:00")
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    expect(badge(page)).to_be_hidden()

    fired = 0
    for _ in range(40):
        live_server.clock.advance(seconds=10)
        fired += send_due(live_server).sent
        next_poll(page, reqs)
    assert fired == 3
    _expect_badge(page, 3)

    open_records(page)
    expect(recent_rows(page)).to_have_count(3)
    assert sorted(ids_of(recent_rows(page))) == sorted([a, b, c])
    expect(recent_new_rows(page)).to_have_count(3)


def test_ac26_8_boundary_keep_120s_and_pruned_item_counts_again(page: Page, live_server):
    """6.2-2·3·5: 응답의 `now`(서버 시각, 브라우저 시계 아님) − 120000ms보다 **작은** 것만 지운다.
    `now − 120000`과 같은 것과 미래 시각은 남는다. 지운 항목이 다시 오면 새것으로 센다. 정리는
    배지를 줄이지 않는다."""
    feed, reqs = _open_fake(page, live_server, body(NOW0))
    kept = item("k", "경계 같음", fired_at="2026-12-12T03:00:10.000Z")
    dropped = item("d", "경계 1ms 앞", fired_at="2026-12-12T03:00:09.999Z")
    future = item("f", "미래 시각", fired_at="2026-12-12T03:05:00.000Z")

    _poll(page, reqs, feed, body("2026-12-12T03:00:30.000Z", fired=[kept, dropped, future]))
    _expect_badge(page, 3)

    # now − 120000 = 03:00:10.000: d만 지워진다. 배지는 그대로(정리는 다시 세지 않음).
    _poll(page, reqs, feed, body("2026-12-12T03:02:10.000Z"))
    _expect_badge(page, 3)

    # 셋이 다시 오면(이론상 없음, 6.2-3) 지운 d만 새것.
    _poll(page, reqs, feed, body("2026-12-12T03:02:20.000Z", fired=[kept, dropped, future]))
    _expect_badge(page, 4)
    page.wait_for_timeout(300)
    _expect_badge(page, 4)


def test_ac26_8_prune_runs_after_counting_after_hidden_tab(page: Page, live_server):
    """6.2-2 "새 알림 표시를 다 계산한 **뒤에**": 탭이 오래 숨었다 보이면(W-15) `since`는 앞서
    받아들인 `now` − 60초라 서버는 이미 본 알림을 다시 준다. 그 알림이 이번 `now` 기준 120초보다
    오래됐어도 먼저 센 뒤 지우므로 새것이 아니다."""
    feed, reqs = _open_fake(page, live_server, body(NOW0))
    seen = item("p", "본 알림", fired_at="2026-12-12T03:00:20Z")
    _poll(page, reqs, feed, body("2026-12-12T03:00:30Z", fired=[seen]))
    _expect_badge(page, 1)

    set_visibility(page, "hidden")
    feed.body = body("2026-12-12T03:06:00Z", fired=[seen])  # since 02:59:30 뒤라 서버가 다시 줌
    set_visibility(page, "visible")
    wait_until(lambda: len(feed.requests) == 3, page, what="보이자마자 읽기")
    since = since_of(feed.requests[2][0])
    assert since is not None and parse_since(since) == minus_60("2026-12-12T03:00:30Z"), since
    wait_settled(page, reqs, 3)
    _expect_badge(page, 1)

    # 그 뒤로는 서버가 주지 않는다(since 03:05:00). 배지 그대로.
    _poll(page, reqs, feed, body("2026-12-12T03:06:10Z"))
    _expect_badge(page, 1)


def test_ac26_8_dropped_out_of_order_response_is_not_used_for_pruning(page: Page, live_server):
    """6.4 (다): 차례 검사(KAN-48 10.2 (가))로 버린 늦은 응답은 정리에도 쓰지 않는다. 버린 응답의
    `now`가 한 시간 뒤여도 본 알림을 지우지 않아, 다음 폴링에 그 알림이 다시 와도 새것이 아니다."""
    todo_id = add_todo(live_server, "고쳐서 다시 읽게 할 일")
    feed, reqs = _open_fake(page, live_server, body(NOW0))
    seen = item("s", "본 알림", fired_at="2026-12-12T03:00:20Z")
    _poll(page, reqs, feed, body("2026-12-12T03:00:30Z", fired=[seen]))
    _expect_badge(page, 1)
    show_view(page, "할 일")

    feed.hold_next()
    page.clock.run_for(10_000)
    wait_until(lambda: len(feed.held) == 1, page, what="폴링(붙잡음)")

    feed.body = body("2026-12-12T03:00:50Z", fired=[seen])
    row = todo_row(page, todo_id)
    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("고친 제목")
    row.locator('button[data-action="save"]').click()
    wait_until(lambda: len(feed.requests) == 4, page, what="W-7 다시 읽기")
    page.wait_for_timeout(500)

    feed.release(0, body("2026-12-12T04:00:00Z"))  # 버려질 늦은 응답
    page.wait_for_timeout(800)
    _expect_badge(page, 1)

    _poll(page, reqs, feed, body("2026-12-12T03:01:00Z", fired=[seen]))
    _expect_badge(page, 1)
