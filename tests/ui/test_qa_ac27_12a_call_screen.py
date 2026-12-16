"""QA 인수 테스트: KAN-56 PR 12a 통화 승인 카드와 통화 창.

대상 AC: `AC27-1`·`AC27-2`·`AC27-4`·`AC27-5`의 화면 부분.
기준: spec `docs/specs/KAN-56/spec.md` 9.1(카드), 9.2(창), 9.4(상태별 표시),
9.5(다시 읽기), 9.8(문구), 8장(폴링 2초, 응답 뒤 다음 타이머, 탭이 숨으면 멈추고
보이면 바로 한 번), 5.4~5.7(응답 모양·에러), 6.7(알림 문장), 16장 12a 행.
기획서 S27, 정책서 POL-56·61·65.

선택자는 spec 9.7 표와 PR #71 "QA용 선택자"만 쓴다. 준비는 공개 API·FakeLlm·연습
어댑터, 진행은 `container.calls.run_due()`. 브라우저 시계는 멈춰 두고 폴링 회차는
`page.clock.run_for`로 돌린다. 경합 꼴(9.6)은 `test_qa_ac27_12a_call_races.py`.
애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import open_with_stored_id, show_view
from tests.ui.call_helpers import AT_EIGHT, BEFORE_EIGHT
from tests.ui.kan42_helpers import ask_delete
from tests.ui.kan48_6b_helpers import pause_page_clock, set_visibility
from tests.ui.qa_kan48_stream_helpers import select_conversation
from tests.ui.qa_kan56_12a_helpers import (
    APPROVAL_LIST_URL,
    CALL_POLL_MS,
    CARD_FIELDS,
    CARD_NAMES,
    CHOICE_LABELS,
    DECISION_URL,
    END_REASONS,
    HANGUP_URL,
    LIST_URL,
    SPEAKERS,
    STATUS_TEXTS,
    TAKEOVER_URL,
    TEXT_CALL_ALREADY_ENDED,
    TEXT_CALL_CONTROL_FAILED,
    TEXT_CALL_NOT_FOUND,
    TEXT_CALLER_EMPTY,
    TEXT_PRACTICE_BADGE,
    TEXT_PRACTICE_LINE,
    TEXT_SHARE_NONE,
    TEXT_TAKEOVER_LINE,
    CallFeed,
    Gate,
    Traffic,
    after_seq,
    api_call,
    api_lines,
    approval_notice,
    ask,
    call_card,
    call_cards,
    call_path,
    card_choice,
    card_field,
    close,
    detail,
    ended_text,
    error_body,
    fulfill,
    hangup,
    line,
    lines,
    list_item,
    messages_path,
    notice_denied,
    notice_in_progress,
    notice_messages,
    notice_outside_hours,
    notice_placed,
    opening,
    panel,
    port_calls,
    pump_until,
    run_calls,
    screen_lines,
    settle,
    start_call,
    status,
    summary,
    takeover,
    title_text,
    wait_until,
)

pytestmark = pytest.mark.ui


def _open(page: Page, live_server) -> Traffic:
    pause_page_clock(page)
    traffic = Traffic(page)
    open_with_stored_id(page, live_server.url)
    return traffic


def _places(live_server) -> list:
    return [c for c in port_calls(live_server) if c[0] == "place"]


def _expect_lines_match_server(page: Page, live_server, call_id: str) -> None:
    want = [(s, sp, SPEAKERS[sp], t) for s, sp, t in api_lines(live_server, call_id)]
    wait_until(lambda: screen_lines(page) == want, page, what=f"화면 줄 = 서버 줄 {want}")


def _expect_buttons(page: Page, state: str) -> None:
    """spec 9.4 표의 버튼 칸."""
    if state in ("DIALING", "IN_PROGRESS"):
        expect(hangup(page)).to_be_visible()
        expect(hangup(page)).to_be_enabled()
        expect(takeover(page)).to_be_visible()
        expect(takeover(page)).to_be_enabled()
        expect(close(page)).to_be_hidden()
    elif state == "TAKEN_OVER":
        expect(hangup(page)).to_be_visible()
        expect(hangup(page)).to_be_enabled()
        expect(takeover(page)).to_be_hidden()
        expect(close(page)).to_be_hidden()
    else:  # ENDED
        expect(hangup(page)).to_be_hidden()
        expect(takeover(page)).to_be_hidden()
        expect(close(page)).to_be_visible()


def _open_in_progress(page: Page, live_server, **overrides) -> tuple[Traffic, str, str]:
    """API로 건 통화가 있는 상태로 화면을 열고, 진행 중 찾기로 창이 열려 첫 줄이 보일 때까지."""
    conversation_id, call_id = start_call(live_server, **overrides)
    traffic = _open(page, live_server)
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: lines(page).count() >= 1, "첫 줄")
    settle(page, traffic)
    return traffic, conversation_id, call_id


# ---- AC27-1 통화 승인 카드 (9.1) ----


def test_ac27_1_card_badge_fields_in_order_and_two_choices(page: Page, live_server_calling):
    """9.1: `data-kind="CALL"` 카드, 맨 위 "연습 통화" 배지, `dl.call-card` 칸 일곱(순서·dt
    이름·값),
    버튼은 "한 번 허용"·"거부" 둘(이 대화 동안 허용 없음). 16장 12a 행: phone "010-1234-5678",
    estimate "약 3분 · 0원"."""
    ask(live_server_calling)
    _open(page, live_server_calling)
    card = call_card(page)
    expect(card).to_have_count(1)
    badge = card.locator(".call-practice-badge")
    expect(badge).to_have_text(TEXT_PRACTICE_BADGE)
    dl = card.locator("dl.call-card")
    assert badge.bounding_box()["y"] < dl.bounding_box()["y"], "배지가 카드 맨 위가 아님"

    assert [t.strip() for t in dl.locator("dt").all_inner_texts()] == CARD_NAMES
    fields = dl.locator("dd").evaluate_all("els => els.map(e => e.dataset.field)")
    assert fields == CARD_FIELDS
    expect(card_field(card, "phone")).to_have_text("010-1234-5678")
    expect(card_field(card, "callee")).to_have_text("정비소")
    expect(card_field(card, "purpose")).to_have_text("문의 · 수리 끝났는지 묻기")
    expect(card_field(card, "share")).to_have_text("차량 번호: 12가3456")
    expect(card_field(card, "caller")).to_have_text(TEXT_CALLER_EMPTY)
    expect(card_field(card, "opening")).to_have_text(opening())
    expect(card_field(card, "estimate")).to_have_text("약 3분 · 0원")

    buttons = card.locator("button[data-choice]")
    expect(buttons).to_have_count(2)
    expect(card_choice(card, "ONCE")).to_have_text(CHOICE_LABELS["ONCE"])
    expect(card_choice(card, "DENY")).to_have_text(CHOICE_LABELS["DENY"])
    expect(card_choice(card, "CONVERSATION")).to_have_count(0)
    expect(card.get_by_role("button", name=CHOICE_LABELS["CONVERSATION"])).to_have_count(0)
    assert _places(live_server_calling) == []


def test_ac27_1_card_with_caller_name_no_share_other_purpose_and_number(
    page: Page, live_server_calling
):
    """9.1: 정보 없으면 "없음", 내 이름이 있으면 그 이름, 첫 문장은 3.5 이름 있는 꼴, 용건 이름은
    9.8 표(예약), 번호는 3.3 표시 형식(서울), 예상 시간은 요청 값."""
    ask(
        live_server_calling,
        phone_number="0212345678",
        callee_name="미용실",
        purpose="RESERVATION",
        task="토요일 오후 커트 예약",
        share=None,
        caller_name="홍길동",
        expected_minutes=5,
    )
    _open(page, live_server_calling)
    card = call_card(page)
    expect(card).to_have_count(1)
    expect(card_field(card, "phone")).to_have_text("02-1234-5678")
    expect(card_field(card, "callee")).to_have_text("미용실")
    expect(card_field(card, "purpose")).to_have_text("예약 · 토요일 오후 커트 예약")
    expect(card_field(card, "share")).to_have_text(TEXT_SHARE_NONE)
    expect(card_field(card, "caller")).to_have_text("홍길동")
    expect(card_field(card, "opening")).to_have_text(opening("홍길동"))
    expect(card_field(card, "estimate")).to_have_text("약 5분 · 0원")


def test_ac27_1_card_share_lines_and_confirmation_purpose(page: Page, live_server_calling):
    """9.1 "말해도 되는 정보": "이름: 값" 줄들(한 줄에 하나). 9.8 `CONFIRMATION` "확인"."""
    ask(
        live_server_calling,
        phone_number="15881234",
        callee_name="택배 고객센터",
        purpose="CONFIRMATION",
        task="배송 예정일 묻기",
        share=[
            {"label": "송장 번호", "value": "123456789012"},
            {"label": "받는 사람", "value": "김씨"},
        ],
    )
    _open(page, live_server_calling)
    card = call_card(page)
    expect(card_field(card, "phone")).to_have_text("1588-1234")
    expect(card_field(card, "purpose")).to_have_text("확인 · 배송 예정일 묻기")
    share = card_field(card, "share")
    rows = [s.strip() for s in share.inner_text().splitlines() if s.strip()]
    assert rows == ["송장 번호: 123456789012", "받는 사람: 김씨"], rows


def test_ac27_1_badge_only_when_practice(page: Page, live_server_calling):
    """9.1: 배지는 `call.practice`일 때. 응답이 `practice: false`면 배지가 없다(이번 스프린트에는 늘
    `true`라 응답을 바꿔 본다)."""
    ask(live_server_calling)

    def handler(route) -> None:
        resp = route.fetch()
        payload = resp.json()
        for item in payload.get("items", []):
            if item.get("kind") == "CALL":
                item["call"]["practice"] = False
        fulfill(route, payload, resp.status)

    page.route(APPROVAL_LIST_URL, handler)
    _open(page, live_server_calling)
    card = call_card(page)
    expect(card).to_have_count(1)
    expect(card_field(card, "callee")).to_have_text("정비소")
    expect(card.locator(".call-practice-badge")).to_have_count(0)


def test_ac27_1_tool_card_keeps_three_choices_next_to_call_card(page: Page, live_server_calling):
    """9.1 버튼은 응답의 `choices`에서: 할 일 승인(`TOOL`)은 기존 셋, 통화 카드는 둘. 할 일 카드에는
    통화 칸이 없다."""
    ask_delete(live_server_calling, "보고서 쓰기")
    ask(live_server_calling)
    _open(page, live_server_calling)
    rows = page.locator("#approval-area li.approval-row")
    expect(rows).to_have_count(2)
    tool = rows.filter(has_text="보고서 쓰기")
    expect(tool).to_have_count(1)
    expect(tool.locator("[data-choice]")).to_have_count(3)
    for value, label in CHOICE_LABELS.items():
        expect(tool.locator(f"[data-choice={value}]")).to_have_text(label)
    expect(tool.locator("dl.call-card")).to_have_count(0)
    assert tool.get_attribute("data-kind") != "CALL"
    expect(call_card(page).locator("button[data-choice]")).to_have_count(2)


def test_ac27_1_card_buttons_locked_until_decision_response(page: Page, live_server_calling):
    """9.1 "버튼을 누르면 응답이 올 때까지 그 카드의 버튼을 모두 막는다(기존)". 한 번만 보낸다."""
    ask(live_server_calling)
    gate = Gate(page, DECISION_URL)
    gate.hold_next()
    traffic = _open(page, live_server_calling)
    card = call_card(page)
    card_choice(card, "ONCE").click()
    wait_until(lambda: len(gate.held) == 1, page, what="결정 요청")
    expect(card_choice(card, "ONCE")).to_be_disabled()
    expect(card_choice(card, "DENY")).to_be_disabled()
    card_choice(card, "ONCE").click(force=True)
    page.wait_for_timeout(300)
    assert len(gate.requests) == 1, gate.requests
    gate.release(0)
    expect(panel(page)).to_be_visible()
    expect(call_cards(page)).to_have_count(0)
    assert len(traffic.posts(DECISION_URL)) == 1


# ---- AC27-2 허용·거부, 통화 창 (9.1·9.2·9.5) ----


def test_ac27_2_deny_removes_card_places_nothing_and_shows_notice(page: Page, live_server_calling):
    """`AC27-2` 거부: 카드가 사라지고 걸지 않으며 창이 열리지 않는다. 열린 대화에 6.7 알림
    "통화 요청을 거부했어요: 정비소"(기존 다시 읽기)."""
    cid, _ = ask(live_server_calling)
    _open(page, live_server_calling)
    select_conversation(page, cid)
    card_choice(call_card(page), "DENY").click()
    expect(call_cards(page)).to_have_count(0)
    expect(notice_messages(page).filter(has_text=notice_denied("정비소"))).to_have_count(1)
    page.wait_for_timeout(300)
    expect(panel(page)).to_be_hidden()
    assert _places(live_server_calling) == []


def test_ac27_2_allow_opens_window_with_first_ai_line(page: Page, live_server_calling):
    """`AC27-2`·9.1·9.2: "한 번 허용" → 연습 통화를 걸고(`place` 1번) `#call-panel`이 열린다. 제목
    "{상대 이름}에게 거는 통화", 연습 문구, 상태 "통화 중 …", 첫 줄 `data-seq=1`·`data-speaker=AI`
    "AI 비서"·밝힘 문장. 9.4 버튼(끊기·내가 받기 보임, 닫기 숨김). 9.5: 승인 목록과 열린 대화 메시지
    (알림 "연습 통화를 걸었어요: 정비소")를 다시 읽고 `GET /v1/calls?limit=1`을 부른다."""
    cid, approval = ask(live_server_calling)
    traffic = _open(page, live_server_calling)
    expect(panel(page)).to_be_hidden()
    select_conversation(page, cid)
    mark = traffic.mark()
    card_choice(call_card(page), "ONCE").click()

    expect(panel(page)).to_be_visible()
    expect(call_cards(page)).to_have_count(0)
    pump_until(page, traffic, lambda: lines(page).count() >= 1, "첫 줄")
    expect(page.locator("#call-title")).to_have_text(title_text("정비소"))
    expect(page.locator("#call-practice")).to_have_text(TEXT_PRACTICE_LINE)
    expect(status(page)).to_have_text(STATUS_TEXTS["IN_PROGRESS"])
    first = lines(page).first
    expect(first).to_have_attribute("data-seq", "1")
    expect(first).to_have_attribute("data-speaker", "AI")
    expect(first.locator(".call-speaker")).to_have_text(SPEAKERS["AI"])
    expect(first.locator(".call-text")).to_have_text(opening())
    _expect_buttons(page, "IN_PROGRESS")
    expect(summary(page)).to_be_hidden()
    expect(notice_messages(page).filter(has_text=notice_placed("정비소"))).to_have_count(1)

    assert _places(live_server_calling) == [("place", approval["call"]["id"])]
    assert [h for _, h in traffic.gets(LIST_URL, mark)] and all(
        h == "alice" for _, h in traffic.gets(LIST_URL, mark)
    ), traffic.items[mark:]
    assert traffic.gets(APPROVAL_LIST_URL, mark), "허용 뒤 승인 목록을 다시 읽지 않음"
    assert traffic.gets(messages_path(cid), mark), "허용 뒤 열린 대화 메시지를 다시 읽지 않음"
    _expect_lines_match_server(page, live_server_calling, approval["call"]["id"])


def test_ac27_2_status_and_attrs_of_window(page: Page, live_server_calling):
    """9.2: `#call-status`는 `role="status"`·`aria-live="polite"`, `#call-notice`는 `role="alert"`.
    `#call-panel`은 `#approval-area` 바로 아래(다음 형제)."""
    _open_in_progress(page, live_server_calling)
    expect(status(page)).to_have_attribute("role", "status")
    expect(status(page)).to_have_attribute("aria-live", "polite")
    expect(page.locator("#call-notice")).to_have_attribute("role", "alert")
    prev = page.evaluate("() => document.getElementById('call-panel').previousElementSibling?.id")
    assert prev == "approval-area", prev
    area = page.locator("#approval-area").bounding_box()
    box = panel(page).bounding_box()
    assert box["y"] >= area["y"] + area["height"] - 1, (area, box)


def test_ac27_2_lines_arrive_by_polling_then_summary_and_close(page: Page, live_server_calling):
    """`AC27-2`·8장·9.2·9.5: 줄은 2초 폴링으로 붙고(`after_seq` = 앞 응답의 마지막 줄 번호,
    같은 줄을
    두 번 그리지 않음) 서버 줄과 같다. 끝나면 "끝남 · 통화를 마쳤어요.", 요약(줄바꿈 그대로, 첫 줄
    `[연습 통화]`), 닫기만 보이고, 열린 대화를 다시 읽어 요약 알림이 한 번 보인다. 그 뒤 폴링
    멈춤."""
    traffic, cid, call_id = _open_in_progress(page, live_server_calling)
    select_conversation(page, cid)
    _expect_lines_match_server(page, live_server_calling, call_id)

    run_calls(live_server_calling, 6)  # 각본 6초까지(상대 줄)
    before = len(traffic.polls())
    shown = max(s for s, *_ in screen_lines(page))
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    assert len(traffic.polls()) == before + 1
    assert after_seq(traffic.polls()[before][0]) == shown, traffic.polls()[before]
    _expect_lines_match_server(page, live_server_calling, call_id)
    assert any(sp == "CALLEE" for _, sp, *_ in screen_lines(page))
    expect(status(page)).to_have_text(STATUS_TEXTS["IN_PROGRESS"])

    run_calls(live_server_calling, 5)  # 11초: COMPLETED
    mark = traffic.mark()
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))
    _expect_lines_match_server(page, live_server_calling, call_id)
    want = api_call(live_server_calling, call_id)["summary"]
    assert want.startswith("[연습 통화]"), want
    expect(summary(page)).to_be_visible()
    got = summary(page).inner_text()
    assert [s.strip() for s in got.strip().splitlines()] == want.strip().splitlines(), got
    _expect_buttons(page, "ENDED")
    first_line = want.splitlines()[0]
    expect(notice_messages(page).filter(has_text=first_line)).to_have_count(1)
    assert traffic.gets(messages_path(cid), mark), "끝난 뒤 열린 대화를 다시 읽지 않음"

    after = len(traffic.polls())
    page.clock.run_for(CALL_POLL_MS * 6)
    page.wait_for_timeout(300)
    assert len(traffic.polls()) == after, traffic.polls()[after:]

    close(page).click()
    expect(panel(page)).to_be_hidden()


def test_ac27_2_poll_every_2s_after_response_never_overlapping(page: Page, live_server_calling):
    """8장: 2초(`CALL_POLL_MS = 2000`), 응답을 받은 뒤 다음 타이머(겹치지 않음)."""
    _, call_id = start_call(live_server_calling)
    pause_page_clock(page)
    traffic = Traffic(page)
    feed = CallFeed(page)
    open_with_stored_id(page, live_server_calling.url)
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: lines(page).count() >= 1, "첫 줄")
    settle(page, traffic)

    n = len(feed.requests)
    page.clock.run_for(CALL_POLL_MS - 1)
    page.wait_for_timeout(300)
    assert len(feed.requests) == n, "2초 전에 폴링"
    page.clock.run_for(1)
    wait_until(lambda: len(feed.requests) == n + 1, page, what="2초 뒤 폴링")
    settle(page, traffic)

    feed.hold_next()
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(feed.held) == 1, page, what="붙잡은 폴링")
    page.clock.run_for(CALL_POLL_MS * 5)
    page.wait_for_timeout(300)
    assert len(feed.requests) == n + 2, "응답 전에 다음 폴링이 나감(겹침)"
    feed.release(0)
    settle(page, traffic)
    page.clock.run_for(CALL_POLL_MS - 1)
    page.wait_for_timeout(300)
    assert len(feed.requests) == n + 2, "응답 뒤 2초 전에 폴링"
    page.clock.run_for(1)
    wait_until(lambda: len(feed.requests) == n + 3, page, what="응답 2초 뒤 폴링")
    assert all(u.split("?")[0].endswith(call_id) for u, _ in feed.requests)
    assert all(h == "alice" for _, h in feed.requests)


def test_ac27_2_hidden_tab_pauses_polling_and_visible_polls_at_once(
    page: Page, live_server_calling
):
    """8장: 탭이 숨으면 멈추고, 보이면 바로 한 번 부른다(시계를 움직이지 않아도). 숨은 동안
    생긴 줄은
    보이자마자 붙는다."""
    traffic, _, call_id = _open_in_progress(page, live_server_calling)
    set_visibility(page, "hidden")
    page.wait_for_timeout(200)
    n = len(traffic.polls())
    run_calls(live_server_calling, 6)
    page.clock.run_for(CALL_POLL_MS * 10)
    page.wait_for_timeout(300)
    assert len(traffic.polls()) == n, traffic.polls()[n:]

    set_visibility(page, "visible")
    wait_until(lambda: len(traffic.polls()) == n + 1, page, what="보이자마자 폴링")
    settle(page, traffic)
    _expect_lines_match_server(page, live_server_calling, call_id)
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(traffic.polls()) == n + 2, page, what="그 2초 뒤 폴링")


def test_ac27_2_window_and_polling_in_every_view(page: Page, live_server_calling):
    """9.2 창 위치: 승인 영역 바로 아래(Dev 해석 ②: 보기 탭 아래, 세 보기 공통). 할 일·알림과 기록
    보기에서도 창이 보이고 폴링이 이어진다."""
    traffic, _, call_id = _open_in_progress(page, live_server_calling)
    for view in ("할 일", "알림과 기록", "대화"):
        show_view(page, view)
        expect(panel(page)).to_be_visible()
        n = len(traffic.polls())
        page.clock.run_for(CALL_POLL_MS)
        wait_until(lambda n=n: len(traffic.polls()) == n + 1, page, what=f"{view} 보기 폴링")
        settle(page, traffic)
    run_calls(live_server_calling, 11)
    show_view(page, "할 일")
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))
    _expect_lines_match_server(page, live_server_calling, call_id)


def test_ac27_2_new_lines_scroll_to_bottom(page: Page, live_server_calling):
    """9.2 "새 줄이 오면 맨 아래로 스크롤한다": 줄 40개가 오면 마지막 줄이 `#call-lines` 보이는 칸
    안에 있다(목록이 스크롤 칸이면 맨 아래까지 내려가 있다)."""
    pause_page_clock(page)
    traffic = Traffic(page)
    feed = CallFeed(page)
    page.route(
        LIST_URL,
        lambda r: fulfill(r, {"items": [list_item("qa-call", "IN_PROGRESS")], "next_cursor": None}),
    )
    many = [line(1, "AI", opening())] + [
        line(i, "CALLEE" if i % 2 else "AI", f"QA 줄 {i} " + "말이 이어져요. " * 6)
        for i in range(2, 41)
    ]
    feed.default = detail("qa-call", "IN_PROGRESS", many)
    open_with_stored_id(page, live_server_calling.url)
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: lines(page).count() == 40, "줄 40개")
    page.wait_for_timeout(300)
    inside = page.evaluate(
        """() => {
            const ol = document.getElementById('call-lines');
            const items = ol.querySelectorAll('li.call-line');
            const last = items[items.length - 1].getBoundingClientRect();
            const box = ol.getBoundingClientRect();
            const scrolls = ol.scrollHeight > ol.clientHeight + 1;
            const atBottom = !scrolls || ol.scrollTop + ol.clientHeight >= ol.scrollHeight - 2;
            return {atBottom, lastIn: last.bottom <= box.bottom + 1 && last.top >= box.top - 1};
        }"""
    )
    assert inside == {"atBottom": True, "lastIn": True}, inside


# ---- 진행 중 통화 찾기, 다시 열기 (9.2 끝, 9.5) ----


def test_spec_9_2_open_finds_call_in_progress(page: Page, live_server_calling):
    """9.2: 화면을 열 때 `GET /v1/calls?limit=1`, 첫 항목이 진행 중이면 창을 연다(승인은 API로)."""
    traffic, _, call_id = _open_in_progress(page, live_server_calling)
    assert traffic.gets(LIST_URL), traffic.items
    assert all(h == "alice" for _, h in traffic.gets(LIST_URL))
    expect(page.locator("#call-title")).to_have_text(title_text("정비소"))
    expect(status(page)).to_have_text(STATUS_TEXTS["IN_PROGRESS"])
    _expect_buttons(page, "IN_PROGRESS")
    _expect_lines_match_server(page, live_server_calling, call_id)


def test_spec_9_2_reload_after_end_shows_no_window(page: Page, live_server_calling):
    """9.2: 끝난 통화만 있으면 창을 열지 않고 폴링하지 않는다. 끝난 창을 보던 화면을 다시 열어도
    창이 다시 뜨지 않는다."""
    traffic, _, _ = _open_in_progress(page, live_server_calling)
    run_calls(live_server_calling, 11)
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))

    page.reload()
    expect(page.locator("#user-id-label")).to_contain_text("alice")
    wait_until(lambda: len(traffic.gets(LIST_URL)) >= 2, page, what="다시 연 뒤 진행 중 찾기")
    n = len(traffic.polls())
    page.clock.run_for(CALL_POLL_MS * 3)
    page.wait_for_timeout(500)
    expect(panel(page)).to_be_hidden()
    assert len(traffic.polls()) == n, traffic.polls()[n:]


def test_spec_9_2_no_call_no_window(page: Page, live_server_calling):
    """9.2: 통화가 없으면 창은 숨김, 폴링 없음."""
    traffic = _open(page, live_server_calling)
    wait_until(lambda: len(traffic.gets(LIST_URL)) >= 1, page, what="진행 중 찾기")
    page.clock.run_for(CALL_POLL_MS * 3)
    page.wait_for_timeout(300)
    expect(panel(page)).to_be_hidden()
    assert traffic.polls() == []


# ---- 9.4 상태별 표시 (응답을 정해 본다) ----


@pytest.mark.parametrize("state", ["DIALING", "IN_PROGRESS", "TAKEN_OVER"])
def test_spec_9_4_status_text_and_buttons_while_active(page: Page, live_server_calling, state):
    """9.4 표의 진행 중 세 줄: 상태 문구와 끊기·내가 받기·닫기의 보임·눌림."""
    pause_page_clock(page)
    traffic = Traffic(page)
    feed = CallFeed(page)
    page.route(
        LIST_URL,
        lambda r: fulfill(r, {"items": [list_item("qa-call", state)], "next_cursor": None}),
    )
    feed.default = detail("qa-call", state, [line(1, "AI", opening())])
    open_with_stored_id(page, live_server_calling.url)
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: lines(page).count() == 1, "첫 줄")
    expect(status(page)).to_have_text(STATUS_TEXTS[state])
    _expect_buttons(page, state)
    expect(summary(page)).to_be_hidden()


@pytest.mark.parametrize("reason", list(END_REASONS))
def test_spec_9_4_ended_text_per_reason_and_close_only(page: Page, live_server_calling, reason):
    """9.4 `ENDED` 줄과 9.8 끝난 까닭 문구 아홉: "끝남 · {문구}", 닫기만 보임, 요약 보임, 폴링
    멈춤."""
    pause_page_clock(page)
    traffic = Traffic(page)
    feed = CallFeed(page)
    page.route(
        LIST_URL,
        lambda r: fulfill(r, {"items": [list_item("qa-call", "IN_PROGRESS")], "next_cursor": None}),
    )
    result = f"결과: {END_REASONS[reason]}"
    text = f"[연습 통화] 정비소 · 문의\n{result}\n상대 답: 없음\n사용자 확인 필요: 없음"
    feed.fulfill_next(detail("qa-call", "IN_PROGRESS", [line(1, "AI", opening())]))
    feed.default = detail(
        "qa-call",
        "ENDED",
        [],
        last_seq=1,
        end_reason=reason,
        ended_at="2026-12-12T03:00:11Z",
        summary=text,
    )
    open_with_stored_id(page, live_server_calling.url)
    expect(panel(page)).to_be_visible()
    pump_until(page, traffic, lambda: status(page).inner_text().startswith("끝남"), "끝남 상태")
    expect(status(page)).to_have_text(ended_text(reason))
    _expect_buttons(page, "ENDED")
    expect(summary(page)).to_be_visible()
    assert (
        summary(page).inner_text().strip().splitlines()[1].strip() == f"결과: {END_REASONS[reason]}"
    )
    n = len(feed.requests)
    page.clock.run_for(CALL_POLL_MS * 5)
    page.wait_for_timeout(300)
    assert len(feed.requests) == n, "끝난 뒤에도 폴링"


# ---- AC27-4 승인 때 막힘 (9.1) ----


def test_ac27_4_blocked_allow_shows_notice_and_places_nothing(page: Page, live_server_calling):
    """`AC27-4`·9.1: 19:59에 만든 요청을 20:00에 허용 → `BLOCKED`. 응답 알림 문장(6.7)이
    `#approval-notice`에 보이고, 창은 열리지 않고 걸지 않는다."""
    live_server_calling.clock.set(BEFORE_EIGHT)
    cid, _ = ask(live_server_calling)
    live_server_calling.clock.set(AT_EIGHT)
    traffic = _open(page, live_server_calling)
    select_conversation(page, cid)
    card_choice(call_card(page), "ONCE").click()
    expect(approval_notice(page)).to_have_text(notice_outside_hours("정비소"))
    expect(approval_notice(page)).to_be_visible()
    expect(call_cards(page)).to_have_count(0)
    expect(notice_messages(page).filter(has_text=notice_outside_hours("정비소"))).to_have_count(1)
    page.clock.run_for(CALL_POLL_MS * 3)
    page.wait_for_timeout(300)
    expect(panel(page)).to_be_hidden()
    assert traffic.polls() == []
    assert _places(live_server_calling) == []


def test_ac27_4_blocked_by_call_in_progress_keeps_the_open_window(page: Page, live_server_calling):
    """`AC27-4`·W-5: 진행 중 통화(정비소)가 있는데 대기 중이던 두 번째 요청(치과)을 허용 →
    `CALL_IN_PROGRESS` 알림이 `#approval-notice`에 보이고, 창은 그대로 정비소 통화를 보인다."""
    _, second = ask(live_server_calling, callee_name="치과", task="진료 시간 묻기")
    traffic, _, first_id = _open_in_progress(page, live_server_calling)
    expect(call_card(page, "치과")).to_have_count(1)
    card_choice(call_card(page, "치과"), "ONCE").click()
    expect(approval_notice(page)).to_have_text(notice_in_progress("치과"))
    expect(call_card(page, "치과")).to_have_count(0)
    expect(page.locator("#call-title")).to_have_text(title_text("정비소"))
    expect(status(page)).to_have_text(STATUS_TEXTS["IN_PROGRESS"])
    assert _places(live_server_calling) == [("place", first_id)]
    page.clock.run_for(CALL_POLL_MS)
    settle(page, traffic)
    assert all(call_path(first_id).search(u) for u, _ in traffic.polls())
    assert second["call"]["id"] != first_id


# ---- AC27-5 끊기·내가 받기 (9.2·9.4·9.5) ----


def test_ac27_5_hangup_ends_with_summary_and_stops_polling(page: Page, live_server_calling):
    """`AC27-5`·9.5: "끊기" → 응답으로 "끝남 · 사용자가 끊었어요.", 바로 한 번 폴링해 요약을 보인다.
    끊기·받기 숨김, 닫기 보임, 포트 `hang_up` 1번, 그 뒤 폴링 없음."""
    traffic, _, call_id = _open_in_progress(page, live_server_calling)
    n = len(traffic.polls())
    hangup(page).click()
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    wait_until(lambda: len(traffic.polls()) == n + 1, page, what="끊기 뒤 바로 폴링")
    settle(page, traffic)
    _expect_buttons(page, "ENDED")
    want = api_call(live_server_calling, call_id)["summary"]
    expect(summary(page)).to_be_visible()
    assert "결과: 사용자가 끊었어요." in summary(page).inner_text()
    assert [s.strip() for s in summary(page).inner_text().strip().splitlines()] == (
        want.strip().splitlines()
    )
    assert [c[0] for c in port_calls(live_server_calling)].count("hang_up") == 1
    page.clock.run_for(CALL_POLL_MS * 5)
    page.wait_for_timeout(300)
    assert len(traffic.polls()) == n + 1
    close(page).click()
    expect(panel(page)).to_be_hidden()


def test_ac27_5_takeover_shows_taken_over_system_line_and_keeps_hangup(
    page: Page, live_server_calling
):
    """`AC27-5`·9.4·9.5: "내가 받기" → "사용자가 받음 (…)", 내가 받기 숨김·끊기 보임, 바로 폴링해
    SYSTEM 줄 "안내"·5.6 문장이 붙는다. 폴링은 이어지고, 받은 뒤 끊기도 된다."""
    traffic, _, call_id = _open_in_progress(page, live_server_calling)
    n = len(traffic.polls())
    takeover(page).click()
    expect(status(page)).to_have_text(STATUS_TEXTS["TAKEN_OVER"])
    wait_until(lambda: len(traffic.polls()) >= n + 1, page, what="받기 뒤 바로 폴링")
    settle(page, traffic)
    _expect_buttons(page, "TAKEN_OVER")
    last = lines(page).last
    expect(last).to_have_attribute("data-speaker", "SYSTEM")
    expect(last.locator(".call-speaker")).to_have_text(SPEAKERS["SYSTEM"])
    expect(last.locator(".call-text")).to_have_text(TEXT_TAKEOVER_LINE)
    _expect_lines_match_server(page, live_server_calling, call_id)

    m = len(traffic.polls())
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(traffic.polls()) == m + 1, page, what="받은 뒤 폴링")
    settle(page, traffic)
    hangup(page).click()
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    _expect_buttons(page, "ENDED")


def test_ac27_5_buttons_locked_while_request_runs_and_polling_goes_on(
    page: Page, live_server_calling
):
    """9.2 `callBusy`·9.4 "버튼 요청 중": 누르는 동안 끊기·내가 받기 모두 막히고, 상태 문구는
    그대로,
    폴링은 이어진다. 9.6 (다): 빠르게 두 번 눌러도 요청은 하나."""
    traffic, _, _ = _open_in_progress(page, live_server_calling)
    gate = Gate(page, HANGUP_URL)
    gate.hold_next()
    hangup(page).dblclick()
    wait_until(lambda: len(gate.held) == 1, page, what="끊기 요청")
    expect(hangup(page)).to_be_disabled()
    expect(takeover(page)).to_be_disabled()
    expect(status(page)).to_have_text(STATUS_TEXTS["IN_PROGRESS"])
    n = len(traffic.polls())
    page.clock.run_for(CALL_POLL_MS)
    wait_until(lambda: len(traffic.polls()) == n + 1, page, what="버튼 요청 중 폴링")
    settle(page, traffic)
    expect(hangup(page)).to_be_disabled()
    expect(takeover(page)).to_be_disabled()
    gate.release(0)
    expect(status(page)).to_have_text(ended_text("HUNG_UP"))
    page.wait_for_timeout(300)
    assert len(gate.requests) == 1, gate.requests
    assert len(traffic.posts(HANGUP_URL)) == 1
    assert [c[0] for c in port_calls(live_server_calling)].count("hang_up") == 1


@pytest.mark.parametrize("button", ["hangup", "takeover"])
def test_ac27_5_already_ended_409_shows_text_and_polls_once(
    page: Page, live_server_calling, button
):
    """5.7·9.6 (다): 화면이 모르는 새 서버에서 끝난 통화에 끊기·내가 받기 → 409
    `CALL_ALREADY_ENDED`.
    에러 대신 "이미 끝난 통화예요."를 `#call-notice`에 보이고 한 번 폴링해 끝난 상태를 보인다."""
    traffic, _, _ = _open_in_progress(page, live_server_calling)
    run_calls(live_server_calling, 11)  # 서버에서 끝남. 화면은 아직 모름(시계 멈춤)
    expect(status(page)).to_have_text(STATUS_TEXTS["IN_PROGRESS"])
    n = len(traffic.polls())
    (hangup if button == "hangup" else takeover)(page).click()
    expect(page.locator("#call-notice")).to_have_text(TEXT_CALL_ALREADY_ENDED)
    wait_until(lambda: len(traffic.polls()) == n + 1, page, what="409 뒤 폴링")
    settle(page, traffic)
    expect(status(page)).to_have_text(ended_text("COMPLETED"))
    _expect_buttons(page, "ENDED")
    page.clock.run_for(CALL_POLL_MS * 5)
    page.wait_for_timeout(300)
    assert len(traffic.polls()) == n + 1


@pytest.mark.parametrize(
    ("button", "code", "http", "text"),
    [
        ("hangup", "CALL_CONTROL_FAILED", 503, TEXT_CALL_CONTROL_FAILED),
        ("takeover", "CALL_CONTROL_FAILED", 503, TEXT_CALL_CONTROL_FAILED),
        ("hangup", "CALL_NOT_FOUND", 404, TEXT_CALL_NOT_FOUND),
    ],
)
def test_ac27_5_control_errors_show_policy_text_and_keep_state(
    page: Page, live_server_calling, button, code, http, text
):
    """5.7·9.8: 503 `CALL_CONTROL_FAILED`·404 `CALL_NOT_FOUND` → `#call-notice`에 정책서 8장 문구,
    상태·버튼은 그대로(다시 누를 수 있음). 다시 누르면 실제 서버로 가서 바뀐다."""
    _open_in_progress(page, live_server_calling)
    url = HANGUP_URL if button == "hangup" else TAKEOVER_URL
    gate = Gate(page, url)
    gate.fulfill_next(error_body(code), http)
    target = hangup(page) if button == "hangup" else takeover(page)
    target.click()
    expect(page.locator("#call-notice")).to_have_text(text)
    expect(status(page)).to_have_text(STATUS_TEXTS["IN_PROGRESS"])
    _expect_buttons(page, "IN_PROGRESS")
    target.click()
    want = "HUNG_UP" if button == "hangup" else None
    if want:
        expect(status(page)).to_have_text(ended_text(want))
    else:
        expect(status(page)).to_have_text(STATUS_TEXTS["TAKEN_OVER"])
    assert len(gate.requests) == 2
