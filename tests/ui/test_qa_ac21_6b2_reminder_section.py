"""QA 인수 테스트: KAN-48 PR 6b-2 "알림과 기록" 보기의 알림 칸 (`AC21-1`, `AC21-8`, `AC20-5`).

기준: spec `docs/specs/KAN-48/spec.md` 4.3(알림 칸이 활동 기록 위), 7.1(한국 시간 `M월 D일 HH:mm`),
7.3(다가오는 알림: `upcoming[]` 순서 그대로, 제목·시각·"끄기"(`aria-label` "{제목} 알림 끄기"),
빈 글자, 끄기 요청과 다시 읽기, 실패 문구, 최근 알림: 시각은 `fired_at` 없으면 `remind_at`, 상태
글자 보냄·늦은 알림·놓침, `#reminder-notice`, 폴링 실패는 조용히), 3.8(끄기 뒤 초점: 다음 줄 "끄기",
앞 줄, 목록 제목), 10.1(알림 끄기 성공·404 → 할 일 목록, 오늘 요약, 다가오는 알림), 16장(390px,
44px, 가로 스크롤 없음), 3.3(글자 대비 4.5), 2.2-5(POL-22 글자로만), 기획서 `AC21-1`·`AC21-8`·
`AC20-5`, 정책서 8장 문구.

선택자는 PR #49 "QA용 선택자" 표와 접근성 이름만 쓴다. 애플리케이션 코드와 Dev 화면 테스트는
읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Browser, Page, expect

from app.application.ports import LlmResponse
from tests.ui.ac6_helpers import (
    USER_ID,
    api,
    api_create_conversation,
    api_todos,
    messages,
    open_with_stored_id,
    show_view,
    tool_call,
)
from tests.ui.kan48_6b_helpers import (
    ReminderRequests,
    next_poll,
    open_records,
    pause_page_clock,
    seed_reminder,
    send_due,
    wait_settled,
)
from tests.ui.qa_kan42_helpers import wait_until
from tests.ui.qa_kan48_6b2_helpers import (
    LABEL_LATE,
    LABEL_MISSED,
    LABEL_SENT,
    TEXT_CLEAR,
    TEXT_INTERNAL_ERROR,
    TEXT_NEW,
    TEXT_RECENT,
    TEXT_RECENT_EMPTY,
    TEXT_SECTION,
    TEXT_TODO_NOT_FOUND,
    TEXT_UPCOMING,
    TEXT_UPCOMING_EMPTY,
    TODO_BRIEFING,
    TODO_LIST,
    ReminderFeed,
    Requests,
    active_label,
    body,
    clear_in,
    clear_name,
    ids_of,
    item,
    recent_empty,
    recent_new_rows,
    recent_rows,
    reminder_notice,
    section,
    upcoming_empty,
    upcoming_item,
    upcoming_row,
    upcoming_rows,
)
from tests.ui.qa_kan48_6b_helpers import api_delete_todo, text_contrast, todo_row
from tests.ui.qa_kan48_helpers import NARROW, has_horizontal_scroll
from tests.ui.qa_kan48_stream_helpers import input_box, send_btn

pytestmark = pytest.mark.ui

REMINDER_LIST = re.compile(r"/v1/reminders(\?.*)?$")


def _api_reminders(base_url: str, user: str = USER_ID) -> dict:
    with api(base_url, user) as c:
        r = c.get("/v1/reminders")
    assert r.status_code == 200, r.text
    return r.json()


def _todo(base_url: str, todo_id: str) -> dict | None:
    return next((t for t in api_todos(base_url) if t["id"] == todo_id), None)


def _notice_shown(page: Page) -> bool:
    """`#reminder-notice`에 글자가 보이는지(숨었거나 비었으면 False)."""
    n = reminder_notice(page)
    return n.is_visible() and n.inner_text().strip() != ""


def _open_records(page: Page, live_server) -> None:
    open_with_stored_id(page, live_server.url)
    open_records(page)


# ---- 4.3 배치, 7.3 빈 글자 ----


def test_spec_4_3_reminder_section_above_activity_with_headings(page: Page, live_server):
    """4.3: "알림과 기록" 보기 위에서 아래로 `#reminder-section`(제목 "알림"), `#activity-section`.
    7.3·12.3: "다가오는 알림"(`#upcoming-title`, `tabindex=-1`), "최근 알림", `#reminder-notice`
    `role=alert`."""
    _open_records(page, live_server)
    sec = section(page)
    expect(sec).to_be_visible()
    expect(sec.get_by_role("heading", level=2, name=TEXT_SECTION, exact=True)).to_be_visible()
    upcoming_title = page.locator("#upcoming-title")
    expect(upcoming_title).to_have_text(TEXT_UPCOMING)
    expect(upcoming_title).to_have_attribute("tabindex", "-1")
    expect(sec.get_by_role("heading", level=3, name=TEXT_UPCOMING, exact=True)).to_be_visible()
    expect(page.locator("#recent-title")).to_have_text(TEXT_RECENT)
    expect(sec.get_by_role("heading", level=3, name=TEXT_RECENT, exact=True)).to_be_visible()
    expect(reminder_notice(page)).to_have_attribute("role", "alert")
    order = page.evaluate(
        """() => {
            const r = document.getElementById('reminder-section');
            const a = document.getElementById('activity-section');
            return {
                before: !!(r.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING),
                rTop: r.getBoundingClientRect().top,
                aTop: a.getBoundingClientRect().top,
                sameView: !!r.closest('#view-records') && !!a.closest('#view-records'),
            };
        }"""
    )
    assert order["before"] and order["sameView"], order
    assert order["rTop"] < order["aTop"], order


def test_spec_7_3_empty_texts_when_no_reminders(page: Page, live_server):
    """7.3: 비면 "다가오는 알림이 없어요", "지난 하루 동안 보낸 알림이 없어요"."""
    _open_records(page, live_server)
    expect(upcoming_empty(page)).to_be_visible()
    expect(upcoming_empty(page)).to_have_text(TEXT_UPCOMING_EMPTY)
    expect(recent_empty(page)).to_be_visible()
    expect(recent_empty(page)).to_have_text(TEXT_RECENT_EMPTY)
    expect(upcoming_rows(page)).to_have_count(0)
    expect(recent_rows(page)).to_have_count(0)
    page.wait_for_timeout(300)
    assert not _notice_shown(page)


# ---- AC21-1 화면: 다가오는 알림 ----


def test_ac21_1_upcoming_shows_title_and_kst_time_in_server_order(browser: Browser, live_server):
    """`AC21-1`·7.1·7.3: 다가오는 알림에 제목과 한국 시간(`M월 D일 HH:mm`, 연도 없음). 순서는
    `upcoming[]` 그대로. 브라우저 시간대가 한국이 아니어도 한국 시간. 제목은 글자로만(POL-22)."""
    cases = [
        ("새해 인사", "2027-01-01T08:00:00+09:00", "1월 1일 08:00"),
        ("보고서", "2026-12-13T09:05:00+09:00", "12월 13일 09:05"),
        ("<b>굵게</b> & 끝", "2026-12-12T13:00:00+09:00", "12월 12일 13:00"),
        ("새벽 운동", "2026-12-13T00:30:00+09:00", "12월 13일 00:30"),
    ]
    ids = {seed_reminder(live_server, t, at): (t, want) for t, at, want in cases}
    server_order = [r["todo_id"] for r in _api_reminders(live_server.url)["upcoming"]]
    assert sorted(server_order) == sorted(ids)

    context = browser.new_context(
        timezone_id="America/Los_Angeles", viewport={"width": 1280, "height": 900}
    )
    try:
        page = context.new_page()
        _open_records(page, live_server)
        expect(upcoming_rows(page)).to_have_count(len(cases))
        assert ids_of(upcoming_rows(page)) == server_order
        for todo_id, (title, want) in ids.items():
            row = upcoming_row(page, todo_id)
            expect(row.locator(".reminder-title")).to_have_text(title)
            expect(row.locator(".reminder-time")).to_have_text(want)
            button = clear_in(row)
            expect(button).to_have_text(TEXT_CLEAR)
            expect(button).to_have_accessible_name(clear_name(title))
            assert "2026" not in row.inner_text() and "2027" not in row.inner_text()
        assert page.locator("#reminder-section b").count() == 0
        expect(upcoming_empty(page)).to_be_hidden()
    finally:
        context.close()


def test_ac21_1_reminder_set_in_chat_shows_in_upcoming_without_reload(page: Page, live_server):
    """`AC21-1`·W-7: 대화에서 알림 도구가 시각을 정하면, 보내기 `done` 뒤 다가오는 알림을 다시 읽어
    (폴링 회차 없이) 다가오는 알림에 시각이 보인다."""
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, USER_ID, "보고서", None)
        uow.commit()
    live_server.clock.advance(seconds=1)
    api_create_conversation(live_server.url)
    live_server.fake_llm.queue(
        tool_call("update_todo", {"todo_id": todo.id, "remind_at": "2026-12-13T09:00:00+09:00"}),
        LlmResponse(text="내일 오전 9시에 알려 드릴게요."),
    )
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    expect(upcoming_rows(page)).to_have_count(0)

    input_box(page).fill("보고서 내일 오전 9시에 알려줘")
    send_btn(page).click()
    expect(messages(page)).to_have_count(2)
    wait_settled(page, reqs, 2)
    open_records(page)
    row = upcoming_row(page, todo.id)
    expect(row.locator(".reminder-title")).to_have_text("보고서")
    expect(row.locator(".reminder-time")).to_have_text("12월 13일 09:00")


# ---- 7.3 최근 알림 ----


def test_spec_7_3_recent_labels_and_times_from_real_server(page: Page, live_server):
    """7.3 표: `SENT`·`late=false` "보냄", `SENT`·`late=true` "늦은 알림"(W-25), `MISSED` "놓침".
    시각은 `fired_at`(한국 시간). 실제 확인 작업으로 만든 세 상태, 서버 순서(`fired_at`
    내림차순)."""
    missed = seed_reminder(live_server, "놓친 알림", "2026-12-12T12:01:00+09:00")
    sent = seed_reminder(live_server, "제때 알림", "2026-12-13T12:30:00+09:00")
    late = seed_reminder(live_server, "늦은 알림 일", "2026-12-13T12:40:00+09:00")
    for when in (
        datetime(2026, 12, 13, 3, 2, 30, tzinfo=UTC),  # 놓친 알림 + 24시간 1분 30초
        datetime(2026, 12, 13, 3, 30, 5, tzinfo=UTC),  # 제때
        datetime(2026, 12, 13, 3, 45, 30, tzinfo=UTC),  # 늦은 알림 일 + 5분 30초
    ):
        live_server.clock.set(when)
        send_due(live_server)
    fired = _api_reminders(live_server.url)["fired"]
    assert [f["todo_id"] for f in fired] == [late, sent, missed], fired

    _open_records(page, live_server)
    expect(recent_rows(page)).to_have_count(3)
    assert ids_of(recent_rows(page)) == [late, sent, missed]
    want = [
        ("늦은 알림 일", LABEL_LATE, "12월 13일 12:45"),
        ("제때 알림", LABEL_SENT, "12월 13일 12:30"),
        ("놓친 알림", LABEL_MISSED, "12월 13일 12:02"),
    ]
    for i, (title, label, when) in enumerate(want):
        row = recent_rows(page).nth(i)
        expect(row).to_contain_text(title)
        expect(row).to_contain_text(when)
        expect(row.locator(".reminder-state")).to_have_text(label)
        expect(clear_in(row)).to_have_count(0)
    expect(recent_new_rows(page)).to_have_count(0)
    expect(recent_empty(page)).to_be_hidden()
    expect(upcoming_rows(page)).to_have_count(0)
    expect(upcoming_empty(page)).to_be_visible()


def test_spec_7_3_recent_time_falls_back_to_remind_at_and_title_is_plain_text(
    page: Page, live_server
):
    """7.3: 시각은 `fired_at`, 없으면 `remind_at`. 제목은 글자로만(POL-22)."""
    first = body(
        "2026-12-12T03:00:00Z",
        fired=[
            item(
                "r1",
                "<i>기울임</i> 제목",
                remind_at="2026-12-12T00:30:00Z",
                fired_at="2026-12-12T02:45:00Z",
            ),
            item(
                "r2",
                "시각 없는 기록",
                remind_at="2026-12-11T23:10:00Z",
                fired_at=None,
                state="MISSED",
            ),
        ],
    )
    page.route(
        "**/v1/reminders*",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps(first)
        ),
    )
    _open_records(page, live_server)
    expect(recent_rows(page)).to_have_count(2)
    r1, r2 = recent_rows(page).nth(0), recent_rows(page).nth(1)
    expect(r1).to_contain_text("<i>기울임</i> 제목")
    expect(r1).to_contain_text("12월 12일 11:45")
    expect(r1).not_to_contain_text("09:30")
    expect(r2).to_contain_text("12월 12일 08:10")
    expect(r2.locator(".reminder-state")).to_have_text(LABEL_MISSED)
    assert page.locator("#reminder-section i").count() == 0


# ---- AC21-8 다가오는 알림 "끄기" ----


def test_ac21_8_clear_from_upcoming_patches_null_rereads_and_moves_focus(page: Page, live_server):
    """7.3·W-14: 확인 없이 `PATCH v1/todos/{id}` `{"remind_at": null}`. 성공하면 다가오는 알림,
    할 일 목록, 오늘 요약을 다시 읽는다(10.1). 3.8: 그 줄이 없어지면 초점은 다음 줄 "끄기", 없으면
    앞 줄, 그것도 없으면 목록 제목."""
    ids = [
        seed_reminder(live_server, "첫째 알림 일", "2026-12-13T09:00:00+09:00"),
        seed_reminder(live_server, "둘째 알림 일", "2026-12-13T10:00:00+09:00"),
        seed_reminder(live_server, "셋째 알림 일", "2026-12-13T11:00:00+09:00"),
    ]
    titles = dict(zip(ids, ["첫째 알림 일", "둘째 알림 일", "셋째 알림 일"], strict=True))
    dialogs: list = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    patches: list = []
    page.on(
        "request",
        lambda r: patches.append((r.url, r.post_data)) if r.method == "PATCH" else None,
    )
    rec = Requests(page)
    _open_records(page, live_server)
    expect(upcoming_rows(page)).to_have_count(3)
    order = ids_of(upcoming_rows(page))

    mark = rec.mark()
    clear_in(upcoming_row(page, order[1])).click()
    expect(upcoming_row(page, order[1])).to_have_count(0)
    expect(upcoming_rows(page)).to_have_count(2)
    expect(page.get_by_role("button", name=clear_name(titles[order[2]]))).to_be_focused()
    assert dialogs == []
    assert len(patches) == 1
    assert patches[0][0].endswith(f"/v1/todos/{order[1]}")
    assert json.loads(patches[0][1]) == {"remind_at": None}
    wait_until(
        lambda: rec.count(REMINDER_LIST, since=mark) >= 1, page, what="다가오는 알림 다시 읽기"
    )
    wait_until(lambda: rec.count(TODO_LIST, since=mark) >= 1, page, what="할 일 목록 다시 읽기")
    wait_until(lambda: rec.count(TODO_BRIEFING, since=mark) >= 1, page, what="오늘 요약 다시 읽기")
    cleared = _todo(live_server.url, order[1])
    assert cleared is not None and cleared["remind_at"] is None

    page.keyboard.press("Enter")  # 초점이 셋째 줄 "끄기"에 있음 → 마지막 줄을 끔
    expect(upcoming_row(page, order[2])).to_have_count(0)
    expect(page.get_by_role("button", name=clear_name(titles[order[0]]))).to_be_focused()

    clear_in(upcoming_row(page, order[0])).click()
    expect(upcoming_rows(page)).to_have_count(0)
    expect(page.locator("#upcoming-title")).to_be_focused()
    expect(upcoming_empty(page)).to_have_text(TEXT_UPCOMING_EMPTY)

    show_view(page, "할 일")
    for todo_id in ids:
        expect(todo_row(page, todo_id)).to_be_visible()
        expect(todo_row(page, todo_id).locator(".reminder")).to_have_count(0)


def test_spec_7_3_clear_404_shows_text_and_rereads_upcoming_and_todos(page: Page, live_server):
    """7.3: 실패하면 `#reminder-notice`에 문구, `TODO_NOT_FOUND`면 다가오는 알림을 다시 읽음.
    10.1: 알림 끄기 404 → 할 일 목록, 오늘 요약, 다가오는 알림."""
    gone = seed_reminder(live_server, "이미 지운 일", "2026-12-13T09:00:00+09:00")
    keep = seed_reminder(live_server, "남은 일", "2026-12-13T10:00:00+09:00")
    rec = Requests(page)
    _open_records(page, live_server)
    expect(upcoming_rows(page)).to_have_count(2)
    api_delete_todo(live_server.url, gone)

    mark = rec.mark()
    clear_in(upcoming_row(page, gone)).click()
    expect(reminder_notice(page)).to_have_text(TEXT_TODO_NOT_FOUND)
    expect(upcoming_row(page, gone)).to_have_count(0)
    expect(upcoming_row(page, keep)).to_have_count(1)
    wait_until(
        lambda: rec.count(REMINDER_LIST, since=mark) >= 1, page, what="다가오는 알림 다시 읽기"
    )
    wait_until(lambda: rec.count(TODO_LIST, since=mark) >= 1, page, what="할 일 목록 다시 읽기")
    wait_until(lambda: rec.count(TODO_BRIEFING, since=mark) >= 1, page, what="오늘 요약 다시 읽기")


@pytest.mark.parametrize("failure", ["500", "network"])
def test_spec_7_3_clear_other_failure_shows_text_and_keeps_row(page: Page, live_server, failure):
    """7.3: 그 밖의 실패 → `#reminder-notice`에 정책서 문구, 줄과 "끄기"는 그대로, 서버 값
    그대로."""
    todo_id = seed_reminder(live_server, "실패할 끄기", "2026-12-13T09:00:00+09:00")

    def handler(route) -> None:
        if route.request.method != "PATCH":
            route.continue_()
        elif failure == "500":
            route.fulfill(
                status=500,
                content_type="application/json",
                body=json.dumps({"error": {"code": "INTERNAL_ERROR", "message": "x"}}),
            )
        else:
            route.abort()

    page.route(f"**/v1/todos/{todo_id}", handler)
    _open_records(page, live_server)
    clear_in(upcoming_row(page, todo_id)).click()
    expect(reminder_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    row = upcoming_row(page, todo_id)
    expect(row).to_have_count(1)
    expect(clear_in(row)).to_be_enabled()
    assert _todo(live_server.url, todo_id)["remind_at"] is not None


def test_spec_7_3_poll_failure_is_silent_and_next_round_reads_again(page: Page, live_server):
    """7.3: 폴링 실패는 조용히 넘기고(문구를 띄우지 않음) 다음 회차에 다시 읽는다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    feed = ReminderFeed(
        page, body("2026-12-12T03:00:01Z", upcoming=[upcoming_item("u1", "처음 알림")])
    )
    _open_records(page, live_server)
    wait_settled(page, reqs, 1)
    expect(upcoming_rows(page)).to_have_count(1)

    feed.fail_next(500, "INTERNAL_ERROR")
    next_poll(page, reqs)
    page.wait_for_timeout(300)
    assert not _notice_shown(page)
    assert ids_of(upcoming_rows(page)) == ["u1"]

    feed.body = body("2026-12-12T03:00:30Z", upcoming=[upcoming_item("u2", "다음 회차 알림")])
    next_poll(page, reqs)
    expect(upcoming_row(page, "u2")).to_have_count(1)
    expect(upcoming_row(page, "u1")).to_have_count(0)
    assert not _notice_shown(page)


# ---- AC20-5, 16장, 3.3 ----


def test_ac20_5_narrow_keyboard_only_clears_upcoming_with_visible_focus(
    browser: Browser, live_server
):
    """`AC20-5`·3.8·14장: 폭 390px, 키보드만으로 보기 탭(화살표)과 다가오는 알림 "끄기". 정지점마다
    초점 고리 실선. 끈 뒤 초점은 다음 줄 "끄기". 가로 스크롤 없음."""
    a = seed_reminder(live_server, "키보드 첫째", "2026-12-13T09:00:00+09:00")
    b = seed_reminder(live_server, "키보드 둘째", "2026-12-13T10:00:00+09:00")
    context = browser.new_context(viewport=NARROW)
    try:
        page = context.new_page()
        open_with_stored_id(page, live_server.url)
        expect(upcoming_rows(page)).to_have_count(2)
        first, second = ids_of(upcoming_rows(page))
        names = {a: "키보드 첫째", b: "키보드 둘째"}

        def tab_until(done) -> dict:
            for _ in range(80):
                page.keyboard.press("Tab")
                info = active_label(page)
                if info["body"]:
                    continue
                assert info["outline"] == "solid", info
                if done(info):
                    return info
            raise AssertionError("Tab으로 목표에 닿지 못함")

        tab_until(lambda i: i["id"] == "tab-chat")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowRight")
        expect(page.locator("#tab-records")).to_have_attribute("aria-selected", "true")
        expect(page.locator("#tab-records")).to_be_focused()
        tab_until(lambda i: i["label"] == clear_name(names[first]))
        page.keyboard.press("Enter")
        expect(upcoming_row(page, first)).to_have_count(0)
        expect(page.get_by_role("button", name=clear_name(names[second]))).to_be_focused()
        assert not has_horizontal_scroll(page)
    finally:
        context.close()


def test_spec_16_narrow_reminder_rows_tap_size_and_no_horizontal_scroll(
    browser: Browser, live_server
):
    """16장: 폭 390px에서 가로 스크롤 없음, 버튼 높이 44px 이상. 긴 제목도."""
    long = "아주 긴 제목 " * 12
    first = body(
        "2026-12-12T03:00:00Z",
        upcoming=[upcoming_item("u1", long), upcoming_item("u2", "짧은 일")],
        fired=[item("f1", long, late=True), item("f2", "보낸 일")],
    )
    context = browser.new_context(viewport=NARROW)
    try:
        page = context.new_page()
        page.route(
            "**/v1/reminders*",
            lambda route: route.fulfill(
                status=200, content_type="application/json", body=json.dumps(first)
            ),
        )
        _open_records(page, live_server)
        expect(upcoming_rows(page)).to_have_count(2)
        expect(recent_rows(page)).to_have_count(2)
        for i in range(2):
            box = clear_in(upcoming_rows(page).nth(i)).bounding_box()
            assert box is not None and box["height"] >= 44, box
        assert not has_horizontal_scroll(page)
    finally:
        context.close()


def test_spec_3_3_reminder_texts_contrast_including_new_highlight(page: Page, live_server):
    """3.3·POL-54: 글자 대비 4.5 이상. 새 알림 줄(`.is-new`, `success-bg`)의 글자와 "새 알림"도.
    7.3: 색만으로 알리지 않는다(글자 "새 알림")."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    feed = ReminderFeed(
        page,
        body(
            "2026-12-12T03:00:01Z",
            upcoming=[upcoming_item("u1", "다가올 일")],
            fired=[item("old", "지난 알림", fired_at="2026-12-12T02:50:00Z")],
        ),
    )
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    feed.body = body(
        "2026-12-12T03:00:30Z",
        upcoming=[upcoming_item("u1", "다가올 일")],
        # 서버는 since(02:59:01) 뒤에 보낸 것만 준다. "old"는 화면이 모아 둔 목록에 남는다.
        # 본 알림 정리(KAN-55 6.2) 뒤 다시 오면 새것으로 세므로 서버처럼 빼 둔다
        fired=[item("new", "새로 온 알림", fired_at="2026-12-12T03:00:20Z", late=True)],
    )
    next_poll(page, reqs)
    open_records(page)
    new_row = recent_new_rows(page)
    expect(new_row).to_have_count(1)
    expect(new_row.locator(".reminder-new")).to_have_text(TEXT_NEW)
    old_row = page.locator('#recent-reminders li.reminder-row[data-todo-id="old"]')
    targets = [
        new_row.locator(".reminder-new"),
        new_row.locator(".reminder-state"),
        old_row.locator(".reminder-state"),
        upcoming_rows(page).first.locator(".reminder-title"),
        upcoming_rows(page).first.locator(".reminder-time"),
        clear_in(upcoming_rows(page).first),
    ]
    for target in targets:
        ratio = text_contrast(target)
        assert ratio >= 4.5, (target, ratio)
