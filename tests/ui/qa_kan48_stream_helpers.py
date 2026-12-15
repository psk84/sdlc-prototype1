"""KAN-48 PR 6a(스트리밍 표시) QA 인수 테스트 공통 도우미.

QA는 애플리케이션 코드(`app/**`)와 화면 HTML·JS를 읽지 않았다. 선택자는 spec
`docs/specs/KAN-48/spec.md` 12.3 표와 PR #44 본문 "QA 메모"에 적힌 것만 쓴다.
기대 문구는 spec 3.7·11장 `AVATAR_LABELS`, 정책서 8장 "화면 문구"에서 옮겼다.
이벤트 모양은 KAN-46 spec 6.3·6.4.

스트림 몸통을 조금씩 흘리거나 열어 둔 채로 두어야 하는 테스트(SSE 읽기 규칙 5.3,
45초 감시 W-9, 끊김 확인 일정 5.6)는 `page.route`의 `fulfill`이 몸통을 한 번에 넘겨서
재현할 수 없다. 그래서 `FETCH_STUB`을 `add_init_script`로 넣어, 화면이 스트림 경로에
`fetch`를 부르면 테스트가 쥔 `ReadableStream` 응답을 돌려준다(spec 6.1 "`fetch` +
`response.body` 읽기", 5.3). 화면 코드는 바꾸지 않고 네트워크 자리만 바꾼다.
다른 요청은 실제 `fetch`로 간다.
"""

from __future__ import annotations

import json
import re

from playwright.sync_api import Locator, Page

# ---- 기대 문구 ----

# spec 3.7 표, 11장 AVATAR_LABELS
AVATAR_LABELS = {
    "idle": "준비됐어요",
    "thinking": "생각하는 중",
    "reading": "할 일 보는 중",
    "writing": "할 일 바꾸는 중",
    "approval": "승인 요청 만드는 중",
    "answering": "답 쓰는 중",
    "checking": "답을 확인하는 중",
}
AVATAR_STATES = tuple(AVATAR_LABELS)
PHASES = ("thinking", "reading", "writing", "approval", "answering")  # KAN-46 spec 6.4

# 정책서 8장 화면 문구 (POL-23)
TEXT = {
    "UNAUTHORIZED": "사용자 ID를 확인해 주세요. 영문, 숫자, -, _ 로 64자까지 쓸 수 있어요.",
    "INVALID_REQUEST": (
        "입력을 확인해 주세요. 메시지는 4,000자, 할 일 제목은 200자까지 쓸 수 있어요."
    ),
    "CONVERSATION_NOT_FOUND": "대화를 찾을 수 없어요. 목록을 새로 고쳤어요.",
    "DAILY_LIMIT_EXCEEDED": (
        "오늘 보낼 수 있는 메시지 100개를 다 썼어요. 한국 시간 자정에 다시 쓸 수 있어요."
    ),
    "SEND_IN_PROGRESS": "앞 메시지에 답하는 중이에요. 답이 온 뒤 다시 보내 주세요.",
    "LLM_UNAVAILABLE": "비서가 지금 답할 수 없어요. 잠시 뒤 다시 보내 주세요.",
    "INTERNAL_ERROR": "문제가 생겼어요. 잠시 뒤 다시 시도해 주세요.",
}
TEXT_TYPING = "답하는 중…"  # AC6-4
TEXT_AI_BADGE = "AI 답변"  # KAN-42 spec 5.3

# ---- 요청 경로 ----

STREAM_PATH = re.compile(r"/v1/conversations/[^/?]+/messages/stream(\?|$)")
SYNC_SEND_PATH = re.compile(r"/v1/conversations/[^/?]+/messages(\?|$)")  # POST면 동기 전송
CONVERSATION_LIST = re.compile(r"/v1/conversations(\?|$)")
TODO_LIST = re.compile(r"/v1/todos(\?|$)")
TODO_BRIEFING = re.compile(r"/v1/todos/briefing(\?|$)")
APPROVAL_LIST = re.compile(r"/v1/approvals(\?|$)")


def messages_path(conversation_id: str) -> re.Pattern[str]:
    return re.compile(rf"/v1/conversations/{re.escape(conversation_id)}/messages(\?|$)")


# ---- 화면 요소 (spec 12.3, PR #44 QA 메모) ----


def avatar(page: Page) -> Locator:
    return page.locator("#avatar")


def avatar_status(page: Page) -> Locator:
    return page.locator("#avatar-status")


def drafts(page: Page) -> Locator:
    return page.locator("#stream-list li.draft")


def user_draft(page: Page) -> Locator:
    return page.locator("#stream-list li.draft.draft-user")


def assistant_draft(page: Page) -> Locator:
    return page.locator("#stream-list li.draft.draft-assistant")


def stored_messages(page: Page) -> Locator:
    return page.locator("#message-list li.message")


def typing(page: Page) -> Locator:
    return page.locator("#typing")


def notice(page: Page) -> Locator:
    return page.locator("#notice")


def input_box(page: Page) -> Locator:
    return page.locator("#message-input")


def send_btn(page: Page) -> Locator:
    return page.locator("#send-button")


def select_conversation(page: Page, conversation_id: str) -> None:
    row = page.locator(f'#conversation-list li.conversation[data-id="{conversation_id}"]')
    row.click()
    row.and_(page.locator('[aria-current="true"]')).wait_for()


def active_id(page: Page) -> str:
    return page.evaluate("() => document.activeElement && document.activeElement.id")


def input_read_only(page: Page) -> bool:
    return page.evaluate("() => document.getElementById('message-input').readOnly")


# ---- SSE 몸통 ----


def sse_block(name: str, data: dict, line_end: str = "\n") -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {name}{line_end}data: {payload}{line_end}{line_end}"


def status(seq: int, phase: str) -> str:
    return sse_block("status", {"seq": seq, "phase": phase})


def text(seq: int, delta: str) -> str:
    return sse_block("text", {"seq": seq, "delta": delta})


def error(seq: int, code: str) -> str:
    return sse_block("error", {"seq": seq, "error": {"code": code, "message": "x"}})


def stored(mid: str, role: str, content: str) -> dict:
    return {
        "id": mid,
        "role": role,
        "content": content,
        "created_at": "2026-12-12T03:00:00Z",
        "ai_generated": role == "assistant",
    }


def done(seq: int, user_text: str, answer: str, uid: str = "qa-u-1", aid: str = "qa-a-1") -> str:
    return sse_block(
        "done",
        {
            "seq": seq,
            "user_message": stored(uid, "user", user_text),
            "assistant_message": stored(aid, "assistant", answer),
            "todos_changed": False,
            "approvals_created": 0,
        },
    )


def fulfill_body(body: str, content_type: str = "text/event-stream; charset=utf-8"):
    def handler(route) -> None:
        route.fulfill(status=200, headers={"Content-Type": content_type}, body=body.encode("utf-8"))

    return handler


def fulfill_json_error(status_code: int, code: str):
    def handler(route) -> None:
        route.fulfill(
            status=status_code,
            headers={"Content-Type": "application/json"},
            body=json.dumps({"error": {"code": code, "message": "x"}}),
        )

    return handler


# ---- 테스트가 쥔 스트림 (위 머리말) ----

FETCH_STUB = r"""(() => {
  const realFetch = window.fetch.bind(window);
  const enc = new TextEncoder();
  const S = (window.__sse = { calls: 0, urls: [], bodies: [], aborted: false, cancelled: false,
                              ctrl: null, contentType: 'text/event-stream; charset=utf-8' });
  S.push = (t) => S.ctrl.enqueue(enc.encode(t));
  S.pushBytes = (a) => S.ctrl.enqueue(new Uint8Array(a));
  S.close = () => S.ctrl.close();
  S.fail = () => S.ctrl.error(new TypeError('network'));
  window.fetch = (input, init) => {
    const url = input instanceof Request ? input.url : String(input);
    if (!/\/messages\/stream(\?|$)/.test(url)) return realFetch(input, init);
    S.calls += 1; S.urls.push(url); S.bodies.push(init && init.body ? String(init.body) : null);
    S.aborted = false; S.cancelled = false;
    const stream = new ReadableStream({
      start(c) { S.ctrl = c; },
      cancel() { S.cancelled = true; },
    });
    const signal = init && init.signal;
    if (signal) signal.addEventListener('abort', () => {
      S.aborted = true;
      try { S.ctrl.error(new DOMException('aborted', 'AbortError')); } catch (e) {}
    });
    const headers = { 'Content-Type': S.contentType };
    return Promise.resolve(new Response(stream, { status: 200, headers }));
  };
})();"""


class HeldStream:
    """`FETCH_STUB`을 넣은 페이지의 스트림을 조종한다."""

    def __init__(self, page: Page) -> None:
        self.page = page

    @property
    def calls(self) -> int:
        return self.page.evaluate("() => window.__sse.calls")

    @property
    def last_url(self) -> str:
        return self.page.evaluate("() => window.__sse.urls[window.__sse.urls.length - 1]")

    @property
    def last_body(self) -> dict:
        return json.loads(
            self.page.evaluate("() => window.__sse.bodies[window.__sse.bodies.length - 1]")
        )

    @property
    def conversation_id(self) -> str:
        m = re.search(r"/conversations/([^/]+)/messages/stream", self.last_url)
        assert m, self.last_url
        return m.group(1)

    def opened(self) -> bool:
        return self.page.evaluate("() => window.__sse.ctrl !== null && window.__sse.calls > 0")

    def push(self, chunk: str) -> None:
        self.page.evaluate("(t) => window.__sse.push(t)", chunk)

    def push_bytes(self, data: bytes) -> None:
        self.page.evaluate("(a) => window.__sse.pushBytes(a)", list(data))

    def close(self) -> None:
        self.page.evaluate("() => window.__sse.close()")

    def fail(self) -> None:
        self.page.evaluate("() => window.__sse.fail()")

    def flag(self, name: str) -> bool:
        return self.page.evaluate(f"() => window.__sse.{name}")

    def set_content_type(self, value: str) -> None:
        self.page.evaluate("(v) => { window.__sse.contentType = v; }", value)


class Requests:
    """페이지가 보낸 요청(메서드, URL)을 차례로 모은다."""

    def __init__(self, page: Page) -> None:
        self.items: list[tuple[str, str]] = []
        page.on("request", lambda r: self.items.append((r.method, r.url)))

    def mark(self) -> int:
        return len(self.items)

    def since(self, mark: int = 0) -> list[tuple[str, str]]:
        return self.items[mark:]

    def count(self, pattern: re.Pattern[str], method: str = "GET", since: int = 0) -> int:
        return sum(1 for m, u in self.items[since:] if m == method and pattern.search(u))


# ---- 아바타 기록 ----

# 상태 글자 칸(#avatar-status)이 바뀐 기록을 그대로(같은 글자 반복도) 모은다. 한 번에 받은 몸통은 한
# 작업 안에서 그려지므로 지금 값이 아니라 바뀌기 전 값과 넣은 글자를 모은다.
RECORD_RAW = """() => {
  window.__qa = { states: [], writes: [] };
  const a = document.getElementById('avatar');
  const s = document.getElementById('avatar-status');
  new MutationObserver((rs) => { for (const r of rs) window.__qa.states.push(r.oldValue); })
    .observe(a, { attributeFilter: ['data-state'], attributeOldValue: true });
  new MutationObserver((rs) => {
    for (const r of rs) {
      if (r.type === 'characterData') window.__qa.writes.push(r.target.data);
      else for (const n of r.addedNodes) window.__qa.writes.push(n.textContent);
    }
  }).observe(s, { childList: true, characterData: true, subtree: true });
}"""

READ_RAW = """() => ({
  states: [...window.__qa.states, document.getElementById('avatar').getAttribute('data-state')],
  writes: window.__qa.writes,
})"""


def squeeze(seq: list) -> list:
    return [x for i, x in enumerate(seq) if i == 0 or x != seq[i - 1]]
