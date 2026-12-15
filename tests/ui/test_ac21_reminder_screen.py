"""AC21-1·AC21-8 리마인더 화면 (KAN-48 spec 7장, 9장, 14장). Dev 화면 테스트, CI `ui`.

6b-1: 할 일 줄 알림(7.2). 6b-2: 알림과 기록 보기의 알림 칸(7.3), 폴링과 새 알림(7.4), W-7(10.1).
폴링 회차를 정해 돌리는 테스트는 브라우저 시계를 멈추고(`pause_page_clock`)
`next_poll`로 한 회차씩 돌린다.

서버 시계는 2026-12-12 12:00 KST(`tests/ui/conftest.py`). 알림 시각은 한국 시간으로 정하고 화면은
"M월 D일 HH:mm"으로 보인다(7.1).
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api,
    api_create_conversation,
    conversations,
    open_with_stored_id,
    show_view,
    type_and_send,
)
from tests.ui.kan42_helpers import approval_area, ask_delete, error_route
from tests.ui.kan48_6b_helpers import (
    REMINDERS_PATH,
    REMINDERS_URL,
    TEXT_NEW,
    TEXT_RECENT,
    TEXT_RECENT_EMPTY,
    TEXT_UPCOMING,
    TEXT_UPCOMING_EMPTY,
    ReminderRequests,
    fulfill_json,
    next_poll,
    open_records,
    pause_page_clock,
    recent_rows,
    records_badge,
    records_tab,
    reminder_body,
    reminder_item,
    seed_reminder,
    send_due,
    set_visibility,
    since_of,
    todo_row,
    upcoming_rows,
    wait_settled,
)
from tests.ui.qa_kan42_helpers import change_user

pytestmark = pytest.mark.ui

TEXT_INTERNAL = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."  # 정책서 8장


def test_ac21_1_todo_row_time(page: Page, live_server):
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")
    row = todo_row(page, todo_id)
    expect(row.locator(".reminder")).to_have_text("알림 12월 12일 15:00")
    expect(row.get_by_role("button", name="약 먹기 알림 끄기", exact=True)).to_have_text("끄기")

    # 고치는 중인 줄에는 알림 표시가 없다 (7.2)
    row.locator('button[data-action="edit"]').click()
    expect(row.locator(".reminder")).to_have_count(0)
    expect(row.locator('[data-action="clear-reminder"]')).to_have_count(0)
    row.locator('button[data-action="cancel"]').click()
    expect(row.locator(".reminder")).to_have_text("알림 12월 12일 15:00")


def test_ac21_8_clear_from_todo_row(page: Page, live_server):
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    patches: list[str] = []
    page.on("request", lambda r: patches.append(r.post_data or "") if r.method == "PATCH" else None)
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")
    row = todo_row(page, todo_id)
    row.get_by_role("button", name="약 먹기 알림 끄기", exact=True).click()  # 확인 없이 바로 (W-14)
    expect(row.locator(".reminder")).to_have_count(0)
    expect(row.locator('[data-action="clear-reminder"]')).to_have_count(0)
    assert patches == ['{"remind_at":null}']
    expect(row.locator('button[data-action="edit"]')).to_be_focused()  # 기존 runTodoAction 초점


def test_ac21_8_sent_missed_rows(page: Page, live_server):
    sent_id = seed_reminder(live_server, "보낸 알림", "2026-12-12T12:05:00+09:00")
    live_server.clock.advance(minutes=6)
    assert send_due(live_server).sent == 1
    missed_id = seed_reminder(live_server, "놓친 알림", "2026-12-12T12:30:00+09:00")
    live_server.clock.advance(hours=25)
    assert send_due(live_server).missed == 1
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")
    expect(todo_row(page, sent_id).locator(".reminder")).to_have_text("알림 보냄 12월 12일 12:05")
    expect(todo_row(page, missed_id).locator(".reminder")).to_have_text("알림 놓침 12월 12일 12:30")
    expect(page.locator('#todo-list [data-action="clear-reminder"]')).to_have_count(0)


def test_clear_from_todo_row_failure_keeps_row(page: Page, live_server):
    """7.2: 404가 아닌 실패는 #todo-notice에 문구, 표시는 그대로."""
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    page.route(
        f"**/v1/todos/{todo_id}",
        lambda route: route.fulfill(
            status=500,
            content_type="application/json",
            body='{"error": {"code": "INTERNAL_ERROR", "message": "x"}}',
        ),
    )
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")
    row = todo_row(page, todo_id)
    row.get_by_role("button", name="약 먹기 알림 끄기", exact=True).click()
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL)
    expect(row.locator(".reminder")).to_have_text("알림 12월 12일 15:00")
    expect(row.locator('[data-action="clear-reminder"]')).to_be_enabled()


def test_clear_from_todo_row_failure_returns_focus_to_clear(page: Page, live_server):
    """3.8(Review R-1): 404가 아닌 실패면 줄과 "끄기"가 남으므로 초점은 그 "끄기"로 돌아온다
    (요청 중 잠긴 버튼에서 빠진 초점을 되돌림, KAN-25 2.3 "실패"와 같은 꼴)."""
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    page.route(
        f"**/v1/todos/{todo_id}",
        lambda route: route.fulfill(
            status=500,
            content_type="application/json",
            body='{"error": {"code": "INTERNAL_ERROR", "message": "x"}}',
        ),
    )
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")
    clear = todo_row(page, todo_id).get_by_role("button", name="약 먹기 알림 끄기", exact=True)
    clear.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#todo-notice")).to_have_text(TEXT_INTERNAL)
    expect(clear).to_be_enabled()
    expect(clear).to_be_focused()


def test_clear_from_todo_row_not_found_focus_follows_delete_rule(page: Page, live_server):
    """3.8(SQ-6b1-1): 끄기가 404면 그 줄이 없어지므로 KAN-25 2.3 "지운 뒤" 규칙대로
    다음 줄 고치기로 초점."""
    first_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    second_id = seed_reminder(live_server, "물 마시기", "2026-12-12T16:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")
    expect(todo_row(page, second_id)).to_be_visible()
    order = page.locator("#todo-list li.todo").evaluate_all("rows => rows.map((r) => r.dataset.id)")
    assert sorted(order) == sorted([first_id, second_id])
    gone, rest = order
    title = "약 먹기" if gone == first_id else "물 마시기"
    with api(live_server.url) as c:
        assert c.delete(f"/v1/todos/{gone}").status_code == 204
    todo_row(page, gone).get_by_role("button", name=f"{title} 알림 끄기", exact=True).click()
    expect(todo_row(page, gone)).to_have_count(0)
    expect(todo_row(page, rest).locator('button[data-action="edit"]')).to_be_focused()


# ---- 6b-2: 알림과 기록 보기의 알림 칸 (spec 7.3), 폴링과 새 알림 (7.4) ----

TEXT_NOT_FOUND = "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요."  # 정책서 8장


def _upcoming_clear(page: Page, title: str):
    return (
        upcoming_rows(page)
        .filter(has_text=title)
        .get_by_role("button", name=f"{title} 알림 끄기", exact=True)
    )


def test_ac21_1_upcoming_time(page: Page, live_server):
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    open_records(page)
    section = page.locator("#reminder-section")
    expect(section.get_by_role("heading", level=2)).to_have_text("알림")
    expect(page.locator("#upcoming-title")).to_have_text(TEXT_UPCOMING)
    expect(page.locator("#recent-title")).to_have_text(TEXT_RECENT)
    row = page.locator(f'#upcoming-reminders li.reminder-row[data-todo-id="{todo_id}"]')
    expect(row.locator(".reminder-title")).to_have_text("약 먹기")
    expect(row.locator(".reminder-time")).to_have_text("12월 12일 15:00")  # 한국 시간 (7.1)
    expect(_upcoming_clear(page, "약 먹기")).to_have_text("끄기")
    expect(page.locator("[data-testid=reminders-empty]")).to_be_hidden()
    expect(page.locator("[data-testid=recent-reminders-empty]")).to_have_text(TEXT_RECENT_EMPTY)
    # 알림 칸은 활동 기록 칸 위에 있다 (4.3)
    reminder_box = section.bounding_box()
    activity_box = page.locator("#activity-section").bounding_box()
    assert reminder_box and activity_box and reminder_box["y"] < activity_box["y"]


def test_upcoming_follows_server_order(page: Page, live_server):
    seed_reminder(live_server, "늦은 시각", "2026-12-12T18:00:00+09:00")
    seed_reminder(live_server, "이른 시각", "2026-12-12T13:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    open_records(page)
    expect(upcoming_rows(page).locator(".reminder-title")).to_have_text(["이른 시각", "늦은 시각"])
    expect(page.locator("[data-testid=reminders-empty]")).to_be_hidden()


def test_reminder_lists_empty_texts(page: Page, live_server):
    with page.expect_response(lambda r: REMINDERS_PATH.search(r.url) is not None):
        open_with_stored_id(page, live_server.url)
    open_records(page)
    expect(page.locator("[data-testid=reminders-empty]")).to_have_text(TEXT_UPCOMING_EMPTY)
    expect(page.locator("[data-testid=recent-reminders-empty]")).to_have_text(TEXT_RECENT_EMPTY)
    expect(upcoming_rows(page)).to_have_count(0)
    expect(recent_rows(page)).to_have_count(0)
    expect(page.locator("#reminder-notice")).to_be_hidden()


def test_ac21_8_clear_from_upcoming(page: Page, live_server):
    """그 줄 빠짐, 할 일 줄 표시 사라짐. 초점은 다음 줄, 없으면 앞 줄, 없으면 제목 (3.8)."""
    ids = {
        title: seed_reminder(live_server, title, at)
        for title, at in (
            ("가", "2026-12-12T13:00:00+09:00"),
            ("나", "2026-12-12T14:00:00+09:00"),
            ("다", "2026-12-12T15:00:00+09:00"),
        )
    }
    patches: list[str] = []
    page.on("request", lambda r: patches.append(r.post_data or "") if r.method == "PATCH" else None)
    open_with_stored_id(page, live_server.url)
    open_records(page)
    expect(upcoming_rows(page)).to_have_count(3)

    _upcoming_clear(page, "나").click()  # 확인 없이 바로 (W-14)
    expect(upcoming_rows(page).locator(".reminder-title")).to_have_text(["가", "다"])
    expect(_upcoming_clear(page, "다")).to_be_focused()  # 다음 줄
    assert patches == ['{"remind_at":null}']

    _upcoming_clear(page, "다").click()
    expect(upcoming_rows(page).locator(".reminder-title")).to_have_text(["가"])
    expect(_upcoming_clear(page, "가")).to_be_focused()  # 다음 줄이 없으면 앞 줄

    page.keyboard.press("Enter")  # 키보드로도 끈다
    expect(upcoming_rows(page)).to_have_count(0)
    expect(page.locator("#upcoming-title")).to_be_focused()  # 줄이 없으면 목록 제목
    expect(page.locator("[data-testid=reminders-empty]")).to_have_text(TEXT_UPCOMING_EMPTY)

    show_view(page, "할 일")  # 할 일 목록도 다시 읽었다
    for todo_id in ids.values():
        expect(todo_row(page, todo_id).locator(".reminder")).to_have_count(0)


def test_clear_from_upcoming_failure_keeps_row(page: Page, live_server):
    """7.3: 404가 아닌 실패는 #reminder-notice에 문구, 줄은 그대로, 버튼은 다시 눌림."""
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    page.route(f"**/v1/todos/{todo_id}", error_route(500, "INTERNAL_ERROR"))
    open_with_stored_id(page, live_server.url)
    open_records(page)
    _upcoming_clear(page, "약 먹기").click()
    expect(page.locator("#reminder-notice")).to_have_text(TEXT_INTERNAL)
    expect(upcoming_rows(page)).to_have_count(1)
    expect(_upcoming_clear(page, "약 먹기")).to_be_enabled()
    expect(_upcoming_clear(page, "약 먹기")).to_be_focused()


def test_clear_from_upcoming_not_found_rereads(page: Page, live_server):
    """7.3: TODO_NOT_FOUND면 문구와 함께 다가오는 알림을 다시 읽는다."""
    gone = seed_reminder(live_server, "지워진 일", "2026-12-12T15:00:00+09:00")
    seed_reminder(live_server, "남은 일", "2026-12-12T16:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    open_records(page)
    expect(upcoming_rows(page)).to_have_count(2)
    with api(live_server.url) as c:
        assert c.delete(f"/v1/todos/{gone}").status_code == 204
    _upcoming_clear(page, "지워진 일").click()
    expect(page.locator("#reminder-notice")).to_have_text(TEXT_NOT_FOUND)
    expect(upcoming_rows(page).locator(".reminder-title")).to_have_text(["남은 일"])
    expect(_upcoming_clear(page, "남은 일")).to_be_focused()


def test_ac21_8_new_reminder_within_30s(page: Page, live_server):
    """실제 시간으로 기다린다(SQ-7). 확인 작업은 테스트가 직접 부른다."""
    api_create_conversation(live_server.url, "열린 대화")
    seed_reminder(live_server, "약 먹기", "2026-12-12T12:05:00+09:00")
    with page.expect_response(lambda r: REMINDERS_PATH.search(r.url) is not None):
        open_with_stored_id(page, live_server.url)
    expect(page.locator("#chat-title")).to_have_text("열린 대화")
    expect(records_badge(page)).to_be_hidden()

    live_server.clock.advance(minutes=6)
    assert send_due(live_server).sent == 1
    notice_row = page.locator("#message-list li.message.notice").filter(has_text="알림: 약 먹기")
    expect(notice_row).to_have_count(1, timeout=30_000)
    expect(records_badge(page)).to_have_text("1")  # 대화 보기에 있으므로 배지
    expect(records_tab(page)).to_have_accessible_name("알림과 기록 새 알림 1개")

    open_records(page)
    row = recent_rows(page).first
    expect(row).to_have_class(re.compile(r"\bis-new\b"))
    expect(row.locator(".reminder-new")).to_have_text(TEXT_NEW)
    expect(row.locator(".reminder-title")).to_have_text("약 먹기")
    expect(row.locator(".reminder-state")).to_have_text("보냄")
    expect(row.locator(".reminder-time")).to_have_text("12월 12일 12:06")  # fired_at
    expect(records_badge(page)).to_be_hidden()


def test_ac21_8_late_label(page: Page, live_server):
    fired = [
        reminder_item("t1", "늦게 보낸 일", fired_at="2026-12-12T02:40:00Z", late=True),
        reminder_item("t2", "보낸 일", fired_at="2026-12-12T02:30:00Z"),
        reminder_item("t3", "놓친 일", remind_at="2026-12-11T01:00:00Z", fired_at=None,
                      state="MISSED"),
    ]  # fmt: skip
    page.route(REMINDERS_URL, fulfill_json(reminder_body("2026-12-12T03:00:00Z", fired=fired)))
    open_with_stored_id(page, live_server.url)
    open_records(page)
    rows = recent_rows(page)
    expect(rows.locator(".reminder-title")).to_have_text(["늦게 보낸 일", "보낸 일", "놓친 일"])
    expect(rows.locator(".reminder-state")).to_have_text(["늦은 알림", "보냄", "놓침"])
    # 시각은 fired_at, 없으면 remind_at (7.3)
    expect(rows.locator(".reminder-time")).to_have_text(
        ["12월 12일 11:40", "12월 12일 11:30", "12월 11일 10:00"]
    )
    expect(page.locator("#recent-reminders .is-new")).to_have_count(0)  # 첫 읽기는 새 알림이 아님


def test_ac21_8_badge_and_highlight_lifecycle(page: Page, live_server):
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    seed_reminder(live_server, "하나", "2026-12-12T12:05:00+09:00")
    seed_reminder(live_server, "둘", "2026-12-12T12:06:00+09:00")
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    live_server.clock.advance(minutes=10)
    assert send_due(live_server).sent == 2

    next_poll(page, reqs)
    expect(records_badge(page)).to_have_text("2")
    expect(records_badge(page)).to_have_attribute("aria-hidden", "true")
    expect(records_tab(page)).to_have_accessible_name("알림과 기록 새 알림 2개")
    expect(conversations(page)).to_have_count(
        1
    )  # 알림이 새 대화를 만들어 대화 목록을 다시 읽음 (W-16)

    open_records(page)
    expect(records_badge(page)).to_be_hidden()  # 들어가면 0
    expect(records_tab(page)).to_have_accessible_name("알림과 기록")
    expect(page.locator("#recent-reminders li.is-new")).to_have_count(2)  # 강조는 보는 동안 남음

    page.locator("#tab-chat").click()
    expect(page.locator("#recent-reminders li.is-new")).to_have_count(0)  # 떠나면 지움
    expect(page.locator("#recent-reminders .reminder-new")).to_have_count(0)
    expect(recent_rows(page)).to_have_count(2)
    next_poll(page, reqs)  # 이미 본 알림은 다시 새 알림이 아니다 (since 겹침 60초)
    expect(records_badge(page)).to_be_hidden()


def test_first_read_fired_are_not_new(page: Page, live_server):
    """7.4: 첫 읽기(since 없음)의 fired는 새 알림으로 치지 않는다."""
    seed_reminder(live_server, "지난 알림", "2026-12-12T12:05:00+09:00")
    live_server.clock.advance(minutes=6)
    assert send_due(live_server).sent == 1
    with page.expect_response(lambda r: REMINDERS_PATH.search(r.url) is not None):
        open_with_stored_id(page, live_server.url)
    page.wait_for_timeout(300)
    expect(records_badge(page)).to_be_hidden()
    open_records(page)
    expect(recent_rows(page).locator(".reminder-title")).to_have_text(["지난 알림"])
    expect(page.locator("#recent-reminders .is-new")).to_have_count(0)


def test_poll_since_is_accepted_now_minus_60s(page: Page, live_server):
    """7.4: 첫 읽기는 since 없이, 다음은 앞 응답 now − 60초를 toISOString으로 인코딩해 보낸다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    statuses: list[int] = []
    page.on(
        "response", lambda r: statuses.append(r.status) if REMINDERS_PATH.search(r.url) else None
    )
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    assert since_of(reqs.urls[0]) is None
    live_server.clock.advance(minutes=3)  # 서버 now = 2026-12-12T03:03:00Z

    url = next_poll(page, reqs)
    assert since_of(url) == "2026-12-12T02:59:00.000Z"  # 첫 응답 now(03:00:00Z) − 60초
    assert "since=2026-12-12T02%3A59%3A00.000Z" in url  # 인코딩된 채로 보냄
    url = next_poll(page, reqs)
    assert since_of(url) == "2026-12-12T03:02:00.000Z"
    assert statuses and set(statuses) == {200}


def test_since_from_offset_now_is_encoded(page: Page, live_server):
    """now가 +09:00 꼴이어도 since는 UTC로 바꿔 보낸다. 날것의 "+"는 질의에서 공백이 된다(400)."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    page.route(REMINDERS_URL, fulfill_json(reminder_body("2026-12-12T12:00:00+09:00")))
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    url = next_poll(page, reqs)
    assert since_of(url) == "2026-12-12T02:59:00.000Z"
    assert "+" not in url


def test_recent_keeps_new_on_top_max_20_without_age_drop(page: Page, live_server):
    """W-17(리드 결정): 새 알림을 위에 붙이고 20개까지, 시간이 지났다고 빼지 않는다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    old = [
        reminder_item(
            f"old-{i:02d}", f"지난 일 {i:02d}", fired_at=f"2026-12-12T02:{59 - i:02d}:00Z"
        )
        for i in range(20)
    ]
    bodies = [
        reminder_body("2026-12-12T03:00:00Z", fired=old),
        reminder_body(
            "2026-12-12T03:00:10Z",
            fired=[reminder_item("new-1", "새 일", fired_at="2026-12-12T03:00:05Z")],
        ),
        reminder_body("2026-12-13T05:00:00Z"),  # 하루가 지나 서버가 아무것도 보내지 않음
    ]

    def handler(route) -> None:
        fulfill_json(bodies.pop(0) if len(bodies) > 1 else bodies[0])(route)

    page.route(REMINDERS_URL, handler)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    open_records(page)
    expect(recent_rows(page)).to_have_count(20)

    next_poll(page, reqs)
    rows = recent_rows(page)
    expect(rows).to_have_count(20)
    expect(rows.first.locator(".reminder-title")).to_have_text("새 일")
    expect(rows.first).to_have_class(re.compile(r"\bis-new\b"))
    expect(rows.nth(1).locator(".reminder-title")).to_have_text("지난 일 00")
    expect(rows.last.locator(".reminder-title")).to_have_text(
        "지난 일 18"
    )  # 가장 오래된 것이 밀려남

    next_poll(page, reqs)
    expect(recent_rows(page)).to_have_count(20)  # 서버 창 밖이어도 화면은 빼지 않는다
    expect(page.locator("[data-testid=recent-reminders-empty]")).to_be_hidden()


def test_poll_failure_is_quiet_first_read_failure_shows_notice(page: Page, live_server):
    """7.3: 첫 읽기 실패는 #reminder-notice, 폴링 실패는 문구 없이 다음 회차에 다시 읽는다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    outcomes = ["fail", "ok", "fail"]

    def handler(route) -> None:
        if outcomes and outcomes.pop(0) == "fail":
            error_route(500, "INTERNAL_ERROR")(route)
        else:
            route.continue_()

    page.route(REMINDERS_URL, handler)
    seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    open_records(page)
    expect(page.locator("#reminder-notice")).to_have_text(TEXT_INTERNAL)
    expect(upcoming_rows(page)).to_have_count(0)

    next_poll(page, reqs)  # 성공하면 문구를 지우고 그린다
    expect(page.locator("#reminder-notice")).to_be_hidden()
    expect(upcoming_rows(page)).to_have_count(1)

    next_poll(page, reqs)  # 폴링 실패는 조용히
    expect(page.locator("#reminder-notice")).to_be_hidden()
    expect(upcoming_rows(page)).to_have_count(1)
    url = next_poll(page, reqs)  # 다음 회차에 다시 읽음. since는 마지막으로 받아들인 응답 기준
    assert since_of(url) == "2026-12-12T02:59:01.000Z"


def test_polling_stops_while_hidden_and_reads_when_visible(page: Page, live_server):
    """W-15: 브라우저 탭이 숨으면 멈추고, 다시 보이면 바로 한 번 읽고 이어 간다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    next_poll(page, reqs)
    set_visibility(page, "hidden")
    page.clock.run_for(60_000)
    page.wait_for_timeout(300)
    assert len(reqs.requests) == 2

    set_visibility(page, "visible")  # 시계를 움직이지 않아도 바로 읽는다
    wait_settled(page, reqs, 3)
    next_poll(page, reqs)
    assert len(reqs.requests) == 4


def test_polling_restarts_for_new_user(page: Page, live_server):
    """7.4: 사용자를 바꾸면 멈췄다가 새 사용자로 처음부터(since 없이) 다시 시작한다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    seed_reminder(live_server, "앨리스 알림", "2026-12-12T15:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)
    next_poll(page, reqs)
    open_records(page)
    expect(upcoming_rows(page)).to_have_count(1)
    before = len(reqs.requests)

    change_user(page, "bob")
    wait_settled(page, reqs, before + 1)
    first_bob = reqs.requests[before]
    assert first_bob.headers.get("x-user-id") == "bob"
    assert since_of(first_bob.url) is None
    next_poll(page, reqs)
    assert all(r.headers.get("x-user-id") == "bob" for r in reqs.requests[before:])
    open_records(page)
    expect(upcoming_rows(page)).to_have_count(0)
    expect(page.get_by_text("앨리스 알림")).to_have_count(0)


def test_w7_upcoming_reread_after_send_decision_and_todo_action(page: Page, live_server):
    """10.1·W-7: 보내기 done, 승인 결정, 할 일 동작 뒤 다가오는 알림을 늘 다시 읽는다."""
    pause_page_clock(page)
    reqs = ReminderRequests(page)
    ask_delete(live_server, "보고서")
    todo_id = seed_reminder(live_server, "약 먹기", "2026-12-12T15:00:00+09:00")
    open_with_stored_id(page, live_server.url)
    wait_settled(page, reqs, 1)

    live_server.fake_llm.queue("할 일은 그대로예요")  # todos_changed=false여도 다시 읽는다
    type_and_send(page, "안녕")
    expect(page.locator("#message-list li.message").last).to_contain_text("할 일은 그대로예요")
    wait_settled(page, reqs, 2)

    approval_area(page).locator("li.approval-row [data-choice=DENY]").click()
    expect(approval_area(page)).to_be_hidden()
    wait_settled(page, reqs, 3)

    show_view(page, "할 일")
    todo_row(page, todo_id).locator('button[data-action="edit"]').click()
    todo_row(page, todo_id).locator('input[name="title"]').fill("약 먹기 저녁")
    todo_row(page, todo_id).locator('button[data-action="save"]').click()
    expect(todo_row(page, todo_id).locator(".title")).to_have_text("약 먹기 저녁")
    wait_settled(page, reqs, 4)
    open_records(page)
    expect(upcoming_rows(page).locator(".reminder-title")).to_have_text(["약 먹기 저녁"])
    assert len(reqs.requests) == 4  # 시계를 멈춰 폴링 회차는 끼지 않았다
