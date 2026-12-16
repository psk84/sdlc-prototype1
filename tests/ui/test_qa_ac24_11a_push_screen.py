"""QA 인수 테스트: KAN-54 PR 11a 앱 밖 알림 화면과 서비스 워커.

AC: `AC24-1`·`AC24-4`·`AC24-5`(화면), `AC24-7`.

기준: spec `docs/specs/KAN-54/spec.md` 8.1(칸 배치·선택자), 8.2(상태 표, 위에서 처음 맞는
줄, 요청 중 버튼 잠김, 권한 `denied` 안내), 8.3(켜기 1~7, 실패 갈래, 끄기 1~3, 사용자 바꾸기
W-17·W-2), 8.4(서비스 워커 `push`·`notificationclick`, `aiboNotification`·`aiboOpenUrl`),
8.5(`?conversation=`, 워커 메시지), 8.9(다시 읽는 목록), 8.10(경합 (가)·(라)), 15장 `AC24-*`
화면 행, 18장 W-21·W-22. 기획서 S24 `AC24-1`·`AC24-4`·`AC24-5`·`AC24-7`, 정책서 POL-66과 8장 문구.

선택자와 가짜는 PR #67 "QA에 넘길 것"과 CLAUDE.md 7장 "앱 밖 알림 화면" 줄(`install_fake_push`,
`register_worker`, `live_server_push_off`)만 쓴다. 애플리케이션 코드와 Dev 화면 테스트는 읽지
않았다. 이 세션은 브라우저를 받을 수 없어(playwright 다운로드 막힘) CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import json
import re
from datetime import timedelta

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    USER_ID,
    api,
    api_conversations,
    api_create_conversation,
    api_messages,
    id_dialog,
    messages,
    open_with_stored_id,
    show_view,
)
from tests.ui.kan48_6b_helpers import open_records, seed_reminder, send_due
from tests.ui.push_helpers import (
    FAKE_ENDPOINT,
    fake_push_state,
    install_fake_push,
    register_worker,
    release_permission,
    stored_record,
)
from tests.ui.qa_kan42_helpers import change_user, wait_until
from tests.ui.qa_kan54_11a_helpers import (
    DEFAULT_TITLE,
    DISPATCH_CLICK,
    DISPATCH_PUSH,
    PUSH_STATUS_URL,
    SUBSCRIBE_URL,
    SUBSCRIPTION_URL,
    TEXT_BLOCKED,
    TEXT_ENABLE_FAILED,
    TEXT_INTERNAL_ERROR,
    TEXT_INVALID_REQUEST,
    TEXT_NOT_ALLOWED,
    TEXT_OFF,
    TEXT_ON,
    TEXT_PUSH_GROUP,
    TEXT_SECTION,
    TEXT_TURN_OFF,
    TEXT_TURN_ON,
    TEXT_UNAVAILABLE,
    TEXT_UNSUPPORTED,
    PushRequests,
    api_push_ids,
    api_push_status,
    chat_tab,
    conversation_item,
    current_conversation,
    error_body,
    failing_subscribe,
    key_bytes,
    push_notice,
    push_state,
    push_toggle,
    remember_fake_subscription,
    restore_fake_subscription,
    unavailable_body,
)

pytestmark = pytest.mark.ui

BOB = "bob"
REMINDER_TITLE = "보고서 제출"


# ---- 준비 ----


def open_screen(page: Page, base_url: str, user: str = USER_ID) -> PushRequests:
    """가짜 권한·구독을 이미 깐 page로 화면을 열고 "알림과 기록" 보기로 간다."""
    reqs = PushRequests().attach(page)
    open_with_stored_id(page, base_url, user)
    open_records(page)
    return reqs


def expect_off(page: Page) -> None:
    expect(push_state(page)).to_have_attribute("data-state", "off")
    expect(push_state(page)).to_have_text(TEXT_OFF)
    expect(push_toggle(page)).to_be_visible()
    expect(push_toggle(page)).to_have_text(TEXT_TURN_ON)
    expect(push_toggle(page)).to_be_enabled()


def expect_on(page: Page) -> None:
    expect(push_state(page)).to_have_attribute("data-state", "on")
    expect(push_state(page)).to_have_text(TEXT_ON)
    expect(push_toggle(page)).to_be_visible()
    expect(push_toggle(page)).to_have_text(TEXT_TURN_OFF)
    expect(push_toggle(page)).to_be_enabled()


def turn_on(page: Page) -> None:
    expect_off(page)
    push_toggle(page).click()
    expect_on(page)


def reminder_fires(live_server, title: str = REMINDER_TITLE):
    """알림 시각을 지금 + 2분(분 단위)으로 정하고 그 1초 뒤로 시계를 옮겨 확인 작업을 한 번 돌린다
    (KAN-49 하네스, API로 정한 알림은 가장 최근 대화에 남는다, POL-51)."""
    at = live_server.clock.now().replace(second=0, microsecond=0) + timedelta(minutes=2)
    seed_reminder(live_server, title, at.isoformat())
    live_server.clock.set(at + timedelta(seconds=1))
    return send_due(live_server)


def notice_conversation(base_url: str, title: str = REMINDER_TITLE) -> str:
    """알림 메시지 `알림: {title}`이 남은 대화 id."""
    found = [
        conv["id"]
        for conv in api_conversations(base_url)
        for m in api_messages(base_url, conv["id"])
        if m["role"] == "notice" and title in m["content"]
    ]
    assert len(found) == 1, found
    return found[0]


def two_conversations(live_server) -> tuple[str, str]:
    """A(오래됨)와 B(최근). 각자 질문 하나와 답 하나."""
    ids = []
    for name in ("A", "B"):
        conv = api_create_conversation(live_server.url, f"대화 {name}")
        live_server.fake_llm.queue(f"{name}의 답")
        with api(live_server.url) as c:
            r = c.post(f"/v1/conversations/{conv}/messages", json={"content": f"{name}의 질문"})
        assert r.status_code == 201, r.text
        live_server.clock.advance(minutes=1)
        ids.append(conv)
    return ids[0], ids[1]


def expect_conversation_open(page: Page, conv_id: str, question: str) -> None:
    expect(chat_tab(page)).to_have_attribute("aria-selected", "true")
    expect(current_conversation(page)).to_have_attribute("data-id", conv_id)
    expect(messages(page).first).to_contain_text(question)


# ---- 8.1 배치 ----


def test_ac24_1_notify_section_is_first_in_records_view(page: Page, live_server):
    """8.1: "알림과 기록" 보기 맨 위, `#reminder-section` 앞에 "알림 받기" 칸과 "앱 밖 알림"
    묶음."""
    install_fake_push(page)
    open_screen(page, live_server.url)

    section = page.locator("#notify-section")
    expect(section).to_be_visible()
    expect(section.get_by_role("heading", name=TEXT_SECTION, exact=True)).to_be_visible()
    group = section.get_by_role("group", name=TEXT_PUSH_GROUP, exact=True)
    expect(group).to_be_visible()
    expect(group.get_by_role("heading", name=TEXT_PUSH_GROUP, exact=True)).to_be_visible()
    expect(group.locator("#push-state")).to_have_attribute("role", "status")
    expect(group.locator("#push-notice")).to_have_attribute("role", "alert")
    expect(group.locator("#push-toggle")).to_have_attribute("type", "button")
    order = page.evaluate(
        """() => {
            const view = document.querySelector("#view-records");
            const first = view.querySelector("section");
            const notify = document.querySelector("#notify-section");
            const reminder = document.querySelector("#reminder-section");
            return {
              first: first && first.id,
              before: !!(notify.compareDocumentPosition(reminder)
                         & Node.DOCUMENT_POSITION_FOLLOWING),
            };
        }"""
    )
    assert order == {"first": "notify-section", "before": True}


# ---- AC24-1 켜기 ----


def test_ac24_1_opening_screen_and_reading_state_never_asks_permission(page: Page, live_server):
    """`AC24-1` "누르기 전에는 권한을 묻지 않는다"(8.3-2): 화면 열기, 보기 바꾸기, 다시 열기, 상태
    다시 읽기(사용자 바꾸기) 어디서도 묻지 않고 등록하지 않는다."""
    install_fake_push(page)
    reqs = open_screen(page, live_server.url)
    expect_off(page)
    expect(push_notice(page)).to_be_hidden()

    show_view(page, "대화")
    open_records(page)
    page.reload()
    open_records(page)
    expect_off(page)
    change_user(page, BOB)
    open_records(page)  # ID 바꾸기 뒤 화면은 대화 보기로 돌아간다
    expect_off(page)

    state = fake_push_state(page)
    assert state["asks"] == 0, state
    assert state["subscribes"] == 0, state
    assert reqs.posts == [] and reqs.deletes == []
    assert len(reqs.status_reads) >= 1
    assert api_push_ids(live_server.url, USER_ID) == []
    assert api_push_ids(live_server.url, BOB) == []


def test_ac24_1_turn_on_asks_once_registers_and_shows_on(page: Page, live_server):
    """`AC24-1`: 켜기 → 권한 1번 → 서버 공개 키로 구독 → `POST`(몸통 `sub.toJSON()`) → 로컬 기록 →
    `GET v1/push` 다시 읽어 `on`(8.3 1~7, 8.9). 그 브라우저가 등록돼 리마인더 푸시를 받는다."""
    install_fake_push(page)
    reqs = open_screen(page, live_server.url)
    expect_off(page)
    reads_before = len(reqs.status_reads)

    push_toggle(page).click()
    expect_on(page)

    state = fake_push_state(page)
    assert state["asks"] == 1, state
    assert state["subscribes"] == 1, state
    assert state["key"] == key_bytes(live_server.fake_push.public_key)  # 8.3-5
    assert len(reqs.posts) == 1
    post = reqs.posts[0]
    assert post.user == USER_ID
    assert post.body["endpoint"] == FAKE_ENDPOINT
    assert set(post.body["keys"]) >= {"p256dh", "auth"}
    assert len(reqs.status_reads) > reads_before  # 8.9 켜기 성공 → GET v1/push

    ids = api_push_ids(live_server.url, USER_ID)
    assert len(ids) == 1
    assert stored_record(page) == {"userId": USER_ID, "id": ids[0]}
    expect(push_notice(page)).to_be_hidden()

    # 등록된 브라우저로 리마인더 푸시가 간다 (POL-66 "켜면 그 브라우저로").
    reminder_fires(live_server)
    assert [s.endpoint for s in live_server.fake_push.sent] == [FAKE_ENDPOINT]


def test_ac24_1_denied_permission_does_not_register(page: Page, live_server):
    """`AC24-1` "권한을 거부하면 등록하지 않고 안내가 보인다"(8.3-3)."""
    install_fake_push(page, answer="denied")
    reqs = open_screen(page, live_server.url)
    expect_off(page)

    push_toggle(page).click()

    expect(push_notice(page)).to_be_visible()
    expect(push_notice(page)).to_have_text(TEXT_NOT_ALLOWED)
    expect_off(page)
    state = fake_push_state(page)
    assert state["asks"] == 1, state
    assert state["subscribes"] == 0, state
    assert reqs.posts == []
    assert stored_record(page) is None
    assert api_push_ids(live_server.url, USER_ID) == []


def test_ac24_1_dismissed_permission_prompt_does_not_register(page: Page, live_server):
    """8.3-3 `perm !== "granted"`: 질문을 닫아 `default`가 와도 등록하지 않는다."""
    install_fake_push(page, answer="default")
    reqs = open_screen(page, live_server.url)
    push_toggle(page).click()

    expect(push_notice(page)).to_have_text(TEXT_NOT_ALLOWED)
    expect_off(page)
    assert fake_push_state(page)["subscribes"] == 0
    assert reqs.posts == []
    assert api_push_ids(live_server.url, USER_ID) == []


def test_ac24_1_blocked_permission_shows_settings_notice_without_asking(page: Page, live_server):
    """8.2: 권한이 이미 `denied`면 `off`이고 막힘 안내. 열 때 묻지 않는다."""
    install_fake_push(page, permission="denied", answer="denied")
    reqs = open_screen(page, live_server.url)

    expect_off(page)
    expect(push_notice(page)).to_be_visible()
    expect(push_notice(page)).to_have_text(TEXT_BLOCKED)
    assert fake_push_state(page)["asks"] == 0
    assert reqs.posts == []


def test_ac24_1_toggle_is_locked_while_asking(page: Page, live_server):
    """8.2 "요청 중에는 `#push-toggle.disabled = true`", 8.3-1. 끝나면 다시 쓸 수 있다."""
    install_fake_push(page, hold=True)
    reqs = open_screen(page, live_server.url)
    push_toggle(page).click()

    wait_until(lambda: fake_push_state(page)["asks"] == 1, page, what="권한 질문")
    expect(push_toggle(page)).to_be_disabled()
    expect(push_toggle(page)).not_to_have_attribute("aria-busy", "true")
    assert reqs.posts == []

    release_permission(page)
    expect_on(page)
    assert len(reqs.posts) == 1


def test_ac24_1_stale_browser_subscription_is_replaced(page: Page, live_server):
    """8.3-5: 브라우저 구독의 서버 키가 지금 공개 키와 다르면 풀고 새로 구독한다."""
    install_fake_push(page, stale=True)
    reqs = open_screen(page, live_server.url)
    turn_on(page)

    state = fake_push_state(page)
    assert state["unsubscribes"] == 1, state
    assert state["subscribes"] == 1, state
    assert state["key"] == key_bytes(live_server.fake_push.public_key)
    assert len(reqs.posts) == 1


def test_ac24_1_subscription_error_shows_notice_and_does_not_register(page: Page, live_server):
    """8.3 실패: 4·5(워커 등록·구독)에서 예외 → 켜지 못함 안내, 등록 없음."""
    install_fake_push(page)
    failing_subscribe(page)
    reqs = open_screen(page, live_server.url)
    push_toggle(page).click()

    expect(push_notice(page)).to_have_text(TEXT_ENABLE_FAILED)
    expect_off(page)
    assert reqs.posts == []
    assert stored_record(page) is None
    assert api_push_ids(live_server.url, USER_ID) == []


@pytest.mark.parametrize(
    ("status", "code", "text"),
    [(500, "INTERNAL_ERROR", TEXT_INTERNAL_ERROR), (400, "INVALID_REQUEST", TEXT_INVALID_REQUEST)],
)
def test_ac24_1_register_error_keeps_off_and_reuses_browser_subscription(
    page: Page, live_server, status, code, text
):
    """8.3 실패 6: 409 밖 오류 → `messageFor(code)`, `off`. 브라우저 구독은 남겨 다음 켜기에서
    다시 쓴다."""
    install_fake_push(page)
    reqs = open_screen(page, live_server.url)
    failed = {"n": 0}

    def fail_once(route: Route) -> None:
        if route.request.method == "POST" and failed["n"] == 0:
            failed["n"] += 1
            route.fulfill(status=status, json=error_body(code))
        else:
            route.continue_()

    page.route(SUBSCRIBE_URL, fail_once)
    push_toggle(page).click()

    expect(push_notice(page)).to_have_text(text)
    expect_off(page)
    assert stored_record(page) is None
    assert fake_push_state(page)["has_sub"] is True

    push_toggle(page).click()
    expect_on(page)
    expect(push_notice(page)).to_be_hidden()
    state = fake_push_state(page)
    assert state["subscribes"] == 1, state  # 남긴 구독을 다시 씀
    assert len(reqs.posts) == 2
    assert len(api_push_ids(live_server.url, USER_ID)) == 1


def test_ac24_1_on_state_survives_reload_and_needs_server_registration(page: Page, live_server):
    """8.2 `on` 조건(권한 `granted`, 구독 있음, 로컬 기록 사용자 = 지금 사용자, 그 id가 응답에
    있음). 다시 열어도 묻지 않고 `on`. 서버 등록이 없어지면(다른 곳에서 지움) 다시 열 때 `off`."""
    install_fake_push(page)
    restore_fake_subscription(page)
    open_screen(page, live_server.url)
    turn_on(page)
    remember_fake_subscription(page)
    sid = stored_record(page)["id"]

    page.reload()
    open_records(page)
    expect_on(page)
    assert fake_push_state(page)["asks"] == 0

    with api(live_server.url) as c:
        assert c.delete(f"/v1/push/subscriptions/{sid}").status_code == 204
    page.reload()
    open_records(page)
    expect_off(page)
    assert fake_push_state(page)["asks"] == 0


# ---- AC24-4 끄기 ----


def test_ac24_4_turn_off_deletes_registration_and_no_more_push(page: Page, live_server):
    """`AC24-4`: 끄기 → `DELETE {로컬 id}` → 구독 풀기 → 로컬 기록 지움 → 다시 읽어 `off`(8.3 끄기,
    8.9). 그 뒤 리마인더는 대화 안 알림으로만 오고 그 브라우저로 푸시가 가지 않는다."""
    install_fake_push(page)
    reqs = open_screen(page, live_server.url)
    turn_on(page)
    sid = stored_record(page)["id"]
    reads_before = len(reqs.status_reads)

    push_toggle(page).click()
    expect_off(page)

    assert [(d.path, d.user) for d in reqs.deletes] == [(f"/v1/push/subscriptions/{sid}", USER_ID)]
    assert fake_push_state(page)["unsubscribes"] == 1
    assert fake_push_state(page)["has_sub"] is False
    assert stored_record(page) is None
    assert len(reqs.status_reads) > reads_before
    assert api_push_ids(live_server.url, USER_ID) == []
    expect(push_notice(page)).to_be_hidden()

    reminder_fires(live_server)
    assert live_server.fake_push.sent == []
    notice_conversation(live_server.url)  # 대화 안 알림은 남는다


def test_ac24_4_turn_off_404_counts_as_success(page: Page, live_server):
    """8.3 끄기 1: 404(이미 만료·밀려남)도 성공으로 본다."""
    install_fake_push(page)
    open_screen(page, live_server.url)
    turn_on(page)
    page.route(
        SUBSCRIPTION_URL,
        lambda route: route.fulfill(status=404, json=error_body("PUSH_SUBSCRIPTION_NOT_FOUND")),
    )

    push_toggle(page).click()

    expect_off(page)
    expect(push_notice(page)).to_be_hidden()
    assert fake_push_state(page)["unsubscribes"] == 1
    assert stored_record(page) is None


def test_ac24_4_turn_off_server_error_stays_on(page: Page, live_server):
    """8.3 끄기: 404 밖 실패 → `messageFor(code)`, 상태 `on` 그대로(등록·구독·로컬 기록 남음)."""
    install_fake_push(page)
    open_screen(page, live_server.url)
    turn_on(page)
    record = stored_record(page)
    page.route(
        SUBSCRIPTION_URL,
        lambda route: route.fulfill(status=500, json=error_body("INTERNAL_ERROR")),
    )

    push_toggle(page).click()

    expect(push_notice(page)).to_have_text(TEXT_INTERNAL_ERROR)
    expect_on(page)
    assert stored_record(page) == record
    assert fake_push_state(page)["has_sub"] is True
    assert api_push_ids(live_server.url, USER_ID) == [record["id"]]


def test_ac24_4_other_user_cannot_see_or_remove_registration(page: Page, live_server):
    """`AC24-4` "다른 사용자의 등록은 보거나 지울 수 없다", W-17: ID 바꾸기는 지우지 않고, 새 사용자
    화면은 `off`. 다시 alice로 오면 `on`."""
    install_fake_push(page)
    reqs = open_screen(page, live_server.url)
    turn_on(page)
    sid = stored_record(page)["id"]

    change_user(page, BOB)
    open_records(page)
    expect_off(page)
    assert reqs.deletes == []
    assert api_push_ids(live_server.url, USER_ID) == [sid]
    assert api_push_status(live_server.url, BOB)["subscriptions"] == []
    with api(live_server.url, BOB) as c:
        r = c.delete(f"/v1/push/subscriptions/{sid}")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "PUSH_SUBSCRIPTION_NOT_FOUND"

    change_user(page, USER_ID)
    open_records(page)
    expect_on(page)
    assert api_push_ids(live_server.url, USER_ID) == [sid]


def test_ac24_4_new_user_turning_on_takes_over_the_browser(page: Page, live_server):
    """8.3 마지막 문단, W-2: 새 사용자가 같은 브라우저에서 켜면 주소가 새 사용자에게 옮겨지고,
    이전 사용자의 화면은 `off`다. 알림은 새 사용자의 것만 그 브라우저로 간다."""
    install_fake_push(page)
    open_screen(page, live_server.url)
    turn_on(page)

    change_user(page, BOB)
    open_records(page)
    turn_on(page)
    bob_ids = api_push_ids(live_server.url, BOB)
    assert len(bob_ids) == 1
    assert stored_record(page) == {"userId": BOB, "id": bob_ids[0]}
    assert api_push_ids(live_server.url, USER_ID) == []

    change_user(page, USER_ID)
    open_records(page)
    expect_off(page)

    reminder_fires(live_server)  # alice의 알림
    assert live_server.fake_push.sent == []


# ---- AC24-5 키 없음 ----


def test_ac24_5_server_without_keys_shows_notice_instead_of_toggle(
    page: Page, live_server_push_off
):
    """`AC24-5`: 키 없는 서버 → `unavailable` 안내, 켜기 숨김, 권한 묻지 않음. 리마인더는 대화 안
    알림으로만 온다."""
    server = live_server_push_off
    api_create_conversation(server.url, "알림 받을 대화")
    install_fake_push(page)
    reqs = open_screen(page, server.url)

    expect(push_state(page)).to_have_attribute("data-state", "unavailable")
    expect(push_state(page)).to_have_text(TEXT_UNAVAILABLE)
    expect(push_state(page)).to_be_visible()
    expect(push_toggle(page)).to_be_hidden()
    page.reload()
    open_records(page)
    expect(push_state(page)).to_have_attribute("data-state", "unavailable")
    expect(push_toggle(page)).to_be_hidden()

    state = fake_push_state(page)
    assert state["asks"] == 0 and state["subscribes"] == 0, state
    assert reqs.posts == []

    reminder_fires(server)
    assert server.fake_push.sent == []
    conv = notice_conversation(server.url)
    page.reload()
    show_view(page, "대화")
    conversation_item(page, conv).click()
    expect(messages(page).filter(has_text=REMINDER_TITLE)).to_have_count(1)


def test_ac24_5_unavailable_wins_over_leftover_browser_record(page: Page, live_server_push_off):
    """8.2 "처음 맞는 줄": 권한 허용, 브라우저 구독, 이 사용자의 로컬 기록이 남아 있어도 서버에
    키가 없으면 `unavailable`."""
    server = live_server_push_off
    page.add_init_script(
        "localStorage.setItem('qa.fakePushSub', JSON.stringify(new Array(65).fill(4)));"
        f"localStorage.setItem('aibo.push', JSON.stringify({{userId: '{USER_ID}', id: 'left'}}));"
    )
    install_fake_push(page, permission="granted")
    restore_fake_subscription(page)
    open_screen(page, server.url)

    expect(push_state(page)).to_have_attribute("data-state", "unavailable")
    expect(push_state(page)).to_have_text(TEXT_UNAVAILABLE)
    expect(push_toggle(page)).to_be_hidden()
    assert fake_push_state(page)["asks"] == 0


def test_ac24_5_keys_gone_while_turning_on_shows_unavailable(page: Page, live_server):
    """8.3 실패 6 + 8.9: 등록이 409 `PUSH_UNAVAILABLE`이면 `GET v1/push`를 다시 읽어
    `unavailable`."""
    install_fake_push(page)
    reqs = open_screen(page, live_server.url)
    gone = {"keys": False}

    def on_status(route: Route) -> None:
        if gone["keys"]:
            route.fulfill(status=200, json=unavailable_body())
        else:
            route.continue_()

    def on_subscribe(route: Route) -> None:
        gone["keys"] = True
        route.fulfill(status=409, json=error_body("PUSH_UNAVAILABLE"))

    page.route(PUSH_STATUS_URL, on_status)
    page.route(SUBSCRIBE_URL, on_subscribe)
    reads_before = len(reqs.status_reads)
    push_toggle(page).click()

    expect(push_state(page)).to_have_attribute("data-state", "unavailable")
    expect(push_state(page)).to_have_text(TEXT_UNAVAILABLE)
    expect(push_toggle(page)).to_be_hidden()
    assert len(reqs.status_reads) > reads_before
    assert stored_record(page) is None


def test_ac24_5_unsupported_browser_says_so(page: Page, live_server):
    """8.2 `unsupported`: `PushManager`가 없는 브라우저 → 안내, 켜기 숨김, 권한 묻지 않음."""
    page.add_init_script(
        """(() => {
             window.__asks = 0;
             Notification.requestPermission = async () => { window.__asks += 1; return "default"; };
             delete window.PushManager;
           })();"""
    )
    reqs = open_screen(page, live_server.url)

    expect(push_state(page)).to_have_attribute("data-state", "unsupported")
    expect(push_state(page)).to_have_text(TEXT_UNSUPPORTED)
    expect(push_toggle(page)).to_be_hidden()
    assert page.evaluate("() => window.__asks") == 0
    assert reqs.posts == []


def test_ac24_5_loading_state_hides_toggle_until_first_read(page: Page, live_server):
    """8.2 `loading`: 첫 `GET v1/push` 응답 전에는 상태 글자를 비우고 버튼을 숨긴다."""
    install_fake_push(page)
    held: list[Route] = []
    hold = {"on": True}

    def maybe_hold(route: Route) -> None:
        if hold["on"]:
            held.append(route)
        else:
            route.continue_()

    page.route(PUSH_STATUS_URL, maybe_hold)
    open_screen(page, live_server.url)

    wait_until(lambda: len(held) >= 1, page, what="첫 GET v1/push")
    expect(push_state(page)).to_have_attribute("data-state", "loading")
    expect(push_state(page)).to_have_text("")
    expect(push_toggle(page)).to_be_hidden()
    assert fake_push_state(page)["asks"] == 0

    hold["on"] = False
    for route in held:
        route.continue_()
    expect_off(page)


# ---- 8.10 경합 ----


def test_ac24_1_late_push_read_of_previous_user_is_not_drawn(page: Page, live_server):
    """8.10 (가): alice의 `GET v1/push`가 늦게 와도 bob으로 바꾼 뒤에는 그리지 않는다. 늦은 응답은
    `available: false`로 바꿔 보내 잘못 그리면 `unavailable`이 보이게 한다."""
    install_fake_push(page)
    held: list[Route] = []

    def hold_alice(route: Route) -> None:
        if route.request.headers.get("x-user-id") == USER_ID and not held:
            held.append(route)
        else:
            route.continue_()

    page.route(PUSH_STATUS_URL, hold_alice)
    open_screen(page, live_server.url)
    wait_until(lambda: len(held) == 1, page, what="alice의 GET v1/push")

    change_user(page, BOB)
    open_records(page)
    expect_off(page)

    held[0].fulfill(status=200, json=unavailable_body())
    page.wait_for_timeout(500)
    expect_off(page)


def test_ac24_1_user_switch_during_permission_question_does_not_register(page: Page, live_server):
    """8.10 (라): 권한 질문 도중 사용자를 바꾸면 그 켜기는 POST하지 않고 끝난다."""
    install_fake_push(page, hold=True)
    reqs = open_screen(page, live_server.url)
    push_toggle(page).click()
    wait_until(lambda: fake_push_state(page)["asks"] == 1, page, what="권한 질문")

    change_user(page, BOB)
    open_records(page)
    release_permission(page)
    page.wait_for_timeout(500)

    expect(push_state(page)).to_have_attribute("data-state", "off")
    assert reqs.posts == []
    assert stored_record(page) is None
    assert api_push_ids(live_server.url, USER_ID) == []
    assert api_push_ids(live_server.url, BOB) == []


def test_ac24_1_user_switch_after_post_does_not_draw_or_record(page: Page, live_server):
    """8.10 (라): POST 뒤에 사용자가 바뀌었으면 결과를 그리지 않고 로컬 기록도 쓰지 않는다(서버
    등록은 이전 사용자에게 남음)."""
    install_fake_push(page)
    reqs = open_screen(page, live_server.url)
    held: list[Route] = []
    page.route(SUBSCRIBE_URL, lambda route: held.append(route))
    push_toggle(page).click()
    wait_until(lambda: len(held) == 1, page, what="POST v1/push/subscriptions")

    change_user(page, BOB)
    open_records(page)
    expect_off(page)
    held[0].continue_()
    wait_until(lambda: len(api_push_ids(live_server.url, USER_ID)) == 1, page, what="alice 등록")
    page.wait_for_timeout(500)

    expect_off(page)
    assert stored_record(page) is None
    assert [p.user for p in reqs.posts] == [USER_ID]
    assert api_push_ids(live_server.url, BOB) == []


# ---- AC24-7 알림을 눌러 대화로 ----


def test_ac24_7_push_event_shows_notification_for_that_conversation(page: Page, live_server):
    """`AC24-7` "받은 푸시 알림"(8.4 `push`): 리마인더가 보낸 실제 페이로드로 `push` 이벤트를 보내면
    `showNotification(title, {body, tag, data: {conversation_id}})`를 `waitUntil`로 부른다."""
    two_conversations(live_server)
    install_fake_push(page)
    open_screen(page, live_server.url)
    turn_on(page)
    reminder_fires(live_server)
    payload = live_server.fake_push.payloads()[0]
    conv = notice_conversation(live_server.url)
    assert payload["conversation_id"] == conv

    worker = register_worker(page)
    result = worker.evaluate(DISPATCH_PUSH, json.dumps(payload, ensure_ascii=False))

    assert result["waited"] >= 1
    assert result["shown"] == [
        {
            "title": payload["title"],
            "options": {
                "body": REMINDER_TITLE,
                "tag": payload["tag"],
                "data": {"conversation_id": conv},
            },
        }
    ]
    pure = worker.evaluate(
        "(p) => { const n = aiboNotification(p); return [n.title, n.options.body, n.options.tag,"
        " n.options.data]; }",
        payload,
    )
    assert pure == [payload["title"], REMINDER_TITLE, payload["tag"], {"conversation_id": conv}]


@pytest.mark.parametrize("text", [None, "not json", '{"title": "제목만"}'])
def test_ac24_7_push_without_usable_payload_still_shows_default_notice(
    page: Page, live_server, text
):
    """8.4: 페이로드가 없거나 JSON이 아니거나 칸이 없어도 알림을 하나 보인다(`userVisibleOnly`).
    기본은 `{title: "AI 비서 알림", options: {body: "", data: {}}}`."""
    install_fake_push(page)
    open_screen(page, live_server.url)
    worker = register_worker(page)

    result = worker.evaluate(DISPATCH_PUSH, text)

    assert len(result["shown"]) == 1, result
    shown = result["shown"][0]
    assert shown["title"] == DEFAULT_TITLE
    assert shown["options"].get("body") == ""
    assert shown["options"].get("data") == {}


def test_ac24_7_clicking_notification_opens_its_conversation_in_open_screen(
    page: Page, live_server
):
    """`AC24-7`: 화면이 열려 있으면(다른 대화, "알림과 기록" 보기) 알림을 누르면 그 창에서 대화
    보기로 바뀌고 알림의 대화가 열린다(8.4 `notificationclick` → `postMessage`, 8.5). 알림은
    닫힌다."""
    a, b = two_conversations(live_server)
    install_fake_push(page)
    open_screen(page, live_server.url)
    turn_on(page)
    reminder_fires(live_server)
    target = live_server.fake_push.payloads()[0]["conversation_id"]
    other = a if target != a else b
    show_view(page, "대화")
    conversation_item(page, other).click()
    expect(current_conversation(page)).to_have_attribute("data-id", other)
    open_records(page)

    worker = register_worker(page)
    log = worker.evaluate(DISPATCH_CLICK, [target, False])

    assert log["closed"] == 1, log
    assert log["waited"] >= 1, log
    assert log["opened"] == [], log  # 열린 창이 있으면 새 창을 열지 않는다 (W-21)
    expect(chat_tab(page)).to_have_attribute("aria-selected", "true")
    expect(current_conversation(page)).to_have_attribute("data-id", target)
    expect(messages(page).filter(has_text=REMINDER_TITLE)).to_have_count(1)
    assert page.url.rstrip("/") == live_server.url


def test_ac24_7_clicking_notification_without_open_screen_opens_that_address(
    page: Page, live_server
):
    """`AC24-7`, W-21: 열린 창이 없으면 `clients.openWindow(<서버>/?conversation=<id>)`. 그 주소를
    열면 그 대화가 열리고 주소의 질의는 지워진다(8.5)."""
    a, b = two_conversations(live_server)
    install_fake_push(page)
    open_screen(page, live_server.url)
    worker = register_worker(page)

    log = worker.evaluate(DISPATCH_CLICK, [a, True])

    assert log["closed"] == 1, log
    assert log["opened"] == [f"{live_server.url}/?conversation={a}"], log

    page.goto(log["opened"][0])
    expect_conversation_open(page, a, "A의 질문")
    expect(page).to_have_url(f"{live_server.url}/")


def test_ac24_7_worker_open_url_is_screen_address(page: Page, live_server):
    """8.4 `aiboOpenUrl(scope, id)`: 범위 `…/static/`의 위 주소 +
    `?conversation=<encodeURIComponent>`. 경로 접두사 아래에서도 맞고, id가 없으면 질의 없이
    화면 주소."""
    install_fake_push(page)
    open_screen(page, live_server.url)
    worker = register_worker(page)

    def open_url(scope: str | None, cid) -> str:
        return worker.evaluate(
            "([s, c]) => String(aiboOpenUrl(s ?? self.registration.scope, c))", [scope, cid]
        )

    assert worker.evaluate("self.registration.scope") == f"{live_server.url}/static/"
    assert open_url(None, "A") == f"{live_server.url}/?conversation=A"
    assert open_url("https://h/assistant/static/", "c-1") == "https://h/assistant/?conversation=c-1"
    assert open_url(None, "a b/c?&=") == f"{live_server.url}/?conversation=a%20b%2Fc%3F%26%3D"
    assert open_url(None, None) == f"{live_server.url}/"


def test_ac24_7_address_opens_conversation_beyond_first_page(page: Page, live_server):
    """8.5: `/?conversation=A`로 열면 첫 대화(최근) 대신 A가 열린다. A가 대화 목록 첫 쪽(20개)에
    없어도 연다. 주소의 질의는 지운다."""
    target = api_create_conversation(live_server.url, "오래된 대화")
    live_server.fake_llm.queue("오래된 답")
    with api(live_server.url) as c:
        r = c.post(f"/v1/conversations/{target}/messages", json={"content": "오래된 질문"})
    assert r.status_code == 201, r.text
    for i in range(21):
        live_server.clock.advance(minutes=1)
        api_create_conversation(live_server.url, f"최근 대화 {i:02d}")

    page.add_init_script(f"localStorage.setItem('aibo.userId', '{USER_ID}')")
    page.goto(f"{live_server.url}/?conversation={target}")

    expect(messages(page).first).to_contain_text("오래된 질문")
    expect(messages(page)).to_have_count(2)
    expect(page).to_have_url(f"{live_server.url}/")
    expect(chat_tab(page)).to_have_attribute("aria-selected", "true")


@pytest.mark.parametrize("whose", ["missing", "bob"])
def test_ac24_7_unknown_or_other_users_conversation_falls_back_to_first(
    page: Page, live_server, whose
):
    """W-22: 없는 대화나 다른 사용자의 대화면 첫 대화(최근)로 간다. 다른 사용자의 대화 내용은
    보이지 않는다."""
    a, b = two_conversations(live_server)
    if whose == "bob":
        with api(live_server.url, BOB) as c:
            r = c.post("/v1/conversations", json={"title": "bob의 대화"})
        assert r.status_code == 201, r.text
        cid = r.json()["id"]
    else:
        cid = "00000000-0000-4000-8000-000000000000"

    page.add_init_script(f"localStorage.setItem('aibo.userId', '{USER_ID}')")
    page.goto(f"{live_server.url}/?conversation={cid}")

    expect_conversation_open(page, b, "B의 질문")
    expect(page).to_have_url(f"{live_server.url}/")
    expect(page.get_by_text("bob의 대화")).to_have_count(0)


def test_ac24_7_worker_message_is_ignored_before_user_id(page: Page, live_server):
    """8.5: 사용자 ID가 없으면(대화 상자) 워커 메시지를 무시한다."""
    a, _ = two_conversations(live_server)
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()
    worker = register_worker(page)

    worker.evaluate(DISPATCH_CLICK, [a, False])
    page.wait_for_timeout(500)

    expect(id_dialog(page)).to_be_visible()
    expect(messages(page)).to_have_count(0)
    assert re.fullmatch(rf"{re.escape(live_server.url)}/?", page.url)
