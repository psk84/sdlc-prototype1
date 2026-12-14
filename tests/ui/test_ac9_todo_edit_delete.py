"""AC9: 화면에서 할 일 고치고 지우기 (S9, KAN-20).

기대값: 기획서 S9 AC9-1~AC9-6, spec `docs/specs/KAN-13/spec.md` 6장(줄 상태, `#todo-notice`,
문구)과 8장 매핑, 정책서 8장 "화면 문구". 선택자는 spec 6.4와 PR #10 "QA에 넘길 것"만 쓴다.
QA는 화면 구현(HTML·JS)을 읽지 않았다.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Dialog, Locator, Page, expect

from tests.ui.ac6_helpers import (
    api,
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

# 정책서 8장 "화면 문구 (POL-23)" / spec 6.3
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
TEXT_TODO_NOT_FOUND = "할 일을 찾을 수 없어요. 목록을 새로 고쳤어요."
# spec 6.1 "지우기 확인" 상태 문장
TEXT_CONFIRM_DELETE = "이 할 일을 지울까요?"

TITLE = "견적서 보내기"
DUE = "2026-12-13"


# ---- 도우미 ----


def _row(page: Page, todo_id: str) -> Locator:
    return page.locator(f'#todo-list li.todo[data-id="{todo_id}"]')


def _todo_notice(page: Page) -> Locator:
    return page.locator("#todo-notice")


def _collect_dialogs(page: Page) -> list[Dialog]:
    seen: list[Dialog] = []

    def on_dialog(d: Dialog) -> None:
        seen.append(d)
        d.dismiss()

    page.on("dialog", on_dialog)
    return seen


def _start_with_todo(page: Page, live_server, title: str = TITLE, due: str | None = DUE) -> str:
    """ID 입력 → 새 대화 → FakeLlm `add_todo` 각본으로 할 일 하나를 만든다. 할 일 id를 돌려준다."""
    enter_user_id(page, live_server.url)
    start_new_conversation(page)
    args = {"title": title} if due is None else {"title": title, "due_date": due}
    live_server.fake_llm.queue(tool_call("add_todo", args), "추가했어요.")
    type_and_send(page, "할 일 추가해줘")
    expect(messages(page)).to_have_count(2)
    [todo] = api_todos(live_server.url)
    expect(_row(page, todo["id"])).to_have_count(1)
    show_view(page, "할 일")  # KAN-48 5c: 할 일은 "할 일" 보기에 있다 (spec 14.1)
    return todo["id"]


def _api_todo(base_url: str, todo_id: str) -> dict | None:
    return next((t for t in api_todos(base_url) if t["id"] == todo_id), None)


# ---- AC9-1 ----


def test_ac9_1_edit_title_and_due_date_shows_new_values_in_list(page: Page, live_server):
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)

    row.locator('button[data-action="edit"]').click()
    expect(row.locator('input[name="title"]')).to_have_value(TITLE)
    row.locator('input[name="title"]').fill("견적서 다시 보내기")
    row.locator('input[name="due_date"]').fill("2026-12-20")
    row.locator('button[data-action="save"]').click()

    # 보기 상태로 돌아와 줄에 새 값이 보인다
    expect(row.locator('input[name="title"]')).to_have_count(0)
    expect(row).to_contain_text("견적서 다시 보내기")
    expect(row).to_contain_text("2026-12-20")
    expect(row).not_to_contain_text(DUE)
    expect(_todo_notice(page)).to_be_hidden()
    saved = _api_todo(live_server.url, todo_id)
    assert saved is not None
    assert saved["title"] == "견적서 다시 보내기"
    assert saved["due_date"] == "2026-12-20"


def test_ac9_1_clearing_due_date_removes_it(page: Page, live_server):
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)

    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="due_date"]').fill("")
    row.locator('button[data-action="save"]').click()

    expect(row.locator('input[name="due_date"]')).to_have_count(0)
    expect(row).to_contain_text(TITLE)
    expect(row).not_to_contain_text(DUE)
    saved = _api_todo(live_server.url, todo_id)
    assert saved is not None
    assert saved["due_date"] is None
    assert saved["title"] == TITLE


# ---- AC9-2 ----


def test_ac9_2_delete_asks_in_page_cancel_keeps_confirm_removes(page: Page, live_server):
    dialogs = _collect_dialogs(page)
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)

    # 지우기 → 화면 안 확인 → 취소: 그대로
    row.locator('button[data-action="delete"]').click()
    expect(row).to_contain_text(TEXT_CONFIRM_DELETE)
    expect(row.locator('button[data-action="confirm-delete"]')).to_be_visible()
    row.locator('button[data-action="cancel-delete"]').click()
    expect(row).not_to_contain_text(TEXT_CONFIRM_DELETE)
    expect(row.locator('button[data-action="delete"]')).to_be_visible()
    expect(row).to_contain_text(TITLE)
    assert _api_todo(live_server.url, todo_id) is not None

    # 다시 지우기 → 확인: 목록에서 사라짐
    row.locator('button[data-action="delete"]').click()
    expect(row).to_contain_text(TEXT_CONFIRM_DELETE)
    row.locator('button[data-action="confirm-delete"]').click()
    expect(row).to_have_count(0)
    expect(todos(page)).to_have_count(0)
    assert _api_todo(live_server.url, todo_id) is None

    # 브라우저 대화상자(confirm 등)는 한 번도 뜨지 않는다
    page.wait_for_timeout(300)
    assert dialogs == []


# ---- AC9-3 ----


@pytest.mark.parametrize(
    "bad_title",
    ["", "   ", "가" * 201],
    ids=["empty", "blank", "201-chars"],
)
def test_ac9_3_invalid_title_shows_invalid_request_and_keeps_input(
    page: Page, live_server, bad_title: str
):
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)

    row.locator('button[data-action="edit"]').click()
    title_input = row.locator('input[name="title"]')
    title_input.fill(bad_title)
    row.locator('button[data-action="save"]').click()

    expect(_todo_notice(page)).to_be_visible()
    expect(_todo_notice(page)).to_have_text(TEXT_INVALID_REQUEST)
    # 고치기 상태와 입력값이 남는다
    expect(title_input).to_be_visible()
    expect(title_input).to_have_value(bad_title)
    # 저장되지 않았다
    saved = _api_todo(live_server.url, todo_id)
    assert saved is not None
    assert saved["title"] == TITLE
    assert saved["due_date"] == DUE


# ---- AC9-4 ----


def _delete_via_api(base_url: str, todo_id: str) -> None:
    with api(base_url) as c:
        r = c.delete(f"/v1/todos/{todo_id}")
    assert r.status_code == 204, r.text


def test_ac9_4_edit_of_todo_deleted_elsewhere_shows_not_found_and_refreshes(
    page: Page, live_server
):
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)
    expect(row).to_contain_text(TITLE)

    _delete_via_api(live_server.url, todo_id)

    row.locator('button[data-action="edit"]').click()
    row.locator('input[name="title"]').fill("다른 곳에서 지운 할 일")
    row.locator('button[data-action="save"]').click()

    expect(_todo_notice(page)).to_be_visible()
    expect(_todo_notice(page)).to_have_text(TEXT_TODO_NOT_FOUND)
    expect(row).to_have_count(0)
    expect(todos(page)).to_have_count(0)


def test_ac9_4_delete_of_todo_deleted_elsewhere_shows_not_found_and_refreshes(
    page: Page, live_server
):
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)
    expect(row).to_contain_text(TITLE)

    _delete_via_api(live_server.url, todo_id)

    row.locator('button[data-action="delete"]').click()
    row.locator('button[data-action="confirm-delete"]').click()

    expect(_todo_notice(page)).to_be_visible()
    expect(_todo_notice(page)).to_have_text(TEXT_TODO_NOT_FOUND)
    expect(row).to_have_count(0)
    expect(todos(page)).to_have_count(0)


# ---- AC9-5 ----


def test_ac9_5_assistant_delete_todo_reply_removes_row(page: Page, live_server):
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)
    expect(row).to_contain_text(TITLE)

    live_server.fake_llm.queue(
        tool_call("delete_todo", {"todo_id": todo_id}),
        f"'{TITLE}' 할 일을 지웠어요.",
    )
    show_view(page, "대화")
    type_and_send(page, "견적서 할 일 지워줘")

    # KAN-36부터 지우기 도구는 승인 요청을 남기고 멈춘다(AC16-1). 승인 전에는 줄이 남는다.
    expect(messages(page)).to_have_count(4)
    expect(row).to_have_count(1)

    with api(live_server.url) as c:
        pending = c.get("/v1/approvals", params={"status": "PENDING"}).json()["items"]
        assert len(pending) == 1, pending
        r = c.post(f"/v1/approvals/{pending[0]['id']}/decision", json={"choice": "ONCE"})
    assert r.status_code == 200, r.text

    # 승인 뒤 다음 답변이 오면 목록이 새로 고쳐진다(AC9-5).
    type_and_send(page, "고마워")
    expect(row).to_have_count(0)
    expect(todos(page)).to_have_count(0)


def test_ac9_5_assistant_update_todo_reply_refreshes_row(page: Page, live_server):
    todo_id = _start_with_todo(page, live_server)
    row = _row(page, todo_id)
    expect(row).to_contain_text(DUE)

    live_server.fake_llm.queue(
        tool_call(
            "update_todo",
            {"todo_id": todo_id, "title": "견적서 보내기 (수정)", "due_date": "2026-12-14"},
        ),
        "제목과 기한을 바꿨어요.",
    )
    show_view(page, "대화")
    type_and_send(page, "견적서 기한 모레로, 제목도 바꿔줘")

    expect(messages(page)).to_have_count(4)
    expect(row).to_contain_text("견적서 보내기 (수정)")
    expect(row).to_contain_text("2026-12-14")
    expect(row).not_to_contain_text(DUE)


# ---- AC9-6 ----


def test_ac9_6_html_title_shown_literally_in_row_and_edit_input(page: Page, live_server):
    dialogs = _collect_dialogs(page)
    html_title = "<b>x</b>"
    todo_id = _start_with_todo(page, live_server, title=html_title, due=None)
    row = _row(page, todo_id)

    # 목록: 글자 그대로, b 요소 없음
    expect(row).to_contain_text(html_title)
    expect(page.locator("#todo-list b")).to_have_count(0)

    # 고치기 입력칸: 값이 글자 그대로, b 요소 없음
    row.locator('button[data-action="edit"]').click()
    expect(row.locator('input[name="title"]')).to_have_value(html_title)
    expect(page.locator("#todo-list b")).to_have_count(0)

    page.wait_for_timeout(300)
    assert dialogs == []
