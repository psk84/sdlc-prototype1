"""스트리밍 화면 테스트 도우미 (KAN-48 PR 6a). Dev 화면 테스트와 QA가 같이 쓸 수 있다.

가짜 SSE 몸통:  page.route(STREAM_URL, fulfill_sse(sse(("status", {"seq": 1, "phase": "thinking"}),
                                                        done(2, "보낸 문장", "저장본"))))
done 전에 멈춘 스트림: FakeStep(response=..., deltas=HeldDeltas([LlmDelta("text", "끝")], gate)),
테스트 끝에 gate.set().
아바타 상태 순서: page.evaluate(RECORD_AVATAR) 뒤 보내고 page.evaluate(READ_AVATAR).
"""

from __future__ import annotations

import json
import threading

from app.application.ports import LlmDelta

STREAM_URL = "**/v1/conversations/*/messages/stream"


def sse(*events: tuple[str, dict], line_end: str = "\n") -> str:
    out = []
    for name, data in events:
        payload = json.dumps(data, ensure_ascii=False)
        out.append(f"event: {name}{line_end}data: {payload}{line_end}{line_end}")
    return "".join(out)


def fulfill_sse(body: str):
    def handler(route) -> None:
        route.fulfill(
            status=200,
            headers={"Content-Type": "text/event-stream; charset=utf-8"},
            body=body.encode("utf-8"),
        )

    return handler


def message(mid: str, role: str, content: str) -> dict:
    return {
        "id": mid,
        "role": role,
        "content": content,
        "created_at": "2026-12-12T03:00:00Z",
        "ai_generated": role == "assistant",
    }


def done(seq: int, user_text: str, answer: str) -> tuple[str, dict]:
    return (
        "done",
        {
            "seq": seq,
            "user_message": message("u-1", "user", user_text),
            "assistant_message": message("a-1", "assistant", answer),
            "todos_changed": False,
            "approvals_created": 0,
        },
    )


class HeldDeltas(list):
    """FakeLlm.stream이 조각을 다 알린 뒤 gate가 놓일 때까지(최대 10초) 막는다."""

    def __init__(self, items: list[LlmDelta], gate: threading.Event) -> None:
        super().__init__(items)
        self.gate = gate

    def __iter__(self):
        yield from super().__iter__()
        self.gate.wait(10)


# 아바타 data-state와 상태 글자가 바뀐 순서를 모은다. 한 번에 받은 몸통은 한 작업 안에서 그려지므로
# 지금 값이 아니라 바뀌기 전 값(oldValue)과 넣은 글자 노드를 모은다.
RECORD_AVATAR = """() => {
  window.__avatar = { states: [], labels: [] };
  const avatar = document.getElementById('avatar');
  const status = document.getElementById('avatar-status');
  new MutationObserver((records) => {
    for (const r of records) window.__avatar.states.push(r.oldValue);
  }).observe(avatar, { attributeFilter: ['data-state'], attributeOldValue: true });
  new MutationObserver((records) => {
    for (const r of records) for (const n of r.addedNodes) window.__avatar.labels.push(n.data);
  }).observe(status, { childList: true });
}"""

# 연달아 같은 값은 하나로. labels 앞에는 처음 글자 "준비됐어요"를 둔다.
READ_AVATAR = """() => {
  const squeeze = (all) => all.filter((s, i) => i === 0 || s !== all[i - 1]);
  const a = window.__avatar;
  const now = document.getElementById('avatar').getAttribute('data-state');
  return { states: squeeze([...a.states, now]), labels: squeeze(['준비됐어요', ...a.labels]) };
}"""
