"""QA 도우미: KAN-54 PR 11b 아침 브리핑 칸, 이용 안내 두 줄, KAN-55 후속 2건(R-7, 본 알림 정리).

`AC25-5`(화면), `AC26-7`, `AC26-8`, 11a 리뷰 R-3.

기대 문구는 spec `docs/specs/KAN-54/spec.md` 8.1·8.6·8.8과 정책서 8장에서 그대로 옮겼다(Dev 상수를
쓰지 않는다). 선택자는 PR #69 본문 "QA용 선택자" 표와 spec 8.1 HTML 예시의 id·역할·이름만 쓴다.
가짜 권한·구독은 하네스 `tests/ui/push_helpers.install_fake_push`(CLAUDE.md 7장 "앱 밖 알림 화면").
QA는 애플리케이션 코드와 Dev 화면 테스트를 읽지 않았다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import httpx
from playwright.sync_api import Locator, Page, Request, Route

# ---- spec 8.1·8.6 문구 (I-23) ----

TEXT_BRIEF_GROUP = "아침 브리핑"
TEXT_BRIEF_ENABLED = "아침 브리핑 받기"
TEXT_BRIEF_TIME = "시각"
TEXT_SAVE = "저장"
TEXT_BRIEF_OFF = "꺼져 있어요."
TEXT_PUSH_HINT = "앱 밖 알림을 켜면 브라우저 알림으로도 받아요."
# spec 8.1: 05:00부터 11:00까지 30분마다 13개
BRIEF_TIMES = [f"{m // 60:02d}:{m % 60:02d}" for m in range(300, 661, 30)]


def brief_on_text(time: str) -> str:
    """spec 8.6 `enabled`가 참일 때 `#brief-state`."""
    return f"매일 {time}에 오늘 할 일을 대화로 보내요. 할 일이 없는 날은 보내지 않아요."


def brief_on_with_hint(time: str) -> re.Pattern[str]:
    """spec 8.6: 앱 밖 알림이 `on`이 아니고 켠 채 저장하면 상태 글자 **뒤에** 안내를 붙인다.

    사이 띄어쓰기는 spec이 정하지 않아 공백 0개 이상을 받는다."""
    return re.compile(rf"^{re.escape(brief_on_text(time))}\s*{re.escape(TEXT_PUSH_HINT)}$")


# spec 8.8 이용 안내 두 줄
GUIDE_AI_HEADING = "AI가 하는 일"
GUIDE_DATA_HEADING = "저장하는 데이터"
GUIDE_BRIEF_LINE = (
    "아침 브리핑을 켜면 정한 시각에 오늘 할 일을 대화로 알려 줘요. "
    "할 일 정리는 AI가 아니라 정해진 규칙으로 해요."
)
GUIDE_PUSH_LINE = (
    "앱 밖 알림을 켜면 그 브라우저의 알림 주소를 저장하고, 끄면 지워요. 브라우저는 5개까지예요."
)

# 정책서 8장 화면 문구 (messageFor)
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
TEXT_CONVERSATION_NOT_FOUND = "대화를 찾을 수 없어요. 목록을 새로 고쳤어요."
TEXT_LLM_UNAVAILABLE = "비서가 지금 답할 수 없어요. 잠시 뒤 다시 보내 주세요."

BRIEF_URL = re.compile(r"/v1/morning-brief(\?.*)?$")
CONVERSATION_LIST = re.compile(r"/v1/conversations(\?.*)?$")


def messages_url(conversation_id: str) -> re.Pattern[str]:
    return re.compile(rf"/v1/conversations/{re.escape(conversation_id)}/messages(\?.*)?$")


# ---- 화면 요소 (PR #69 "QA용 선택자") ----


def brief_group(page: Page) -> Locator:
    return page.locator("#notify-section").get_by_role("group", name=TEXT_BRIEF_GROUP, exact=True)


def brief_enabled(page: Page) -> Locator:
    return page.locator("#brief-enabled")


def brief_time(page: Page) -> Locator:
    return page.locator("#brief-time")


def brief_save(page: Page) -> Locator:
    return page.locator("#brief-save")


def brief_state(page: Page) -> Locator:
    return page.locator("#brief-state")


def brief_notice(page: Page) -> Locator:
    return page.locator("#brief-notice")


# ---- 요청 기록 ----


@dataclass
class BriefCall:
    method: str
    user: str | None
    body: dict | None


@dataclass
class BriefRequests:
    """화면이 보낸 `/v1/morning-brief` 요청(방법, `X-User-Id`, 몸통)을 차례로 모은다."""

    calls: list[BriefCall] = field(default_factory=list)

    def attach(self, page: Page) -> BriefRequests:
        page.on("request", self._on_request)
        return self

    def _on_request(self, request: Request) -> None:
        if not BRIEF_URL.search(request.url):
            return
        body = None
        if request.method == "PUT" and request.post_data:
            body = json.loads(request.post_data)
        self.calls.append(BriefCall(request.method, request.headers.get("x-user-id"), body))

    @property
    def gets(self) -> list[BriefCall]:
        return [c for c in self.calls if c.method == "GET"]

    @property
    def puts(self) -> list[BriefCall]:
        return [c for c in self.calls if c.method == "PUT"]


class Held:
    """정규식에 맞는 요청 중 고른 것을 붙잡아 둔다. `pick(route)`이 참이면 붙잡는다."""

    def __init__(self, page: Page, pattern: re.Pattern[str], pick) -> None:
        self.routes: list[Route] = []
        self.seen = 0
        self._pick = pick
        page.route(pattern, self._handle)

    def _handle(self, route: Route) -> None:
        self.seen += 1
        if self._pick(route, self.seen):
            self.routes.append(route)
        else:
            route.continue_()


def json_error(route: Route, status: int, code: str) -> None:
    route.fulfill(
        status=status,
        content_type="application/json",
        body=json.dumps({"error": {"code": code, "message": "x"}}),
    )


# ---- 공개 API ----


def api_brief(base_url: str, user_id: str) -> dict:
    with httpx.Client(base_url=base_url, headers={"X-User-Id": user_id}, timeout=10) as c:
        r = c.get("/v1/morning-brief")
    assert r.status_code == 200, r.text
    return r.json()


def api_put_brief(base_url: str, user_id: str, body: dict) -> dict:
    with httpx.Client(base_url=base_url, headers={"X-User-Id": user_id}, timeout=10) as c:
        r = c.put("/v1/morning-brief", json=body)
    assert r.status_code == 200, r.text
    return r.json()
