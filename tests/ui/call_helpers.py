"""KAN-56 화면(PR 12a) 테스트 도우미 (Dev).

선택자는 `docs/specs/KAN-56/spec.md` 9.7 표만 쓴다. 준비 데이터는 공개 API와 FakeLlm
각본으로 만들고, 통화 진행은 연습 어댑터와 `container.calls.run_due()`로 움직인다
(CLAUDE.md "가짜 어댑터 사용법" 9b·10a 줄).
서버는 `live_server_calling` 픽스처(통화 스위치 켬)를 쓴다.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from playwright.sync_api import Locator, Page

from tests.ui.ac6_helpers import api_create_conversation, tool_call
from tests.ui.kan42_helpers import pending_approvals, send_via_api

CALL_ARGS = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 묻기",
    "share": [{"label": "차량 번호", "value": "12가3456"}],
    "expected_minutes": 3,
}

CALL_URL = re.compile(r"/v1/calls/[^/?]+\?after_seq=\d+$")  # 폴링 GET
CALLS_URL = re.compile(r"/v1/calls\?limit=1$")  # 진행 중 통화 찾기
HANGUP_URL = re.compile(r"/v1/calls/[^/?]+/hangup$")
TAKEOVER_URL = re.compile(r"/v1/calls/[^/?]+/takeover$")

# 19:59 KST (통화 가능 시간 끝 1분 전)과 20:00 KST
BEFORE_EIGHT = datetime(2026, 12, 12, 10, 59, tzinfo=UTC)
AT_EIGHT = datetime(2026, 12, 12, 11, 0, tzinfo=UTC)


def ask_call(live_server, conversation_id: str | None = None, **overrides) -> tuple[str, dict]:
    """대화에서 `request_call`을 불러 결정 전 통화 승인 요청을 하나 만든다. (대화 id, 승인 항목)."""
    conversation_id = conversation_id or api_create_conversation(live_server.url)
    send_via_api(
        live_server,
        conversation_id,
        tool_call("request_call", {**CALL_ARGS, **overrides}),
        "통화를 걸려면 승인이 필요해요.",
        content="정비소에 전화해 줘",
    )
    items = [a for a in pending_approvals(live_server) if a["kind"] == "CALL"]
    assert len(items) == 1, items
    return conversation_id, items[0]


def run_calls(live_server, seconds: int) -> None:
    """시계를 옮기고 통화 작업을 한 번 돌린다(10a 각본: `answer`는 연결 뒤 11초에 끝남)."""
    live_server.clock.advance(seconds=seconds)
    live_server.app.state.container.calls.run_due()


def telephony(live_server):
    return live_server.app.state.container.telephony


# ---- 화면 요소 (spec 9.7) ----


def call_card(page: Page) -> Locator:
    return page.locator('#approval-area li.approval-row[data-kind="CALL"]')


def card_field(page: Page, field: str) -> Locator:
    return call_card(page).locator(f'dl.call-card dd[data-field="{field}"]')


def call_choice(page: Page, value: str) -> Locator:
    return call_card(page).locator(f'button[data-choice="{value}"]')


def call_panel(page: Page) -> Locator:
    return page.locator("#call-panel")


def call_lines(page: Page) -> Locator:
    return page.locator("#call-lines li.call-line")
