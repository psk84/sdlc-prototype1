"""QA 인수 테스트: KAN-56 PR 12a 통화 창의 응답 순서 경합 (spec 9.6 (가)~(라), I-21·I-30).

기준: spec `docs/specs/KAN-56/spec.md` 9.6 표, 9.4 상태 순위
(`DIALING` < `IN_PROGRESS` < `TAKEN_OVER` < `ENDED`), 9.5(사용자 바꿈 → 창 닫고 폴링
멈춤, 새 사용자로 진행 중 통화 찾기), 8장(응답 뒤 다음 타이머).
Dev 해석 ②(PR #71 "기록할 것"): 폴링 응답은 요청 순번으로 마지막 것만 쓰고, 끊기·
내가 받기 응답은 상태 순위로 막는다. QA는 spec 문장을 기대값으로 삼고 그 해석이
문장을 채우는지 본다.

응답은 `page.route`로 붙잡았다가 실제 서버로 보내거나(`release(i)`) 그때의 낡은 몸통을
준다(`release(i, 몸통)`). 선택자는 spec 9.7 표와 PR #71 "QA용 선택자"만 쓴다.
애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.kan48_6b_helpers import pause_page_clock
from tests.ui.qa_kan42_helpers import change_user
from tests.ui.qa_kan56_12a_helpers import (
    CALL_POLL_MS,
    HANGUP_URL,
    LIST_URL,
    SPEAKERS,
    STATUS_TEXTS,
    TAKEOVER_URL,
    TEXT_TAKEOVER_LINE,
    CallFeed,
    Gate,
    Traffic,
    after_seq,
    api_call,
    call_path,
    close,
    detail,
    ended_text,
    hangup,
    line,
    lines,
    list_item,
    opening,
    panel,
    pump_until,
    run_calls,
    screen_lines,
    settle,
    start_call,
    status,
    takeover,
    title_text,
    wait_until,
)

pytestmark = pytest.mark.ui


def _open_call(page: Page, live_server, user: str = "alice") -> tuple[Traffic, CallFeed, str]:
    """API로 건 통화가 있는 상태로 화면을 열고 첫 줄까지 기다린다."""
    _, call_id = start_call(live_server, user)
    pause_page_clock(page)
    traffic = Traffic(page)
    feed = CallFeed(page)
    open_with_stored_id(page, live_server.url, user)
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: lines(page).count() >= 1, "첫 줄")
    settle(page, traffic)
    return traffic, feed, call_id


def _server_lines(live_server, call_id: str, user: str = "alice") -> list[tuple]:
    body = api_call(live_server, call_id, user)
    return [(x["seq"], x["speaker"], SPEAKERS[x["speaker"]], x["text"]) for x in body["lines"]]


def _no_duplicate_seq(page: Page) -> None:
    seqs = [s for s, *_ in screen_lines(page)]
    assert len(seqs) == len(set(seqs)), seqs
    assert seqs == sorted(seqs), seqs


# ---- (가) 늦게 온 응답 ----


def test_race_ga_older_poll_answered_after_newer_is_dropped(page: Page, live_server_calling):
    """(가): 폴링 A가 나간 사이 "내가 받기" → 응답 뒤 바로 폴링 B. B(받은 상태·SYSTEM 줄)가
    먼저 오고
    A(그때의 낡은 몸통: `IN_PROGRESS`, 새 줄 없음, `last_seq` 1)가 뒤에 온다 → 마지막 요청의 응답만
    쓴다: 상태 "사용자가 받음", 줄은 서버와 같고 두 번 그리지 않으며, 다음 폴링의 `after_seq`는 B의
    마지막 줄 번호(낡은 A의 `last_seq`로 되돌아가지 않음)."""
    traffic, feed, call_id = _open_call(page, live_server_calling)
    stale = detail(call_id, "IN_PROGRESS", [], last_seq=1)

    feed.hold_next()
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(feed.held) == 1, page, what="폴링 A 붙잡음")

    n = len(feed.requests)
    takeover(page).click()
    expect(status(page)).to_have_text(STATUS_TEXTS["TAKEN_OVER"])
    wait_until(lambda: len(feed.requests) >= n + 1, page, what="받기 뒤 폴링 B")
    settle(page, traffic, outstanding=1)
    expect(lines(page).last.locator(".call-text")).to_have_text(TEXT_TAKEOVER_LINE)

    feed.release(0, stale)
    settle(page, traffic)
    page.wait_for_timeout(300)
    expect(status(page)).to_have_text(STATUS_TEXTS["TAKEN_OVER"])
    expect(takeover(page)).to_be_hidden()
    assert screen_lines(page) == _server_lines(live_server_calling, call_id)
    _no_duplicate_seq(page)

    last = max(s for s, *_ in screen_lines(page))
    m = len(feed.requests)
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(feed.requests) == m + 1, page, what="다음 폴링")
    assert after_seq(feed.requests[m][0]) == last, (feed.requests[m], last)


def test_race_ga_lines_merged_by_seq_never_drawn_twice(page: Page, live_server_calling):
    """(가) 둘째 문장: 줄은 `seq`로 합친다. 앞서 그린 줄이 다시 와도(겹친 응답) 두 번 그리지 않고,
    새 줄만 붙는다."""
    traffic, feed, call_id = _open_call(page, live_server_calling)
    first = screen_lines(page)
    assert [s for s, *_ in first] == [1], first
    again = detail(
        call_id,
        "IN_PROGRESS",
        [line(1, "AI", opening()), line(2, "AI", "QA 겹친 응답의 둘째 줄")],
    )
    feed.fulfill_next(again)
    feed.fulfill_next(again)
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    got = screen_lines(page)
    assert [(s, sp) for s, sp, *_ in got] == [(1, "AI"), (2, "AI")], got
    assert got[1][3] == "QA 겹친 응답의 둘째 줄"


# ---- (나) 상태가 뒤로 감 ----


def test_race_na_poll_sent_before_hangup_arrives_after_it(page: Page, live_server_calling):
    """(나) 상황 그대로: 끊기 응답(`ENDED`) 뒤에 그 전에 보낸 폴링 응답(`IN_PROGRESS`)이 온다 →
    상태를
    바꾸지 않는다. 끝남·닫기 그대로, 줄은 두 번 그리지 않고, 폴링도 다시 시작하지 않는다."""
    traffic, feed, call_id = _open_call(page, live_server_calling)
    run_calls(live_server_calling, 4)  # 서버에 3초 AI 줄이 생김(화면은 아직 모름)
    stale = detail(
        call_id,
        "IN_PROGRESS",
        [line(2, "AI", "다름이 아니라, 수리 끝났는지 묻기 때문에 연락드렸어요.")],
        last_seq=2,
    )
    feed.hold_next()
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(feed.held) == 1, page, what="폴링 A 붙잡음")

    n = len(feed.requests)
    hangup(page).click()
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    wait_until(lambda: len(feed.requests) >= n + 1, page, what="끊기 뒤 폴링 B")
    settle(page, traffic, outstanding=1)

    feed.release(0, stale)
    settle(page, traffic)
    page.wait_for_timeout(300)
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    expect(close(page)).to_be_visible()
    expect(hangup(page)).to_be_hidden()
    expect(takeover(page)).to_be_hidden()
    _no_duplicate_seq(page)
    assert screen_lines(page) == _server_lines(live_server_calling, call_id)

    n = len(feed.requests)
    page.clock.run_for(CALL_POLL_MS * 5)
    page.wait_for_timeout(300)
    assert len(feed.requests) == n, feed.requests[n:]


def test_race_na_lower_rank_poll_after_takeover_keeps_taken_over(page: Page, live_server_calling):
    """(나) 규칙 "상태 순위가 내려가는 응답은 상태를 바꾸지 않는다(줄은 합침)": 받은 뒤의 폴링
    응답이
    `IN_PROGRESS`(낮은 순위)로 와도 "사용자가 받음"·내가 받기 숨김 그대로, 새 줄은 붙는다.
    (Dev 해석: 폴링 응답은 순번으로만 거름. 이 응답은 마지막 요청의 것이라 순번으로는 걸러지지
    않는다.)"""
    traffic, feed, call_id = _open_call(page, live_server_calling)
    takeover(page).click()
    expect(status(page)).to_have_text(STATUS_TEXTS["TAKEN_OVER"])
    settle(page, traffic)
    wait_until(
        lambda: any(sp == "SYSTEM" for _, sp, *_ in screen_lines(page)), page, what="SYSTEM 줄"
    )
    shown = screen_lines(page)
    nxt = shown[-1][0] + 1
    lower = detail(
        call_id,
        "IN_PROGRESS",
        [line(nxt, "CALLEE", "QA 낮은 순위 응답의 새 줄")],
        last_seq=nxt,
    )
    feed.fulfill_next(lower)
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    page.wait_for_timeout(300)
    expect(status(page)).to_have_text(STATUS_TEXTS["TAKEN_OVER"])
    expect(takeover(page)).to_be_hidden()
    expect(hangup(page)).to_be_visible()
    got = screen_lines(page)
    assert got[:-1] == shown and got[-1][:2] == (nxt, "CALLEE"), got


def test_race_button_response_lower_than_polled_end_keeps_ended(page: Page, live_server_calling):
    """9.6 (나) 규칙을 버튼 응답에(Dev 해석 ②): "내가 받기" 요청이 걸려 있는 사이 폴링이 끝남
    (`COMPLETED`)을 보였다. 뒤늦게 온 받기 응답(`TAKEN_OVER`, 낮은 순위)은 상태를 바꾸지 않는다."""
    traffic, feed, call_id = _open_call(page, live_server_calling)
    gate = Gate(page, TAKEOVER_URL)
    gate.hold_next()
    takeover(page).click()
    wait_until(lambda: len(gate.held) == 1, page, what="받기 요청 붙잡음")

    run_calls(live_server_calling, 11)  # 서버에서 각본이 끝냄
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))

    feed.hold_next()  # 받기 응답 뒤 폴링이 나가더라도 붙잡아, 그 사이의 화면을 본다
    gate.release(0, list_item(call_id, "TAKEN_OVER", taken_over_at="2026-12-12T03:00:05Z"))
    page.wait_for_timeout(500)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))
    expect(close(page)).to_be_visible()
    expect(hangup(page)).to_be_hidden()
    expect(takeover(page)).to_be_hidden()


# ---- (다) 두 번 누름: test_qa_ac27_12a_call_screen.py의 잠금·409 테스트 ----


def test_race_da_double_hangup_sends_one_request(page: Page, live_server_calling):
    """(다): "끊기"를 빠르게 두 번 → 첫 요청 중 버튼이 막혀 한 번만 간다."""
    traffic, _, _ = _open_call(page, live_server_calling)
    hangup(page).dblclick()
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    page.wait_for_timeout(500)
    assert len(traffic.posts(HANGUP_URL)) == 1, traffic.posts(HANGUP_URL)
    expect(page.locator("#call-notice")).not_to_have_text("이미 끝난 통화예요.")


# ---- (라) 사용자 바꿈 중 응답 ----


def test_race_ra_old_users_poll_after_switch_is_dropped(page: Page, live_server_calling):
    """(라)·9.5: alice의 폴링이 나간 사이 bob으로 바꾼다 → 창 닫고 폴링 멈춤, bob으로 진행 중 찾기.
    뒤늦게 온 alice 응답(새 줄)은 버린다(창은 숨김, 그 줄 없음). 그 뒤 alice 통화는 폴링하지 않는다.
    alice로 돌아오면 alice 통화 창이 다시 열린다."""
    traffic, feed, call_id = _open_call(page, live_server_calling)
    feed.hold_next()
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(feed.held) == 1, page, what="alice 폴링 붙잡음")
    assert feed.requests[-1][1] == "alice"

    mark = traffic.mark()
    change_user(page, "bob")
    wait_until(
        lambda: any(h == "bob" for _, h in traffic.gets(LIST_URL, mark)),
        page,
        what="bob 진행 중 찾기",
    )
    expect(panel(page)).to_be_hidden()
    late = detail(
        call_id,
        "IN_PROGRESS",
        [line(2, "CALLEE", "QA alice의 늦은 줄")],
        last_seq=2,
    )
    feed.release(0, late)
    settle(page, traffic)
    page.wait_for_timeout(300)
    expect(panel(page)).to_be_hidden()
    expect(page.get_by_text("QA alice의 늦은 줄")).to_have_count(0)

    n = len(feed.requests)
    page.clock.run_for(CALL_POLL_MS * 5)
    page.wait_for_timeout(300)
    assert len(feed.requests) == n, feed.requests[n:]

    change_user(page, "alice")
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: lines(page).count() >= 1, "alice 첫 줄")
    settle(page, traffic)
    expect(page.locator("#call-title")).to_have_text(title_text("정비소"))
    expect(page.get_by_text("QA alice의 늦은 줄")).to_have_count(0)
    assert screen_lines(page) == _server_lines(live_server_calling, call_id)


def test_race_ra_switch_to_user_with_own_call_polls_only_that_call(page: Page, live_server_calling):
    """9.5 사용자 바꿈: bob에게도 진행 중 통화(치과)가 있으면 바꾼 뒤 창은 bob 통화를 보이고, 폴링은
    bob 머리글로 bob 통화만 부른다(alice 통화 폴링 없음, alice 줄 없음)."""
    _, bob_call = start_call(
        live_server_calling, "bob", callee_name="치과", purpose="RESERVATION", task="진료 예약"
    )
    traffic, feed, alice_call = _open_call(page, live_server_calling)
    mark = traffic.mark()
    change_user(page, "bob")
    expect(panel(page)).to_be_visible()
    expect(page.locator("#call-title")).to_have_text(title_text("치과"))
    pump_until(page, traffic, lambda: lines(page).count() >= 1, "bob 첫 줄")
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    polls = traffic.polls(mark)
    assert polls, traffic.items[mark:]
    assert all(call_path(bob_call).search(u) and h == "bob" for u, h in polls), polls
    assert not any(call_path(alice_call).search(u) for u, _ in polls), polls
    assert screen_lines(page) == _server_lines(live_server_calling, bob_call, "bob")
