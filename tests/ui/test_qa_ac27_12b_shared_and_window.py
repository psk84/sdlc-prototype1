"""QA 인수 테스트: KAN-56 PR 12b 공용 화면 바뀜(9.9), 통화 끝 → 기록 목록 다시 읽기(9.5),
12a 리뷰 S-1(끝난 통화의 요약 읽기를 끝난 상태 응답이 올 때까지 다음 회차·탭이 보일 때).

기준: spec `docs/specs/KAN-56/spec.md` 9.9(도구 이름 "전화 걸기", 안내 창 "AI가 하는 일" 끝
문단), 9.5 둘째 줄("통화 기록 목록(기록 보기가 열려 있으면)"), 9.4, 8장(2초 폴링, 탭 숨김
멈춤·보이면 바로 한 번), `docs/review/KAN-56/review-12a.md` S-1, KAN-42 spec 3장(활동 기록 줄
`{도구 이름} · {결과 말}`), KAN-54 spec 8.8(브리핑 안내 줄).

선택자는 spec 9.7 표, PR #72 "QA에 넘길 것"의 선택자 표(`.approval-what`, `#guide-dialog` 절의
마지막 `li`)와 기존 KAN-42·KAN-48 선택자만 쓴다. 애플리케이션 코드와 Dev 화면 테스트는 읽지
않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.kan42_helpers import activity_rows, guide_dialog
from tests.ui.kan48_6b_helpers import open_records, pause_page_clock, set_visibility
from tests.ui.qa_kan54_11b_helpers import GUIDE_AI_HEADING, GUIDE_BRIEF_LINE
from tests.ui.qa_kan56_12a_helpers import (
    CALL_POLL_MS,
    POLL_URL,
    CallFeed,
    Traffic,
    ask,
    call_card,
    close,
    detail,
    ended_text,
    error_body,
    fulfill,
    hangup,
    lines,
    panel,
    pump_until,
    run_calls,
    screen_lines,
    settle,
    start_call,
    status,
    summary,
    takeover,
    wait_until,
)
from tests.ui.qa_kan56_12b_helpers import (
    GUIDE_CALL_LINE,
    TEXT_APPROVAL_PENDING,
    TOOL_LABEL_CALL,
    blank_or_hidden,
    is_records_list,
    repo_call,
    row,
    row_text,
)

pytestmark = pytest.mark.ui


def _records_gets(traffic: Traffic, since: int = 0) -> list[str]:
    return [u for m, u, _ in traffic.items[since:] if m == "GET" and is_records_list(u)]


def _open_in_progress(page: Page, live_server) -> tuple[Traffic, str]:
    """API로 건 통화가 있는 상태로 화면을 열고(브라우저 시계 멈춤), 진행 중 찾기로 창이 열려 첫
    줄이 보일 때까지."""
    _, call_id = start_call(live_server)
    pause_page_clock(page)
    traffic = Traffic(page)
    open_with_stored_id(page, live_server.url)
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: lines(page).count() >= 1, "첫 줄")
    settle(page, traffic)
    return traffic, call_id


def _server_summary(live_server, call_id: str) -> str:
    call, _ = repo_call(live_server, call_id)
    assert call.summary, call
    return call.summary


# ---- 9.9 도구 이름 ----


def test_spec_9_9_card_top_line_reads_call_tool_name(page: Page, live_server_calling):
    """9.9·9.1: 통화 승인 카드 위 줄(`.approval-what`)이 "전화 걸기 · 정비소"(12a의
    "request_call · …"이 아님). 화면 어디에도 "request_call" 글자가 없다."""
    ask(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    card = call_card(page)
    expect(card).to_have_count(1)
    expect(card.locator(".approval-what")).to_have_text(f"{TOOL_LABEL_CALL} · 정비소")
    assert "request_call" not in page.locator("body").inner_text()


def test_spec_9_9_activity_record_reads_call_tool_name(page: Page, live_server_calling):
    """9.9 "활동 기록에 '전화 걸기'로 보인다": 통화 요청의 활동 기록 줄(`.activity-what`)이
    "전화 걸기 · 승인 대기"(KAN-42 줄 꼴 `{도구 이름} · {결과 말}`)."""
    ask(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    open_records(page)
    first = activity_rows(page).first
    expect(first.locator(".activity-what")).to_have_text(
        f"{TOOL_LABEL_CALL} · {TEXT_APPROVAL_PENDING}"
    )
    assert "request_call" not in page.locator("#view-records").inner_text()


# ---- 9.9 안내 창 ----


def test_spec_9_9_guide_call_line_is_last_of_ai_section_after_brief_line(
    page: Page, live_server_calling
):
    """9.9: 안내 창 절은 5개 그대로, "AI가 하는 일" 절의 마지막 줄이 전화 걸기 문단(글자 그대로),
    그 바로 앞이 KAN-54 브리핑 줄(기존 줄 순서 유지). 전화 걸기 문단은 안내 창에 한 번만."""
    open_with_stored_id(page, live_server_calling.url)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    sections = guide_dialog(page).locator("section")
    expect(sections).to_have_count(5)
    ai = sections.filter(has=page.locator("h3", has_text=GUIDE_AI_HEADING))
    expect(ai).to_have_count(1)
    items = [t.strip() for t in ai.locator("li").all_inner_texts()]
    assert len(items) >= 2, items
    assert items[-1] == GUIDE_CALL_LINE, items
    assert items[-2] == GUIDE_BRIEF_LINE, items
    expect(guide_dialog(page).get_by_text(GUIDE_CALL_LINE, exact=True)).to_have_count(1)


# ---- 9.5 통화 끝 → 기록 목록 다시 읽기 ----


def test_spec_9_5_call_end_rereads_list_when_records_view_open(page: Page, live_server_calling):
    """9.5: 기록 보기가 열린 채 창의 통화가 폴링으로 `ENDED`가 되면 기록 목록을 다시 읽어 그 줄이
    "정비소 · 문의 · 끝남 · 통화를 마쳤어요."로 바뀐다(열 때는 "통화 중 (…)")."""
    traffic, call_id = _open_in_progress(page, live_server_calling)
    mark = traffic.mark()
    open_records(page)
    wait_until(lambda: len(_records_gets(traffic, mark)) >= 1, page, what="기록 목록 GET")
    expect(row(page, call_id).locator(".call-what")).to_have_text(
        row_text("정비소", "INQUIRY", "IN_PROGRESS")
    )

    run_calls(live_server_calling, 11)
    mark = traffic.mark()
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))
    wait_until(lambda: len(_records_gets(traffic, mark)) >= 1, page, what="끝난 뒤 목록 GET")
    expect(row(page, call_id).locator(".call-what")).to_have_text(
        row_text("정비소", "INQUIRY", "ENDED", "COMPLETED")
    )
    page.clock.run_for(CALL_POLL_MS * 3)
    settle(page, traffic)
    assert len(_records_gets(traffic, mark)) == 1, _records_gets(traffic, mark)


def test_spec_9_5_call_end_in_chat_view_reads_list_on_next_open(page: Page, live_server_calling):
    """9.5 "(기록 보기가 열려 있으면)": 대화 보기에서 통화가 끝나면 기록 목록을 읽지 않고, 기록
    보기를 열 때 읽어 끝난 줄을 보인다."""
    traffic, call_id = _open_in_progress(page, live_server_calling)
    run_calls(live_server_calling, 11)
    mark = traffic.mark()
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))
    page.wait_for_timeout(300)
    assert _records_gets(traffic, mark) == []

    open_records(page)
    wait_until(lambda: len(_records_gets(traffic, mark)) == 1, page, what="열 때 목록 GET")
    expect(row(page, call_id).locator(".call-what")).to_have_text(
        row_text("정비소", "INQUIRY", "ENDED", "COMPLETED")
    )


# ---- 12a 리뷰 S-1 ----


def test_s1_failed_summary_read_after_hangup_retries_next_tick(page: Page, live_server_calling):
    """S-1: 끊기 응답(`ENDED`) 뒤 요약을 읽는 폴링이 500으로 실패하면 창 요약이 빈 채로 멈추지 않고,
    다음 회차(2초 뒤)에 다시 읽어 서버 요약을 보인다. 끝난 상태 응답을 받은 뒤에는 폴링이 멈춘다."""
    traffic, call_id = _open_in_progress(page, live_server_calling)
    feed = CallFeed(page)
    feed.fulfill_next(error_body("INTERNAL_ERROR"), status=500)
    mark = traffic.mark()
    hangup(page).click()
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    wait_until(lambda: len(traffic.polls(mark)) >= 1, page, what="끊기 뒤 폴링")
    settle(page, traffic)
    assert len(traffic.polls(mark)) == 1, traffic.polls(mark)
    assert blank_or_hidden(summary(page))
    expect(close(page)).to_be_visible()

    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    assert len(traffic.polls(mark)) == 2, traffic.polls(mark)
    expect(summary(page)).to_have_text(_server_summary(live_server_calling, call_id))
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))

    page.clock.run_for(CALL_POLL_MS * 5)
    settle(page, traffic)
    assert len(traffic.polls(mark)) == 2, traffic.polls(mark)
    expect(hangup(page)).to_be_hidden()
    expect(takeover(page)).to_be_hidden()
    expect(close(page)).to_be_visible()


def test_s1_non_ended_response_after_hangup_keeps_reading(page: Page, live_server_calling):
    """S-1 "끝난 상태 응답이 올 때까지": 끊기 뒤 첫 폴링 응답이 낡은 `IN_PROGRESS`(새 줄 없음)면
    상태는 끝남 그대로(9.6 나), 요약은 아직 없고, 다음 회차에 다시 읽어 요약을 보인 뒤 멈춘다."""
    traffic, call_id = _open_in_progress(page, live_server_calling)
    last = screen_lines(page)[-1][0]
    feed = CallFeed(page)
    feed.fulfill_next(detail(call_id, "IN_PROGRESS", [], last_seq=last))
    mark = traffic.mark()
    hangup(page).click()
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    wait_until(lambda: len(traffic.polls(mark)) >= 1, page, what="끊기 뒤 폴링")
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    assert blank_or_hidden(summary(page))

    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    expect(summary(page)).to_have_text(_server_summary(live_server_calling, call_id))
    n = len(traffic.polls(mark))
    page.clock.run_for(CALL_POLL_MS * 5)
    settle(page, traffic)
    assert len(traffic.polls(mark)) == n, traffic.polls(mark)


def test_s1_hidden_tab_reads_summary_when_visible(page: Page, live_server_calling):
    """S-1·8장: 탭이 숨은 동안 끊기로 끝나면(그 사이 폴링이 나가더라도 실패) 숨은 동안은 더 읽지
    않고 요약은 비어 있다. 탭이 보이면 시계를 움직이지 않아도 바로 한 번 읽어 요약을 보이고,
    그 뒤로는 폴링하지 않는다."""
    traffic, call_id = _open_in_progress(page, live_server_calling)
    state = {"fail": True}

    def handler(route: Route) -> None:
        if route.request.method == "GET" and state["fail"]:
            fulfill(route, error_body("INTERNAL_ERROR"), 500)
        else:
            route.continue_()

    page.route(POLL_URL, handler)
    set_visibility(page, "hidden")
    hangup(page).click()
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    page.wait_for_timeout(300)
    settle(page, traffic)
    hidden_mark = len(traffic.polls())
    page.clock.run_for(CALL_POLL_MS * 5)
    settle(page, traffic)
    assert len(traffic.polls()) == hidden_mark, "숨은 동안 폴링이 돌았다"
    assert blank_or_hidden(summary(page))

    state["fail"] = False
    mark = traffic.mark()
    set_visibility(page, "visible")
    wait_until(lambda: len(traffic.polls(mark)) >= 1, page, what="보이자마자 폴링")
    settle(page, traffic)
    expect(summary(page)).to_have_text(_server_summary(live_server_calling, call_id))
    page.clock.run_for(CALL_POLL_MS * 5)
    settle(page, traffic)
    assert len(traffic.polls(mark)) == 1, traffic.polls(mark)
