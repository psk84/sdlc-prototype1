"""KAN-56 통화 승인 카드와 통화 창 (PR 12a, `AC27-1`·`2`·`4`·`5` 화면).

spec `docs/specs/KAN-56/spec.md` 9.1(카드), 9.2(통화 창), 9.4(상태별 표시), 9.5(다시 읽기),
9.6(경합 꼴), 9.7(선택자), 9.8(문구). CI `ui`에서만 돈다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.call_helpers import (
    AT_EIGHT,
    BEFORE_EIGHT,
    CALL_URL,
    CALLS_URL,
    HANGUP_URL,
    TAKEOVER_URL,
    ask_call,
    call_card,
    call_choice,
    call_lines,
    call_panel,
    card_field,
    run_calls,
    telephony,
)
from tests.ui.kan42_helpers import (
    approval_rows,
    decide_via_api,
    error_route,
    pending_approvals,
    wait_until,
)

pytestmark = pytest.mark.ui

TEXT_OUTSIDE_HOURS = "통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: 정비소"


# ---- 9.1 카드 (AC27-1) ----


def test_ac27_1_call_card_shows_fields_badge_and_two_choices(page: Page, live_server_calling):
    _, approval = ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)

    card = call_card(page)
    expect(card).to_have_count(1)
    expect(card.locator(".call-practice-badge")).to_have_text("연습 통화")
    expect(card_field(page, "phone")).to_have_text("010-1234-5678")
    expect(card_field(page, "callee")).to_have_text("정비소")
    expect(card_field(page, "purpose")).to_have_text("문의 · 수리 끝났는지 묻기")
    expect(card_field(page, "share")).to_have_text("차량 번호: 12가3456")
    expect(card_field(page, "caller")).to_have_text("비워 둠 (고객님으로 불러요)")
    expect(card_field(page, "opening")).to_have_text(approval["call"]["opening"])
    expect(card_field(page, "estimate")).to_have_text("약 3분 · 0원")
    expect(card.locator("dl.call-card dt")).to_have_text(
        [
            "상대 번호",
            "상대 이름",
            "용건",
            "말해도 되는 정보",
            "상대에게 말할 내 이름",
            "첫 문장",
            "예상 시간·비용",
        ]
    )
    expect(card.locator("button")).to_have_count(2)
    expect(call_choice(page, "ONCE")).to_have_text("한 번 허용")
    expect(call_choice(page, "DENY")).to_have_text("거부")
    expect(card.locator('[data-choice="CONVERSATION"]')).to_have_count(0)


def test_ac27_1_card_with_caller_name_and_no_share(page: Page, live_server_calling):
    ask_call(live_server_calling, share=[], caller_name="김민수")
    open_with_stored_id(page, live_server_calling.url)

    expect(card_field(page, "share")).to_have_text("없음")
    expect(card_field(page, "caller")).to_have_text("김민수")


def test_ac27_1_tool_approval_rows_keep_three_choices(page: Page, live_server_calling):
    # 기존 승인(할 일 지우기)은 응답의 choices 셋 그대로 (spec 5.1)
    from tests.ui.kan42_helpers import ask_delete

    ask_delete(live_server_calling, "보고서")
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)

    expect(approval_rows(page)).to_have_count(2)
    tool_row = page.locator("#approval-area li.approval-row:not([data-kind])")
    expect(tool_row.locator("button")).to_have_text(["한 번 허용", "이 대화 동안 허용", "거부"])
    expect(tool_row.locator(".call-practice-badge")).to_have_count(0)


def test_ac27_2_deny_removes_card_and_places_nothing(page: Page, live_server_calling):
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)

    call_choice(page, "DENY").click()
    expect(call_card(page)).to_have_count(0)
    expect(page.locator("#approval-notice")).to_be_hidden()
    assert pending_approvals(live_server_calling) == []
    assert telephony(live_server_calling).calls == []


# ---- 막힌 허용 (AC27-4) ----


def test_ac27_4_blocked_allow_shows_notice_in_approval_area(page: Page, live_server_calling):
    live_server_calling.clock.set(BEFORE_EIGHT)
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    expect(call_card(page)).to_have_count(1)

    live_server_calling.clock.set(AT_EIGHT)
    call_choice(page, "ONCE").click()

    notice = page.locator("#approval-notice")
    expect(notice).to_be_visible()
    expect(notice).to_have_text(TEXT_OUTSIDE_HOURS)
    expect(call_card(page)).to_have_count(0)
    assert telephony(live_server_calling).calls == []


# ---- 9.2·9.4 통화 창과 버튼 (AC27-2·AC27-5) ----

TEXT_IN_PROGRESS = "통화 중 (AI 비서가 말하고 있어요)"
TEXT_TAKEN_OVER = "사용자가 받음 (연습 통화라 실제로 연결되지는 않아요)"


def _allow(page: Page, live_server) -> dict:
    """카드에서 "한 번 허용"을 누르고 통화 창이 뜰 때까지 기다린다. 통화 한 건(API)을 돌려준다."""
    _, approval = ask_call(live_server)
    open_with_stored_id(page, live_server.url)
    call_choice(page, "ONCE").click()
    expect(call_panel(page)).to_be_visible()
    return approval["call"]


def _change_user(page: Page, user_id: str) -> None:
    page.locator("#change-user").click()
    page.get_by_label("사용자 ID", exact=True).fill(user_id)
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(page.locator("#user-id-label")).to_have_text(user_id)


def _buttons(page: Page):
    return page.locator("#call-hangup"), page.locator("#call-takeover"), page.locator("#call-close")


def test_ac27_2_allow_opens_call_window(page: Page, live_server_calling):
    _allow(page, live_server_calling)

    expect(page.locator("#call-title")).to_have_text("정비소에게 거는 통화")
    expect(page.locator("#call-practice")).to_have_text("연습 통화 · 실제로 전화가 걸리지 않아요")
    expect(page.locator("#call-status")).to_have_text(TEXT_IN_PROGRESS)
    expect(page.locator("#call-status")).to_have_attribute("role", "status")
    hangup, takeover, close = _buttons(page)
    expect(hangup).to_have_text("끊기")
    expect(hangup).to_be_enabled()
    expect(takeover).to_have_text("내가 받기")
    expect(takeover).to_be_enabled()
    expect(close).to_be_hidden()
    expect(call_card(page)).to_have_count(0)
    assert [kind for kind, _ in telephony(live_server_calling).calls] == ["place"]


def test_no_call_window_before_any_call(page: Page, live_server_calling):
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    expect(call_card(page)).to_have_count(1)
    expect(call_panel(page)).to_be_hidden()


def test_ac27_5_hangup_ends_call_and_shows_close(page: Page, live_server_calling):
    _allow(page, live_server_calling)
    hangup, takeover, close = _buttons(page)

    hangup.click()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    expect(hangup).to_be_hidden()
    expect(takeover).to_be_hidden()
    expect(close).to_be_visible()
    expect(close).to_have_text("닫기")

    close.click()
    expect(call_panel(page)).to_be_hidden()


def test_hangup_response_end_reloads_open_conversation_summary(page: Page, live_server_calling):
    # 9.5 (Review R-1, QA 질문 2): 끊기 응답으로 끝나도 열린 대화의 요약 알림을 다시 읽는다.
    # 뒤따르는 폴링은 막아 둔다: 요약 알림은 폴링이 아니라 끊기 응답에서 온다.
    _allow(page, live_server_calling)
    page.route(CALL_URL, lambda route: route.abort())
    page.locator("#call-hangup").click()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    summary_notice = page.locator("#message-list .message.notice", has_text="[연습 통화]")
    expect(summary_notice).to_have_count(1)
    expect(summary_notice).to_contain_text("결과: 사용자가 끊었어요.")


def test_ac27_5_takeover_shows_taken_over_and_keeps_hangup(page: Page, live_server_calling):
    _allow(page, live_server_calling)
    hangup, takeover, close = _buttons(page)

    takeover.click()
    expect(page.locator("#call-status")).to_have_text(TEXT_TAKEN_OVER)
    expect(takeover).to_be_hidden()
    expect(hangup).to_be_visible()
    expect(hangup).to_be_enabled()
    expect(close).to_be_hidden()

    hangup.click()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")


def test_buttons_locked_while_request_runs_and_one_request_only(page: Page, live_server_calling):
    # 9.2 callBusy, 9.6 (다): 첫 요청 중 두 버튼이 막혀 한 번만 간다
    _allow(page, live_server_calling)
    hangup, takeover, _ = _buttons(page)
    held: list[Route] = []
    page.route(HANGUP_URL, lambda route: held.append(route))
    page.route(TAKEOVER_URL, lambda route: held.append(route))

    hangup.click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 끊기 요청")
    expect(hangup).to_be_disabled()
    expect(takeover).to_be_disabled()
    hangup.click(force=True)
    takeover.click(force=True)
    page.wait_for_timeout(200)
    held[0].continue_()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    assert len(held) == 1  # 막힌 동안 다른 요청은 없었다


def test_hangup_409_shows_already_ended_text(page: Page, live_server_calling):
    # 9.6 (다): 서버가 이미 끝났다고 하면 에러 대신 "이미 끝난 통화예요."
    _allow(page, live_server_calling)
    page.route(HANGUP_URL, error_route(409, "CALL_ALREADY_ENDED"))
    page.locator("#call-hangup").click()
    expect(page.locator("#call-notice")).to_have_text("이미 끝난 통화예요.")
    expect(page.locator("#call-notice")).to_have_attribute("role", "alert")


def test_takeover_503_keeps_state_and_unlocks_buttons(page: Page, live_server_calling):
    _allow(page, live_server_calling)
    page.route(TAKEOVER_URL, error_route(503, "CALL_CONTROL_FAILED"))
    hangup, takeover, _ = _buttons(page)

    takeover.click()
    expect(page.locator("#call-notice")).to_have_text(
        "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요."
    )
    expect(page.locator("#call-status")).to_have_text(TEXT_IN_PROGRESS)
    expect(takeover).to_be_enabled()
    expect(hangup).to_be_enabled()


# ---- 폴링: 줄, 끝, 요약 (AC27-2, spec 8장·9.5) ----


def test_ac27_2_lines_arrive_by_polling_and_summary_when_ended(page: Page, live_server_calling):
    _allow(page, live_server_calling)

    lines = call_lines(page)
    expect(lines.first).to_have_attribute("data-speaker", "AI")  # 첫 줄은 AI 밝힘 문장 (POL-57)
    expect(lines.first).to_have_attribute("data-seq", "1")
    expect(lines.first.locator(".call-speaker")).to_have_text("AI 비서")
    expect(page.locator("#call-summary")).to_be_hidden()

    run_calls(live_server_calling, 11)  # 각본 answer: 연결 뒤 11초에 COMPLETED
    expect(page.locator("#call-status")).to_have_text("끝남 · 통화를 마쳤어요.")
    summary = page.locator("#call-summary")
    expect(summary).to_be_visible()
    expect(summary).to_contain_text("[연습 통화] 정비소 · 문의")
    expect(summary).to_contain_text("결과: 통화를 마쳤어요.")
    expect(page.locator("#call-lines li.call-line[data-speaker=CALLEE]").first).to_be_visible()
    expect(page.locator("#call-close")).to_be_visible()
    expect(page.locator("#call-hangup")).to_be_hidden()
    # 같은 대화에 요약 알림이 다시 읽혀 보인다 (9.5)
    expect(page.locator("#message-list .message.notice").last).to_contain_text("[연습 통화]")
    seqs = [int(x) for x in lines.evaluate_all("els => els.map(e => e.dataset.seq)")]
    assert seqs == sorted(set(seqs))  # 같은 줄을 두 번 그리지 않는다


def test_polling_asks_only_for_new_lines_and_stops_after_end(page: Page, live_server_calling):
    urls: list[str] = []
    page.on("request", lambda r: urls.append(r.url) if CALL_URL.search(r.url) else None)
    _allow(page, live_server_calling)
    expect(call_lines(page)).to_have_count(1)
    wait_until(lambda: any(u.endswith("after_seq=1") for u in urls), page, 6000, "after_seq=1 폴링")
    assert urls[0].endswith("after_seq=0")

    run_calls(live_server_calling, 11)
    expect(page.locator("#call-close")).to_be_visible()
    count = len(urls)
    page.wait_for_timeout(4500)  # 2초 폴링 두 번 넘게
    assert len(urls) == count  # 끝난 뒤에는 폴링하지 않는다


def test_takeover_line_shows_as_system(page: Page, live_server_calling):
    _allow(page, live_server_calling)
    page.locator("#call-takeover").click()
    system = page.locator("#call-lines li.call-line[data-speaker=SYSTEM]")
    expect(system).to_have_count(1)
    expect(system.locator(".call-speaker")).to_have_text("안내")
    expect(system.locator(".call-text")).to_have_text(
        "사용자가 통화를 받았어요(연습 통화라 실제로 연결되지는 않아요)."
    )


def test_open_page_finds_call_in_progress(page: Page, live_server_calling):
    # 9.2: 화면을 열 때 GET /v1/calls?limit=1의 첫 항목이 진행 중이면 창을 연다
    _, approval = ask_call(live_server_calling)
    decide_via_api(live_server_calling, approval["id"], "ONCE")
    open_with_stored_id(page, live_server_calling.url)

    expect(call_panel(page)).to_be_visible()
    expect(page.locator("#call-status")).to_have_text(TEXT_IN_PROGRESS)
    expect(call_lines(page).first).to_have_attribute("data-speaker", "AI")


def test_open_page_with_only_ended_call_shows_no_window(page: Page, live_server_calling):
    _, approval = ask_call(live_server_calling)
    decide_via_api(live_server_calling, approval["id"], "ONCE")
    run_calls(live_server_calling, 11)
    open_with_stored_id(page, live_server_calling.url)
    page.wait_for_load_state("networkidle")
    expect(call_panel(page)).to_be_hidden()


def test_user_switch_closes_window_and_stops_polling(page: Page, live_server_calling):
    # 9.5 사용자 바꿈: 창 닫고 폴링 멈춤, 새 사용자로 진행 중 통화 찾기
    _, approval = ask_call(live_server_calling)
    decide_via_api(live_server_calling, approval["id"], "ONCE")
    open_with_stored_id(page, live_server_calling.url)
    expect(call_panel(page)).to_be_visible()

    urls: list[str] = []
    page.on("request", lambda r: urls.append(r.url) if CALL_URL.search(r.url) else None)
    finds: list[str] = []
    page.on(
        "request",
        lambda r: finds.append(r.headers.get("x-user-id", "")) if CALLS_URL.search(r.url) else None,
    )
    _change_user(page, "bob")
    expect(call_panel(page)).to_be_hidden()
    wait_until(lambda: "bob" in finds, page, what="bob의 진행 중 통화 찾기")
    count = len(urls)
    page.wait_for_timeout(4500)
    assert len(urls) == count


# ---- 9.6 경합 꼴 ----


def test_race_a_b_late_poll_after_hangup_changes_nothing(page: Page, live_server_calling):
    # (가) 늦게 온 폴링 응답은 버리고 (나) 상태가 뒤로 가지 않는다. 줄은 두 번 그리지 않는다.
    held: list[Route] = []

    def hold_first(route: Route) -> None:
        if not held:
            held.append(route)
        else:
            route.continue_()

    page.route(CALL_URL, hold_first)
    _allow(page, live_server_calling)
    wait_until(lambda: len(held) == 1, page, what="붙잡은 첫 폴링")
    stale = held[0].fetch()  # 아직 진행 중일 때의 응답

    page.locator("#call-hangup").click()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    expect(page.locator("#call-summary")).to_be_visible()
    before = call_lines(page).count()

    held[0].fulfill(response=stale)
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    expect(page.locator("#call-close")).to_be_visible()
    expect(call_lines(page)).to_have_count(before)


def test_race_c_already_ended_polls_once_and_shows_end(page: Page, live_server_calling):
    # (다) 서버가 409를 주면 "이미 끝난 통화예요."를 보이고 한 번 폴링해 끝난 상태를 그린다
    _allow(page, live_server_calling)
    expect(call_lines(page)).to_have_count(1)
    held: list[Route] = []
    page.route(CALL_URL, lambda route: held.append(route))  # 화면은 아직 진행 중으로 둔다
    wait_until(lambda: len(held) == 1, page, 6000, "붙잡은 다음 폴링")
    run_calls(live_server_calling, 11)  # 서버에서는 끝남
    page.route(HANGUP_URL, error_route(409, "CALL_ALREADY_ENDED"))

    page.locator("#call-hangup").click()
    expect(page.locator("#call-notice")).to_have_text("이미 끝난 통화예요.")
    wait_until(lambda: len(held) >= 2, page, 6000, "끊기 뒤 한 번 폴링")
    for route in held:
        route.continue_()
    expect(page.locator("#call-status")).to_have_text("끝남 · 통화를 마쳤어요.")
    expect(page.locator("#call-summary")).to_be_visible()


def test_race_d_poll_response_after_user_switch_is_dropped(page: Page, live_server_calling):
    # (라) 사용자 A의 폴링 응답이 B로 바꾼 뒤 오면 버린다
    _, approval = ask_call(live_server_calling)
    decide_via_api(live_server_calling, approval["id"], "ONCE")
    held: list[Route] = []
    page.route(CALL_URL, lambda route: held.append(route))
    open_with_stored_id(page, live_server_calling.url)
    wait_until(lambda: len(held) == 1, page, what="붙잡은 alice 폴링")

    _change_user(page, "bob")
    expect(page.locator("#user-id-label")).to_have_text("bob")
    held[0].continue_()
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(call_panel(page)).to_be_hidden()
    expect(call_lines(page)).to_have_count(0)


# ---- 리뷰 12a S-1: 끝난 뒤 요약 읽기 다시 하기 (spec 8장 "끝나면 한 번 읽고 멈춤") ----


def test_end_summary_read_is_retried_when_first_read_after_hangup_fails(
    page: Page, live_server_calling
):
    # 끊기 응답(목록 한 줄 모양)에는 요약이 없다. 그 뒤 한 번의 폴링이 실패해도 다음 회차에
    # 다시 읽어 창에 요약을 보인다. 끊기 응답이 화면에 닿기 전에 표시를 켜서, 끝난 뒤 첫 폴링만
    # 실패시킨다.
    _allow(page, live_server_calling)
    ended: list[bool] = []
    failed: list[str] = []

    def hangup(route: Route) -> None:
        response = route.fetch()
        ended.append(True)
        route.fulfill(response=response)

    def poll(route: Route) -> None:
        if ended and not failed:
            failed.append(route.request.url)
            route.abort()
        else:
            route.continue_()

    page.route(HANGUP_URL, hangup)
    page.route(CALL_URL, poll)
    page.locator("#call-hangup").click()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    wait_until(lambda: len(failed) == 1, page, what="끝난 뒤 실패한 폴링")
    summary = page.locator("#call-summary")
    expect(summary).to_be_visible(timeout=6000)
    expect(summary).to_contain_text("결과: 사용자가 끊었어요.")

    urls: list[str] = []
    page.on("request", lambda r: urls.append(r.url) if CALL_URL.search(r.url) else None)
    page.wait_for_timeout(4500)  # 요약을 받은 뒤에는 폴링하지 않는다
    assert urls == []


def test_end_summary_read_when_tab_becomes_visible_after_hidden_end(
    page: Page, live_server_calling
):
    # 끊기 응답이 탭이 숨은 동안 오면 폴링을 다시 시작하지 않는다. 탭이 다시 보이면 끝난 통화도
    # 요약을 아직 못 받았으니 한 번 읽는다.
    from tests.ui.kan48_6b_helpers import set_visibility

    _allow(page, live_server_calling)
    held: list[Route] = []
    page.route(HANGUP_URL, lambda route: held.append(route))
    page.locator("#call-hangup").click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 끊기 요청")
    set_visibility(page, "hidden")
    held[0].continue_()
    expect(page.locator("#call-status")).to_have_text("끝남 · 사용자가 끊었어요.")
    page.wait_for_timeout(500)
    expect(page.locator("#call-summary")).to_be_hidden()

    set_visibility(page, "visible")
    summary = page.locator("#call-summary")
    expect(summary).to_be_visible()
    expect(summary).to_contain_text("결과: 사용자가 끊었어요.")
