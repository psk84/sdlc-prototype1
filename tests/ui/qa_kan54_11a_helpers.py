"""QA 도우미: KAN-54 PR 11a 앱 밖 알림 화면과 서비스 워커.

`AC24-1`·`AC24-4`·`AC24-5`(화면), `AC24-7`.

기대 문구는 spec `docs/specs/KAN-54/spec.md` 8.2·8.3 표와 정책서 8장에서 그대로 옮겼다(Dev 도우미의
상수를 쓰지 않는다). 가짜 권한·구독은 하네스 `tests/ui/push_helpers.install_fake_push`(CLAUDE.md 7장
"앱 밖 알림 화면")를 쓰고, 이 파일은 그 위에 QA가 필요한 것만 더한다:

- `PushRequests`: 화면이 보낸 `/v1/push…` 요청(방법, 경로, 몸통, `X-User-Id`)을 차례로 모은다.
- `remember_fake_subscription(page)` + `restore_fake_subscription(page)`: 가짜 구독을 다시 열기
  (`reload`) 뒤에도 "이 브라우저의 구독이 있음"으로 남긴다(8.2 `on` 조건). 하네스 가짜는 문서마다
  새로 만들어지므로 QA가 `localStorage` `qa.fakePushSub`에 키를 적어 두고 다음 문서에서 되살린다.
- `failing_subscribe(page)`: 브라우저 구독이 예외를 낸다(8.3 실패 4·5).
- 서비스 워커 안에서 `push`·`notificationclick` 이벤트를 보내는 JS(8.4). 합성 이벤트는 `isTrusted`가
  거짓이라 진짜 `ExtendableEvent.waitUntil`이 예외를 내므로, 이벤트에 `notification`·`data`·
  `waitUntil`을 붙인 보통 `Event`를 `self.dispatchEvent`로 보낸다. 리스너가 등록돼 있고 spec 8.4대로
  처리하는지를 본다(실제 알림 표시와 사용자 누름은 브라우저 권한·사용자 동작이 필요해 하지 않는다).

푸시 서비스로는 아무것도 나가지 않는다. 키는 하네스가 실행 때 만든다(repo에 키 없음).
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field

import httpx
from playwright.sync_api import Locator, Page, Request

# ---- spec 8.2·8.3 문구 (I-23) ----

TEXT_SECTION = "알림 받기"
TEXT_PUSH_GROUP = "앱 밖 알림"
TEXT_TURN_ON = "켜기"
TEXT_TURN_OFF = "끄기"
TEXT_UNAVAILABLE = "이 서버에서는 앱 밖 알림을 쓸 수 없어요. 알림은 대화 안에서만 와요."
TEXT_UNSUPPORTED = (
    "이 브라우저에서는 앱 밖 알림을 쓸 수 없어요. "
    "아이폰·아이패드는 홈 화면에 추가한 앱에서만 될 수 있어요."
)
TEXT_ON = "켜짐: 이 브라우저로 리마인더와 아침 브리핑을 보내요."
TEXT_OFF = "꺼짐"
TEXT_BLOCKED = (
    "브라우저에서 이 사이트의 알림이 막혀 있어요. 브라우저 설정에서 허용한 뒤 다시 켜 주세요."
)
TEXT_NOT_ALLOWED = (
    "알림 권한을 허용하지 않아 켜지 않았어요. 브라우저 설정에서 허용한 뒤 다시 눌러 주세요."
)
TEXT_ENABLE_FAILED = "이 브라우저에서 앱 밖 알림을 켜지 못했어요. 잠시 뒤 다시 시도해 주세요."
# 정책서 8장 화면 문구 (messageFor)
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
# spec 8.4 기본 알림
DEFAULT_TITLE = "AI 비서 알림"

PUSH_PATH = re.compile(r"/v1/push(/subscriptions(/[^/?]+)?)?(\?.*)?$")
PUSH_STATUS_URL = re.compile(r"/v1/push(\?.*)?$")
SUBSCRIBE_URL = re.compile(r"/v1/push/subscriptions$")
SUBSCRIPTION_URL = re.compile(r"/v1/push/subscriptions/[^/?]+$")


def error_body(code: str, message: str = "x") -> dict:
    return {"error": {"code": code, "message": message}}


def unavailable_body() -> dict:
    """spec 4.1 `available == false` 응답."""
    return {"available": False, "public_key": None, "subscriptions": []}


# ---- 화면 요소 (PR #67 "QA에 넘길 것" 선택자) ----


def push_state(page: Page) -> Locator:
    return page.locator("#push-state")


def push_toggle(page: Page) -> Locator:
    return page.locator("#push-toggle")


def push_notice(page: Page) -> Locator:
    return page.locator("#push-notice")


def current_conversation(page: Page) -> Locator:
    return page.locator('#conversation-list li.conversation[aria-current="true"]')


def conversation_item(page: Page, conversation_id: str) -> Locator:
    return page.locator(f'#conversation-list li.conversation[data-id="{conversation_id}"]')


def chat_tab(page: Page) -> Locator:
    return page.locator("#view-nav").get_by_role("tab", name=re.compile(r"^대화( |$)"))


# ---- 요청 기록 ----


@dataclass
class PushCall:
    method: str
    path: str
    user: str | None
    body: dict | None


@dataclass
class PushRequests:
    calls: list[PushCall] = field(default_factory=list)

    def attach(self, page: Page) -> PushRequests:
        page.on("request", self._on_request)
        return self

    def _on_request(self, request: Request) -> None:
        path = request.url.split("://", 1)[-1].split("/", 1)[-1]
        path = "/" + path
        if not PUSH_PATH.search(path.split("?", 1)[0]):
            return
        body = None
        if request.method == "POST" and request.post_data:
            body = json.loads(request.post_data)
        user = request.headers.get("x-user-id")
        self.calls.append(PushCall(request.method, path.split("?", 1)[0], user, body))

    def of(self, method: str, kind: str = "") -> list[PushCall]:
        return [c for c in self.calls if c.method == method and kind in c.path]

    @property
    def posts(self) -> list[PushCall]:
        return [c for c in self.calls if c.method == "POST"]

    @property
    def deletes(self) -> list[PushCall]:
        return [c for c in self.calls if c.method == "DELETE"]

    @property
    def status_reads(self) -> list[PushCall]:
        return [c for c in self.calls if c.method == "GET" and c.path.endswith("/v1/push")]


# ---- 공개 API ----


def api_push_status(base_url: str, user_id: str) -> dict:
    with httpx.Client(base_url=base_url, headers={"X-User-Id": user_id}, timeout=10) as c:
        r = c.get("/v1/push")
    assert r.status_code == 200, r.text
    return r.json()


def api_push_ids(base_url: str, user_id: str) -> list[str]:
    return [s["id"] for s in api_push_status(base_url, user_id)["subscriptions"]]


def key_bytes(public_key: str) -> list[int]:
    """`GET /v1/push`의 `public_key`(base64url) → 바이트 목록."""
    return list(base64.urlsafe_b64decode(public_key + "=" * (-len(public_key) % 4)))


# ---- 가짜 구독 다시 열기 뒤에도 남기기 ----

_RESTORE = """
(() => {
  const raw = localStorage.getItem("qa.fakePushSub");
  const f = window.__fakePush;
  if (!raw || !f) return;
  f.permission = "granted";
  // 하네스의 가짜 subscribe는 await 없이 구독을 만든다. 되살린 것은 subscribes에 세지 않는다.
  PushManager.prototype.subscribe.call(null, {
    userVisibleOnly: true,
    applicationServerKey: new Uint8Array(JSON.parse(raw)),
  });
  f.subscribes = 0;
})();
"""


def restore_fake_subscription(page: Page) -> None:
    """`install_fake_push` 뒤, 화면을 열기 전에 부른다."""
    page.add_init_script(_RESTORE)


def remember_fake_subscription(page: Page) -> None:
    page.evaluate(
        """() => localStorage.setItem(
            "qa.fakePushSub", JSON.stringify(Array.from(new Uint8Array(window.__fakePush.key))))"""
    )


def failing_subscribe(page: Page) -> None:
    """`install_fake_push` 뒤에 부른다. 브라우저 구독이 예외를 낸다."""
    page.add_init_script(
        """PushManager.prototype.subscribe = async function () {
             window.__fakePush.subscribes += 1;
             throw new DOMException("registration failed", "AbortError");
           };"""
    )


# ---- 서비스 워커 이벤트 (spec 8.4) ----

DISPATCH_PUSH = """
async (text) => {
  const shown = [];
  const reg = self.registration;
  reg.showNotification = async (title, options) => {
    shown.push({ title, options: JSON.parse(JSON.stringify(options ?? {})) });
  };
  const ev = new Event("push");
  const data = text === null ? null : {
    text: () => text,
    json: () => JSON.parse(text),
    arrayBuffer: () => new TextEncoder().encode(text).buffer,
  };
  Object.defineProperty(ev, "data", { value: data });
  const pending = [];
  Object.defineProperty(ev, "waitUntil", { value: (p) => pending.push(Promise.resolve(p)) });
  try {
    self.dispatchEvent(ev);
    await Promise.allSettled(pending);
  } finally {
    delete reg.showNotification;
  }
  return { shown, waited: pending.length };
}
"""

DISPATCH_CLICK = """
async ([id, noWindow]) => {
  const log = { closed: 0, waited: 0, opened: [], matched: 0 };
  const cs = self.clients;
  if (noWindow) {
    cs.matchAll = async () => [];
    cs.openWindow = async (url) => { log.opened.push(String(url)); return null; };
  }
  const notification = {
    title: "AI 비서 알림", body: "QA", tag: "reminder-qa",
    data: { conversation_id: id },
    close() { log.closed += 1; },
  };
  const ev = new Event("notificationclick");
  Object.defineProperty(ev, "notification", { value: notification });
  Object.defineProperty(ev, "action", { value: "" });
  const pending = [];
  Object.defineProperty(ev, "waitUntil", {
    value: (p) => { log.waited += 1; pending.push(Promise.resolve(p)); },
  });
  try {
    self.dispatchEvent(ev);
    await Promise.allSettled(pending);
  } finally {
    if (noWindow) { delete cs.matchAll; delete cs.openWindow; }
  }
  return log;
}
"""
