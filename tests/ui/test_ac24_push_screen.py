"""AC24 앱 밖 알림 화면 (KAN-54 spec 8장, 15장 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-7` 화면 행).

Dev 화면 테스트, CI `ui`.

서비스 워커는 실제 `static/sw.js`를 등록해 그 안의 함수를 부른다(8.4). 권한과 브라우저 구독은
`tests/ui/push_helpers.install_fake_push`의 가짜로 바꾼다(푸시 서비스로 나가는 요청 없음).
"""

from __future__ import annotations

import base64
import re

import pytest
from playwright.sync_api import Page, Request, Route, expect

from tests.ui.ac6_helpers import (
    api,
    api_create_conversation,
    id_dialog,
    notice,
    open_with_stored_id,
    show_view,
)
from tests.ui.kan42_helpers import error_route
from tests.ui.push_helpers import (
    PUSH_URL,
    SUBSCRIBE_URL,
    SUBSCRIPTION_URL,
    TEXT_BLOCKED,
    TEXT_NOT_ALLOWED,
    TEXT_OFF,
    TEXT_ON,
    TEXT_UNAVAILABLE,
    fake_push_state,
    install_fake_push,
    push_notice,
    push_state,
    push_toggle,
    register_worker,
    release_permission,
    stored_record,
)
from tests.ui.qa_kan42_helpers import change_user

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


# ---- 도우미 ----

TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)
TEXT_INTERNAL = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."


def _push_requests(page: Page) -> list[Request]:
    seen: list[Request] = []
    page.on("request", lambda r: seen.append(r) if "/v1/push" in r.url else None)
    return seen


def _posts(seen: list[Request]) -> list[Request]:
    return [r for r in seen if r.method == "POST" and SUBSCRIBE_URL.search(r.url)]


def _deletes(seen: list[Request]) -> list[Request]:
    return [r for r in seen if r.method == "DELETE" and SUBSCRIPTION_URL.search(r.url)]


def _server_subscriptions(live_server, user: str = "alice") -> list[dict]:
    with api(live_server.url, user) as client:
        return client.get("/v1/push").json()["subscriptions"]


def _open_records(page: Page, live_server, **fake) -> list[Request]:
    install_fake_push(page, **fake)
    seen = _push_requests(page)
    open_with_stored_id(page, live_server.url)
    show_view(page, "알림과 기록")
    return seen


def _expect_view(page: Page, view: str, text: str) -> None:
    expect(push_state(page)).to_have_attribute("data-state", view)
    expect(push_state(page)).to_have_text(text)


def _turn_on(page: Page) -> None:
    expect(push_toggle(page)).to_have_text("켜기")
    push_toggle(page).click()
    _expect_view(page, "on", TEXT_ON)
    expect(push_toggle(page)).to_have_text("끄기")
    expect(push_toggle(page)).to_be_enabled()


def _hold(page: Page, url, method: str) -> list[Route]:
    held: list[Route] = []

    def handler(route: Route) -> None:
        if route.request.method == method:
            held.append(route)
        else:
            route.continue_()

    page.route(url, handler)
    return held


def _wait_held(page: Page, held: list[Route]) -> None:
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(100)
    assert len(held) == 1


# ---- 8.1·8.2 칸과 처음 상태 ----


def test_notify_section_is_first_in_records_view(page: Page, live_server):
    _open_records(page, live_server)
    section = page.locator("#view-records > section").first
    expect(section).to_have_id("notify-section")
    expect(page.get_by_role("heading", name="알림 받기", exact=True)).to_be_visible()
    expect(page.get_by_role("group", name="앱 밖 알림", exact=True)).to_be_visible()
    expect(push_state(page)).to_have_attribute("role", "status")
    expect(push_notice(page)).to_be_hidden()


def test_ac24_1_permission_not_asked_on_open_or_read(page: Page, live_server):
    seen = _open_records(page, live_server)
    _expect_view(page, "off", TEXT_OFF)
    expect(push_toggle(page)).to_have_text("켜기")
    show_view(page, "대화")
    show_view(page, "알림과 기록")
    assert fake_push_state(page)["asks"] == 0
    assert [r.method for r in seen] == ["GET"]  # 화면을 열 때는 GET v1/push 한 번
    assert page.context.service_workers == []  # 워커도 켜기 전에는 등록하지 않는다


# ---- AC24-1 켜기 ----


def test_ac24_1_turn_on_asks_once_then_registers(page: Page, live_server):
    seen = _open_records(page, live_server)
    _turn_on(page)
    fake = fake_push_state(page)
    assert fake["asks"] == 1
    assert fake["subscribes"] == 1
    server_key = base64.urlsafe_b64decode(live_server.fake_push.public_key + "==")
    assert bytes(fake["key"]) == server_key  # GET v1/push의 public_key를 풀어 넘김
    assert len(_posts(seen)) == 1
    subs = _server_subscriptions(live_server)
    assert len(subs) == 1
    assert stored_record(page) == {"userId": "alice", "id": subs[0]["id"]}
    expect(push_notice(page)).to_be_hidden()
    assert page.context.service_workers[0].url.endswith("/static/sw.js")


def test_ac24_1_denied_permission_does_not_register(page: Page, live_server):
    seen = _open_records(page, live_server, answer="denied")
    push_toggle(page).click()
    expect(push_notice(page)).to_have_text(TEXT_NOT_ALLOWED)
    _expect_view(page, "off", TEXT_OFF)
    expect(push_toggle(page)).to_be_enabled()
    assert fake_push_state(page)["asks"] == 1
    assert fake_push_state(page)["subscribes"] == 0
    assert _posts(seen) == []
    assert _server_subscriptions(live_server) == []
    assert stored_record(page) is None


def test_blocked_permission_shows_notice_on_open_without_asking(page: Page, live_server):
    _open_records(page, live_server, permission="denied")
    _expect_view(page, "off", TEXT_OFF)
    expect(push_notice(page)).to_have_text(TEXT_BLOCKED)
    assert fake_push_state(page)["asks"] == 0


def test_turn_on_replaces_subscription_made_with_other_server_key(page: Page, live_server):
    _open_records(page, live_server, stale=True)
    _turn_on(page)
    fake = fake_push_state(page)
    assert fake["unsubscribes"] == 1  # 키가 다른 구독은 풀고
    assert fake["subscribes"] == 1  # 새 키로 다시 구독
    assert len(_server_subscriptions(live_server)) == 1


def test_toggle_locked_while_registering(page: Page, live_server):
    _open_records(page, live_server)
    held = _hold(page, SUBSCRIBE_URL, "POST")
    push_toggle(page).click()
    _wait_held(page, held)
    expect(push_toggle(page)).to_be_disabled()
    push_toggle(page).click(force=True)  # 막힌 동안 눌러도 아무 일 없음
    held[0].continue_()
    _expect_view(page, "on", TEXT_ON)
    expect(push_toggle(page)).to_be_enabled()
    assert fake_push_state(page)["asks"] == 1


def test_post_409_rereads_and_shows_unavailable(page: Page, live_server):
    seen = _open_records(page, live_server)
    page.route(SUBSCRIBE_URL, error_route(409, "PUSH_UNAVAILABLE"))
    page.route(
        PUSH_URL,
        lambda route: route.fulfill(
            json={"available": False, "public_key": None, "subscriptions": []}
        ),
    )
    push_toggle(page).click()
    _expect_view(page, "unavailable", TEXT_UNAVAILABLE)
    expect(push_toggle(page)).to_be_hidden()
    assert [r.method for r in seen].count("GET") == 2  # 409 뒤 GET v1/push 다시 (8.9)
    assert stored_record(page) is None


def test_post_400_shows_invalid_request_and_stays_off(page: Page, live_server):
    _open_records(page, live_server)
    page.route(SUBSCRIBE_URL, error_route(400, "INVALID_REQUEST"))
    push_toggle(page).click()
    expect(push_notice(page)).to_have_text(TEXT_INVALID_REQUEST)
    _expect_view(page, "off", TEXT_OFF)
    expect(push_toggle(page)).to_be_enabled()
    assert fake_push_state(page)["unsubscribes"] == 0  # 브라우저 구독은 남겨 둔다
    assert stored_record(page) is None


def test_reread_failure_after_register_keeps_toggle_usable(page: Page, live_server):
    # I-16: 성공 뒤 후속 요청(GET v1/push 다시 읽기)이 실패해도 버튼이 풀리고 문구가 보인다
    seen = _open_records(page, live_server)
    page.route(PUSH_URL, error_route(500, "INTERNAL_ERROR"))
    push_toggle(page).click()
    expect(push_notice(page)).to_have_text(TEXT_INTERNAL)
    expect(push_toggle(page)).to_be_enabled()
    assert len(_posts(seen)) == 1
    assert stored_record(page) is not None


# ---- AC24-4 끄기 ----


def test_ac24_4_turn_off_deletes_and_unsubscribes(page: Page, live_server):
    seen = _open_records(page, live_server)
    _turn_on(page)
    push_toggle(page).click()
    _expect_view(page, "off", TEXT_OFF)
    expect(push_toggle(page)).to_have_text("켜기")
    assert len(_deletes(seen)) == 1
    assert fake_push_state(page)["unsubscribes"] == 1
    assert stored_record(page) is None
    assert _server_subscriptions(live_server) == []


def test_ac24_4_turn_off_404_is_success(page: Page, live_server):
    _open_records(page, live_server)
    _turn_on(page)
    page.route(SUBSCRIPTION_URL, error_route(404, "PUSH_SUBSCRIPTION_NOT_FOUND"))
    push_toggle(page).click()
    _expect_view(page, "off", TEXT_OFF)
    expect(push_notice(page)).to_be_hidden()
    assert fake_push_state(page)["unsubscribes"] == 1
    assert stored_record(page) is None


def test_turn_off_500_keeps_on_with_notice(page: Page, live_server):
    _open_records(page, live_server)
    _turn_on(page)
    page.route(SUBSCRIPTION_URL, error_route(500, "INTERNAL_ERROR"))
    push_toggle(page).click()
    expect(push_notice(page)).to_have_text(TEXT_INTERNAL)
    _expect_view(page, "on", TEXT_ON)
    expect(push_toggle(page)).to_be_enabled()
    assert fake_push_state(page)["unsubscribes"] == 0
    assert stored_record(page) is not None
    assert len(_server_subscriptions(live_server)) == 1


# ---- AC24-5 키 없음 ----


def test_ac24_5_unavailable_server_hides_toggle(page: Page, live_server_push_off):
    _open_records(page, live_server_push_off)
    _expect_view(page, "unavailable", TEXT_UNAVAILABLE)
    expect(push_toggle(page)).to_be_hidden()
    assert fake_push_state(page)["asks"] == 0


# ---- 8.10 경합 ----


def test_user_switch_while_asking_permission_does_not_register(page: Page, live_server):
    # (라) 권한 질문 도중 사용자를 바꾸면 POST하지 않는다
    seen = _open_records(page, live_server, hold=True)
    push_toggle(page).click()
    page.wait_for_function("() => window.__fakePush.asks === 1")
    change_user(page, "bob")
    release_permission(page)
    show_view(page, "알림과 기록")
    _expect_view(page, "off", TEXT_OFF)
    expect(push_toggle(page)).to_be_enabled()
    page.wait_for_timeout(300)
    assert _posts(seen) == []
    assert stored_record(page) is None
    assert fake_push_state(page)["subscribes"] == 0


def test_user_switch_after_post_sent_keeps_new_user_view(page: Page, live_server):
    # (라) POST 뒤에 바뀌었으면 결과를 그리지 않고 로컬 기록도 쓰지 않는다
    _open_records(page, live_server)
    held = _hold(page, SUBSCRIBE_URL, "POST")
    push_toggle(page).click()
    _wait_held(page, held)
    change_user(page, "bob")
    show_view(page, "알림과 기록")
    _expect_view(page, "off", TEXT_OFF)
    held[0].continue_()
    page.wait_for_timeout(500)
    _expect_view(page, "off", TEXT_OFF)
    assert stored_record(page) is None
    assert len(_server_subscriptions(live_server, "alice")) == 1  # 서버 등록은 이전 사용자에게
    assert _server_subscriptions(live_server, "bob") == []


def test_late_push_read_of_previous_user_is_dropped(page: Page, live_server):
    # (가) 이전 사용자의 늦은 GET v1/push 응답은 그리지 않는다
    install_fake_push(page)
    held: list[Route] = []

    def hold_first(route: Route) -> None:
        # 첫 GET(alice)만 붙잡고 그 뒤(bob)는 보낸다.
        # unroute는 붙잡은 요청을 놓아 버리므로 쓰지 않는다.
        if not held and route.request.method == "GET":
            held.append(route)
        else:
            route.continue_()

    page.route(PUSH_URL, hold_first)
    page.add_init_script("localStorage.setItem('aibo.userId', 'alice')")
    page.goto(live_server.url + "/")
    _wait_held(page, held)
    change_user(page, "bob")
    show_view(page, "알림과 기록")
    _expect_view(page, "off", TEXT_OFF)
    held[0].fulfill(json={"available": False, "public_key": None, "subscriptions": []})
    page.wait_for_timeout(500)
    _expect_view(page, "off", TEXT_OFF)


# ---- AC24-7 알림을 눌러 대화로 (8.5) ----

TEXT_CONVERSATION_NOT_FOUND = "대화를 찾을 수 없어요. 목록을 새로 고쳤어요."


def _two_conversations(live_server) -> tuple[str, str]:
    """대화 A(오래됨)와 B(최근). 목록 첫 줄은 B다."""
    a = api_create_conversation(live_server.url, "대화 A")
    live_server.clock.advance(seconds=1)
    b = api_create_conversation(live_server.url, "대화 B")
    return a, b


def _expect_open(page: Page, conversation_id: str, title: str) -> None:
    expect(page.locator("#view-chat")).to_be_visible()
    current = page.locator('#conversation-list li.conversation[aria-current="true"]')
    expect(current).to_have_attribute("data-id", conversation_id)
    expect(page.locator("#chat-title")).to_have_text(title)


def test_ac24_7_open_url_opens_that_conversation_and_clears_query(page: Page, live_server):
    a, b = _two_conversations(live_server)
    page.add_init_script("localStorage.setItem('aibo.userId', 'alice')")
    page.goto(f"{live_server.url}/?conversation={a}")
    expect(page.locator("#conversation-list li.conversation").first).to_have_attribute("data-id", b)
    _expect_open(page, a, "대화 A")
    assert page.url == f"{live_server.url}/"  # 질의를 지움


def test_ac24_7_unknown_conversation_falls_back_to_first(page: Page, live_server):
    # W-22: 없거나 다른 사용자의 것이면 기존 404 처리 뒤 평소처럼 첫 대화
    _, b = _two_conversations(live_server)
    page.add_init_script("localStorage.setItem('aibo.userId', 'alice')")
    page.goto(f"{live_server.url}/?conversation=nope")
    _expect_open(page, b, "대화 B")
    expect(notice(page)).to_have_text(TEXT_CONVERSATION_NOT_FOUND)
    assert page.url == f"{live_server.url}/"


def test_ac24_7_query_kept_until_user_id_entered(page: Page, live_server):
    a, _ = _two_conversations(live_server)
    page.goto(f"{live_server.url}/?conversation={a}")
    expect(id_dialog(page)).to_be_visible()
    page.get_by_label("사용자 ID", exact=True).fill("alice")
    page.get_by_role("button", name="시작하기", exact=True).click()
    _expect_open(page, a, "대화 A")


def test_ac24_7_worker_message_opens_conversation_in_open_screen(page: Page, live_server):
    a, b = _two_conversations(live_server)
    open_with_stored_id(page, live_server.url)
    _expect_open(page, b, "대화 B")
    show_view(page, "알림과 기록")
    worker = register_worker(page)
    # 알림 누름 처리(8.4)와 같은 함수: 열린 화면을 찾아 postMessage 뒤 focus(실패해도 넘어감)
    worker.evaluate("(id) => aiboOpenConversation(id).then(() => true)", a)
    _expect_open(page, a, "대화 A")
    expect(page.get_by_role("tab", name="대화", exact=True)).to_have_attribute(
        "aria-selected", "true"
    )


def test_ac24_7_worker_message_ignored_before_user_id(page: Page, live_server):
    a, _ = _two_conversations(live_server)
    v1: list[str] = []
    page.on("request", lambda r: v1.append(r.url) if "/v1/" in r.url else None)
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()
    worker = register_worker(page)
    worker.evaluate("(id) => aiboOpenConversation(id).then(() => true)", a)
    page.wait_for_timeout(500)
    expect(id_dialog(page)).to_be_visible()
    assert v1 == []  # AC6-1: ID 전에는 /v1 요청 없음


CONVERSATIONS_LIST = re.compile(r"/v1/conversations\?")


def test_query_conversation_not_opened_for_user_changed_during_first_read(page: Page, live_server):
    # 11a 리뷰 R-3: /?conversation=A의 첫 목록을 읽는 동안 사용자를 바꾸면
    # A를 새 사용자로 열지 않는다
    a, _ = _two_conversations(live_server)
    with api(live_server.url, "bob") as client:
        c = client.post("/v1/conversations", json={"title": "대화 C"}).json()["id"]
    held: list[Route] = []

    def hold_first(route: Route) -> None:
        if not held:
            held.append(route)
        else:
            route.continue_()

    page.route(CONVERSATIONS_LIST, hold_first)
    opened: list[str] = []
    page.on("request", lambda r: opened.append(r.url) if f"/conversations/{a}/" in r.url else None)
    page.add_init_script("localStorage.setItem('aibo.userId', 'alice')")
    page.goto(f"{live_server.url}/?conversation={a}")
    _wait_held(page, held)
    change_user(page, "bob")
    _expect_open(page, c, "대화 C")
    held[0].continue_()
    page.wait_for_timeout(500)
    _expect_open(page, c, "대화 C")
    expect(notice(page)).to_be_hidden()
    assert opened == []  # A의 메시지를 어느 사용자로도 읽지 않았다
