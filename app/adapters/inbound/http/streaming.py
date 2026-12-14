"""스트리밍 전송 (KAN-50, KAN-46 spec 6·7장). Server-Sent Events로 진행 상태, 답 글자, 끝을 보낸다.

준비(입력 검사 + ①)와 작업자 시작을 한 스레드 호출 안에서 한다. 준비가 끝난 뒤 작업자를 시작하지
못하면 그 자리에서 전송 표시를 푼다(PR 2a 리뷰: 표시가 만료될 때까지 409가 나지 않게).
작업자 스레드는 `chat.run`(② + ③)을 돌고, `SseSink`가 이벤트마다 `seq`를 매겨 이벤트 루프의
큐로 넘긴다. 화면이 끊겨도 작업자는 끝까지 돌아 답을 저장한다(Q-28).
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from app.adapters.inbound.http.errors import INTERNAL_MESSAGE
from app.adapters.inbound.http.schemas import MessageOut
from app.application.chat_service import ChatService, PreparedSend
from app.application.ports import ProgressPhase
from app.domain.errors import DomainError, LlmUnavailableError

logger = logging.getLogger("app.stream")

KEEPALIVE_S = 15.0  # 이 시간 동안 보낼 이벤트가 없으면 주석 줄 (W-4)
KEEPALIVE = ": keepalive\n\n"
HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
END_EVENTS = frozenset({"done", "error"})
Event = tuple[str, dict[str, Any]]
# 큐에서 이벤트 하나를 꺼낸다. timeout_s 안에 없으면 None (테스트는 가상 시간으로 바꿔 넣는다)
GetEvent = Callable[["asyncio.Queue[Event]", float], Awaitable[Event | None]]


def format_event(name: str, data: dict[str, Any]) -> str:
    """6.3 형식. JSON은 UTF-8 그대로 한 줄, `id:`·`retry:` 줄 없음."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {name}\ndata: {payload}\n\n"


def _error(exc: DomainError) -> dict[str, Any]:
    return {"error": {"code": exc.code, "message": exc.message}}


class SseSink:
    """ProgressSink 구현. 예외를 내지 않고, 끊긴 뒤(`detached`)의 이벤트는 조용히 버린다."""

    def __init__(self, put: Callable[[Event], None]) -> None:
        self._put = put
        self._lock = threading.Lock()
        self.seq = 0
        self.detached = False

    def status(self, phase: ProgressPhase) -> None:
        self.emit("status", {"phase": phase.value})

    def text(self, delta: str) -> None:
        self.emit("text", {"delta": delta})

    def emit(self, name: str, data: dict[str, Any]) -> None:
        with self._lock:
            if self.detached:
                return
            self.seq += 1
            event = name, {"seq": self.seq, **data}
        try:
            self._put(event)
        except Exception:  # 이벤트 루프가 이미 닫힘 등. 작업자를 멈추지 않는다
            self.detach()

    def close_with(self, name: str, data: dict[str, Any], seq: int) -> Event | None:
        """안전 상한의 끝 이벤트. `seq`는 화면이 받은 마지막 번호 다음, 그 뒤 이벤트는 모두 버린다.

        작업자가 번호를 매겼지만 큐에 닿지 않은 이벤트는 버려지므로 화면의 `seq`에 빈틈이 없다(R-1).
        """
        with self._lock:
            if self.detached:
                return None
            self.detached = True
            self.seq = seq  # 끝 로그의 events는 화면이 받은 수
            return name, {"seq": seq, **data}

    def detach(self) -> None:
        with self._lock:
            self.detached = True


def run_stream(chat: ChatService, prep: PreparedSend, sink: SseSink) -> None:
    """작업자 본문: 끝나면 done, 도메인 오류면 그 코드의 error, 그 밖은 INTERNAL_ERROR."""
    started = time.perf_counter()
    rounds: object = "-"
    code = "-"
    try:
        result = chat.run(prep, sink)  # 실패하면 run이 전송 표시를 풀고 다시 올린다
        rounds = result.llm_rounds
        sink.emit(
            "done",
            {
                "user_message": MessageOut.of(result.user_message).model_dump(mode="json"),
                "assistant_message": MessageOut.of(result.assistant_message).model_dump(
                    mode="json"
                ),
                "todos_changed": result.todos_changed,
                "approvals_created": result.approvals_created,
            },
        )
    except DomainError as exc:
        code = exc.code
        sink.emit("error", _error(exc))
    except Exception as exc:  # 예외 종류만 남긴다 (POL-17)
        code = "INTERNAL_ERROR"
        logger.error("stream worker failed type=%s", type(exc).__name__)
        sink.emit("error", {"error": {"code": code, "message": INTERNAL_MESSAGE}})
    logger.info(
        "stream end user_id=%s outcome=%s error_code=%s llm_rounds=%s events=%d "
        "duration_ms=%.1f detached=%s",
        prep.user_id,
        "done" if code == "-" else "error",
        code,
        rounds,
        sink.seq,
        (time.perf_counter() - started) * 1000,
        str(sink.detached).lower(),
    )


async def _get(queue: asyncio.Queue[Event], timeout_s: float) -> Event | None:
    try:
        return await asyncio.wait_for(queue.get(), timeout_s)
    except TimeoutError:
        return None


async def event_stream(
    queue: asyncio.Queue[Event],
    sink: SseSink,
    limit_s: float,
    *,
    keepalive_s: float = KEEPALIVE_S,
    clock: Callable[[], float] = time.monotonic,
    get: GetEvent = _get,
) -> AsyncIterator[str]:
    """큐의 이벤트를 6.3 형식으로 보낸다. 끝 이벤트 뒤 닫고, 상한 안에 끝이 없으면 error(W-13)."""
    deadline = clock() + limit_s
    ended = False
    sent = 0  # 화면에 보낸 마지막 seq
    try:
        while not ended:
            remaining = deadline - clock()
            if remaining <= 0:
                for _ in range(queue.qsize()):  # 이미 큐에 온 이벤트(done 포함)를 먼저 보낸다 (R-1)
                    item = queue.get_nowait()
                    ended, sent = item[0] in END_EVENTS, item[1]["seq"]
                    yield format_event(*item)
                    if ended:
                        return
                event = sink.close_with("error", _error(LlmUnavailableError()), sent + 1)
                ended = True
                if event is not None:
                    yield format_event(*event)
                return
            item = await get(queue, min(keepalive_s, remaining))
            if item is None:
                if clock() < deadline:
                    yield KEEPALIVE  # 이벤트가 아니므로 seq가 없다
                continue
            ended, sent = item[0] in END_EVENTS, item[1]["seq"]
            yield format_event(*item)
    finally:
        if not ended:  # 끝 이벤트 전에 닫힘(화면이 끊김). 작업자는 계속 돈다
            sink.detach()


class StreamRunner:
    """열린 스트림 하나에 데몬 작업자 스레드 하나 (W-12). 테스트는 `join_all`로 기다린다."""

    def __init__(self) -> None:
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()

    def start(self, target: Callable[[], None]) -> None:
        thread = threading.Thread(target=target, name="stream-worker", daemon=True)
        thread.start()
        with self._lock:
            self._threads = [t for t in self._threads if t.is_alive()] + [thread]

    def join_all(self, timeout_s: float) -> bool:
        """진행 중인 작업자를 기다린다. 모두 끝났으면 True."""
        end = time.monotonic() + timeout_s
        with self._lock:
            threads = list(self._threads)
        for thread in threads:
            thread.join(max(0.0, end - time.monotonic()))
        return not any(t.is_alive() for t in threads)


def _prepare_and_start(
    runner: StreamRunner,
    chat: ChatService,
    sink: SseSink,
    user_id: str,
    conversation_id: str,
    content: str,
) -> None:
    prep = chat.prepare(user_id, conversation_id, content)  # 도메인 오류는 JSON 에러 (6.2)
    try:
        runner.start(lambda: run_stream(chat, prep, sink))
    except BaseException:
        chat.abandon(prep)  # 작업자가 없으면 run이 표시를 풀지 못한다
        raise


async def open_stream(
    runner: StreamRunner,
    chat: ChatService,
    user_id: str,
    conversation_id: str,
    content: str,
    limit_s: float,
) -> StreamingResponse:
    """응답을 돌려주기 전에 작업자를 시작한다. 첫 `thinking`은 LLM 호출 전에 큐에 들어간다."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Event] = asyncio.Queue()
    sink = SseSink(lambda event: loop.call_soon_threadsafe(queue.put_nowait, event))
    try:
        await run_in_threadpool(
            _prepare_and_start, runner, chat, sink, user_id, conversation_id, content
        )
    except asyncio.CancelledError:
        sink.detach()  # 준비 중 끊김. 작업자가 시작됐다면 끝까지 돈다
        raise
    return StreamingResponse(
        event_stream(queue, sink, limit_s), media_type="text/event-stream", headers=HEADERS
    )
