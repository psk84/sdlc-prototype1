"""스트리밍 전송(KAN-46 spec 6장)을 읽는 시험 도우미.

Dev API 테스트, QA 인수 테스트, live 테스트가 같이 쓴다.

    events = stream_events(client, conversation_id, "안녕")   # 끝까지 읽음
    names(events)                    # ["status", "status", "text", ..., "done"]
    assert order_problems(events) == []                         # 6.5 순서 규칙

끊김은 `client.stream(...)`으로 열어 `iter_events(response)`에서 첫 이벤트만 읽고 `with`를 나간다.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from fastapi.testclient import TestClient

PHASES = ("thinking", "reading", "writing", "approval", "answering")  # spec 5.3
KEEPALIVE = "keepalive"  # 주석 줄 `: keepalive`. 이벤트가 아니다


@dataclass(frozen=True)
class SseEvent:
    name: str
    data: dict[str, Any]


def stream_path(conversation_id: str) -> str:
    return f"/v1/conversations/{conversation_id}/messages/stream"


def parse(lines: Iterable[str]) -> Iterator[SseEvent | str]:
    """SSE 줄을 이벤트로 나눈다. 주석 줄은 `KEEPALIVE` 같은 문자열(앞 `: ` 뺌)로 돌려준다."""
    name: str | None = None
    data: list[str] = []
    for raw in lines:
        line = raw.rstrip("\r\n")
        if line.startswith(":"):
            yield line[1:].strip()
        elif line.startswith("event:"):
            name = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data.append(line[len("data:") :].strip())
        elif line == "" and name is not None:
            yield SseEvent(name, json.loads("\n".join(data)))
            name, data = None, []
        elif line:
            raise AssertionError(f"6.3에 없는 줄: {line!r}")


def iter_events(response: Any) -> Iterator[SseEvent]:
    """열린 스트림 응답에서 이벤트만 차례로 꺼낸다(keepalive 주석은 건너뜀)."""
    for item in parse(response.iter_lines()):
        if isinstance(item, SseEvent):
            yield item


def stream_events(
    client: TestClient, conversation_id: str, content: str, user: str = "alice"
) -> list[SseEvent]:
    """스트림 전송을 끝까지 읽는다. 200이 아니면 AssertionError(본문 포함)."""
    with client.stream(
        "POST",
        stream_path(conversation_id),
        headers={"X-User-Id": user},
        json={"content": content},
    ) as response:
        if response.status_code != 200:
            raise AssertionError(f"{response.status_code} {response.read().decode()}")
        return list(iter_events(response))


def names(events: list[SseEvent]) -> list[str]:
    return [e.name for e in events]


def statuses(events: list[SseEvent]) -> list[str]:
    return [e.data["phase"] for e in events if e.name == "status"]


def answer_text(events: list[SseEvent]) -> str:
    """6.5 규칙 4: `status`마다 모은 글자를 지운다. 남는 것이 마지막 LLM 호출의 글자다."""
    text = ""
    for event in events:
        if event.name == "status":
            text = ""
        elif event.name == "text":
            text += event.data["delta"]
    return text


def order_problems(events: list[SseEvent]) -> list[str]:
    """6.4·6.5 규칙을 어긴 곳의 설명 목록. 빈 목록이면 지킴."""
    problems: list[str] = []
    if not events:
        return ["이벤트 없음"]
    first = events[0]
    if first.name != "status" or first.data.get("phase") != "thinking":
        problems.append(f"첫 이벤트가 status thinking이 아님: {first}")
    seqs = [e.data.get("seq") for e in events]
    if seqs != list(range(1, len(events) + 1)):
        problems.append(f"seq가 1부터 빈틈없이 늘지 않음: {seqs}")
    ends = [i for i, e in enumerate(events) if e.name in ("done", "error")]
    if ends != [len(events) - 1]:
        problems.append(f"끝 이벤트(done·error)가 마지막 하나가 아님: 위치 {ends}")
    answering = False  # 이번 LLM 호출에서 answering을 받았나
    for event in events:
        if event.name == "status":
            phase = event.data.get("phase")
            if set(event.data) != {"seq", "phase"} or phase not in PHASES:
                problems.append(f"status 칸이나 값이 틀림: {event.data}")
            answering = phase == "answering"
        elif event.name == "text":
            if not answering:
                problems.append(f"answering 없이 text: {event.data}")
        elif event.name not in ("done", "error"):
            problems.append(f"모르는 이벤트: {event.name}")
    return problems
