"""AC6-6: 비서 답변이나 할 일 제목의 HTML 태그는 글자 그대로 보이고 실행되지 않는다 (POL-22)."""

from __future__ import annotations

import pytest
from playwright.sync_api import Dialog, Page, expect

from tests.ui.ac6_helpers import (
    enter_user_id,
    messages,
    start_new_conversation,
    todos,
    tool_call,
    type_and_send,
)

pytestmark = pytest.mark.ui

ANSWER = "<img src=x onerror=alert(1)><b>굵게</b>"
TODO_TITLE = "<script>window.__aiboXss = 1</script>할 일"


def _collect_dialogs(page: Page) -> list[Dialog]:
    seen: list[Dialog] = []

    def on_dialog(d: Dialog) -> None:
        seen.append(d)
        d.dismiss()

    page.on("dialog", on_dialog)
    return seen


def test_ac6_6_assistant_answer_html_shown_as_text_not_executed(page: Page, live_server):
    dialogs = _collect_dialogs(page)
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    live_server.fake_llm.queue(ANSWER)

    type_and_send(page, "태그 보여줘")

    expect(messages(page)).to_have_count(2)
    answer = messages(page).nth(1)
    expect(answer).to_have_attribute("data-role", "assistant")
    expect(answer).to_contain_text(ANSWER)
    expect(page.locator("#message-list img")).to_have_count(0)
    expect(page.locator("#message-list b")).to_have_count(0)
    page.wait_for_timeout(500)
    assert dialogs == []


def test_ac6_6_todo_title_html_shown_as_text_not_executed(page: Page, live_server):
    dialogs = _collect_dialogs(page)
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    live_server.fake_llm.queue(tool_call("add_todo", {"title": TODO_TITLE}), "추가했어요.")

    type_and_send(page, "할 일 추가해줘")

    expect(messages(page)).to_have_count(2)
    expect(todos(page)).to_have_count(1)
    expect(todos(page).first).to_contain_text(TODO_TITLE)
    expect(page.locator("#todo-list script")).to_have_count(0)
    page.wait_for_timeout(500)
    assert page.evaluate("() => window.__aiboXss") is None
    assert dialogs == []
