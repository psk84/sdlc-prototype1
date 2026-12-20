"""AC6 인수 테스트 공통 도우미 (QA).

선택자는 PR #2 본문 "QA에 넘길 것"에 적힌 접근성 이름과 id만 쓴다.
기대 문구는 정책서 8장 "화면 문구"에서 그대로 옮겼다.
"""

from __future__ import annotations

import re

import httpx
from playwright.sync_api import Locator, Page, expect

from app.application.ports import LlmResponse, ToolCall

USER_ID = "alice"

# 정책서 8장 "화면 문구 (POL-23)"
TEXT_DAILY_LIMIT = "오늘 보낼 수 있는 메시지 100개를 다 썼어요. 한국 시간 자정에 다시 쓸 수 있어요."
TEXT_LLM_UNAVAILABLE = "비서가 지금 답할 수 없어요. 잠시 뒤 다시 보내 주세요."


# ---- 화면 요소 ----


def id_dialog(page: Page) -> Locator:
    return page.get_by_role("dialog", name="사용자 ID 입력")


def new_conversation_button(page: Page) -> Locator:
    # 대화 목록 항목 제목도 "새 대화"일 수 있으므로 목록 밖의 버튼만 고른다.
    return page.get_by_role("button", name="새 대화", exact=True).and_(
        page.locator("button:not(#conversation-list *)")
    )


def message_input(page: Page) -> Locator:
    return page.get_by_label("메시지", exact=True)


def send_button(page: Page) -> Locator:
    return page.get_by_role("button", name="보내기", exact=True)


def waiting_indicator(page: Page) -> Locator:
    return page.get_by_text("답하는 중…")


def notice(page: Page) -> Locator:
    return page.locator("#notice")


def conversations(page: Page) -> Locator:
    return page.locator("#conversation-list li.conversation")


def messages(page: Page) -> Locator:
    return page.locator("#message-list li.message")


def todos(page: Page) -> Locator:
    return page.locator("#todo-list li.todo")


# ---- 동작 ----


def enter_user_id(page: Page, base_url: str, user_id: str = USER_ID) -> None:
    """빈 localStorage로 화면을 열고 ID를 입력해 시작한다."""
    page.goto(base_url + "/")
    expect(id_dialog(page)).to_be_visible()
    page.get_by_label("사용자 ID", exact=True).fill(user_id)
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(id_dialog(page)).to_be_hidden()
    expect(page.locator("#user-id-label")).to_contain_text(user_id)


def open_with_stored_id(page: Page, base_url: str, user_id: str = USER_ID) -> None:
    """ID가 저장된 브라우저로 화면을 연다 (PR 본문의 add_init_script 방법)."""
    page.add_init_script(f"localStorage.setItem('aibo.userId', '{user_id}')")
    page.goto(base_url + "/")
    expect(page.locator("#user-id-label")).to_contain_text(user_id)


def start_new_conversation(page: Page) -> None:
    before = conversations(page).count()
    new_conversation_button(page).click()
    expect(conversations(page)).to_have_count(before + 1)


def type_and_send(page: Page, text: str) -> None:
    message_input(page).fill(text)
    send_button(page).click()


def wait_sent(page: Page, text: str) -> None:
    """보낸 메시지가 저장될 때까지 기다린다 (KAN-61 spec 2.2, KAN-59).

    스트림 중 초안은 `#stream-list`에만 있고, 사용자 메시지·답은 `done` 뒤에 `#message-list`로
    옮겨진다. 알림 메시지(`notices.allowed` 등)로 먼저 통과하지 않게 사용자 메시지 자체와
    스트림 목록이 숨겨지는 것을 본다.
    """
    sent = page.locator("#message-list .message.user").filter(has_text=text)
    expect(sent).to_have_count(1)
    expect(page.locator("#stream-list")).to_be_hidden()


def show_view(page: Page, name: str) -> None:
    """보기 탭 이름("대화", "할 일", "알림과 기록")으로 보기를 고른다 (KAN-48 spec 3.6, SQ-9)."""
    # 6b-2부터 "알림과 기록" 탭 이름 뒤에 배지 글자("새 알림 n개")가 붙을 수 있어
    # 앞부분만 맞춘다 (spec 3.6).
    tab = page.locator("#view-nav").get_by_role("tab", name=re.compile(rf"^{re.escape(name)}( |$)"))
    tab.click()
    expect(tab).to_have_attribute("aria-selected", "true")


# ---- FakeLlm 각본 ----


def tool_call(name: str, arguments: dict, call_id: str = "call-1") -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(id=call_id, name=name, arguments=arguments)])


# ---- 공개 API (준비 데이터) ----


def api(base_url: str, user_id: str = USER_ID) -> httpx.Client:
    return httpx.Client(base_url=base_url, headers={"X-User-Id": user_id}, timeout=10)


def api_create_conversation(base_url: str, title: str | None = None) -> str:
    body = {} if title is None else {"title": title}
    with api(base_url) as c:
        r = c.post("/v1/conversations", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def api_messages(base_url: str, conversation_id: str) -> list[dict]:
    with api(base_url) as c:
        r = c.get(f"/v1/conversations/{conversation_id}/messages")
    assert r.status_code == 200, r.text
    return r.json()["items"]


def api_conversations(base_url: str) -> list[dict]:
    with api(base_url) as c:
        r = c.get("/v1/conversations", params={"limit": 100})
    assert r.status_code == 200, r.text
    return r.json()["items"]


# 할 일 목록은 created_at 오름차순, 같으면 id(uuid4) 오름차순이다. FixedClock 아래 같은 시각에 만든
# 할 일은 순서가 정해지지 않은 것과 같으니 줄은 data-id로 찾는다(QA HR-5). 대화 없이 할 일을 넣는
# 방법은 CLAUDE.md "가짜 어댑터 사용법"의 "할 일 직접 넣기"(QA HR-4).
def api_todos(base_url: str, status: str | None = None) -> list[dict]:
    params = {} if status is None else {"status": status}
    with api(base_url) as c:
        r = c.get("/v1/todos", params=params)
    assert r.status_code == 200, r.text
    return r.json()["items"]
