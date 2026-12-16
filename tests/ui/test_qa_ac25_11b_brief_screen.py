"""QA 인수 테스트: KAN-54 PR 11b 아침 브리핑 설정 칸과 이용 안내 두 줄.

AC: `AC25-5`(화면). 기획서 S25 `AC25-5` "사용자가 시각을 07:30으로 바꿈, When 07:30이 지나면, Then
그때 보낸다. 다른 사용자의 설정은 보거나 바꿀 수 없다."

기준: spec `docs/specs/KAN-54/spec.md` 8.1(배치·선택자, 시각 13개), 8.6(서버 값으로만 그림, 저장 중
잠김, 실패 안내와 입력 그대로, 앱 밖 알림 안내 덧붙임), 8.8(이용 안내 두 줄과 숫자 5), 8.9(저장은
다시 읽지 않음, 사용자 바꾸기는 `GET v1/morning-brief`), 8.10 (가)·(다), 15장 `AC25-5` 화면 행.
정책서 POL-67, 8장 문구.

선택자는 PR #69 "QA용 선택자"와 spec 8.1의 id·역할·이름만 쓴다. 애플리케이션 코드와 Dev 화면
테스트는 읽지 않았다. 이 세션은 브라우저를 받을 수 없어 CI `ui` 작업으로 판정한다.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Page, expect

from tests.push_keys import subscription_body
from tests.ui.ac6_helpers import (
    USER_ID,
    api,
    api_create_conversation,
    api_messages,
    open_with_stored_id,
)
from tests.ui.kan48_6b_helpers import open_records
from tests.ui.push_helpers import install_fake_push
from tests.ui.qa_kan42_helpers import change_user, guide_dialog, wait_until
from tests.ui.qa_kan54_11b_helpers import (
    BRIEF_TIMES,
    BRIEF_URL,
    GUIDE_AI_HEADING,
    GUIDE_BRIEF_LINE,
    GUIDE_DATA_HEADING,
    GUIDE_PUSH_LINE,
    TEXT_BRIEF_ENABLED,
    TEXT_BRIEF_GROUP,
    TEXT_BRIEF_OFF,
    TEXT_BRIEF_TIME,
    TEXT_INTERNAL_ERROR,
    TEXT_INVALID_REQUEST,
    TEXT_SAVE,
    BriefRequests,
    Held,
    api_brief,
    api_put_brief,
    brief_enabled,
    brief_group,
    brief_notice,
    brief_on_text,
    brief_on_with_hint,
    brief_save,
    brief_state,
    brief_time,
    json_error,
)

pytestmark = pytest.mark.ui

BOB = "bob"


# ---- 준비 ----


def open_brief(page: Page, base_url: str, user: str = USER_ID, *, fake_push: bool = True):
    """가짜 권한·구독(앱 밖 알림 `off`)을 깔고 화면을 연 뒤 "알림과 기록" 보기로 간다."""
    if fake_push:
        install_fake_push(page)
    reqs = BriefRequests().attach(page)
    open_with_stored_id(page, base_url, user)
    open_records(page)
    return reqs


def expect_drawn(page: Page, enabled: bool, time: str) -> None:
    """서버 값 (enabled, time)이 입력과 상태 글자에 그려졌다 (8.6 첫 줄)."""
    if enabled:
        expect(brief_enabled(page)).to_be_checked()
        expect(brief_state(page)).to_contain_text(brief_on_text(time))
    else:
        expect(brief_enabled(page)).not_to_be_checked()
        expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    expect(brief_time(page)).to_have_value(time)


def choose(page: Page, enabled: bool, time: str) -> None:
    brief_enabled(page).set_checked(enabled)
    brief_time(page).select_option(time)


# ---- 8.1 배치 ----


def test_ac25_5_brief_group_follows_push_group_in_notify_section(page: Page, live_server):
    """8.1: "알림 받기" 칸 안 `.notify-push` 다음에 `group` "아침 브리핑"(같은 이름 제목), 받기
    체크 상자, 라벨 "시각" 선택(13개, `value` = 글자), 버튼 "저장", 상태(`status`)·안내(`alert`)."""
    open_brief(page, live_server.url)

    group = brief_group(page)
    expect(group).to_be_visible()
    expect(group.get_by_role("heading", name=TEXT_BRIEF_GROUP, exact=True)).to_be_visible()
    expect(group.get_by_role("checkbox", name=TEXT_BRIEF_ENABLED, exact=True)).to_have_id(
        "brief-enabled"
    )
    expect(group.get_by_label(TEXT_BRIEF_TIME, exact=True)).to_have_id("brief-time")
    save = group.get_by_role("button", name=TEXT_SAVE, exact=True)
    expect(save).to_have_id("brief-save")
    expect(save).to_have_attribute("type", "button")
    expect(group.locator("#brief-state")).to_have_attribute("role", "status")
    expect(group.locator("#brief-notice")).to_have_attribute("role", "alert")
    expect(brief_notice(page)).to_be_hidden()

    options = brief_time(page).locator("option")
    expect(options).to_have_count(13)
    got = options.evaluate_all("(os) => os.map((o) => [o.value, o.textContent.trim()])")
    assert got == [[t, t] for t in BRIEF_TIMES]
    assert BRIEF_TIMES[0] == "05:00" and BRIEF_TIMES[-1] == "11:00"

    order = page.evaluate(
        """() => {
            const section = document.querySelector("#notify-section");
            const push = section.querySelector(".notify-push");
            const brief = section.querySelector(".notify-brief");
            const reminder = document.querySelector("#reminder-section");
            const after = (a, b) => !!(a.compareDocumentPosition(b)
                                      & Node.DOCUMENT_POSITION_FOLLOWING);
            return {
              inSection: !!brief && section.contains(brief),
              afterPush: !!push && !!brief && after(push, brief),
              beforeReminder: !!brief && after(brief, reminder),
              isGroup: !!brief && brief.getAttribute("role") === "group",
            };
        }"""
    )
    assert order == {"inSection": True, "afterPush": True, "beforeReminder": True, "isGroup": True}


# ---- AC25-5 화면 행 ----


def test_ac25_5_default_setting_is_drawn_from_server(page: Page, live_server):
    """8.6·POL-67: 설정이 없는 사용자는 서버 기본값(꺼짐, 08:00)이 그려진다."""
    reqs = open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")
    assert [c.user for c in reqs.gets] == [USER_ID]
    assert reqs.puts == []


def test_ac25_5_check_choose_0730_and_save_then_reload_keeps_it(page: Page, live_server):
    """15장 `AC25-5` 화면 행: 체크, 07:30 고름, 저장 → PUT 몸통
    `{"enabled": true, "time": "07:30"}`, `#brief-state` "매일 07:30에…". 서버에 저장되고 다시
    열어도 같은 값."""
    reqs = open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")

    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_contain_text(brief_on_text("07:30"))

    assert len(reqs.puts) == 1
    assert reqs.puts[0].user == USER_ID
    assert reqs.puts[0].body == {"enabled": True, "time": "07:30"}
    assert api_brief(live_server.url, USER_ID) == {"enabled": True, "time": "07:30"}
    expect(brief_notice(page)).to_be_hidden()

    page.reload()
    open_records(page)
    expect_drawn(page, True, "07:30")


def test_ac25_5_brief_saved_on_screen_is_sent_after_0730(page: Page, live_server):
    """`AC25-5` Then "07:30이 지나면 그때 보낸다": 화면에서 12-13 06:00(KST)에 07:30으로 켜고
    저장하면 07:29:59에는 보내지 않고 07:30:05에 가장 최근 대화로 알림 하나를 보낸다."""
    conv = api_create_conversation(live_server.url, "브리핑 받을 대화")
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        container.todo_service.add(uow, USER_ID, "보고서 쓰기", None)
        uow.commit()
    live_server.clock.set(datetime(2026, 12, 12, 21, 0, tzinfo=UTC))  # 12-13 06:00 KST

    open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")
    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_contain_text(brief_on_text("07:30"))

    live_server.clock.set(datetime(2026, 12, 12, 22, 29, 59, tzinfo=UTC))
    assert container.morning_briefs.run_due().sent == 0
    assert [m for m in api_messages(live_server.url, conv) if m["role"] == "notice"] == []

    live_server.clock.set(datetime(2026, 12, 12, 22, 30, 5, tzinfo=UTC))
    assert container.morning_briefs.run_due().sent == 1
    notices = [m for m in api_messages(live_server.url, conv) if m["role"] == "notice"]
    assert len(notices) == 1
    assert notices[0]["ai_generated"] is False


def test_ac25_5_turning_off_saves_false_and_shows_off(page: Page, live_server):
    """8.6: 켜 둔 설정을 끄고 저장하면 PUT `enabled: false`(시각 그대로), "꺼져 있어요."(안내
    덧붙임 없음)."""
    api_put_brief(live_server.url, USER_ID, {"enabled": True, "time": "07:30"})
    reqs = open_brief(page, live_server.url)
    expect_drawn(page, True, "07:30")

    brief_enabled(page).uncheck()
    brief_save(page).click()
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    assert reqs.puts[-1].body == {"enabled": False, "time": "07:30"}
    assert api_brief(live_server.url, USER_ID) == {"enabled": False, "time": "07:30"}


def test_ac25_5_other_user_neither_sees_nor_changes_the_setting(page: Page, live_server):
    """`AC25-5` "다른 사용자의 설정은 보거나 바꿀 수 없다", 8.9 사용자 바꾸기 →
    `GET v1/morning-brief`(새 사용자 헤더): bob 화면은 bob 값(기본)이고, bob이 저장해도 alice
    설정은 그대로."""
    reqs = open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")
    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_contain_text(brief_on_text("07:30"))

    change_user(page, BOB)
    open_records(page)
    expect_drawn(page, False, "08:00")
    assert reqs.gets[-1].user == BOB

    choose(page, True, "09:00")
    brief_save(page).click()
    expect(brief_state(page)).to_contain_text(brief_on_text("09:00"))
    assert reqs.puts[-1].user == BOB
    assert api_brief(live_server.url, BOB) == {"enabled": True, "time": "09:00"}
    assert api_brief(live_server.url, USER_ID) == {"enabled": True, "time": "07:30"}

    change_user(page, USER_ID)
    open_records(page)
    expect_drawn(page, True, "07:30")


# ---- 8.6 서버 값으로만 그림 (I-23) ----


def test_ac25_5_state_text_is_drawn_only_from_server_values(page: Page, live_server):
    """8.6: 상태 글자는 저장 전 입력값으로 그리지 않는다. 저장하면 응답(서버가 저장한 값)으로 입력과
    상태를 다시 그린다(응답이 입력과 달라도 응답)."""
    open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")

    choose(page, True, "10:30")
    page.wait_for_timeout(300)
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)

    page.route(
        BRIEF_URL,
        lambda route: (
            route.fulfill(status=200, json={"enabled": True, "time": "06:00"})
            if route.request.method == "PUT"
            else route.continue_()
        ),
    )
    brief_save(page).click()
    expect(brief_state(page)).to_contain_text(brief_on_text("06:00"))
    expect(brief_time(page)).to_have_value("06:00")
    expect(brief_enabled(page)).to_be_checked()


def test_ac25_5_inputs_locked_while_saving(page: Page, live_server):
    """8.6: 저장 → 체크 상자와 시각을 막고 PUT, 응답 뒤 풀고 다시 그린다."""
    open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")
    held = Held(page, BRIEF_URL, lambda route, _: route.request.method == "PUT")

    choose(page, True, "07:00")
    brief_save(page).click()
    wait_until(lambda: len(held.routes) == 1, page, what="PUT v1/morning-brief")
    expect(brief_enabled(page)).to_be_disabled()
    expect(brief_time(page)).to_be_disabled()
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)

    held.routes[0].continue_()
    expect(brief_state(page)).to_contain_text(brief_on_text("07:00"))
    expect(brief_enabled(page)).to_be_enabled()
    expect(brief_time(page)).to_be_enabled()


@pytest.mark.parametrize(
    ("status", "code", "text"),
    [(500, "INTERNAL_ERROR", TEXT_INTERNAL_ERROR), (400, "INVALID_REQUEST", TEXT_INVALID_REQUEST)],
    ids=["500", "400"],
)
def test_ac25_5_save_failure_shows_notice_and_keeps_inputs(
    page: Page, live_server, status: int, code: str, text: str
):
    """8.6: 저장 실패 → `#brief-notice`에 `messageFor(code)`(정책서 8장), 입력값 그대로(POL-28과
    같은 방식), 상태 글자는 서버 값 그대로, 서버에 저장되지 않음."""
    open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")
    page.route(
        BRIEF_URL,
        lambda route: (
            json_error(route, status, code) if route.request.method == "PUT" else route.continue_()
        ),
    )

    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_notice(page)).to_be_visible()
    expect(brief_notice(page)).to_have_text(text)
    expect(brief_enabled(page)).to_be_checked()
    expect(brief_time(page)).to_have_value("07:30")
    expect(brief_enabled(page)).to_be_enabled()
    expect(brief_time(page)).to_be_enabled()
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    assert api_brief(live_server.url, USER_ID) == {"enabled": False, "time": "08:00"}


def test_ac25_5_save_does_not_reread(page: Page, live_server):
    """8.9: 아침 브리핑 저장 → 다시 읽는 것 없음(응답이 저장된 값)."""
    reqs = open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")
    gets_before = len(reqs.gets)

    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_contain_text(brief_on_text("07:30"))
    page.wait_for_timeout(700)
    assert len(reqs.gets) == gets_before
    assert len(reqs.puts) == 1


# ---- 8.6 앱 밖 알림 안내 덧붙임 ----


def test_ac25_5_saving_on_while_push_is_off_adds_push_hint(page: Page, live_server):
    """8.6: 앱 밖 알림이 `on`이 아니고(`off`) 켠 상태로 저장하면 상태 글자 뒤에
    "앱 밖 알림을 켜면 브라우저 알림으로도 받아요."를 붙인다. 끈 상태로 저장하면 붙이지 않는다."""
    open_brief(page, live_server.url)
    expect(page.locator("#push-state")).to_have_attribute("data-state", "off")
    expect_drawn(page, False, "08:00")

    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_have_text(brief_on_with_hint("07:30"))

    brief_enabled(page).uncheck()
    brief_save(page).click()
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)


def test_ac25_5_no_push_hint_when_push_is_on(page: Page, live_server):
    """8.6: 앱 밖 알림이 `on`이면 안내를 붙이지 않는다."""
    open_brief(page, live_server.url)
    page.locator("#push-toggle").click()
    expect(page.locator("#push-state")).to_have_attribute("data-state", "on")

    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_have_text(brief_on_text("07:30"))


def test_ac25_5_no_push_hint_when_push_unavailable(page: Page, live_server_push_off):
    """8.6: 앱 밖 알림이 `unavailable`(서버에 키 없음)이면 붙이지 않는다."""
    open_brief(page, live_server_push_off.url)
    expect(page.locator("#push-state")).to_have_attribute("data-state", "unavailable")

    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_have_text(brief_on_text("07:30"))


def test_ac25_5_no_push_hint_when_push_unsupported(page: Page, live_server):
    """8.6: 앱 밖 알림이 `unsupported`(브라우저에 `PushManager` 없음)이면 붙이지 않는다."""
    page.add_init_script("delete window.PushManager;")
    open_brief(page, live_server.url, fake_push=False)
    expect(page.locator("#push-state")).to_have_attribute("data-state", "unsupported")

    choose(page, True, "07:30")
    brief_save(page).click()
    expect(brief_state(page)).to_have_text(brief_on_text("07:30"))


# ---- 8.10 경합 ----


def test_ac25_5_late_brief_read_of_previous_user_is_not_drawn(page: Page, live_server):
    """8.10 (가): alice의 `GET v1/morning-brief`가 bob으로 바꾼 뒤에 와도 그리지 않는다(세대)."""
    api_put_brief(live_server.url, USER_ID, {"enabled": True, "time": "07:30"})
    held = Held(
        page,
        BRIEF_URL,
        lambda route, _: (
            route.request.method == "GET" and route.request.headers.get("x-user-id") == USER_ID
        ),
    )
    open_brief(page, live_server.url)
    wait_until(lambda: len(held.routes) == 1, page, what="alice의 GET v1/morning-brief")

    change_user(page, BOB)
    open_records(page)
    expect_drawn(page, False, "08:00")

    held.routes[0].continue_()
    page.wait_for_timeout(700)
    expect_drawn(page, False, "08:00")
    expect(brief_state(page)).not_to_contain_text("07:30")


def test_ac25_5_late_read_does_not_overwrite_inputs_being_edited(page: Page, live_server):
    """8.10 (다): 시각을 바꾸는 중에 늦은 `GET v1/morning-brief` 응답이 오면 입력값을 덮지 않고
    `#brief-state`만 그린다. 저장은 사용자가 고른 시각으로 간다."""
    api_put_brief(live_server.url, USER_ID, {"enabled": True, "time": "07:30"})
    held = Held(page, BRIEF_URL, lambda route, _: route.request.method == "GET")
    reqs = open_brief(page, live_server.url)
    wait_until(lambda: len(held.routes) == 1, page, what="GET v1/morning-brief")

    brief_time(page).select_option("09:00")
    held.routes[0].continue_()
    expect(brief_state(page)).to_contain_text(brief_on_text("07:30"))
    page.wait_for_timeout(300)
    expect(brief_time(page)).to_have_value("09:00")

    brief_save(page).click()
    wait_until(lambda: len(reqs.puts) == 1, page, what="PUT v1/morning-brief")
    assert reqs.puts[0].body["time"] == "09:00"


# ---- 키보드 ----


def test_ac25_5_brief_controls_work_by_keyboard(page: Page, live_server):
    """KAN-48 3.8·`AC20-5`(키보드만으로 모든 기능)를 새 칸에도: Tab으로 받기·시각·저장에 닿고
    초점 고리가 실선이며, Space로 체크하고 Enter로 저장한다."""
    reqs = open_brief(page, live_server.url)
    expect_drawn(page, False, "08:00")

    def tab_to(target_id: str) -> None:
        for _ in range(20):
            page.keyboard.press("Tab")
            info = page.evaluate(
                "() => ({id: document.activeElement && document.activeElement.id,"
                " outline: getComputedStyle(document.activeElement).outlineStyle})"
            )
            if info["id"] == target_id:
                assert info["outline"] == "solid", info
                return
        pytest.fail(f"Tab으로 #{target_id}에 닿지 못함")

    page.locator("#tab-records").focus()
    tab_to("brief-enabled")
    page.keyboard.press("Space")
    expect(brief_enabled(page)).to_be_checked()
    tab_to("brief-time")
    tab_to("brief-save")
    page.keyboard.press("Enter")
    expect(brief_state(page)).to_contain_text(brief_on_text("08:00"))
    assert reqs.puts[-1].body == {"enabled": True, "time": "08:00"}


# ---- 8.8 이용 안내 ----


def test_spec_8_8_guide_has_brief_and_push_lines_and_five_matches_server(page: Page, live_server):
    """8.8·POL-40·W-19: "AI가 하는 일"에 아침 브리핑 줄, "저장하는 데이터"에 앱 밖 알림 줄. 줄의
    "5개"는 서버가 실제로 남기는 브라우저 수와 같다(6번째 등록 뒤 5개, POL-66)."""
    open_with_stored_id(page, live_server.url)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    sections = guide_dialog(page).locator("section")
    expect(sections).to_have_count(5)

    ai = sections.filter(has=page.locator("h3", has_text=GUIDE_AI_HEADING))
    data = sections.filter(has=page.locator("h3", has_text=GUIDE_DATA_HEADING))
    expect(ai).to_have_count(1)
    expect(data).to_have_count(1)
    expect(ai.get_by_text(GUIDE_BRIEF_LINE, exact=True)).to_have_count(1)
    expect(data.get_by_text(GUIDE_PUSH_LINE, exact=True)).to_have_count(1)
    expect(guide_dialog(page).get_by_text(GUIDE_BRIEF_LINE, exact=True)).to_have_count(1)
    expect(guide_dialog(page).get_by_text(GUIDE_PUSH_LINE, exact=True)).to_have_count(1)

    number = int(re.search(r"(\d+)개까지", GUIDE_PUSH_LINE).group(1))
    with api(live_server.url) as c:
        for i in range(number + 1):
            r = c.post(
                "/v1/push/subscriptions",
                json=subscription_body(f"https://fcm.googleapis.com/fcm/send/qa-guide-{i}"),
            )
            assert r.status_code == 201, r.text
            live_server.clock.advance(seconds=1)
        kept = c.get("/v1/push").json()["subscriptions"]
    assert len(kept) == number


# ---- 앞선 PR과 같은 칸 ----


def test_ac25_5_brief_read_failure_does_not_break_push_group(page: Page, live_server):
    """8.6 GET 실패는 spec이 문구를 정하지 않는다. 다만 같은 칸의 앱 밖 알림(11a)은 그대로 쓸 수
    있고 상태 글자를 서버 값 없이 그리지 않는다(I-23: 서버가 준 값으로만)."""
    page.route(
        BRIEF_URL,
        lambda route: (
            json_error(route, 500, "INTERNAL_ERROR")
            if route.request.method == "GET"
            else route.continue_()
        ),
    )
    open_brief(page, live_server.url)
    expect(page.locator("#push-state")).to_have_attribute("data-state", "off")
    page.wait_for_timeout(500)
    expect(brief_state(page)).not_to_contain_text("매일")
    expect(brief_state(page)).not_to_have_text(TEXT_BRIEF_OFF)
