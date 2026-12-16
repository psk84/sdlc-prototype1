"""AC24 앱 밖 알림 화면 (KAN-54 spec 8장, 15장 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-7` 화면 행).

Dev 화면 테스트, CI `ui`.

서비스 워커는 실제 `static/sw.js`를 등록해 그 안의 함수를 부른다(8.4). 권한과 브라우저 구독은
`tests/ui/push_helpers.install_fake_push`의 가짜로 바꾼다(푸시 서비스로 나가는 요청 없음).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import Page

from tests.ui.ac6_helpers import open_with_stored_id
from tests.ui.push_helpers import register_worker

pytestmark = pytest.mark.ui


# ---- 8.4 서비스 워커의 순수 함수 ----


def test_worker_scope_is_static_folder(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    worker = register_worker(page)
    assert worker.url == f"{live_server.url}/static/sw.js"
    assert worker.evaluate("self.registration.scope") == f"{live_server.url}/static/"


def test_worker_open_url_is_screen_address_with_conversation(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    worker = register_worker(page)
    base = live_server.url
    assert worker.evaluate("aiboOpenUrl(self.registration.scope, 'A')") == f"{base}/?conversation=A"
    assert worker.evaluate("aiboOpenUrl(self.registration.scope, null)") == f"{base}/"
    assert worker.evaluate("aiboOpenUrl(self.registration.scope, 'a b&c')") == (
        f"{base}/?conversation=a%20b%26c"
    )
    # 경로 접두사 아래 범위에서도 한 단계 위가 화면 주소다
    prefixed = worker.evaluate("aiboOpenUrl('http://h.test/assistant/static/', 'x')")
    assert prefixed == "http://h.test/assistant/?conversation=x"


def test_worker_notification_from_payload(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    worker = register_worker(page)
    payload = {
        "v": 1,
        "kind": "reminder",
        "title": "AI 비서 알림",
        "body": "보고서 제출",
        "conversation_id": "c-1",
        "tag": "reminder-t-1",
    }
    got = worker.evaluate("(data) => aiboNotification(data)", payload)
    assert got == {
        "title": "AI 비서 알림",
        "options": {
            "body": "보고서 제출",
            "tag": "reminder-t-1",
            "data": {"conversation_id": "c-1"},
        },
    }


@pytest.mark.parametrize(
    "data",
    [
        None,
        "글자",
        3,
        [],
        {"title": "제목"},
        {"title": 1, "body": "", "tag": "", "conversation_id": ""},
    ],
)
def test_worker_notification_falls_back_without_fields(page: Page, live_server, data):
    open_with_stored_id(page, live_server.url)
    worker = register_worker(page)
    got = worker.evaluate("(data) => aiboNotification(data)", data)
    assert got == {"title": "AI 비서 알림", "options": {"body": "", "data": {}}}
