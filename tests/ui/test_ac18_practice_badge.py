"""S18 연습 모드 표시 중 화면 몫 (KAN-46 `AC18-3`, KAN-48 spec 8장, 14장). Dev 화면 테스트, CI `ui`.

상단 바 `#practice-badge`는 페이지를 열 때 한 번 읽는 `/health`의 `llm_mode`가
`practice`일 때만 보인다.
`/health`는 `/v1`이 아니고 사용자 헤더도 없으므로 ID 전에 보내도 `AC6-1`을 어기지 않는다(W-18).
"""

from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import Page, Route, expect

from tests.ui.ac6_helpers import (
    id_dialog,
    messages,
    open_with_stored_id,
    show_view,
    type_and_send,
)

pytestmark = pytest.mark.ui

HEALTH_URL = re.compile(r"/health$")
LABEL = "연습 모드"
TITLE = "실제 모델이 아닌 정해진 답으로 돌아요"


def _badge(page: Page):
    return page.locator("header.topbar [data-testid=practice-badge]")


def _fulfill_health(status: int, body: dict):
    def handler(route: Route) -> None:
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body))

    return handler


def _open_and_wait_health(page: Page, base_url: str) -> None:
    page.add_init_script("localStorage.setItem('aibo.userId', 'alice')")
    with page.expect_response(HEALTH_URL):
        page.goto(base_url + "/")
    expect(page.locator("#user-id-label")).to_contain_text("alice")
    page.wait_for_timeout(200)  # 응답을 받은 뒤 그리기까지


def test_ac18_3_badge_in_practice(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    badge = _badge(page)
    expect(badge).to_be_visible()
    expect(badge).to_have_text(LABEL)
    expect(badge).to_have_attribute("title", TITLE)
    expect(page.locator("#practice-badge")).to_have_count(1)
    # 상단 바에 있어 모든 보기에서 보인다 (AC20-6)
    for name in ("할 일", "알림과 기록", "대화"):
        show_view(page, name)
        expect(badge).to_be_visible()


def test_ac18_3_badge_hidden_in_real(page: Page, live_server):
    page.route(HEALTH_URL, _fulfill_health(200, {"status": "ok", "llm_mode": "real"}))
    _open_and_wait_health(page, live_server.url)
    expect(_badge(page)).to_be_hidden()


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (500, {"error": {"code": "INTERNAL_ERROR", "message": "x"}}),
        (200, {"status": "ok"}),  # llm_mode 없음
        (200, {"status": "ok", "llm_mode": "other"}),
    ],
    ids=["500", "no-mode", "unknown-mode"],
)
def test_ac18_3_badge_hidden_on_failure(page: Page, live_server, status, body):
    page.route(HEALTH_URL, _fulfill_health(status, body))
    _open_and_wait_health(page, live_server.url)
    expect(_badge(page)).to_be_hidden()
    # 다른 기능은 그대로 된다
    live_server.fake_llm.queue("안녕하세요")
    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)


@pytest.fixture
def model_in_settings(monkeypatch):
    # 서버 설정에 모델 값이 있는 경우. 값은 자리표시자이고 테스트는 설정에서 다시 읽는다.
    monkeypatch.setenv("ASSISTANT_LLM_MODEL", "test-model")


def test_ac18_3_no_model_name_on_screen(page: Page, model_in_settings, live_server):
    model = live_server.app.state.container.settings.assistant_llm_model
    assert model, "설정에 모델 값이 있어야 이 테스트가 뜻이 있다"
    open_with_stored_id(page, live_server.url)
    expect(_badge(page)).to_be_visible()
    live_server.fake_llm.queue("안녕하세요")
    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)
    page.locator("#open-guide").click()
    for name in ("할 일", "알림과 기록", "대화"):
        show_view(page, name)
        assert model not in page.content(), name
    assert model not in json.dumps(page.request.get(live_server.url + "/health").json())


def test_health_before_id_is_not_v1(page: Page, live_server):
    requests = []
    page.on("request", lambda r: requests.append(r))
    with page.expect_response(HEALTH_URL):
        page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()
    page.wait_for_timeout(300)
    health = [r for r in requests if HEALTH_URL.search(r.url)]
    assert len(health) == 1  # 한 번만
    assert "x-user-id" not in health[0].headers
    assert [r.url for r in requests if "/v1/" in r.url] == []
    expect(_badge(page)).to_be_visible()  # ID 전에도 상단 바에 보인다
