"""QA 화면 인수 테스트: `AC18-3`의 화면 몫 (KAN-48 PR 5c, KAN-46 S18).

기준: 기획서 `AC18-3` "Given 연습 모드 서버, When 상태 확인을 부르거나 화면을 열면,
Then "연습 모드"가 보이고, 실제 모델 서버에서도 모델 이름은 응답·화면 어디에도 없다".
spec KAN-48 8장(페이지를 열면 사용자 ID와 상관없이 `health`를 한 번, `X-User-Id` 없음,
200이고 `llm_mode === "practice"`일 때만 보임, 그 밖 `"real"`·다른 값·실패·JSON 아님은
숨김, 글자 "연습 모드"와 `title`, 사용자를 바꿔도 다시 읽지 않음), 9장 표시 규칙,
12.3 `#practice-badge`, 14장 `AC18-3` 행(모델 값은 테스트가 설정에서 읽고 글자로 적지 않음).
API 쪽 `AC18-3`은 KAN-46 QA `tests/acceptance/test_ac18_real_model.py`가 덮는다.

하네스: 연습 모드는 `live_server`(가짜 LLM, PR #41 "QA 넘김"). 실제 모드는 두 가지:
(1) PR 본문대로 `page.route`로 `/health` 응답을 바꿈,
(2) CLAUDE.md "실제 어댑터를 키 없이"의 `tests/llm_wire.py` `Wire`로
실제 어댑터(모델은 `llm_wire.TEST_MODEL`)를 넣은 서버를 이 파일에서 띄움.
애플리케이션 코드와 Dev의 새 화면 테스트를 읽지 않았다. CI `ui`.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import uvicorn
from playwright.sync_api import Page, Request, Route, expect

from app.adapters.outbound.clock import FixedClock
from app.config import Settings
from app.main import create_app
from tests import llm_wire as w
from tests.ui.ac6_helpers import (
    id_dialog,
    messages,
    open_with_stored_id,
    show_view,
    type_and_send,
)
from tests.ui.qa_kan42_helpers import (
    TEXT_AI_BADGE,
    activity_dialog,
    ai_notice,
    change_user,
    guide_dialog,
    wait_until,
)
from tests.ui.qa_kan48_helpers import (
    HEALTH_URL,
    TEXT_PRACTICE,
    TEXT_PRACTICE_TITLE,
    VIEW_NAMES,
    practice_badge,
)

pytestmark = pytest.mark.ui

DEFAULT_NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)  # tests/ui/conftest.py와 같은 시각
REAL_REPLY = "실제 어댑터가 준 답이에요."


def _is_health(url: str) -> bool:
    return bool(HEALTH_URL.search(urlsplit(url).path))


# ---- 실제 어댑터 서버 (CLAUDE.md "실제 어댑터를 키 없이") ----


@dataclass
class RealServer:
    url: str
    wire: w.Wire


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def real_server(tmp_path: Path) -> Iterator[RealServer]:
    wire = w.Wire([w.stream(w.text(REAL_REPLY)) for _ in range(3)])
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'real.db'}",
        llm_provider="fake",
        log_level="WARNING",
    )
    app = create_app(settings=settings, llm=wire.llm(), clock=FixedClock(DEFAULT_NOW))
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("real-adapter UI test server did not start")
        time.sleep(0.05)
    try:
        yield RealServer(url=f"http://127.0.0.1:{port}", wire=wire)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        app.state.container.engine.dispose()


# ---- 연습 모드 서버 ----


def test_ac18_3_practice_server_shows_badge_in_topbar(page: Page, live_server):
    open_with_stored_id(page, live_server.url)
    badge = page.locator("header.topbar #practice-badge")
    expect(badge).to_be_visible()
    expect(badge).to_have_attribute("data-testid", "practice-badge")
    expect(badge).to_have_text(TEXT_PRACTICE)
    expect(badge).to_have_attribute("title", TEXT_PRACTICE_TITLE)


def test_ac18_3_health_once_before_id_without_user_header_and_not_v1(page: Page, live_server):
    """8장·W-18: 사용자 ID 전에 `health`를 한 번 읽고, ID 전 `/v1` 요청은 없다(`AC6-1`)."""
    seen: list[Request] = []
    page.on("request", seen.append)
    page.goto(live_server.url + "/")
    expect(id_dialog(page)).to_be_visible()
    wait_until(lambda: any(_is_health(r.url) for r in seen), page, what="health 요청")
    expect(practice_badge(page)).to_be_visible()  # ID와 상관없이 보인다

    assert [r.url for r in seen if "/v1/" in r.url] == []
    [health] = [r for r in seen if _is_health(r.url)]
    assert health.method == "GET"
    assert "/v1/" not in urlsplit(health.url).path
    assert "x-user-id" not in {k.lower() for k in health.headers}

    page.get_by_label("사용자 ID", exact=True).fill("alice")
    page.get_by_role("button", name="시작하기", exact=True).click()
    expect(id_dialog(page)).to_be_hidden()
    wait_until(lambda: any("/v1/" in r.url for r in seen), page, what="ID 뒤 /v1 요청")
    assert sum(1 for r in seen if _is_health(r.url)) == 1


def test_ac18_3_health_not_reread_on_view_switch_or_user_change(page: Page, live_server):
    seen: list[Request] = []
    page.on("request", seen.append)
    open_with_stored_id(page, live_server.url)
    expect(practice_badge(page)).to_be_visible()
    for name in (*VIEW_NAMES, "대화"):
        show_view(page, name)
    change_user(page, "bob")
    expect(page.locator("#user-id-label")).to_contain_text("bob")
    page.wait_for_timeout(300)
    assert sum(1 for r in seen if _is_health(r.url)) == 1
    expect(practice_badge(page)).to_be_visible()


# ---- `health` 응답을 바꿈 (PR 본문: `page.route`) ----


def _fulfill(status: int, body, content_type: str = "application/json"):
    text = body if isinstance(body, str) else json.dumps(body)

    def handler(route: Route) -> None:
        route.fulfill(status=status, content_type=content_type, body=text)

    return handler


def _abort(route: Route) -> None:
    route.abort()


HEALTH_CASES = [
    # 대조군: 가로챈 응답이 practice면 보인다(가로채기가 실제로 먹히는지 확인)
    ("practice", _fulfill(200, {"status": "ok", "llm_mode": "practice"}), True),
    ("real", _fulfill(200, {"status": "ok", "llm_mode": "real"}), False),
    ("other-value", _fulfill(200, {"status": "ok", "llm_mode": "unknown"}), False),
    ("no-llm-mode", _fulfill(200, {"status": "ok"}), False),
    ("500-even-with-practice-body", _fulfill(500, {"status": "ok", "llm_mode": "practice"}), False),
    ("not-json", _fulfill(200, "practice", "text/plain"), False),
    ("network-error", _abort, False),
]


@pytest.mark.parametrize(
    ("handler", "shown"),
    [(h, s) for _, h, s in HEALTH_CASES],
    ids=[i for i, _, _ in HEALTH_CASES],
)
def test_ac18_3_badge_only_for_200_practice_and_other_features_still_work(
    page: Page, live_server, handler, shown
):
    handled: list[str] = []

    def route(r: Route) -> None:
        handled.append(r.request.url)
        handler(r)

    page.route(HEALTH_URL, route)
    open_with_stored_id(page, live_server.url)
    wait_until(lambda: len(handled) >= 1, page, what="health 가로채기")
    page.wait_for_timeout(500)  # 응답 처리 시간
    if shown:
        expect(practice_badge(page)).to_be_visible()
    else:
        expect(practice_badge(page)).to_be_hidden()
    assert len(handled) == 1

    # 다른 기능은 그대로 (spec 14 `AC18-3` "표시 숨김, 다른 기능 정상")
    live_server.fake_llm.queue("연습 모드와 상관없는 답")
    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)
    expect(page.locator(".message.assistant [data-testid=ai-badge]")).to_have_text(TEXT_AI_BADGE)
    expect(ai_notice(page)).to_be_visible()
    show_view(page, "할 일")
    expect(page.locator("#todo-summary")).to_be_visible()
    show_view(page, "알림과 기록")
    expect(activity_dialog(page)).to_be_visible()
    if shown:
        expect(practice_badge(page)).to_be_visible()
    else:
        expect(practice_badge(page)).to_be_hidden()


# ---- 실제 어댑터 서버 ----


def test_ac18_3_real_adapter_server_hides_badge_and_no_model_name_on_screen(
    page: Page, real_server: RealServer
):
    model = w.TEST_MODEL  # 설정 값을 상수에서 읽는다(글자로 적지 않음, spec 14장)
    with page.expect_response(lambda r: _is_health(r.url)) as info:
        open_with_stored_id(page, real_server.url)
    health = info.value
    assert health.status == 200
    assert health.json() == {"status": "ok", "llm_mode": "real"}
    assert model not in health.text()
    page.wait_for_timeout(300)
    expect(practice_badge(page)).to_be_hidden()

    type_and_send(page, "안녕")
    expect(messages(page)).to_have_count(2)
    expect(page.locator(".message.assistant .message-text")).to_have_text(REAL_REPLY)
    # 준비 확인: 이 서버는 정말 그 모델 값으로 실제 어댑터를 불렀다
    assert real_server.wire.bodies and real_server.wire.bodies[0]["model"] == model

    for name in (*VIEW_NAMES, "대화"):
        show_view(page, name)
        assert model not in page.content(), name
        expect(practice_badge(page)).to_be_hidden()
    page.locator("#open-guide").click()
    expect(guide_dialog(page)).to_be_visible()
    assert model not in page.content()
