"""AC25-5 아침 브리핑 설정 화면 (KAN-54 spec 8.1·8.6·8.9·8.10, 15장 `AC25-5` 화면 행).

Dev 화면 테스트, CI `ui`.

알림 받기 칸의 "아침 브리핑" 묶음: 받기 체크 상자 `#brief-enabled`, 시각 `#brief-time`(13개),
`#brief-save`, 상태 글자 `#brief-state`, 안내 `#brief-notice`. 앱 밖 알림 상태(8.2)를 정하기 위해
`install_fake_push`로 권한·구독을 가짜로 둔다(푸시 서비스로 나가는 요청 없음).
"""

from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import Locator, Page, Request, Route, expect

from tests.ui.ac6_helpers import api, open_with_stored_id, show_view
from tests.ui.kan42_helpers import error_route
from tests.ui.push_helpers import TEXT_OFF, TEXT_ON, install_fake_push, push_state, push_toggle
from tests.ui.qa_kan42_helpers import change_user, guide_dialog, guide_sections

pytestmark = pytest.mark.ui

BRIEF_URL = re.compile(r"/v1/morning-brief$")
TIMES = [f"{m // 60:02d}:{m % 60:02d}" for m in range(300, 661, 30)]

# spec 8.6 문구 (messages.js NOTIFY_TEXTS와 같아야 함)
TEXT_BRIEF_OFF = "꺼져 있어요."
TEXT_PUSH_HINT = "앱 밖 알림을 켜면 브라우저 알림으로도 받아요."
TEXT_INTERNAL = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TEXT_INVALID_REQUEST = (
    "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
)


def text_on(time: str) -> str:
    return f"매일 {time}에 오늘 할 일을 대화로 보내요. 할 일이 없는 날은 보내지 않아요."


def enabled_box(page: Page) -> Locator:
    return page.get_by_role("checkbox", name="아침 브리핑 받기", exact=True)


def time_select(page: Page) -> Locator:
    return page.get_by_label("시각", exact=True)


def save_button(page: Page) -> Locator:
    return page.locator("#brief-save")


def brief_state(page: Page) -> Locator:
    return page.locator("#brief-state")


def brief_notice(page: Page) -> Locator:
    return page.locator("#brief-notice")


def _brief_requests(page: Page) -> list[Request]:
    seen: list[Request] = []
    page.on("request", lambda r: seen.append(r) if BRIEF_URL.search(r.url) else None)
    return seen


def _open_records(page: Page, url: str, user: str = "alice") -> list[Request]:
    install_fake_push(page)
    seen = _brief_requests(page)
    open_with_stored_id(page, url, user)
    show_view(page, "알림과 기록")
    return seen


def _api_brief(live_server, user: str = "alice") -> dict:
    with api(live_server.url, user) as client:
        return client.get("/v1/morning-brief").json()


def _api_put(live_server, body: dict, user: str = "alice") -> None:
    with api(live_server.url, user) as client:
        assert client.put("/v1/morning-brief", json=body).status_code == 200


def _hold(page: Page, method: str) -> list[Route]:
    """BRIEF_URL의 `method` 요청 중 첫 번째만 붙잡는다.

    unroute는 붙잡은 요청을 놓아 버리므로 쓰지 않는다."""
    held: list[Route] = []

    def handler(route: Route) -> None:
        if not held and route.request.method == method:
            held.append(route)
        else:
            route.continue_()

    page.route(BRIEF_URL, handler)
    return held


def _wait_held(page: Page, held: list[Route]) -> None:
    for _ in range(100):
        if held:
            return
        page.wait_for_timeout(100)
    raise AssertionError("붙잡을 요청이 오지 않았다")


def _expect_inputs(page: Page, enabled: bool, time: str) -> None:
    if enabled:
        expect(enabled_box(page)).to_be_checked()
    else:
        expect(enabled_box(page)).not_to_be_checked()
    expect(time_select(page)).to_have_value(time)


# ---- 8.1·8.6 칸과 처음 상태 ----


def test_brief_group_shows_defaults_and_thirteen_times(page: Page, live_server):
    seen = _open_records(page, live_server.url)
    expect(page.get_by_role("group", name="아침 브리핑", exact=True)).to_be_visible()
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    expect(brief_state(page)).to_have_attribute("role", "status")
    _expect_inputs(page, False, "08:00")
    options = time_select(page).locator("option")
    expect(options).to_have_count(13)
    assert options.evaluate_all("(os) => os.map((o) => [o.value, o.textContent])") == [
        [t, t] for t in TIMES
    ]
    expect(save_button(page)).to_have_text("저장")
    expect(brief_notice(page)).to_be_hidden()
    assert [r.method for r in seen] == ["GET"]


# ---- AC25-5 화면 ----


def test_ac25_5_save_sends_choice_and_reopen_shows_it(page: Page, live_server):
    seen = _open_records(page, live_server.url)
    expect(push_state(page)).to_have_attribute("data-state", "off")
    enabled_box(page).check()
    time_select(page).select_option("07:30")
    save_button(page).click()
    # 앱 밖 알림이 꺼진 채 켜서 저장하면 안내를 붙인다 (8.6)
    expect(brief_state(page)).to_have_text(f"{text_on('07:30')} {TEXT_PUSH_HINT}")
    puts = [r for r in seen if r.method == "PUT"]
    assert len(puts) == 1
    assert json.loads(puts[0].post_data) == {"enabled": True, "time": "07:30"}
    assert _api_brief(live_server) == {"enabled": True, "time": "07:30"}

    page.reload()
    show_view(page, "알림과 기록")
    _expect_inputs(page, True, "07:30")
    expect(brief_state(page)).to_have_text(text_on("07:30"))  # 저장 전이라 안내 없음


def test_ac25_5_saved_off_shows_off(page: Page, live_server):
    _api_put(live_server, {"enabled": True, "time": "09:00"})
    _open_records(page, live_server.url)
    _expect_inputs(page, True, "09:00")
    expect(brief_state(page)).to_have_text(text_on("09:00"))
    enabled_box(page).uncheck()
    save_button(page).click()
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    assert _api_brief(live_server) == {"enabled": False, "time": "09:00"}


def test_brief_state_follows_server_not_unsaved_input(page: Page, live_server):
    _open_records(page, live_server.url)
    enabled_box(page).check()
    time_select(page).select_option("10:00")
    page.wait_for_timeout(300)
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)


def test_brief_hint_not_added_when_push_is_on(page: Page, live_server):
    _open_records(page, live_server.url)
    push_toggle(page).click()
    expect(push_state(page)).to_have_text(TEXT_ON)
    enabled_box(page).check()
    save_button(page).click()
    expect(brief_state(page)).to_have_text(text_on("08:00"))


def test_brief_hint_dropped_when_push_turned_on_after_save(page: Page, live_server):
    _open_records(page, live_server.url)
    enabled_box(page).check()
    save_button(page).click()
    expect(brief_state(page)).to_have_text(f"{text_on('08:00')} {TEXT_PUSH_HINT}")
    push_toggle(page).click()
    expect(push_state(page)).to_have_text(TEXT_ON)
    expect(brief_state(page)).to_have_text(text_on("08:00"))
    push_toggle(page).click()
    expect(push_state(page)).to_have_text(TEXT_OFF)
    expect(brief_state(page)).to_have_text(f"{text_on('08:00')} {TEXT_PUSH_HINT}")


def test_brief_hint_not_added_when_push_unavailable(page: Page, live_server_push_off):
    _open_records(page, live_server_push_off.url)
    expect(push_state(page)).to_have_attribute("data-state", "unavailable")
    enabled_box(page).check()
    save_button(page).click()
    expect(brief_state(page)).to_have_text(text_on("08:00"))


# ---- 실패와 잠김 (I-16) ----


@pytest.mark.parametrize(
    ("status", "code", "text"),
    [(500, "INTERNAL_ERROR", TEXT_INTERNAL), (400, "INVALID_REQUEST", TEXT_INVALID_REQUEST)],
)
def test_save_failure_keeps_input_and_shows_notice(page: Page, live_server, status, code, text):
    _open_records(page, live_server.url)
    page.route(
        BRIEF_URL,
        lambda route: (
            error_route(status, code)(route) if route.request.method == "PUT" else route.continue_()
        ),
    )
    enabled_box(page).check()
    time_select(page).select_option("06:30")
    save_button(page).click()
    expect(brief_notice(page)).to_have_text(text)
    _expect_inputs(page, True, "06:30")
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    for control in (enabled_box(page), time_select(page), save_button(page)):
        expect(control).to_be_enabled()
    assert _api_brief(live_server) == {"enabled": False, "time": "08:00"}


def test_save_after_failure_clears_notice(page: Page, live_server):
    _open_records(page, live_server.url)
    failing = {"on": True}

    def handler(route: Route) -> None:
        if route.request.method == "PUT" and failing["on"]:
            error_route(500, "INTERNAL_ERROR")(route)
        else:
            route.continue_()

    page.route(BRIEF_URL, handler)
    enabled_box(page).check()
    save_button(page).click()
    expect(brief_notice(page)).to_have_text(TEXT_INTERNAL)
    failing["on"] = False
    save_button(page).click()
    expect(brief_state(page)).to_contain_text(text_on("08:00"))
    expect(brief_notice(page)).to_be_hidden()


def test_controls_locked_while_saving(page: Page, live_server):
    seen = _open_records(page, live_server.url)
    held = _hold(page, "PUT")
    enabled_box(page).check()
    save_button(page).click()
    _wait_held(page, held)
    for control in (enabled_box(page), time_select(page), save_button(page)):
        expect(control).to_be_disabled()
    save_button(page).click(force=True)  # 막힌 동안 눌러도 아무 일 없음
    held[0].continue_()
    expect(brief_state(page)).to_contain_text(text_on("08:00"))
    for control in (enabled_box(page), time_select(page), save_button(page)):
        expect(control).to_be_enabled()
    assert len([r for r in seen if r.method == "PUT"]) == 1


def test_first_read_failure_shows_notice(page: Page, live_server):
    install_fake_push(page)
    page.route(BRIEF_URL, error_route(500, "INTERNAL_ERROR"))
    open_with_stored_id(page, live_server.url)
    show_view(page, "알림과 기록")
    expect(brief_notice(page)).to_have_text(TEXT_INTERNAL)
    expect(brief_state(page)).to_have_text("")


# ---- 8.9 사용자 바꾸기, 8.10 경합 ----


def test_user_change_rereads_brief(page: Page, live_server):
    _api_put(live_server, {"enabled": True, "time": "07:00"})
    _open_records(page, live_server.url)
    _expect_inputs(page, True, "07:00")
    change_user(page, "bob")
    show_view(page, "알림과 기록")
    _expect_inputs(page, False, "08:00")
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    assert _api_brief(live_server) == {"enabled": True, "time": "07:00"}  # alice 그대로


def test_late_brief_read_of_previous_user_is_dropped(page: Page, live_server):
    # (가) 앞 사용자의 늦은 GET 응답은 그리지 않는다
    install_fake_push(page)
    held = _hold(page, "GET")
    page.add_init_script("localStorage.setItem('aibo.userId', 'alice')")
    page.goto(live_server.url + "/")
    _wait_held(page, held)
    change_user(page, "bob")
    show_view(page, "알림과 기록")
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    held[0].fulfill(json={"enabled": True, "time": "09:00"})
    page.wait_for_timeout(500)
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    _expect_inputs(page, False, "08:00")


def test_late_read_does_not_overwrite_edited_inputs(page: Page, live_server):
    # (다) 입력을 건드린 뒤 온 GET 응답은 건드린 입력(시각)을 덮지 않고, 건드리지 않은 체크 상자는
    # 서버 값으로 채운다(리뷰 R-1: 시각만 바꿔 저장해도 서버의 켜짐이 꺼짐으로 바뀌지 않는다)
    _api_put(live_server, {"enabled": True, "time": "09:30"})
    install_fake_push(page)
    held = _hold(page, "GET")
    open_with_stored_id(page, live_server.url)
    show_view(page, "알림과 기록")
    _wait_held(page, held)
    time_select(page).select_option("10:00")
    held[0].continue_()
    expect(brief_state(page)).to_contain_text(text_on("09:30"))
    _expect_inputs(page, True, "10:00")
    save_button(page).click()  # 저장 뒤에는 응답이 입력값을 정한다
    expect(brief_state(page)).to_contain_text(text_on("10:00"))
    _expect_inputs(page, True, "10:00")
    assert _api_brief(live_server) == {"enabled": True, "time": "10:00"}


def test_late_read_keeps_checked_box_and_fills_untouched_time(page: Page, live_server):
    # (다) 리뷰 R-1: 첫 GET 전에 체크 상자만 건드리면 시각은 서버 값으로 채운다
    # (기본값 08:00으로 저장하지 않음)
    _api_put(live_server, {"enabled": False, "time": "07:30"})
    install_fake_push(page)
    held = _hold(page, "GET")
    open_with_stored_id(page, live_server.url)
    show_view(page, "알림과 기록")
    _wait_held(page, held)
    enabled_box(page).check()
    held[0].continue_()
    expect(brief_state(page)).to_have_text(TEXT_BRIEF_OFF)
    _expect_inputs(page, True, "07:30")
    save_button(page).click()
    expect(brief_state(page)).to_contain_text(text_on("07:30"))
    _expect_inputs(page, True, "07:30")
    assert _api_brief(live_server) == {"enabled": True, "time": "07:30"}


# ---- 8.8 이용 안내 ----


def test_guide_tells_brief_rule_and_push_storage(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    sections = guide_sections(page)
    expect(sections).to_have_count(5)
    # KAN-56 spec 9.9: the call line comes after the brief line, so the
    # brief line is now second from last in "AI가 하는 일".
    ai_items = sections.nth(0).locator("li")
    expect(ai_items.nth(ai_items.count() - 2)).to_have_text(
        "아침 브리핑을 켜면 정한 시각에 오늘 할 일을 대화로 알려 줘요. "
        "할 일 정리는 AI가 아니라 정해진 규칙으로 해요."
    )
    expect(sections.nth(2).locator("li").last).to_have_text(
        "앱 밖 알림을 켜면 그 브라우저의 알림 주소를 저장하고, 끄면 지워요. 브라우저는 5개까지예요."
    )
