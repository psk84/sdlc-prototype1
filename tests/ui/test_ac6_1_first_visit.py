"""AC6-1: 첫 방문이면 ID 입력을 먼저 요청하고 대화·할 일 요청을 보내지 않는다 (POL-21)."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, Request, expect

from tests.ui.ac6_helpers import USER_ID, enter_user_id, id_dialog

pytestmark = pytest.mark.ui


def _record_requests(page: Page) -> list[Request]:
    seen: list[Request] = []
    page.on("request", seen.append)
    return seen


def test_ac6_1_first_visit_shows_id_dialog_and_sends_no_api_request(page: Page, live_server):
    seen = _record_requests(page)

    page.goto(live_server.url + "/")

    expect(id_dialog(page)).to_be_visible()
    expect(page.get_by_label("사용자 ID", exact=True)).to_be_visible()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    api_calls = [r.url for r in seen if "/v1/" in r.url]
    assert api_calls == []
    # 기록이 실제로 동작했는지: 페이지 자체 요청은 잡혔어야 한다
    assert any(r.url.rstrip("/") == live_server.url for r in seen)


def test_ac6_1_api_requests_start_only_after_id_entered_with_user_header(page: Page, live_server):
    seen = _record_requests(page)

    enter_user_id(page, live_server.url)
    page.wait_for_load_state("networkidle")

    api_calls = [r for r in seen if "/v1/" in r.url]
    paths = [r.url for r in api_calls]
    assert any("/v1/conversations" in u for u in paths), paths
    assert any("/v1/todos" in u for u in paths), paths
    # POL-21: 모든 API 요청에 사용자 ID 헤더
    assert all(r.headers.get("x-user-id") == USER_ID for r in api_calls)
