"""실제 모델 확인 스크립트 (KAN-46 spec 11.4). 사람이 자기 맥북에서 돌린다(클라우드에는 키가 없다).

    uv run python scripts/check_llm.py            # 답 글자도 찍는다(자기 터미널)
    uv run python scripts/check_llm.py --quiet    # 답 글자는 찍지 않는다

로컬 `.env`(또는 환경 변수)의 `ANTHROPIC_API_KEY`, `ASSISTANT_LLM_MODEL`로 메모리 SQLite 앱을 만들고
(1) 할 일 추가 요청 (2) 같은 대화로 두 번째 요청 (3) 같은 대화로 스트림 전송(KAN-50)을 한다.
단계마다 결과(성공/코드), `stop_reason`, 사용량 네 칸을 찍고, 스트림은 이벤트 이름 순서도 찍는다.
둘째 요청의 `cache_read`가 0보다 크면 캐시 적중이다(AC18-8, SQ-3).
키와 모델 이름은 찍지 않는다. 하나라도 실패하면 종료 코드 1. 실제 호출이라 비용이 든다.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path
from typing import TextIO

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # 패키지로 설치하지 않으므로 repo 루트를 import 경로에 둔다
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.adapters.outbound.llm.anthropic_llm import LlmConfigError  # noqa: E402
from app.application.ports import LlmPort  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

USER_ID = "check-llm"
TODO_WORD = "우유"
STEPS = (
    ("할 일 추가", "우유 사기 할 일 추가해줘"),
    ("같은 대화 두 번째", "지금 할 일 목록을 알려줘"),
)
STREAM_STEP = ("스트림 전송", "오늘 할 일을 짧게 정리해줘")
PHASES = ("thinking", "reading", "writing", "approval", "answering")  # KAN-46 spec 5.3
USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read", "cache_write")
_FIELD = re.compile(r"(\w+)=(\S+)")


class _CallLog(logging.Handler):
    """`app.llm`의 `llm call ok` 줄(숫자만 담김, spec 9장)에서 stop_reason과 사용량을 모은다."""

    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.calls: list[dict[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if message.startswith("llm call ok "):
            self.calls.append(dict(_FIELD.findall(message)))


def build_app(settings: Settings | None = None, llm: LlmPort | None = None) -> FastAPI:
    """실제 어댑터 앱. 설정이 없으면 `.env`를 읽되 공급자는 anthropic, DB는 메모리로 고정한다.

    리마인더 확인 작업과 통화 작업은 끈다: 메모리 SQLite는 연결 하나라 작업 스레드가 같은 연결로
    트랜잭션을 열면 요청이 500이 된다 (KAN-47 spec 6.5, Review R-1; KAN-56 spec 6.3,
    Review 10a R-1).
    """
    settings = settings or Settings(
        llm_provider="anthropic",
        database_url="sqlite://",
        reminder_check_interval_seconds=0,
        call_tick_seconds=0,
    )
    return create_app(settings=settings, llm=llm)


def _usage_text(calls: list[dict[str, str]]) -> tuple[str, int]:
    totals = {k: sum(int(c.get(k, 0)) for c in calls) for k in USAGE_KEYS}
    stops = ",".join(c.get("stop_reason", "-") for c in calls) or "-"
    numbers = " ".join(f"{k}={totals[k]}" for k in USAGE_KEYS)
    return f"stop_reason={stops} {numbers} llm_calls={len(calls)}", totals["cache_read"]


def read_events(lines: list[str]) -> list[tuple[str, dict]]:
    """SSE 줄(KAN-46 spec 6.3)을 (이벤트 이름, data) 목록으로. 주석 줄(keepalive)은 건너뛴다."""
    events: list[tuple[str, dict]] = []
    name, data = None, ""
    for line in lines:
        if line.startswith("event:"):
            name = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data = line[len("data:") :].strip()
        elif not line and name is not None:
            events.append((name, json.loads(data)))
            name, data = None, ""
    return events


def order_problem(events: list[tuple[str, dict]]) -> str | None:
    """6.5 순서 규칙을 어긴 첫 곳. 지키면 None."""
    if not events or events[0] != ("status", {"seq": 1, "phase": "thinking"}):
        return "첫 이벤트가 status thinking이 아님"
    if [d.get("seq") for _, d in events] != list(range(1, len(events) + 1)):
        return "seq가 1부터 빈틈없이 늘지 않음"
    if [n for n, _ in events if n in ("done", "error")] != [events[-1][0]]:
        return "끝 이벤트가 마지막 하나가 아님"
    answering = False
    for name, data in events:
        if name == "status":
            if data.get("phase") not in PHASES:
                return f"모르는 단계 {data.get('phase')}"
            answering = data["phase"] == "answering"
        elif name == "text" and not answering:
            return "answering 없이 text"
    return None


def event_names(events: list[tuple[str, dict]]) -> str:
    """이벤트 이름 순서. status는 단계를 붙이고, 이어지는 text는 개수로 줄인다."""
    parts: list[str] = []
    texts = 0
    for name, data in events:
        if name == "text":
            texts += 1
            continue
        if texts:
            parts.append(f"text×{texts}")
            texts = 0
        parts.append(f"status:{data['phase']}" if name == "status" else name)
    if texts:
        parts.append(f"text×{texts}")
    return " ".join(parts)


def _stream_step(
    client: TestClient, conversation_id: str, headers: dict, log: _CallLog, out: TextIO, quiet: bool
) -> bool:
    """(3) 스트림 전송. 200, 끝 이벤트 done, 6.5 순서를 지키면 성공."""
    number, (name, content) = len(STEPS) + 1, STREAM_STEP
    start = len(log.calls)
    with client.stream(
        "POST",
        f"/v1/conversations/{conversation_id}/messages/stream",
        headers=headers,
        json={"content": content},
    ) as response:
        if response.status_code != 200:
            code = json.loads(response.read()).get("error", {}).get("code", "-")
            usage, _ = _usage_text(log.calls[start:])
            print(f"[{number}] {name}: 실패 {response.status_code} {code} {usage}", file=out)
            return False
        events = read_events(list(response.iter_lines()))
    usage, _ = _usage_text(log.calls[start:])
    problem = order_problem(events)
    last_name, last = events[-1] if events else ("-", {})
    if problem is None and last_name == "done":
        print(f"[{number}] {name}: 성공 {usage}", file=out)
    else:
        code = last.get("error", {}).get("code", "-") if last_name == "error" else "-"
        print(f"[{number}] {name}: 실패 {last_name} {code} {usage}", file=out)
    print(f"    이벤트: {event_names(events)}", file=out)
    if problem is not None:
        print(f"    순서: 실패 ({problem})", file=out)
    if last_name == "done" and not quiet:
        print(f"    답: {last['assistant_message']['content']}", file=out)
    return problem is None and last_name == "done"


def run_checks(app: FastAPI, out: TextIO, quiet: bool = False) -> int:
    """두 요청과 스트림 전송을 하고 결과를 찍는다. 모두 성공이면 0, 하나라도 실패면 1."""
    log = _CallLog()
    llm_logger = logging.getLogger("app.llm")
    old_level = llm_logger.level
    llm_logger.addHandler(log)
    llm_logger.setLevel(logging.INFO)
    failed = False
    second_cache_read: int | None = None
    try:
        with TestClient(app) as client:
            headers = {"X-User-Id": USER_ID}
            mode = client.get("/health").json().get("llm_mode")
            print(f"[0] 모드: {mode}", file=out)
            if mode != "real":
                print("    실패: 실제 모델 모드가 아니에요", file=out)
                return 1
            created = client.post("/v1/conversations", headers=headers, json={})
            if created.status_code != 201:
                print(f"[0] 대화 만들기: 실패 {created.status_code}", file=out)
                return 1
            conversation_id = created.json()["id"]
            for number, (name, content) in enumerate(STEPS, start=1):
                start = len(log.calls)
                response = client.post(
                    f"/v1/conversations/{conversation_id}/messages",
                    headers=headers,
                    json={"content": content},
                )
                usage, cache_read = _usage_text(log.calls[start:])
                if response.status_code == 201:
                    print(f"[{number}] {name}: 성공 {usage}", file=out)
                    if not quiet:
                        answer = response.json()["assistant_message"]["content"]
                        print(f"    답: {answer}", file=out)
                else:
                    code = response.json().get("error", {}).get("code", "-")
                    result = f"실패 {response.status_code} {code}"
                    print(f"[{number}] {name}: {result} {usage}", file=out)
                    failed = True
                    continue
                if number == 1:
                    todos = client.get("/v1/todos", headers=headers).json()["items"]
                    titles = [t["title"] for t in todos]
                    if any(TODO_WORD in t for t in titles):
                        print(f"    할 일 확인: 성공 ('{TODO_WORD}'가 든 할 일이 생김)", file=out)
                    else:
                        print(f"    할 일 확인: 실패 ('{TODO_WORD}'가 든 할 일이 없음)", file=out)
                        failed = True
                if number == 2:
                    second_cache_read = cache_read
            if not _stream_step(client, conversation_id, headers, log, out, quiet):
                failed = True
    finally:
        llm_logger.removeHandler(log)
        llm_logger.setLevel(old_level)
    if second_cache_read is not None:
        if second_cache_read > 0:
            print(f"캐시: 캐시 적중 (둘째 요청 cache_read={second_cache_read})", file=out)
        else:
            print("캐시: 캐시 안 맞음 (SQ-3 참고)", file=out)
    print("결과: " + ("실패 있음" if failed else "모두 성공"), file=out)
    return 1 if failed else 0


def main(argv: list[str] | None = None, out: TextIO = sys.stdout) -> int:
    parser = argparse.ArgumentParser(description="로컬 실제 모델 확인 (KAN-46 spec 11.4)")
    parser.add_argument("--quiet", action="store_true", help="답 글자를 찍지 않는다")
    args = parser.parse_args(argv)
    try:
        app = build_app()
    except (LlmConfigError, ValidationError) as exc:
        # 두 오류 문장 모두 변수 이름과 규칙만 담는다(값 없음, spec 4.8)
        print(f"설정 오류: {exc}", file=out)
        return 1
    try:
        return run_checks(app, out, quiet=args.quiet)
    finally:
        app.state.container.engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
