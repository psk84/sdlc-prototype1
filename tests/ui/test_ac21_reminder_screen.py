"""AC21-1·AC21-8 리마인더 화면 (KAN-48 spec 7장, 9장, 14장). Dev 화면 테스트, CI `ui`.

서버 시계는 2026-12-12 12:00 KST(`tests/ui/conftest.py`). 알림 시각은 한국 시간으로 정하고 화면은
"M월 D일 HH:mm"으로 보인다(7.1).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import api, open_with_stored_id, show_view
from tests.ui.kan48_6b_helpers import seed_reminder, send_due, todo_row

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
