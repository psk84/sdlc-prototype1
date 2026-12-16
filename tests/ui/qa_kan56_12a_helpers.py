"""KAN-56 PR 12a(통화 승인 카드, 통화 창) QA 인수 테스트 공통 도우미.

QA는 애플리케이션 코드(`app/**`)와 화면 HTML·JS·CSS, Dev의 화면 테스트
(`tests/ui/test_ac27_call_ui.py`)를 읽지 않았다. 선택자는 spec
`docs/specs/KAN-56/spec.md` 9.7 표와 PR #71 "QA용 선택자" 표만 쓰고, 기대 문구는
spec 3.5·5.7·6.7·9.1·9.2·9.4·9.8에서 옮겼다. 준비 데이터는 공개 API, FakeLlm 각본,
연습 통화 어댑터(`container.telephony`)와 `container.calls.run_due()`(CLAUDE.md
"가짜 어댑터 사용법" 9b·9c·10a·12a 줄)로 만든다. 응답을 늦추거나 바꿀 때는
`page.route`로 붙잡거나 `route.fulfill`로 준다. 실제 통화나 외부 서비스 호출은 없다
(연습 어댑터만).
"""

from __future__ import annotations

import json
import re
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Locator, Page, Route

from tests.ui.ac6_helpers import USER_ID, api, tool_call

# ---- 기대 문구 (문서에서 옮김) ----

# spec 9.1 dt 이름(순서대로)과 dd[data-field]
CARD_FIELDS = ["phone", "callee", "purpose", "share", "caller", "opening", "estimate"]
CARD_NAMES = [
    "상대 번호",
    "상대 이름",
    "용건",
    "말해도 되는 정보",
    "상대에게 말할 내 이름",
    "첫 문장",
    "예상 시간·비용",
]
TEXT_PRACTICE_BADGE = "연습 통화"
TEXT_SHARE_NONE = "없음"
TEXT_CALLER_EMPTY = "비워 둠 (고객님으로 불러요)"
# 정책서 POL-43 선택지 문구(기존 APPROVAL_CHOICES)
CHOICE_LABELS = {"ONCE": "한 번 허용", "CONVERSATION": "이 대화 동안 허용", "DENY": "거부"}

# spec 9.8 용건·말한 이·끝난 까닭
PURPOSES = {"INQUIRY": "문의", "RESERVATION": "예약", "CONFIRMATION": "확인"}
SPEAKERS = {"AI": "AI 비서", "CALLEE": "상대", "SYSTEM": "안내"}
END_REASONS = {
    "COMPLETED": "통화를 마쳤어요.",
    "CALLEE_DECLINED_AI": "상대가 AI와 통화하지 않기를 원해 끊었어요.",
    "TIME_LIMIT": "5분이 되어 끊었어요.",
    "HUNG_UP": "사용자가 끊었어요.",
    "PLACE_FAILED": "연습 통화를 걸지 못했어요.",
    "DIAL_TIMEOUT": "연결되지 않아 끊었어요.",
    "POLICY_STOP": "안전 규칙에 맞지 않아 끊었어요.",
    "DISABLED": "통화 기능이 꺼져 끊었어요.",
    "ADAPTER_ERROR": "통화 연결에 문제가 생겨 끊었어요.",
}

# spec 9.4 `#call-status`
STATUS_TEXTS = {
    "DIALING": "거는 중…",
    "IN_PROGRESS": "통화 중 (AI 비서가 말하고 있어요)",
    "TAKEN_OVER": "사용자가 받음 (연습 통화라 실제로 연결되지는 않아요)",
}


def ended_text(reason: str) -> str:
    return f"끝남 · {END_REASONS[reason]}"


# spec 9.2
TEXT_PRACTICE_LINE = "연습 통화 · 실제로 전화가 걸리지 않아요"


def title_text(callee: str) -> str:
    return f"{callee}에게 거는 통화"


# spec 3.5 첫 문장
def opening(caller: str | None = None) -> str:
    who = f"{caller} 님" if caller else "고객님"
    return f"안녕하세요, {who}을 대신해 전화드린 AI 비서예요."


# spec 5.6 SYSTEM 줄
TEXT_TAKEOVER_LINE = "사용자가 통화를 받았어요(연습 통화라 실제로 연결되지는 않아요)."

# spec 5.7·9.8 에러 문구 (정책서 8장)
TEXT_CALL_NOT_FOUND = "통화 기록을 찾을 수 없어요."
TEXT_CALL_ALREADY_ENDED = "이미 끝난 통화예요."
TEXT_CALL_CONTROL_FAILED = "통화를 제어하지 못했어요. 잠시 뒤 다시 눌러 주세요."


# spec 6.7 알림 문장
def notice_placed(callee: str) -> str:
    return f"연습 통화를 걸었어요: {callee}"


def notice_denied(callee: str) -> str:
    return f"통화 요청을 거부했어요: {callee}"


def notice_outside_hours(callee: str) -> str:
    return f"통화 가능 시간(오전 9시~오후 8시)이 아니라 걸지 않았어요: {callee}"


def notice_in_progress(callee: str) -> str:
    return f"진행 중인 통화가 있어 걸지 않았어요: {callee}"


# spec 8장 CALL_POLL_MS
CALL_POLL_MS = 2000

# ---- 요청 경로 ----

# 폴링 GET /v1/calls/{id}?after_seq= (끊기·받기 경로와 목록 `?limit=`은 맞지 않음)
POLL_URL = re.compile(r"/v1/calls/[0-9A-Za-z-]+(\?.*)?$")
LIST_URL = re.compile(r"/v1/calls\?(.*&)?limit=1(&.*)?$")
HANGUP_URL = re.compile(r"/v1/calls/[0-9A-Za-z-]+/hangup$")
TAKEOVER_URL = re.compile(r"/v1/calls/[0-9A-Za-z-]+/takeover$")
DECISION_URL = re.compile(r"/v1/approvals/[^/?]+/decision$")
APPROVAL_LIST_URL = re.compile(r"/v1/approvals(\?.*)?$")


def call_path(call_id: str) -> re.Pattern[str]:
    return re.compile(rf"/v1/calls/{re.escape(call_id)}(\?.*)?$")


def messages_path(conversation_id: str) -> re.Pattern[str]:
    return re.compile(rf"/v1/conversations/{re.escape(conversation_id)}/messages(\?.*)?$")


def after_seq(url: str) -> int | None:
    values = parse_qs(urlsplit(url).query).get("after_seq")
    return int(values[0]) if values else None


# ---- 화면 요소 (spec 9.7) ----


def call_cards(page: Page) -> Locator:
    return page.locator('#approval-area li.approval-row[data-kind="CALL"]')


def call_card(page: Page, callee: str | None = None) -> Locator:
    cards = call_cards(page)
    return cards.filter(has_text=callee) if callee else cards


def card_field(card: Locator, field: str) -> Locator:
    return card.locator(f'dl.call-card dd[data-field="{field}"]')


def card_choice(card: Locator, value: str) -> Locator:
    return card.locator(f'button[data-choice="{value}"]')


def approval_notice(page: Page) -> Locator:
    return page.locator("#approval-notice")


def panel(page: Page) -> Locator:
    return page.locator("#call-panel")


def status(page: Page) -> Locator:
    return page.locator("#call-status")


def lines(page: Page) -> Locator:
    return page.locator("#call-lines li.call-line")


def summary(page: Page) -> Locator:
    return page.locator("#call-summary")


def hangup(page: Page) -> Locator:
    return page.locator("#call-hangup")


def takeover(page: Page) -> Locator:
    return page.locator("#call-takeover")


def close(page: Page) -> Locator:
    return page.locator("#call-close")


def call_notice(page: Page) -> Locator:
    return page.locator("#call-notice")


def notice_messages(page: Page) -> Locator:
    return page.locator("#message-list .message.notice")


def screen_lines(page: Page) -> list[tuple[int, str, str, str]]:
    """화면 받아쓰기 줄: (data-seq, data-speaker, 말한 이 글자, 문장)."""
    rows = page.evaluate(
        """() => Array.from(document.querySelectorAll('#call-lines li.call-line')).map(li => [
            Number(li.dataset.seq), li.dataset.speaker,
            (li.querySelector('.call-speaker') || {}).textContent?.trim() ?? null,
            (li.querySelector('.call-text') || {}).textContent?.trim() ?? null])"""
    )
    return [tuple(r) for r in rows]


# ---- 준비 데이터 (공개 API, FakeLlm, 연습 어댑터) ----

CALL_ARGS = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 묻기",
    "share": [{"label": "차량 번호", "value": "12가3456"}],
    "expected_minutes": 3,
}


def create_conversation(live_server, user: str = USER_ID) -> str:
    with api(live_server.url, user) as c:
        r = c.post("/v1/conversations", json={})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def pending(live_server, user: str = USER_ID) -> list[dict]:
    with api(live_server.url, user) as c:
        r = c.get("/v1/approvals", params={"status": "PENDING"})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def ask(
    live_server, user: str = USER_ID, conversation_id: str | None = None, **overrides
) -> tuple[str, dict]:
    """대화에서 FakeLlm이 `request_call`을 불러 결정 전 통화 승인 요청을 만든다. (대화 id, 승인
    항목)."""
    args = {**CALL_ARGS, **overrides}
    args = {k: v for k, v in args.items() if v is not None}
    conversation_id = conversation_id or create_conversation(live_server, user)
    before = {a["id"] for a in pending(live_server, user)}
    live_server.fake_llm.queue(tool_call("request_call", args), "통화를 걸려면 승인이 필요해요.")
    with api(live_server.url, user) as c:
        r = c.post(
            f"/v1/conversations/{conversation_id}/messages",
            json={"content": f"{args['callee_name']}에 전화해 줘"},
        )
    assert r.status_code == 201, r.text
    live_server.clock.advance(seconds=1)
    new = [a for a in pending(live_server, user) if a["id"] not in before]
    assert len(new) == 1 and new[0]["kind"] == "CALL", new
    return conversation_id, new[0]


def decide(live_server, approval_id: str, choice: str, user: str = USER_ID) -> dict:
    with api(live_server.url, user) as c:
        r = c.post(f"/v1/approvals/{approval_id}/decision", json={"choice": choice})
    assert r.status_code == 200, r.text
    live_server.clock.advance(seconds=1)
    return r.json()


def start_call(live_server, user: str = USER_ID, **overrides) -> tuple[str, str]:
    """요청을 만들고 API로 허용해 연습 통화를 건다. (대화 id, 통화 id)."""
    conversation_id, approval = ask(live_server, user, **overrides)
    decide(live_server, approval["id"], "ONCE", user)
    return conversation_id, approval["call"]["id"]


def run_calls(live_server, seconds: int) -> None:
    """서버 시계를 옮기고 통화 작업을 한 번 돌린다(`answer` 각본은 연결 뒤 11초에 끝남)."""
    live_server.clock.advance(seconds=seconds)
    live_server.app.state.container.calls.run_due()


def port_calls(live_server) -> list[tuple]:
    return list(live_server.app.state.container.telephony.calls)


def api_call(live_server, call_id: str, user: str = USER_ID) -> dict:
    with api(live_server.url, user) as c:
        r = c.get(f"/v1/calls/{call_id}")
    assert r.status_code == 200, r.text
    return r.json()


def api_lines(live_server, call_id: str) -> list[tuple[int, str, str]]:
    return [(x["seq"], x["speaker"], x["text"]) for x in api_call(live_server, call_id)["lines"]]


# ---- 가짜 응답 몸통 (spec 5.3·5.4 모양) ----


def list_item(call_id: str, status: str, callee: str = "정비소", **fields) -> dict:
    item = {
        "id": call_id,
        "practice": True,
        "status": status,
        "end_reason": None,
        "callee_name": callee,
        "purpose": "INQUIRY",
        "placed_at": "2026-12-12T03:00:00Z",
        "ended_at": None,
        "conversation_id": "qa-conv",
        "content_deleted": False,
    }
    item.update(fields)
    return item


def line(seq: int, speaker: str, text: str) -> dict:
    return {"seq": seq, "speaker": speaker, "text": text, "at": "2026-12-12T03:00:00Z"}


def detail(
    call_id: str,
    status: str,
    lines_: list[dict] | None = None,
    last_seq: int | None = None,
    callee: str = "정비소",
    **fields,
) -> dict:
    lines_ = lines_ or []
    if last_seq is None:
        last_seq = lines_[-1]["seq"] if lines_ else 0
    body = {
        "id": call_id,
        "practice": True,
        "status": status,
        "end_reason": None,
        "phone_number": "010-1234-5678",
        "callee_name": callee,
        "purpose": "INQUIRY",
        "task": "수리 끝났는지 묻기",
        "share": [],
        "caller_name": None,
        "expected_minutes": 3,
        "placed_at": "2026-12-12T03:00:00Z",
        "started_at": "2026-12-12T03:00:00Z",
        "taken_over_at": None,
        "ended_at": None,
        "lines": lines_,
        "last_seq": last_seq,
        "summary": None,
        "content_deleted": False,
        "conversation_id": "qa-conv",
    }
    body.update(fields)
    return body


def fulfill(route: Route, payload: dict, status: int = 200) -> None:
    route.fulfill(
        status=status,
        content_type="application/json",
        body=json.dumps(payload, ensure_ascii=False),
    )


def error_body(code: str) -> dict:
    return {"error": {"code": code, "message": "x"}}


# ---- 요청 붙잡기·기록 ----


class CallFeed:
    """폴링 GET `/v1/calls/{id}`를 가로챈다. 기본은 실제 서버로 보낸다.

    `hold_next()` 뒤 첫 요청은 붙잡고 `release(i, 몸통 또는 None)`으로 놓는다(None이면 서버로).
    `fulfill_next(몸통)`은 다음 요청에 그 몸통을 준다. `default`를 정하면 그 뒤 요청은 모두 그 몸통.
    `requests`에는 (URL, 사용자 헤더)가 쌓인다.
    """

    def __init__(self, page: Page) -> None:
        self.requests: list[tuple[str, str | None]] = []
        self.held: list[Route] = []
        self._hold = 0
        self._bodies: list[tuple[int, dict]] = []
        self.default: dict | None = None
        page.route(POLL_URL, self._handle)

    def _handle(self, route: Route) -> None:
        req = route.request
        if req.method != "GET":
            route.continue_()
            return
        self.requests.append((req.url, req.headers.get("x-user-id")))
        if self._hold:
            self._hold -= 1
            self.held.append(route)
            return
        if self._bodies:
            code, payload = self._bodies.pop(0)
            fulfill(route, payload, code)
            return
        if self.default is not None:
            fulfill(route, self.default)
            return
        route.continue_()

    def hold_next(self, n: int = 1) -> None:
        self._hold += n

    def fulfill_next(self, payload: dict, status: int = 200) -> None:
        self._bodies.append((status, payload))

    def release(self, index: int, payload: dict | None = None) -> None:
        route = self.held[index]
        if payload is None:
            route.continue_()
        else:
            fulfill(route, payload)


class Gate:
    """한 경로(POST 끊기·받기, 승인 결정)의 다음 요청을 붙잡거나 정한 응답을 준다."""

    def __init__(self, page: Page, pattern: re.Pattern[str]) -> None:
        self.requests: list[str] = []
        self.held: list[Route] = []
        self._hold = 0
        self._bodies: list[tuple[int, dict]] = []
        page.route(pattern, self._handle)

    def _handle(self, route: Route) -> None:
        self.requests.append(route.request.url)
        if self._hold:
            self._hold -= 1
            self.held.append(route)
            return
        if self._bodies:
            code, payload = self._bodies.pop(0)
            fulfill(route, payload, code)
            return
        route.continue_()

    def hold_next(self, n: int = 1) -> None:
        self._hold += n

    def fulfill_next(self, payload: dict, status: int = 200) -> None:
        self._bodies.append((status, payload))

    def release(self, index: int, payload: dict | None = None, status: int = 200) -> None:
        route = self.held[index]
        if payload is None:
            route.continue_()
        else:
            fulfill(route, payload, status)


class Traffic:
    """페이지 요청(메서드, URL, 사용자 헤더)과 폴링 요청이 끝난 수를 모은다."""

    def __init__(self, page: Page) -> None:
        self.items: list[tuple[str, str, str | None]] = []
        self.poll_finished = 0
        page.on("request", self._start)
        page.on("requestfinished", self._finish)
        page.on("requestfailed", self._finish)

    def _start(self, r) -> None:
        self.items.append((r.method, r.url, r.headers.get("x-user-id")))

    def _finish(self, r) -> None:
        if r.method == "GET" and POLL_URL.search(r.url):
            self.poll_finished += 1

    def mark(self) -> int:
        return len(self.items)

    def gets(self, pattern: re.Pattern[str], since: int = 0) -> list[tuple[str, str | None]]:
        return [(u, h) for m, u, h in self.items[since:] if m == "GET" and pattern.search(u)]

    def posts(self, pattern: re.Pattern[str], since: int = 0) -> list[tuple[str, str | None]]:
        return [(u, h) for m, u, h in self.items[since:] if m == "POST" and pattern.search(u)]

    def polls(self, since: int = 0) -> list[tuple[str, str | None]]:
        return self.gets(POLL_URL, since)

    def settled(self, outstanding: int = 0) -> bool:
        return self.poll_finished >= len(self.polls()) - outstanding


def wait_until(cond, page: Page, timeout_ms: int = 5000, what: str = "조건") -> None:
    waited = 0
    while not cond():
        if waited >= timeout_ms:
            raise AssertionError(f"{what}이(가) 시간 안에 채워지지 않았다")
        page.wait_for_timeout(50)
        waited += 50


def settle(page: Page, traffic: Traffic, outstanding: int = 0) -> None:
    """나간 폴링이 (붙잡은 것 빼고) 모두 끝나고 화면이 처리할 틈을 준다."""
    wait_until(lambda: traffic.settled(outstanding), page, what="폴링 응답")
    page.wait_for_timeout(200)


def pump_until(page: Page, traffic: Traffic, cond, what: str, rounds: int = 4) -> None:
    """조건이 찰 때까지 멈춘 브라우저 시계를 폴링 간격씩 움직인다(첫 폴링이 바로인지 2초 뒤인지
    spec이 정하지 않아, 그 둘 모두를 받아들이는 곳에서만 쓴다)."""
    for _ in range(rounds):
        for _ in range(30):
            if cond():
                return
            page.wait_for_timeout(50)
        page.clock.run_for(CALL_POLL_MS)
        settle(page, traffic)
    wait_until(cond, page, what=what)
