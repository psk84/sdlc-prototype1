"""스프린트 4 화면 PR(#33) QA 인수 테스트 공통 도우미.

QA는 애플리케이션 코드(`app/**`)와 화면 HTML·JS를 읽지 않았다. 선택자는 `docs/specs/KAN-42/spec.md`
5.5 표와 PR #33 본문 "QA용 선택자 목록"에 적힌 것, 그리고 접근성 이름(버튼 글자)만 쓴다.
기대 문구는 기획서 S14~S16, 정책서 8장 "화면 문구", spec KAN-42 5장, spec KAN-36 4.7(알림 문구)에서
옮겼다. 준비 데이터는 공개 API, FakeLlm 각본, CLAUDE.md 7장 하네스(`tests/ui/kan42_helpers.py`의
준비 함수)로 만든다.
"""

from __future__ import annotations

import re

from playwright.sync_api import Locator, Page

from tests.ui.ac6_helpers import USER_ID, api

# ---- 기대 문구 (문서에서 옮김) ----

# spec KAN-42 5.1, 기획서 AC14-1·AC14-2
TEXT_AI_NOTICE = "답변은 AI가 만들어요"
# spec KAN-42 5.3, 기획서 AC14-3
TEXT_AI_BADGE = "AI 답변"
TEXT_NOTICE_LABEL = "알림"
# spec KAN-42 5.4
TEXT_ACTIVITY_EMPTY = "아직 비서가 도구를 쓴 기록이 없어요."
# 정책서 8장 화면 문구
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TEXT_SEND_IN_PROGRESS = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."
TEXT_APPROVAL_ALREADY_DECIDED = "이미 처리했거나 시간이 지난 승인 요청이에요. 목록을 새로 고쳤어요."
# 정책서 POL-43 선택지
CHOICE_LABELS = {"ONCE": "한 번 허용", "CONVERSATION": "이 대화 동안 허용", "DENY": "거부"}


# spec KAN-36 4.7 알림 문구
def notice_deleted(title: str) -> str:
    return f'할 일 "{title}"을(를) 지웠어요.'


def notice_denied(title: str) -> str:
    return f'할 일 "{title}" 지우기를 거부했어요.'


# 화면 시각: FixedClock 2026-12-12 03:00 UTC = 12:00 KST (spec KAN-42 5.4, KST YYYY-MM-DD HH:mm)
KST_NOW = "2026-12-12 12:00"

# 요청 가로채기
APPROVAL_LIST_URL = re.compile(r"/v1/approvals(\?.*)?$")
ACTIVITIES_URL = re.compile(r"/v1/activities(\?.*)?$")


# ---- 화면 요소 ----


def ai_notice(page: Page) -> Locator:
    return page.locator("[data-testid=ai-notice]")


def guide_dialog(page: Page) -> Locator:
    return page.locator("#guide-dialog")


def guide_sections(page: Page) -> Locator:
    return page.locator("#guide-dialog section")


def activity_dialog(page: Page) -> Locator:
    # KAN-48 5c: 활동 기록은 대화 상자가 아니라 "알림과 기록" 보기 안 칸이다 (spec 3.10, 14.1).
    return page.locator("#activity-section")


def activity_rows(page: Page) -> Locator:
    return page.locator("#activity-section li.activity-row")


def approval_area(page: Page) -> Locator:
    return page.locator("#approval-area")


def approval_rows(page: Page) -> Locator:
    return page.locator("#approval-area li.approval-row")


def choice_button(page: Page, value: str, row: int = 0) -> Locator:
    return approval_rows(page).nth(row).locator(f"[data-choice={value}]")


def notice_messages(page: Page) -> Locator:
    return page.locator("#message-list .message.notice")


def todo_rows_titled(page: Page, title: str) -> Locator:
    return page.locator("#todo-list li.todo").filter(has_text=title)


def change_user(page: Page, user_id: str) -> None:
    """상단 바 "ID 바꾸기"로 다른 사용자가 된다 (KAN-4 spec 3.1, 기존 화면 테스트와 같은 이름)."""
    page.get_by_role("button", name="ID 바꾸기", exact=True).click()
    dialog = page.get_by_role("dialog", name="사용자 ID 입력")
    dialog.wait_for(state="visible")
    page.get_by_label("사용자 ID", exact=True).fill(user_id)
    page.get_by_role("button", name="시작하기", exact=True).click()
    dialog.wait_for(state="hidden")


def is_uncovered(page: Page, selector: str) -> bool:
    """선택자 요소의 가운데 점을 다른 요소(대화 상자 등)가 덮고 있지 않은지 본다."""
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} 위치를 알 수 없다"
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    return page.evaluate(
        """([x, y, sel]) => {
            const target = document.querySelector(sel);
            const hit = document.elementFromPoint(x, y);
            return !!target && !!hit && (target === hit || target.contains(hit));
        }""",
        [x, y, selector],
    )


# ---- 공개 API ----


def api_activities(base_url: str, user_id: str = USER_ID, limit: int = 100) -> list[dict]:
    with api(base_url, user_id) as c:
        r = c.get("/v1/activities", params={"limit": limit})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def wait_until(cond, page: Page, timeout_ms: int = 5000, what: str = "조건") -> None:
    waited = 0
    while not cond():
        if waited >= timeout_ms:
            raise AssertionError(f"{what}이(가) 시간 안에 채워지지 않았다")
        page.wait_for_timeout(50)
        waited += 50
