"""AC6-3: 비서가 할 일을 추가·완료한 답변이 오면 할 일 목록이 새로 고쳐진다."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.ui.ac6_helpers import (
    api_todos,
    enter_user_id,
    messages,
    show_view,
    start_new_conversation,
    todos,
    tool_call,
    type_and_send,
)

pytestmark = pytest.mark.ui

TITLE = "우유 사기"


def _add_todo_by_chat(page: Page, live_server) -> None:
    live_server.fake_llm.queue(
        tool_call("add_todo", {"title": TITLE, "due_date": "2026-12-13"}),
        "우유 사기를 추가했어요.",
    )
    type_and_send(page, "내일 우유 사기 추가해줘")
    expect(messages(page)).to_have_count(2)


def test_ac6_3_added_todo_appears_in_panel_after_answer(page: Page, live_server):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    expect(todos(page)).to_have_count(0)

    _add_todo_by_chat(page, live_server)

    item = todos(page).filter(has_text=TITLE)
    expect(item).to_have_count(1)
    expect(item).to_have_attribute("data-status", "OPEN")


def test_ac6_3_completed_todo_leaves_open_tab_and_shows_in_done_tab(page: Page, live_server):
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    _add_todo_by_chat(page, live_server)
    expect(todos(page).filter(has_text=TITLE)).to_have_count(1)
    [todo] = api_todos(live_server.url)

    live_server.fake_llm.queue(
        tool_call("complete_todo", {"todo_id": todo["id"]}),
        "우유 사기를 완료했어요.",
    )
    type_and_send(page, "우유 사기 완료")
    expect(messages(page)).to_have_count(4)

    # 기본 OPEN 탭에서 사라진다
    expect(todos(page).filter(has_text=TITLE)).to_have_count(0)

    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    page.get_by_role("tab", name="DONE", exact=True).click()
    item = todos(page).filter(has_text=TITLE)
    expect(item).to_have_count(1)
    expect(item).to_have_attribute("data-status", "DONE")
