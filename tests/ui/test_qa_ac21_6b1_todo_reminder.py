"""QA 인수 테스트: KAN-48 PR 6b-1 할 일 줄 알림 표시와 "끄기" (S21, KAN-49).

기준: 기획서 `AC21-1`(화면: 할 일 목록에 시각), `AC21-8`(한국 시간, "끄기"). 정책서 8장 문구.
spec `docs/specs/KAN-48/spec.md` 7.1 시각 형식, 7.2 할 일 줄 표, 9장 "할 일 줄 알림 표시"·"끄기" 행,
10.1 "알림 끄기 성공"·"알림 끄기 404" 행(할 일 쪽), 3.8 키보드·초점, 3.3 대비, 16장 좁은 화면,
11장 `REMINDER_STATE_LABELS`·`REMINDER_TEXTS`, W-13, W-14. KAN-47 spec 8.1, KAN-49 PR 3a·3b 동작.
"다가오는 알림" 칸과 그 다시 읽기, 폴링은 6b-2 몫이라 보지 않는다(PR #48 본문, 리드 범위).
애플리케이션 코드와 Dev 화면 테스트는 읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Browser, Page, expect

from app.application.ports import LlmResponse
from tests.ui.ac6_helpers import (
    USER_ID,
    api_create_conversation,
    messages,
    open_with_stored_id,
    show_view,
    tool_call,
)
from tests.ui.qa_kan42_helpers import wait_until
from tests.ui.qa_kan48_6b_helpers import (
    LABEL_MISSED,
    LABEL_SCHEDULED,
    LABEL_SENT,
    TAB_ALL,
    TAB_DONE,
    TAB_OPEN,
    TAB_UPCOMING,
    TEXT_CLEAR,
    TODO_BRIEFING,
    TODO_LIST,
    TODO_UPCOMING,
    Recorder,
    add_todo,
    api_delete_todo,
    api_todo,
    clear_button,
    clear_name,
    complete_todo,
    fulfill_error,
    reminder,
    run_due,
    text_contrast,
    todo_path,
    todo_row,
    todo_tab,
)
from tests.ui.qa_kan48_helpers import NARROW, TAP_MIN, has_horizontal_scroll
from tests.ui.qa_kan48_stream_helpers import TEXT, input_box, select_conversation, send_btn

pytestmark = pytest.mark.ui

TEXT_TODO_NOT_FOUND = "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요."  # 정책서 8장


def _open_todos(page: Page, live_server) -> None:
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")


def _pick_tab(page: Page, index: int) -> None:
    tab = todo_tab(page, index)
    tab.click()
    expect(tab).to_have_attribute("aria-selected", "true")


def _expect_scheduled(page: Page, todo_id: str, title: str, when: str) -> None:
    row = todo_row(page, todo_id)
    expect(reminder(row)).to_have_count(1)
    expect(reminder(row)).to_have_text(f"{LABEL_SCHEDULED} {when}")
    button = clear_button(row)
    expect(button).to_have_count(1)
    expect(button).to_have_text(TEXT_CLEAR)
    expect(button).to_have_attribute("aria-label", clear_name(title))
    expect(row.get_by_role("button", name=clear_name(title), exact=True)).to_be_visible()


def _expect_no_reminder(page: Page, todo_id: str) -> None:
    row = todo_row(page, todo_id)
    expect(row).to_be_visible()
    expect(reminder(row)).to_have_count(0)
    expect(clear_button(row)).to_have_count(0)


# ---- 7.1·7.2 표시 ----


def test_ac21_8_scheduled_rows_show_kst_time_without_year_and_clear_button(
    browser: Browser, live_server
):
    """7.1 "M월 D일 HH:mm"(월·일은 0을 채우지 않음, 시·분은 24시간제, 연도 없음, 한국 시간).

    브라우저 시간대를 한국이 아닌 곳으로 두어도 한국 시간으로 보인다. 날짜·해가 바뀌는 경계도 본다.
    """
    cases = [
        ("보고서", "2026-12-13T09:05:00+09:00", "12월 13일 09:05"),
        ("새벽 운동", "2026-12-13T00:30:00+09:00", "12월 13일 00:30"),  # UTC로는 12월 12일
        ("새해 인사", "2027-01-01T08:00:00+09:00", "1월 1일 08:00"),  # UTC로는 2026년 12월 31일
        ("저녁 약속", "2027-02-03T21:45:00+09:00", "2월 3일 21:45"),
        ("<b>굵게</b> & 끝", "2026-12-12T13:00:00+09:00", "12월 12일 13:00"),  # POL-22
    ]
    ids = [add_todo(live_server, title, remind_at=at) for title, at, _ in cases]
    plain = add_todo(live_server, "알림 없는 일")

    context = browser.new_context(
        timezone_id="America/Los_Angeles", viewport={"width": 1280, "height": 900}
    )
    try:
        page = context.new_page()
        _open_todos(page, live_server)
        for todo_id, (title, _, when) in zip(ids, cases, strict=True):
            _expect_scheduled(page, todo_id, title, when)
            text = reminder(todo_row(page, todo_id)).inner_text()
            assert "2026" not in text and "2027" not in text, text
        _expect_no_reminder(page, plain)
        assert page.locator("#todo-list b").count() == 0
    finally:
        context.close()


def test_ac21_8_sent_and_missed_rows_show_state_without_clear_in_any_status(
    page: Page, live_server
):
    """7.2 `SENT` "알림 보냄 {시각}", `MISSED` "알림 놓침 {시각}", "끄기" 없음. 할 일 상태·탭과
    무관(W-13)."""
    sent = add_todo(live_server, "보낸 알림", remind_at="2026-12-12T12:10:00+09:00")
    missed = add_todo(live_server, "놓친 알림", remind_at="2026-12-12T12:20:00+09:00")
    live_server.clock.set(datetime(2026, 12, 12, 3, 10, 30, tzinfo=UTC))
    run_due(live_server)
    live_server.clock.set(datetime(2026, 12, 13, 3, 21, 0, tzinfo=UTC))  # 놓친 알림 + 24시간 1분
    run_due(live_server)
    complete_todo(live_server, sent)
    assert api_todo(live_server.url, sent)["reminder_state"] == "SENT"
    assert api_todo(live_server.url, missed)["reminder_state"] == "MISSED"

    _open_todos(page, live_server)
    row = todo_row(page, missed)
    expect(reminder(row)).to_have_text(f"{LABEL_MISSED} 12월 12일 12:20")
    expect(clear_button(row)).to_have_count(0)

    _pick_tab(page, TAB_DONE)
    row = todo_row(page, sent)
    expect(reminder(row)).to_have_text(f"{LABEL_SENT} 12월 12일 12:10")
    expect(clear_button(row)).to_have_count(0)

    _pick_tab(page, TAB_ALL)
    expect(reminder(todo_row(page, sent))).to_have_text(f"{LABEL_SENT} 12월 12일 12:10")
    expect(reminder(todo_row(page, missed))).to_have_text(f"{LABEL_MISSED} 12월 12일 12:20")
    expect(page.locator('#todo-list [data-action="clear-reminder"]')).to_have_count(0)


def test_spec_7_2_cancelled_and_no_reminder_rows_show_nothing(page: Page, live_server):
    """7.2 `CANCELLED`·`null`이면 알림 표시도 "끄기"도 없다."""
    cancelled = add_todo(live_server, "끝낸 일", remind_at="2026-12-13T09:00:00+09:00")
    complete_todo(live_server, cancelled)
    assert api_todo(live_server.url, cancelled)["reminder_state"] == "CANCELLED"
    plain = add_todo(live_server, "그냥 일")

    _open_todos(page, live_server)
    _expect_no_reminder(page, plain)
    _pick_tab(page, TAB_DONE)
    _expect_no_reminder(page, cancelled)
    _pick_tab(page, TAB_ALL)
    _expect_no_reminder(page, cancelled)
    _expect_no_reminder(page, plain)


def test_spec_7_2_scheduled_row_shows_in_every_tab_it_appears_in(page: Page, live_server):
    """7.2 "할 일 탭이나 할 일 상태와 상관없이": OPEN, 다가오는 일, 전체 탭 모두 같은 표시."""
    todo_id = add_todo(
        live_server, "내일 마감", due="2026-12-13", remind_at="2026-12-13T08:00:00+09:00"
    )
    _open_todos(page, live_server)
    for tab in (TAB_OPEN, TAB_UPCOMING, TAB_ALL):
        _pick_tab(page, tab)
        _expect_scheduled(page, todo_id, "내일 마감", "12월 13일 08:00")


def test_spec_9_editing_row_hides_reminder_and_clear_confirm_mode_keeps_them(
    page: Page, live_server
):
    """9장 "끄기": `SCHEDULED`이고 고치는 중이 아님. 7.2 고치는 중인 줄은 알림 표시가 없다.

    지우기 확인 중인 줄은 고치는 중이 아니므로 표시와 "끄기"가 남는다(리드 G2 위임 결정).
    """
    a = add_todo(live_server, "고칠 일", remind_at="2026-12-13T09:00:00+09:00")
    b = add_todo(live_server, "옆 줄", remind_at="2026-12-13T10:00:00+09:00")
    _open_todos(page, live_server)
    _expect_scheduled(page, a, "고칠 일", "12월 13일 09:00")

    row = todo_row(page, a)
    row.locator('button[data-action="edit"]').click()
    expect(row.locator('input[name="title"]')).to_be_visible()
    expect(reminder(row)).to_have_count(0)
    expect(clear_button(row)).to_have_count(0)
    _expect_scheduled(page, b, "옆 줄", "12월 13일 10:00")

    row.locator('button[data-action="cancel"]').click()
    _expect_scheduled(page, a, "고칠 일", "12월 13일 09:00")

    row.locator('button[data-action="delete"]').click()
    expect(row.locator('button[data-action="confirm-delete"]')).to_be_visible()
    _expect_scheduled(page, a, "고칠 일", "12월 13일 09:00")
    row.locator('button[data-action="cancel-delete"]').click()
    _expect_scheduled(page, a, "고칠 일", "12월 13일 09:00")


def test_ac21_1_reminder_set_in_chat_shows_on_todo_row(page: Page, live_server):
    """`AC21-1` 화면 몫: 대화에서 알림 도구가 시각을 정하면 할 일 목록에 그 시각이 보인다(한국
    시간)."""
    todo_id = add_todo(live_server, "보고서")
    api_create_conversation(live_server.url)
    live_server.fake_llm.queue(
        tool_call("update_todo", {"todo_id": todo_id, "remind_at": "2026-12-13T09:00:00+09:00"}),
        LlmResponse(text="내일 오전 9시에 알려 드릴게요."),
    )
    open_with_stored_id(page, live_server.url)
    expect(reminder(todo_row(page, todo_id))).to_have_count(0)
    input_box(page).fill("보고서 내일 오전 9시에 알려줘")
    send_btn(page).click()
    expect(messages(page)).to_have_count(2)
    show_view(page, "할 일")
    _expect_scheduled(page, todo_id, "보고서", "12월 13일 09:00")


# ---- 7.2 끄기 ----


def test_ac21_8_clear_sends_patch_null_without_confirm_and_rereads_list_and_summary(
    page: Page, live_server
):
    """7.2·W-14: 확인 없이 바로 `PATCH v1/todos/{id}` `{"remind_at": null}`. 10.1: 성공하면 할
    일 목록(지금 탭)과
    오늘 요약을 다시 읽는다. 줄은 남고 알림 표시와 "끄기"만 사라진다. 다른 줄은 그대로."""
    target = add_todo(live_server, "끌 알림", remind_at="2026-12-13T09:00:00+09:00")
    other = add_todo(live_server, "남길 알림", remind_at="2026-12-13T10:00:00+09:00")
    dialogs: list = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    _open_todos(page, live_server)
    _expect_scheduled(page, target, "끌 알림", "12월 13일 09:00")
    reqs = Recorder(page)

    page.get_by_role("button", name=clear_name("끌 알림"), exact=True).click()
    row = todo_row(page, target)
    expect(reminder(row)).to_have_count(0)
    expect(clear_button(row)).to_have_count(0)
    expect(row).to_contain_text("끌 알림")
    _expect_scheduled(page, other, "남길 알림", "12월 13일 10:00")

    assert dialogs == []
    bodies = reqs.bodies(todo_path(target), "PATCH")
    assert len(bodies) == 1, reqs.items
    assert json.loads(bodies[0]) == {"remind_at": None}
    assert [m for m, _ in reqs.writes()] == ["PATCH"], reqs.writes()
    wait_until(lambda: reqs.count(TODO_LIST) >= 1, page, what="할 일 목록 다시 읽기")
    wait_until(lambda: reqs.count(TODO_BRIEFING) >= 1, page, what="오늘 요약 다시 읽기")
    patch_at = next(i for i, (m, u, _) in enumerate(reqs.items) if m == "PATCH")
    assert reqs.count(TODO_LIST, since=patch_at + 1) >= 1
    assert "status=OPEN" in reqs.urls(TODO_LIST, since=patch_at + 1)[-1]

    saved = api_todo(live_server.url, target)
    assert saved is not None and saved["remind_at"] is None and saved["reminder_state"] is None
    assert api_todo(live_server.url, other)["reminder_state"] == "SCHEDULED"


@pytest.mark.parametrize("tab", [TAB_UPCOMING, TAB_ALL])
def test_spec_10_1_clear_rereads_the_current_tab(page: Page, live_server, tab):
    """10.1 "할 일 목록(지금 탭)": 다가오는 일 탭이면 그 목록을, 전체 탭이면 전체 목록을 다시
    읽는다."""
    todo_id = add_todo(
        live_server, "탭 확인", due="2026-12-14", remind_at="2026-12-13T09:00:00+09:00"
    )
    _open_todos(page, live_server)
    reqs = Recorder(page)
    _pick_tab(page, tab)
    _expect_scheduled(page, todo_id, "탭 확인", "12월 13일 09:00")
    pattern = TODO_UPCOMING if tab == TAB_UPCOMING else TODO_LIST
    wait_until(lambda: reqs.count(pattern) >= 1, page, what="탭 목록 읽기")
    tab_url = reqs.urls(pattern)[-1]
    mark = reqs.mark()

    clear_button(todo_row(page, todo_id)).click()
    expect(reminder(todo_row(page, todo_id))).to_have_count(0)
    wait_until(lambda: reqs.count(pattern, since=mark) >= 1, page, what="지금 탭 다시 읽기")
    assert reqs.urls(pattern, since=mark)[-1] == tab_url
    expect(todo_tab(page, tab)).to_have_attribute("aria-selected", "true")


def test_spec_7_2_todo_buttons_locked_while_clearing_and_one_request(page: Page, live_server):
    """7.2 "기존 `runTodoAction` 방식(… 버튼 잠금, 끝나면 다시 읽기)".

    기존 방식은 KAN-25 spec 2.2 `todoBusy`: 동작 중에는 할 일 영역의 모든 `button[data-action]`과
    탭 버튼이 잠긴다. 요청은 하나만 나가고, 끝나면 풀린다.
    """
    todo_id = add_todo(live_server, "잠글 줄", remind_at="2026-12-13T09:00:00+09:00")
    other = add_todo(live_server, "다른 줄", remind_at="2026-12-13T10:00:00+09:00")
    _open_todos(page, live_server)
    held: list = []
    page.route(f"**/v1/todos/{todo_id}", lambda route: held.append(route))
    reqs = Recorder(page)

    row = todo_row(page, todo_id)
    clear_button(row).click()
    wait_until(lambda: len(held) == 1, page, what="끄기 요청")
    actions = page.locator("#view-todos button[data-action]")
    for i in range(actions.count()):
        expect(actions.nth(i)).to_be_disabled()
    for i in range(4):
        expect(todo_tab(page, i)).to_be_disabled()
    clear_button(row).click(force=True)
    clear_button(todo_row(page, other)).click(force=True)
    page.wait_for_timeout(300)
    assert reqs.count(todo_path(todo_id), method="PATCH") == 1
    assert reqs.count(todo_path(other), method="PATCH") == 0

    held[0].continue_()
    expect(reminder(todo_row(page, todo_id))).to_have_count(0)
    expect(todo_row(page, todo_id).locator('button[data-action="edit"]')).to_be_enabled()
    expect(clear_button(todo_row(page, other))).to_be_enabled()
    _expect_scheduled(page, other, "다른 줄", "12월 13일 10:00")


def test_spec_7_2_clear_todo_not_found_shows_text_and_rereads(page: Page, live_server):
    """7.2·10.1 "알림 끄기 404": 기존 404 처리(문구, 할 일 목록·오늘 요약 다시 읽기)."""
    gone = add_todo(live_server, "이미 지운 일", remind_at="2026-12-13T09:00:00+09:00")
    keep = add_todo(live_server, "남은 일", remind_at="2026-12-13T10:00:00+09:00")
    _open_todos(page, live_server)
    _expect_scheduled(page, gone, "이미 지운 일", "12월 13일 09:00")
    api_delete_todo(live_server.url, gone)
    reqs = Recorder(page)

    clear_button(todo_row(page, gone)).click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT_TODO_NOT_FOUND)
    expect(todo_row(page, gone)).to_have_count(0)
    _expect_scheduled(page, keep, "남은 일", "12월 13일 10:00")
    assert reqs.count(todo_path(gone), method="PATCH") == 1
    wait_until(lambda: reqs.count(TODO_LIST) >= 1, page, what="할 일 목록 다시 읽기")
    wait_until(lambda: reqs.count(TODO_BRIEFING) >= 1, page, what="오늘 요약 다시 읽기")


@pytest.mark.parametrize(
    ("status", "code"),
    [(500, "INTERNAL_ERROR"), (400, "INVALID_REQUEST"), (0, "INTERNAL_ERROR")],
    ids=["500", "400", "network"],
)
def test_spec_7_2_clear_other_failure_shows_text_and_keeps_row(
    page: Page, live_server, status, code
):
    """7.2 "그 밖은 `#todo-notice`에 문구"(정책서 8장, 네트워크 실패는 `INTERNAL_ERROR` 문구).
    줄은 그대로."""
    todo_id = add_todo(live_server, "실패할 끄기", remind_at="2026-12-13T09:00:00+09:00")
    _open_todos(page, live_server)

    def handler(route) -> None:
        if route.request.method != "PATCH":
            route.continue_()
        elif status == 0:
            route.abort()
        else:
            fulfill_error(route, status, code)

    page.route(f"**/v1/todos/{todo_id}", handler)
    clear_button(todo_row(page, todo_id)).click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT[code])
    _expect_scheduled(page, todo_id, "실패할 끄기", "12월 13일 09:00")
    expect(clear_button(todo_row(page, todo_id))).to_be_enabled()
    assert api_todo(live_server.url, todo_id)["reminder_state"] == "SCHEDULED"


# ---- 3.8 키보드·초점, 16장, 3.3 ----


@pytest.mark.parametrize("key", ["Enter", "Space"])
def test_ac20_5_keyboard_clear_works_and_focus_is_not_lost(page: Page, live_server, key):
    """3.8 "할 일 줄의 버튼(…, 6b부터 "끄기")"는 Tab 정지점이고 키보드로 끈다.

    끄기 뒤 "끄기" 버튼이 없어져도 초점이 문서 밖(body)으로 떨어지지 않고 할 일 보기 안에 남는다
    (3.8 "초점이 사라지는 동작의 초점 규칙". 정확한 자리는 spec이 할 일 줄에 대해 정하지 않아
    SQ-6b1-1).
    """
    todo_id = add_todo(live_server, "키보드로 끌 일", remind_at="2026-12-13T09:00:00+09:00")
    add_todo(live_server, "다음 줄", remind_at="2026-12-13T10:00:00+09:00")
    _open_todos(page, live_server)
    todo_tab(page, TAB_OPEN).focus()
    label = ""
    for _ in range(40):
        page.keyboard.press("Tab")
        label = page.evaluate(
            "() => document.activeElement.dataset.action === 'clear-reminder'"
            " ? document.activeElement.getAttribute('aria-label') : ''"
        )
        if label == clear_name("키보드로 끌 일"):
            break
    assert label == clear_name("키보드로 끌 일"), "Tab으로 그 줄의 끄기에 닿지 못함"
    outline = page.evaluate("() => getComputedStyle(document.activeElement).outlineStyle")
    assert outline == "solid", outline

    page.keyboard.press(key)
    expect(reminder(todo_row(page, todo_id))).to_have_count(0)
    page.wait_for_timeout(300)
    where = page.evaluate(
        """() => { const a = document.activeElement;
                   return { body: !a || a === document.body || a === document.documentElement,
                            inTodos: !!(a && a.closest('#view-todos')),
                            id: a ? a.id : '', action: a && a.dataset ? a.dataset.action || '' :
                            '' }; }"""
    )
    assert not where["body"] and where["inTodos"], where


def test_spec_16_narrow_clear_button_tap_size_and_no_horizontal_scroll(page: Page, live_server):
    """16장: 좁은 화면(390px) 버튼 높이 44px 이상, 가로 스크롤 없음. 알림 글자가 보이고 끌 수
    있다."""
    todo_id = add_todo(
        live_server,
        "좁은 화면에서 끄는 꽤 긴 제목의 할 일",
        due="2026-12-20",
        remind_at="2026-12-13T09:00:00+09:00",
    )
    page.set_viewport_size(NARROW)
    _open_todos(page, live_server)
    row = todo_row(page, todo_id)
    expect(reminder(row)).to_be_visible()
    box = clear_button(row).bounding_box()
    assert box is not None and box["height"] >= TAP_MIN, box
    assert box["x"] + box["width"] <= NARROW["width"], box
    assert not has_horizontal_scroll(page)
    clear_button(row).click()
    expect(reminder(todo_row(page, todo_id))).to_have_count(0)


def test_spec_3_3_reminder_text_contrast_on_plain_and_overdue_rows(page: Page, live_server):
    """3.3·POL-54 글자 4.5:1: 보통 줄과 기한 지난 줄(`danger-bg`) 위 알림 글자, "끄기" 글자."""
    plain = add_todo(live_server, "보통 줄", remind_at="2026-12-13T09:00:00+09:00")
    late = add_todo(
        live_server, "기한 지난 줄", due="2026-12-10", remind_at="2026-12-13T09:00:00+09:00"
    )
    _open_todos(page, live_server)
    expect(page.locator(f'#todo-list li.todo.overdue[data-id="{late}"]')).to_have_count(1)
    for todo_id in (plain, late):
        row = todo_row(page, todo_id)
        ratio = text_contrast(reminder(row))
        assert ratio >= 4.5, (todo_id, "reminder", ratio)
        ratio = text_contrast(clear_button(row))
        assert ratio >= 4.5, (todo_id, "clear", ratio)


def test_pol13_clear_changes_only_own_todo(page: Page, live_server):
    """끄기는 지금 사용자의 할 일만 바꾼다(POL-13). 다른 사용자의 같은 시각 알림은 그대로."""
    mine = add_todo(live_server, "내 알림", remind_at="2026-12-13T09:00:00+09:00")
    theirs = add_todo(live_server, "남의 알림", remind_at="2026-12-13T09:00:00+09:00", user="bob")
    _open_todos(page, live_server)
    expect(todo_row(page, theirs)).to_have_count(0)
    clear_button(todo_row(page, mine)).click()
    expect(reminder(todo_row(page, mine))).to_have_count(0)
    assert api_todo(live_server.url, mine, USER_ID)["reminder_state"] is None
    assert api_todo(live_server.url, theirs, "bob")["reminder_state"] == "SCHEDULED"


def test_spec_7_2_clear_does_not_change_chat(page: Page, live_server):
    """끄기는 할 일 쪽 동작이다. 열린 대화의 메시지나 입력창 글은 바뀌지 않는다."""
    cid = api_create_conversation(live_server.url)
    todo_id = add_todo(live_server, "대화와 무관", remind_at="2026-12-13T09:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    select_conversation(page, cid)
    input_box(page).fill("쓰던 글")
    show_view(page, "할 일")
    clear_button(todo_row(page, todo_id)).click()
    expect(reminder(todo_row(page, todo_id))).to_have_count(0)
    show_view(page, "대화")
    expect(input_box(page)).to_have_value("쓰던 글")
    expect(messages(page)).to_have_count(0)
