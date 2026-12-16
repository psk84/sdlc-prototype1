"""앱 밖 알림 화면 테스트 도우미 (KAN-54 spec 8장, 15장 `AC24-*` 화면 행). Dev, CI `ui`.

- `register_worker(page)`: 열린 화면에서 `static/sw.js`를 등록하고 서비스 워커 객체를 준다.
  `worker.evaluate("aiboOpenUrl(self.registration.scope, 'A')")`처럼 워커 안의 함수를 부른다.
- `install_fake_push(page, answer)`: 화면을 열기 **전에** 부른다.
  `Notification.requestPermission`을 세는 가짜로(답은 `answer`), `PushManager.prototype`의
  `subscribe`·`getSubscription`을 가짜 구독으로 바꾼다. 가짜 구독의 키는 실행 때 만든 브라우저 쪽 키
  (`tests.push_keys.ua_keys`, repo에 키 없음)라 서버 검사를 통과하고, 주소는 허용 목록 호스트다.
  푸시 서비스로는 아무것도 나가지 않는다.
- `fake_push_state(page)`: 묻은 수 `asks`, `permission`, `subscribes`, `unsubscribes`, `has_sub`,
  `key`(구독에 넘긴 서버 공개 키 바이트 목록).
"""

from __future__ import annotations

import json
import re

from playwright.sync_api import Locator, Page, Worker

from tests.push_keys import ua_keys

PUSH_URL = re.compile(r"/v1/push(\?.*)?$")
SUBSCRIBE_URL = re.compile(r"/v1/push/subscriptions$")
SUBSCRIPTION_URL = re.compile(r"/v1/push/subscriptions/[^/?]+$")
FAKE_ENDPOINT = "https://fcm.googleapis.com/fcm/send/ui-test-1"

# spec 8.2·8.3 문구 (messages.js NOTIFY_TEXTS와 같아야 함)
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

_FAKE_PUSH = """
(() => {
  const config = %(config)s;
  const fake = {
    asks: 0, answer: config.answer, permission: config.permission,
    subscribes: 0, unsubscribes: 0, sub: null, key: null,
  };
  window.__fakePush = fake;
  Object.defineProperty(Notification, "permission", {
    configurable: true,
    get: () => fake.permission,
  });
  Notification.requestPermission = async () => {
    fake.asks += 1;
    if (config.hold) await new Promise((resolve) => (fake.release = resolve));
    fake.permission = fake.answer;
    return fake.answer;
  };
  const makeSub = (key) => ({
    endpoint: config.endpoint,
    options: { applicationServerKey: key, userVisibleOnly: true },
    toJSON() {
      return { endpoint: config.endpoint, expirationTime: null, keys: config.keys };
    },
    async unsubscribe() {
      fake.unsubscribes += 1;
      fake.sub = null;
      return true;
    },
  });
  // 서버 키가 바뀐 경우(8.3-5): 다른 키(0 바이트 65개)로 만든 구독이 이미 있다.
  if (config.stale) fake.sub = makeSub(new Uint8Array(65).buffer);
  PushManager.prototype.getSubscription = async function () {
    return fake.sub;
  };
  PushManager.prototype.subscribe = async function (options) {
    fake.subscribes += 1;
    const raw = options.applicationServerKey;
    const end = raw.byteOffset + raw.byteLength;
    fake.key = raw instanceof ArrayBuffer ? raw : raw.buffer.slice(raw.byteOffset, end);
    fake.sub = makeSub(fake.key);
    return fake.sub;
  };
})();
"""


def install_fake_push(
    page: Page,
    answer: str = "granted",
    permission: str = "default",
    hold: bool = False,
    stale: bool = False,
) -> None:
    """`hold`: 권한 질문이 `release_permission(page)` 전까지 끝나지 않는다.
    `stale`: 다른 서버 키로 만든 브라우저 구독이 이미 있다."""
    keys = ua_keys()
    config = {
        "answer": answer,
        "permission": permission,
        "hold": hold,
        "stale": stale,
        "endpoint": FAKE_ENDPOINT,
        "keys": {"p256dh": keys.p256dh, "auth": keys.auth},
    }
    page.add_init_script(_FAKE_PUSH % {"config": json.dumps(config)})


def fake_push_state(page: Page) -> dict:
    return page.evaluate(
        """() => {
          const f = window.__fakePush;
          return {
            asks: f.asks, permission: f.permission, subscribes: f.subscribes,
            unsubscribes: f.unsubscribes, has_sub: f.sub !== null,
            key: f.key ? Array.from(new Uint8Array(f.key)) : [],
          };
        }"""
    )


def release_permission(page: Page) -> None:
    page.evaluate("() => window.__fakePush.release()")


def stored_record(page: Page) -> dict | None:
    """`localStorage` `aibo.push` (spec 8.2)."""
    raw = page.evaluate("() => localStorage.getItem('aibo.push')")
    return json.loads(raw) if raw is not None else None


def register_worker(page: Page) -> Worker:
    """열린 화면에서 `static/sw.js`를 등록한다. 이미 있으면 그 워커."""
    if page.context.service_workers:
        return page.context.service_workers[0]
    with page.context.expect_event("serviceworker") as info:
        page.evaluate("navigator.serviceWorker.register('static/sw.js').then(() => true)")
    return info.value


def push_state(page: Page) -> Locator:
    return page.locator("#push-state")


def push_toggle(page: Page) -> Locator:
    return page.locator("#push-toggle")


def push_notice(page: Page) -> Locator:
    return page.locator("#push-notice")
