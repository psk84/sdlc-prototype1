"""QA 인수 테스트: KAN-48 PR 6b-1 할 일 줄 "끄기" 뒤 초점 (spec 3.8, SQ-6b1-1 결정).

기준: spec `docs/specs/KAN-48/spec.md` 3.8 "초점이 사라지는 동작의 초점 규칙"에 리드가 더한 줄
(2026-12-15, `docs/sprints/sprint5-plan.md` 11:00 행): 할 일 줄 "끄기"(7.2)는 성공해도 줄이 남으므로
초점은 그 줄의 "고치기" 버튼으로 가고(KAN-25 "저장 성공"과 같은 꼴), `TODO_NOT_FOUND`(404)로 줄이
없어지면 KAN-25 2.3 "지운 뒤" 규칙(다음 줄 "고치기", 앞 줄, `#todo-list`)을 따른다.
KAN-25 spec 2.3 표: "지우기 성공 → 지운 줄 다음 줄의 `고치기` 버튼, 없으면 이전 줄, 없으면 할 일
목록(`#todo-list`, `tabindex="-1"`)", "실패 → 그 줄 …". Review 정리 R-1이 3.8에 더한 줄: 그 밖의
실패는 초점이 그 "끄기"로 돌아온다. 줄 순서는 화면에 그려진 순서(DOM)로 정한다.
선택자는 PR #48 "QA에 넘길 것"(`li.todo [data-action=clear-reminder]`)과 KAN-25·KAN-28의
`고치기` 버튼(`button[data-action="edit"]`), `#todo-list`. 애플리케이션 코드와 Dev 화면 테스트는
읽지 않았다. CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.ui.ac6_helpers import open_with_stored_id, show_view
from tests.ui.qa_kan48_6b_helpers import (
    add_todo,
    api_delete_todo,
    clear_button,
    fulfill_error,
    reminder,
    todo_row,
)

pytestmark = pytest.mark.ui

TEXT_TODO_NOT_FOUND = "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요."  # 정책서 8장


def _open_todos(page: Page, live_server) -> None:
    open_with_stored_id(page, live_server.url)
    show_view(page, "할 일")


def _edit_button(row: Locator) -> Locator:
    return row.locator('button[data-action="edit"]')


def _row_ids(page: Page) -> list[str]:
    return page.locator("#todo-list li.todo").evaluate_all("(els) => els.map((e) => e.dataset.id)")


def _seed_three(live_server) -> list[str]:
    return [
        add_todo(live_server, "첫째 알림 일", remind_at="2026-12-13T09:00:00+09:00"),
        add_todo(live_server, "둘째 알림 일", remind_at="2026-12-13T10:00:00+09:00"),
        add_todo(live_server, "셋째 알림 일", remind_at="2026-12-13T11:00:00+09:00"),
    ]


def _press_clear(page: Page, row: Locator, how: str) -> None:
    button = clear_button(row)
    if how == "click":
        button.click()
    else:
        button.focus()
        expect(button).to_be_focused()
        page.keyboard.press(how)


@pytest.mark.parametrize("how", ["Enter", "click"])
def test_spec_3_8_clear_success_moves_focus_to_same_rows_edit_button(page: Page, live_server, how):
    """3.8: 끄기 성공 → 줄은 남고 초점은 그 줄의 "고치기" 버튼(다른 줄이 아님)."""
    seeded = _seed_three(live_server)
    _open_todos(page, live_server)
    for todo_id in seeded:
        expect(clear_button(todo_row(page, todo_id))).to_have_count(1)
    ids = _row_ids(page)
    target = ids[1]
    row = todo_row(page, target)

    _press_clear(page, row, how)
    expect(reminder(todo_row(page, target))).to_have_count(0)
    expect(clear_button(todo_row(page, target))).to_have_count(0)
    expect(todo_row(page, target)).to_be_visible()
    expect(_edit_button(todo_row(page, target))).to_be_focused()
    expect(page.locator("#todo-notice")).not_to_have_text(TEXT_TODO_NOT_FOUND)


@pytest.mark.parametrize("which", ["middle", "last"])
def test_spec_3_8_clear_404_focus_follows_kan25_after_delete_rule(page: Page, live_server, which):
    """3.8·KAN-25 2.3: 404로 줄이 없어지면 다음 줄 "고치기", 다음 줄이 없으면 앞 줄 "고치기"."""
    seeded = _seed_three(live_server)
    _open_todos(page, live_server)
    for todo_id in seeded:
        expect(clear_button(todo_row(page, todo_id))).to_have_count(1)
    ids = _row_ids(page)
    assert sorted(ids) == sorted(seeded), ids
    if which == "middle":
        gone, expected = ids[1], ids[2]
    else:
        gone, expected = ids[-1], ids[-2]
    api_delete_todo(live_server.url, gone)

    _press_clear(page, todo_row(page, gone), "Enter")
    expect(page.locator("#todo-notice")).to_have_text(TEXT_TODO_NOT_FOUND)
    expect(todo_row(page, gone)).to_have_count(0)
    expect(_edit_button(todo_row(page, expected))).to_be_focused()


def test_spec_3_8_clear_404_on_only_row_focuses_todo_list(page: Page, live_server):
    """3.8·KAN-25 2.3: 앞뒤 줄이 모두 없으면 할 일 목록(`#todo-list`, `tabindex="-1"`)."""
    gone = add_todo(live_server, "하나뿐인 알림 일", remind_at="2026-12-13T09:00:00+09:00")
    _open_todos(page, live_server)
    expect(clear_button(todo_row(page, gone))).to_have_count(1)
    api_delete_todo(live_server.url, gone)

    _press_clear(page, todo_row(page, gone), "Enter")
    expect(page.locator("#todo-notice")).to_have_text(TEXT_TODO_NOT_FOUND)
    expect(todo_row(page, gone)).to_have_count(0)
    todo_list = page.locator("#todo-list")
    expect(todo_list).to_have_attribute("tabindex", "-1")
    expect(todo_list).to_be_focused()


@pytest.mark.parametrize("status", [500, 0], ids=["500", "network"])
def test_spec_3_8_clear_other_failure_returns_focus_to_same_clear_button(
    page: Page, live_server, status
):
    """3.8(Review 정리 R-1 줄)·KAN-25 2.3 "실패": 404가 아닌 실패면 줄과 "끄기"가 남고 초점은 그
    "끄기"로 돌아온다."""
    seeded = _seed_three(live_server)
    _open_todos(page, live_server)
    for todo_id in seeded:
        expect(clear_button(todo_row(page, todo_id))).to_have_count(1)
    target = _row_ids(page)[1]

    def handler(route) -> None:
        if route.request.method != "PATCH":
            route.continue_()
        elif status == 0:
            route.abort()
        else:
            fulfill_error(route, status, "INTERNAL_ERROR")

    page.route(f"**/v1/todos/{target}", handler)
    _press_clear(page, todo_row(page, target), "Enter")
    expect(page.locator("#todo-notice")).not_to_be_empty()
    button = clear_button(todo_row(page, target))
    expect(button).to_be_enabled()
    expect(button).to_be_focused()
