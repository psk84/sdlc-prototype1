"""KAN-42·KAN-36 화면 테스트 공통 도우미 (Dev, 스프린트 4 화면 PR).

선택자는 `docs/specs/KAN-42/spec.md` 5.5 표와 승인 영역 선택자(`#approval-area`, `li.approval-row`,
`[data-choice=ONCE|CONVERSATION|DENY]`)만 쓴다. 준비 데이터는 공개 API와 FakeLlm 각본으로 만들고,
대량 활동 기록만 저장소로 직접 넣는다(CLAUDE.md "가짜 어댑터 사용법").
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import timedelta

from playwright.sync_api import Locator, Page, Route

from app.adapters.outbound.persistence.orm import ActivityRecordRow
from tests.ui.ac6_helpers import USER_ID, api, api_create_conversation, tool_call

# 정책서 8장 "화면 문구"
TEXT_INTERNAL_ERROR = "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요."
TEXT_APPROVAL_NOT_FOUND = "승인 요청을 찾을 수 없어요. 목록을 새로 고쳤어요."
TEXT_APPROVAL_ALREADY_DECIDED = "이미 처리했거나 시간이 지난 승인 요청이에요. 목록을 새로 고쳤어요."
TEXT_SEND_IN_PROGRESS = "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요."
TEXT_LLM_UNAVAILABLE = "비서가 지금 답할 수 없어요. 잠시 뒤 다시 보내 주세요."

APPROVALS_URL = re.compile(r"/v1/approvals\?")  # 목록 GET
DECISION_URL = re.compile(r"/v1/approvals/[^/?]+/decision$")
ACTIVITIES_URL = re.compile(r"/v1/activities(\?.*)?$")


# ---- 화면 요소 ----


def ai_notice(page: Page) -> Locator:
    return page.locator("[data-testid=ai-notice]")


def guide_dialog(page: Page) -> Locator:
    return page.locator("#guide-dialog")


def activity_dialog(page: Page) -> Locator:
    # KAN-48 5c: 활동 기록은 대화 상자가 아니라 "알림과 기록" 보기 안 칸이다 (spec 3.10, 14.1).
    return page.locator("#activity-section")


def activity_rows(page: Page) -> Locator:
    return page.locator("#activity-section li.activity-row")


def approval_area(page: Page) -> Locator:
    return page.locator("#approval-area")


def approval_rows(page: Page) -> Locator:
    return page.locator("#approval-area li.approval-row")


def choice(page: Page, value: str, row: int = 0) -> Locator:
    return approval_rows(page).nth(row).locator(f"[data-choice={value}]")


# ---- 준비 데이터 ----


def seed_todo(live_server, title: str, user: str = USER_ID) -> str:
    container = live_server.app.state.container
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
    live_server.clock.advance(seconds=1)
    return todo.id


def send_via_api(live_server, conversation_id: str, *script, content: str = "부탁해") -> dict:
    """FakeLlm 각본을 넣고 공개 API로 메시지를 보낸다. 시계를 1초 움직여 기록 순서를 정한다."""
    live_server.fake_llm.queue(*script)
    with api(live_server.url) as c:
        r = c.post(f"/v1/conversations/{conversation_id}/messages", json={"content": content})
    assert r.status_code == 201, r.text
    live_server.clock.advance(seconds=1)
    return r.json()


def ask_delete(live_server, title: str, conversation_id: str | None = None) -> tuple[str, str]:
    """할 일을 만들고 대화에서 지우기 도구를 불러 결정 전 승인 요청을 하나 만든다.

    (대화 id, 할 일 id)를 돌려준다. 활동 기록에는 ASK / 승인 대기가 남는다.
    """
    todo_id = seed_todo(live_server, title)
    conversation_id = conversation_id or api_create_conversation(live_server.url)
    send_via_api(
        live_server,
        conversation_id,
        tool_call("delete_todo", {"todo_id": todo_id}),
        "지우려면 승인이 필요해요. 승인 영역에서 골라 주세요.",
        content=f"{title} 지워줘",
    )
    return conversation_id, todo_id


def pending_approvals(live_server, user: str = USER_ID) -> list[dict]:
    with api(live_server.url, user) as c:
        r = c.get("/v1/approvals", params={"status": "PENDING"})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def decide_via_api(live_server, approval_id: str, value: str) -> dict:
    with api(live_server.url) as c:
        r = c.post(f"/v1/approvals/{approval_id}/decision", json={"choice": value})
    assert r.status_code == 200, r.text
    live_server.clock.advance(seconds=1)
    return r.json()


def seed_activities(live_server, n: int, user: str = USER_ID, **kw) -> list[str]:
    """활동 기록 n개를 1초 간격(앞이 오래됨)으로 저장소에 직접 넣는다. id를 넣은 순서로 돌려준다."""
    container = live_server.app.state.container
    now = live_server.clock.now()
    ids = []
    with container.uow_factory(write=True) as uow:
        for i in range(n):
            rid = str(uuid.uuid4())
            at = now - timedelta(seconds=n - i)
            uow.session.add(
                ActivityRecordRow(
                    id=rid,
                    user_id=user,
                    conversation_id="c1",
                    request_id=str(uuid.uuid4()),
                    seq=1,
                    tool_name=kw.get("tool_name", "list_todos"),
                    risk=kw.get("risk", "READ"),
                    decision=kw.get("decision", "ALLOW"),
                    target_todo_id=None,
                    target_title=kw.get("target_title"),
                    result_code=kw.get("result_code", "OK"),
                    state=kw.get("state", "NOT_APPLICABLE"),
                    attempted_at=at,
                    finalized_at=at,
                )
            )
            ids.append(rid)
        uow.commit()
    return ids


# ---- 요청 가로채기 ----


def error_route(status: int, code: str):
    def handler(route: Route) -> None:
        route.fulfill(
            status=status,
            content_type="application/json",
            body=json.dumps({"error": {"code": code, "message": "x"}}),
        )

    return handler


def wait_until(cond, page: Page, timeout_ms: int = 5000, what: str = "조건") -> None:
    waited = 0
    while not cond():
        if waited >= timeout_ms:
            raise AssertionError(f"{what}이(가) 시간 안에 채워지지 않았다")
        page.wait_for_timeout(50)
        waited += 50
