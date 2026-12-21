"""KAN-56 통화 기록 화면 (PR 12b, `AC27-7` 화면).

spec `docs/specs/KAN-56/spec.md` 9.3(통화 기록), 9.5(통화가 끝나면 목록 다시 읽기),
9.6 꼴(늦은 응답, 사용자 바꿈), 9.7(선택자), 5.3·5.4(목록에는 번호 없음, 한 건은 열람 기록 한 줄).
CI `ui`에서만 돈다.
"""

from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import Page, Route, expect

from app.adapters.outbound.persistence.orm import CallAccessLogRow
from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.call_helpers import ask_call, call_card, call_panel, run_calls
from tests.ui.kan42_helpers import decide_via_api, error_route, wait_until

pytestmark = pytest.mark.ui

LIST_URL = re.compile(r"/v1/calls\?limit=20(&cursor=[^&]+)?$")  # 기록 목록 (한 쪽 20줄)
DETAIL_URL = re.compile(r"/v1/calls/[^/?]+\?after_seq=0$")
TEXT_HELP = (
    "연습 통화 기록이에요. 받아쓰기와 요약은 통화가 끝나고 30일 뒤 지워져요. 녹음은 하지 않아요."
)
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."


def _ended_call(live_server) -> str:
    """통화 요청 → 허용(API) → 각본 answer가 11초에 끝냄. 통화 id."""
    _, approval = ask_call(live_server)
    decide_via_api(live_server, approval["id"], "ONCE")
    run_calls(live_server, 11)
    return approval["call"]["id"]


def _open_records(page: Page) -> None:
    page.locator("#tab-records").click()
    expect(page.locator("#call-section")).to_be_visible()


def _rows(page: Page):
    return page.locator("#call-list li.call-row")


def _row(page: Page, call_id: str):
    return page.locator(f'#call-list li.call-row[data-call-id="{call_id}"]')


def _dialog(page: Page):
    return page.locator("dialog#call-dialog")


def _access_logs(live_server, call_id: str) -> int:
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        rows = uow.session.query(CallAccessLogRow).filter(CallAccessLogRow.call_id == call_id)
        return rows.count()


def _change_user(page: Page, user_id: str) -> None:
    page.locator("#change-user").click()
    page.get_by_label("사용자 ID", exact=True).fill(user_id)
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(page.locator("#user-id-label")).to_have_text(user_id)


def _fulfill(route: Route, body: dict) -> None:
    route.fulfill(status=200, content_type="application/json", body=json.dumps(body))


def _item(call_id: str, callee: str) -> dict:
    return {
        "id": call_id,
        "practice": True,
        "status": "ENDED",
        "end_reason": "COMPLETED",
        "callee_name": callee,
        "purpose": "RESERVATION",
        "placed_at": "2026-12-12T03:00:00Z",
        "ended_at": "2026-12-12T03:00:11Z",
        "conversation_id": "qa-conversation",
        "content_deleted": False,
    }


def _detail(call_id: str, callee: str) -> dict:
    return {
        **_item(call_id, callee),
        "phone_number": "010-1234-5678",
        "task": "자리 묻기",
        "share": [],
        "caller_name": None,
        "expected_minutes": 3,
        "started_at": "2026-12-12T03:00:01Z",
        "taken_over_at": None,
        "lines": [
            {"seq": 1, "speaker": "AI", "text": f"{callee} 줄", "at": "2026-12-12T03:00:01Z"}
        ],
        "last_seq": 1,
        "summary": f"{callee} 요약",
    }


# ---- 칸과 빈 목록 ----


def test_ac27_7_records_section_texts_and_empty_list(page: Page, live_server_calling):
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)

    expect(page.locator("#call-records-title")).to_have_text("통화 기록")
    expect(page.locator("#call-section")).to_contain_text(TEXT_HELP)
    expect(page.locator("#call-empty")).to_have_text("아직 건 통화가 없어요.")
    expect(page.locator("#call-empty")).to_be_visible()
    expect(_rows(page)).to_have_count(0)
    expect(page.locator("#call-more")).to_be_hidden()
    expect(page.locator("#call-records-notice")).to_be_hidden()


# ---- 목록 줄 (AC27-7, 5.3: 번호 없음) ----


def test_ac27_7_row_shows_callee_purpose_status_time_and_badge_without_number(
    page: Page, live_server_calling
):
    call_id = _ended_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)

    row = _row(page, call_id)
    expect(row).to_have_count(1)
    expect(row.locator(".call-practice-badge")).to_have_text("연습 통화")
    expect(row.locator("button.call-open .call-what")).to_have_text(
        "정비소 · 문의 · 끝남 · 통화를 마쳤어요."
    )
    expect(row.locator("button.call-open .call-time")).to_have_text("12월 12일 오후 12:00")
    expect(page.locator("#call-empty")).to_be_hidden()
    assert "010" not in page.locator("#call-section").inner_text()  # 목록에는 번호가 없다
    # 목록은 열람 기록을 남기지 않는다 (W-10)
    assert _access_logs(live_server_calling, call_id) == 0


# ---- 한 건 창 (AC27-7, 5.4) ----


def test_ac27_7_row_opens_dialog_with_number_lines_and_summary(page: Page, live_server_calling):
    call_id = _ended_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    opener = _row(page, call_id).locator("button.call-open")
    opener.click()

    dialog = _dialog(page)
    expect(dialog).to_be_visible()
    expect(page.locator("#call-dialog-title")).to_have_text("정비소 통화")
    card = dialog.locator("dl.call-card")
    expect(card.locator('dd[data-field="phone"]')).to_have_text("010-1234-5678")
    expect(card.locator('dd[data-field="callee"]')).to_have_text("정비소")
    expect(card.locator('dd[data-field="purpose"]')).to_have_text("문의 · 수리 끝났는지 묻기")
    expect(card.locator('dd[data-field="share"]')).to_have_text("차량 번호: 12가3456")
    expect(card.locator('dd[data-field="caller"]')).to_have_text("비워 둠 (고객님으로 불러요)")
    # 기대 바뀜 (KAN-62 D2, spec 6장·SQ-D3): 한 건 응답에 두 칸이 들어가 일곱 칸(화면 파일 그대로)
    expect(card.locator("dt")).to_have_text(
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
    lines = page.locator("#call-dialog-lines li.call-line")
    expect(lines.first).to_have_attribute("data-speaker", "AI")
    expect(lines.first.locator(".call-speaker")).to_have_text("AI 비서")
    callee_lines = page.locator("#call-dialog-lines li.call-line[data-speaker=CALLEE]")
    expect(callee_lines.first).to_be_visible()
    summary = page.locator("#call-dialog-summary")
    expect(summary).to_contain_text("[연습 통화] 정비소 · 문의")
    expect(summary).to_contain_text("결과: 통화를 마쳤어요.")
    expect(page.locator('[data-testid="call-content-deleted"]')).to_be_hidden()
    assert _access_logs(live_server_calling, call_id) == 1  # 창은 GET 한 번

    # 상단 바를 가리지 않는다 (이용 안내와 같은 side-dialog 꼴)
    top = page.locator("header.topbar").bounding_box()
    box = dialog.bounding_box()
    assert top and box and box["y"] >= top["y"] + top["height"]

    close = page.locator("#close-call-dialog")
    expect(close).to_have_attribute("aria-label", "통화 기록 닫기")
    expect(close).to_be_focused()
    close.click()
    expect(dialog).to_be_hidden()
    expect(opener).to_be_focused()
    assert _access_logs(live_server_calling, call_id) == 1


def test_ac27_7_purged_call_dialog_shows_deleted_notice_only(page: Page, live_server_calling):
    call_id = _ended_call(live_server_calling)
    live_server_calling.clock.advance(days=30, minutes=1)
    live_server_calling.app.state.container.calls.purge(live_server_calling.clock.now())
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    _row(page, call_id).locator("button.call-open").click()

    expect(_dialog(page)).to_be_visible()
    deleted = page.locator('[data-testid="call-content-deleted"]')
    expect(deleted).to_be_visible()
    expect(deleted).to_have_text("받아쓰기와 요약은 30일이 지나 지웠어요.")
    expect(page.locator("#call-dialog-lines li.call-line")).to_have_count(0)
    expect(page.locator("#call-dialog-summary")).to_be_hidden()
    expect(_dialog(page).locator('dd[data-field="share"]')).to_have_text("없음")
    expect(_dialog(page).locator('dd[data-field="phone"]')).to_have_text("010-1234-5678")


def test_escape_closes_dialog(page: Page, live_server_calling):
    call_id = _ended_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    _row(page, call_id).locator("button.call-open").click()
    expect(_dialog(page)).to_be_visible()
    page.keyboard.press("Escape")
    expect(_dialog(page)).to_be_hidden()


def test_leaving_records_view_closes_dialog(page: Page, live_server_calling):
    call_id = _ended_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    _row(page, call_id).locator("button.call-open").click()
    expect(_dialog(page)).to_be_visible()
    page.locator("#tab-chat").click()
    expect(_dialog(page)).to_be_hidden()


# ---- 더 보기 (5.3 cursor) ----


def test_more_appends_next_page_and_locks_while_loading(page: Page, live_server_calling):
    urls: list[str] = []
    held: list[Route] = []

    def handle(route: Route) -> None:
        urls.append(route.request.url)
        if "cursor=" not in route.request.url:
            _fulfill(route, {"items": [_item("qa-a", "가게")], "next_cursor": "c1"})
        else:
            held.append(route)

    page.route(LIST_URL, handle)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    more = page.locator("#call-more")
    expect(_rows(page)).to_have_count(1)
    expect(more).to_have_text("더 보기")
    expect(more).to_be_visible()

    more.click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 더 보기 요청")
    assert urls[-1].endswith("cursor=c1")
    expect(more).to_be_disabled()
    _fulfill(held[0], {"items": [_item("qa-b", "식당")], "next_cursor": None})
    expect(_rows(page)).to_have_count(2)
    expect(_rows(page).nth(1)).to_have_attribute("data-call-id", "qa-b")
    expect(_rows(page).nth(1).locator(".call-what")).to_have_text(
        "식당 · 예약 · 끝남 · 통화를 마쳤어요."
    )
    expect(more).to_be_hidden()


# ---- 다시 읽기와 경합 (9.5, 9.6 꼴) ----


def test_reopening_records_drops_late_first_list_response(page: Page, live_server_calling):
    # (가) 늦게 온 앞 목록 응답은 버린다: 보기를 떠났다 돌아오면 새 요청의 응답만 쓴다
    held: list[Route] = []

    def handle(route: Route) -> None:
        if not held:
            held.append(route)
        else:
            _fulfill(route, {"items": [_item("qa-new", "새 응답")], "next_cursor": None})

    page.route(LIST_URL, handle)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    wait_until(lambda: len(held) == 1, page, what="붙잡은 첫 목록 요청")
    page.locator("#tab-chat").click()
    _open_records(page)
    expect(_rows(page)).to_have_count(1)
    expect(_rows(page).first).to_have_attribute("data-call-id", "qa-new")

    _fulfill(held[0], {"items": [_item("qa-old", "앞 응답")], "next_cursor": "c9"})
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(_rows(page)).to_have_count(1)
    expect(_rows(page).first).to_have_attribute("data-call-id", "qa-new")
    expect(page.locator("#call-more")).to_be_hidden()


def test_dialog_shows_last_clicked_row_when_first_answer_is_late(page: Page, live_server_calling):
    page.route(
        LIST_URL,
        lambda r: _fulfill(
            r, {"items": [_item("qa-a", "가게"), _item("qa-b", "식당")], "next_cursor": None}
        ),
    )
    held: list[Route] = []

    def detail(route: Route) -> None:
        if "/v1/calls/qa-a?" in route.request.url:
            held.append(route)
        else:
            _fulfill(route, _detail("qa-b", "식당"))

    page.route(DETAIL_URL, detail)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    _row(page, "qa-a").locator("button.call-open").click()
    wait_until(lambda: len(held) == 1, page, what="붙잡은 가게 한 건 요청")
    _row(page, "qa-b").locator("button.call-open").click()
    expect(page.locator("#call-dialog-title")).to_have_text("식당 통화")

    _fulfill(held[0], _detail("qa-a", "가게"))
    held[0].request.response()
    page.wait_for_timeout(300)
    expect(page.locator("#call-dialog-title")).to_have_text("식당 통화")
    expect(page.locator("#call-dialog-lines li.call-line .call-text")).to_have_text(["식당 줄"])


def test_call_end_rereads_open_records_list(page: Page, live_server_calling):
    # 9.5: 창의 통화가 끝나면(폴링 응답) 기록 보기가 열려 있을 때 목록도 다시 읽는다
    _, approval = ask_call(live_server_calling)
    decide_via_api(live_server_calling, approval["id"], "ONCE")
    call_id = approval["call"]["id"]
    open_with_stored_id(page, live_server_calling.url)
    expect(call_panel(page)).to_be_visible()
    _open_records(page)
    what = _row(page, call_id).locator(".call-what")
    expect(what).to_have_text("정비소 · 문의 · 통화 중 (AI 비서가 말하고 있어요)")

    run_calls(live_server_calling, 11)
    expect(page.locator("#call-status")).to_have_text("끝남 · 통화를 마쳤어요.")
    expect(what).to_have_text("정비소 · 문의 · 끝남 · 통화를 마쳤어요.")


def test_user_switch_closes_dialog_and_clears_list(page: Page, live_server_calling):
    call_id = _ended_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    _row(page, call_id).locator("button.call-open").click()
    expect(_dialog(page)).to_be_visible()

    _change_user(page, "bob")
    expect(_dialog(page)).to_be_hidden()
    _open_records(page)
    expect(page.locator("#call-empty")).to_be_visible()
    expect(_rows(page)).to_have_count(0)


def test_user_switch_leaves_no_previous_record_in_closed_dialog(page: Page, live_server_calling):
    # 리뷰 12b R-1: 닫힌 창(DOM)에도 앞 사용자의 번호·받아쓰기·요약이 남지 않는다
    call_id = _ended_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    _row(page, call_id).locator("button.call-open").click()
    expect(_dialog(page).locator('dd[data-field="phone"]')).to_have_text("010-1234-5678")

    _change_user(page, "bob")
    expect(_dialog(page)).to_be_hidden()
    text = _dialog(page).evaluate("(d) => d.textContent")
    assert "010-1234-5678" not in text
    assert "정비소" not in text
    expect(_dialog(page).locator("dl.call-card")).to_have_count(0)
    expect(page.locator("#call-dialog-lines li")).to_have_count(0)
    expect(page.locator("#call-dialog-summary")).to_have_text("")


# ---- 실패 (I-16) ----


def test_list_failure_shows_notice_and_next_open_clears_it(page: Page, live_server_calling):
    failing = {"on": True}

    def handle(route: Route) -> None:
        if failing["on"]:
            error_route(500, "INTERNAL_ERROR")(route)
        else:
            route.continue_()

    page.route(LIST_URL, handle)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    notice = page.locator("#call-records-notice")
    expect(notice).to_have_text(TEXT_INTERNAL_ERROR)
    expect(notice).to_have_attribute("role", "alert")
    expect(page.locator("#call-empty")).to_be_hidden()

    failing["on"] = False
    page.locator("#tab-chat").click()
    _open_records(page)
    expect(notice).to_be_hidden()
    expect(page.locator("#call-empty")).to_be_visible()


def test_detail_not_found_shows_text_and_keeps_dialog_closed(page: Page, live_server_calling):
    call_id = _ended_call(live_server_calling)
    page.route(DETAIL_URL, error_route(404, "CALL_NOT_FOUND"))
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    _row(page, call_id).locator("button.call-open").click()
    expect(page.locator("#call-records-notice")).to_have_text("통화 기록을 찾을 수 없어요.")
    expect(_dialog(page)).to_be_hidden()


def test_access_log_written_once_per_dialog_open(page: Page, live_server_calling):
    # 5.4: 창을 열 때마다 GET 한 번 → 열람 기록 한 줄씩
    call_id = _ended_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    _open_records(page)
    opener = _row(page, call_id).locator("button.call-open")
    for n in (1, 2):
        opener.click()
        expect(_dialog(page)).to_be_visible()
        wait_until(
            lambda n=n: _access_logs(live_server_calling, call_id) == n, page, what="열람 기록"
        )
        page.locator("#close-call-dialog").click()
        expect(_dialog(page)).to_be_hidden()
    page.wait_for_timeout(300)
    assert _access_logs(live_server_calling, call_id) == 2


# ---- 9.9 공용 화면: 도구 이름, 이용 안내 ----

GUIDE_CALL_LINE = (
    "전화 걸기(연습): 문의·예약·확인 전화를 부탁하면 승인 카드가 떠요. 한 번 허용해야 걸어요. "
    "하루 5통, 한 통 5분, 오전 9시부터 오후 8시 전까지예요. 승인 요청은 30분 뒤 사라져요. "
    "받아쓰기와 요약은 30일 뒤 지워지고 녹음은 하지 않아요. "
    "지금은 연습 통화라 실제로 전화가 걸리지 않아요."
)


def test_spec_9_9_call_card_top_line_and_activity_show_tool_name(page: Page, live_server_calling):
    # 12a에서 "request_call · 정비소"로 보이던 카드 위 줄과 활동 기록이 "전화 걸기"로 보인다
    ask_call(live_server_calling)
    open_with_stored_id(page, live_server_calling.url)
    expect(call_card(page).locator(".approval-what")).to_have_text("전화 걸기 · 정비소")

    _open_records(page)
    activity = page.locator("#activity-section li.activity-row .activity-what")
    expect(activity.first).to_have_text(re.compile(r"^전화 걸기 · "))
    expect(page.locator("#activity-section")).not_to_contain_text("request_call")


def test_spec_9_9_guide_ends_ai_section_with_call_line(page: Page, live_server_calling):
    open_with_stored_id(page, live_server_calling.url)
    page.locator("#open-guide").click()
    dialog = page.locator("#guide-dialog")
    expect(dialog).to_be_visible()
    sections = dialog.locator("section")
    expect(sections).to_have_count(5)
    ai = sections.filter(has=page.locator("h3", has_text="AI가 하는 일"))
    expect(ai).to_have_count(1)
    expect(ai.locator("li").last).to_have_text(GUIDE_CALL_LINE)
    expect(dialog.get_by_text(GUIDE_CALL_LINE, exact=True)).to_have_count(1)
