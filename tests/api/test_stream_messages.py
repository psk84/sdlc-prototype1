"""스트리밍 전송 (KAN-50, KAN-46 spec 6·7장): SSE 단위와 HTTP 경로.

단위(이벤트 형식, `SseSink`, keepalive·안전 상한은 가상 시간)와 `AC22` API 테스트.
스레드 시점에 기대지 않는다: 작업자는 `FakeStep(wait=Event)`로 막고, 끝은 `join_all`로 기다린다.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import Any

import pytest

from app.adapters.inbound.http import streaming
from app.adapters.inbound.http.errors import INTERNAL_MESSAGE
from app.adapters.inbound.http.streaming import (
    KEEPALIVE,
    SseSink,
    StreamRunner,
    event_stream,
    format_event,
)
from app.adapters.outbound.llm.fake import FakeStep
from app.adapters.outbound.persistence.orm import SendLeaseRow
from app.application.ports import LlmDelta, LlmResponse, ProgressPhase, ToolCall
from app.config import Settings
from app.domain.errors import DailyLimitExceededError, LlmUnavailableError
from tests import sse
from tests.conftest import headers

JOIN_S = 10.0  # 작업자를 기다리는 상한. 막힌 FakeStep은 10초 뒤 스스로 풀린다


def _conv(client, user: str = "alice") -> str:
    return client.post("/v1/conversations", headers=headers(user), json={}).json()["id"]


def _tool(name: str, args: dict[str, Any], call_id: str | None = None) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(call_id or f"c-{name}", name, args)])


def _seed_todo(container, title: str, user: str = "alice") -> str:
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
        return todo.id


def _messages(client, cid: str, user: str = "alice") -> list[dict[str, Any]]:
    return client.get(f"/v1/conversations/{cid}/messages", headers=headers(user)).json()["items"]


def _todos(client, user: str = "alice") -> list[dict[str, Any]]:
    return client.get("/v1/todos", headers=headers(user)).json()["items"]


def _lease_count(container, user: str = "alice") -> int:
    with container.uow_factory() as uow:
        return uow.session.query(SendLeaseRow).filter(SendLeaseRow.user_id == user).count()


def _post_stream(client, cid: str, content: str = "안녕", user: str = "alice", **kw):
    return client.post(
        sse.stream_path(cid), headers=kw.pop("hdrs", headers(user)), json={"content": content}
    )


# ---------------------------------------------------------------- 단위: 형식과 sink


def test_format_event_is_one_json_line_in_utf8_without_id_or_retry():
    text = format_event("text", {"seq": 3, "delta": "안녕\n하"})
    assert text == 'event: text\ndata: {"seq":3,"delta":"안녕\\n하"}\n\n'
    assert "id:" not in text and "retry:" not in text


def test_sink_numbers_events_from_one_and_drops_after_detach():
    got: list[Any] = []
    sink = SseSink(got.append)
    sink.status(ProgressPhase.THINKING)
    sink.text("안녕")
    sink.detach()
    sink.status(ProgressPhase.ANSWERING)  # 끊긴 뒤: 버림, seq도 늘지 않음
    assert got == [
        ("status", {"seq": 1, "phase": "thinking"}),
        ("text", {"seq": 2, "delta": "안녕"}),
    ]
    assert sink.seq == 2 and sink.detached


def test_sink_never_raises_when_the_event_loop_is_gone():
    # spec 5.3 첫 항목: 구현체는 예외를 내지 않는다. 하네스는 sink 호출을 감싸지 않는다
    def closed(_event):
        raise RuntimeError("Event loop is closed")

    sink = SseSink(closed)
    sink.status(ProgressPhase.THINKING)
    sink.text("버려짐")
    assert sink.detached


def test_close_with_gives_the_next_sent_seq_and_stops_later_events():
    got: list[Any] = []
    sink = SseSink(got.append)
    sink.status(ProgressPhase.THINKING)
    assert sink.close_with("error", {"x": 1}, 2) == ("error", {"seq": 2, "x": 1})
    sink.text("늦은 글자")
    assert sink.close_with("error", {}, 3) is None
    assert len(got) == 1 and sink.seq == 2


# ---------------------------------------------------------------- 단위: 생성기 (가상 시간)


class Script:
    """event_stream의 `get`·`clock` 대신. 각본: 이벤트(바로 줌) 또는 None(timeout만큼 기다림)."""

    def __init__(self, items: list[Any]) -> None:
        self.items = list(items)
        self.now = 1000.0
        self.waits: list[float] = []

    def clock(self) -> float:
        return self.now

    async def get(self, _queue, timeout_s: float):
        self.waits.append(timeout_s)
        item = self.items.pop(0) if self.items else None
        if item is None:
            self.now += timeout_s
        return item


def _drain(script: Script, sink: SseSink, limit_s: float = 90.0) -> list[str]:
    async def go() -> list[str]:
        gen = event_stream(
            asyncio.Queue(), sink, limit_s, keepalive_s=15.0, clock=script.clock, get=script.get
        )
        return [chunk async for chunk in gen]

    return asyncio.run(go())


def test_keepalive_comment_after_15_seconds_without_events_has_no_seq():
    sink = SseSink(lambda _e: None)
    done = ("done", {"seq": 2})
    out = _drain(Script([("status", {"seq": 1, "phase": "thinking"}), None, None, done]), sink)
    assert out[1:3] == [KEEPALIVE, KEEPALIVE] and KEEPALIVE == ": keepalive\n\n"
    assert out[-1] == format_event(*done)
    assert not sink.detached  # 끝 이벤트까지 보냈다


def test_safety_limit_sends_llm_unavailable_and_closes():
    # W-13: 시작부터 SEND_LEASE_SECONDS 안에 끝 이벤트가 없으면 error로 닫는다
    sink = SseSink(lambda _e: None)
    sink.status(ProgressPhase.THINKING)  # 작업자가 보낸 seq 1
    script = Script([("status", {"seq": 1, "phase": "thinking"})])
    out = _drain(script, sink, limit_s=40.0)
    error = LlmUnavailableError()
    expected = {"seq": 2, "error": {"code": error.code, "message": error.message}}
    assert out == [
        format_event("status", {"seq": 1, "phase": "thinking"}),
        KEEPALIVE,
        KEEPALIVE,
        format_event("error", expected),
    ]
    assert script.waits == [15.0, 15.0, 15.0, 10.0]  # 마지막 기다림은 남은 시간만큼
    assert sink.detached  # 작업자의 늦은 이벤트는 버린다
    sink.text("늦음")
    assert sink.seq == 2


def _drain_queue_at_limit(sink: SseSink, queue: asyncio.Queue, limit_s: float = 90.0) -> list[str]:
    """큐에서 하나를 꺼내는 순간 상한이 지나간다(작업자 이벤트가 큐에 더 쌓여 있음)."""
    now = [1000.0]

    async def get(q, _timeout_s):
        item = q.get_nowait()
        now[0] += limit_s
        return item

    async def go() -> list[str]:
        gen = event_stream(queue, sink, limit_s, clock=lambda: now[0], get=get)
        return [chunk async for chunk in gen]

    return asyncio.run(go())


def _seqs(chunks: list[str]) -> list[int]:
    events = [e for e in sse.parse("".join(chunks).splitlines()) if isinstance(e, sse.SseEvent)]
    return [e.data["seq"] for e in events]


def test_safety_limit_sends_queued_events_first_so_seq_has_no_gap():
    # 6.4: seq는 1부터 하나씩. 상한 순간 큐에 남은 이벤트를 건너뛰고 error를 보내면 빈틈 (R-1)
    queue: asyncio.Queue = asyncio.Queue()
    sink = SseSink(queue.put_nowait)
    sink.status(ProgressPhase.THINKING)
    sink.status(ProgressPhase.ANSWERING)
    sink.text("늦게 온 글자")
    out = _drain_queue_at_limit(sink, queue)
    assert _seqs(out) == [1, 2, 3, 4]
    assert out[-1].startswith("event: error\n") and sink.detached


def test_safety_limit_keeps_seq_gapless_when_a_numbered_event_is_still_in_flight():
    # 번호만 매기고 큐에 못 넣은 이벤트(seq 2)는 버리고, error는 화면이 받은 seq 다음 (R-1)
    sink = SseSink(lambda _e: None)
    sink.status(ProgressPhase.THINKING)  # seq 1 (아래 각본으로 화면에 감)
    sink.text("가는 중")  # seq 2: 상한 때까지 큐에 닿지 못함
    out = _drain(Script([("status", {"seq": 1, "phase": "thinking"})]), sink, limit_s=20.0)
    assert _seqs(out) == [1, 2] and out[-1].startswith("event: error\n")
    sink.text("더 늦음")
    assert sink.seq == 2  # 끝 로그의 events는 화면이 받은 수


def test_safety_limit_sends_a_queued_done_instead_of_error():
    # 6.4 error는 "저장 안 됨". 상한 순간 이미 큐에 온 done을 error로 바꾸지 않는다 (R-1)
    queue: asyncio.Queue = asyncio.Queue()
    sink = SseSink(queue.put_nowait)
    sink.status(ProgressPhase.THINKING)
    sink.emit("done", {"todos_changed": False})
    out = _drain_queue_at_limit(sink, queue)
    assert _seqs(out) == [1, 2] and out[-1].startswith("event: done\n")
    assert not sink.detached


def test_generator_closed_before_the_end_marks_the_sink_detached():
    sink = SseSink(lambda _e: None)

    async def go() -> None:
        script = Script([("status", {"seq": 1, "phase": "thinking"})])
        gen = event_stream(asyncio.Queue(), sink, 90.0, clock=script.clock, get=script.get)
        await gen.__anext__()
        await gen.aclose()  # 화면이 끊김

    asyncio.run(go())
    assert sink.detached


def test_runner_join_all_waits_for_workers():
    gate = threading.Event()
    runner = StreamRunner()
    runner.start(gate.wait)
    assert runner.join_all(0) is False
    gate.set()
    assert runner.join_all(JOIN_S) is True


# ---------------------------------------------------------------- AC22-1


def test_ac22_1_answer_streams_status_text_done_with_seq_and_headers(client, fake_llm):
    reply = "안녕하세요 반가워요"
    fake_llm.queue(reply)
    cid = _conv(client)
    with client.stream(
        "POST", sse.stream_path(cid), headers=headers(), json={"content": "안녕"}
    ) as r:
        assert r.status_code == 200  # W-18
        assert r.headers["content-type"] == "text/event-stream; charset=utf-8"
        assert r.headers["cache-control"] == "no-cache"
        assert r.headers["x-accel-buffering"] == "no"
        lines = list(r.iter_lines())
    events = [e for e in sse.parse(lines) if isinstance(e, sse.SseEvent)]
    assert not any(line.startswith(("id:", "retry:")) for line in lines)
    assert sse.order_problems(events) == []
    assert sse.names(events)[:2] == ["status", "status"] and sse.statuses(events) == [
        "thinking",
        "answering",
    ]
    assert sse.names(events).count("text") >= 2 and sse.answer_text(events) == reply
    done = events[-1].data
    saved = _messages(client, cid)
    assert [done["user_message"], done["assistant_message"]] == saved
    assert (done["todos_changed"], done["approvals_created"]) == (False, 0)
    assert set(done) == {
        "seq",
        "user_message",
        "assistant_message",
        "todos_changed",
        "approvals_created",
    }


def test_ac22_1_lease_is_released_after_the_stream(client, container, fake_llm):
    cid = _conv(client)
    sse.stream_events(client, cid, "첫")
    assert _lease_count(container) == 0
    sync = client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "둘"}
    )
    assert sync.status_code == 201


def test_ac22_1_saved_answer_is_the_last_call_and_restart_clears(client, fake_llm):
    # 6.5 규칙 4·5: status마다 글자를 지우고, done의 저장된 답이 기준
    fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="다시"),
                deltas=[LlmDelta("text", "부분"), LlmDelta("restart"), LlmDelta("text", "다시")],
            )
        ]
    )
    events = sse.stream_events(client, _conv(client), "해줘")
    assert sse.order_problems(events) == []
    assert sse.statuses(events) == ["thinking", "answering", "thinking", "answering"]
    assert sse.answer_text(events) == "다시" == events[-1].data["assistant_message"]["content"]


# ---------------------------------------------------------------- AC22-2


def test_ac22_2_tool_phases_in_order_without_tool_details(client, container, fake_llm):
    tid = _seed_todo(container, "보고서")
    fake_llm.queue(
        _tool("list_todos", {}),
        _tool("add_todo", {"title": "우유 사기"}),
        _tool("delete_todo", {"todo_id": tid}),
        "정리했어요.",
    )
    events = sse.stream_events(client, _conv(client), "정리해줘")
    assert sse.order_problems(events) == []
    assert sse.statuses(events) == [
        "thinking",
        "reading",
        "thinking",
        "writing",
        "thinking",
        "approval",
        "thinking",
        "answering",
    ]
    for event in events:
        if event.name == "status":
            assert set(event.data) == {"seq", "phase"}
        if event.name != "done":
            dumped = json.dumps(event.data, ensure_ascii=False)
            for word in ('"items"', "list_todos", "add_todo", "delete_todo", tid, "보고서"):
                assert word not in dumped
    done = events[-1].data
    assert (done["todos_changed"], done["approvals_created"]) == (True, 1)


# ---------------------------------------------------------------- AC22-3


@pytest.mark.parametrize(
    ("hdrs", "content", "status", "code"),
    [
        ({}, "안녕", 401, "UNAUTHORIZED"),
        (None, "   ", 400, "INVALID_REQUEST"),
        (None, "가" * 4001, 400, "INVALID_REQUEST"),
    ],
)
def test_ac22_3_bad_requests_are_json_errors(client, hdrs, content, status, code):
    cid = _conv(client)
    r = _post_stream(client, cid, content, hdrs=headers() if hdrs is None else hdrs)
    assert r.status_code == status
    assert r.headers["content-type"].startswith("application/json")
    assert r.json()["error"]["code"] == code


def test_ac22_3_unknown_or_other_users_conversation_is_404(client):
    cid = _conv(client, "bob")
    for target in (cid, "no-such-conversation"):
        r = _post_stream(client, target)
        assert (r.status_code, r.json()["error"]["code"]) == (404, "CONVERSATION_NOT_FOUND")
        assert not r.headers["content-type"].startswith("text/event-stream")


class TestDailyLimit:
    @pytest.fixture
    def settings(self) -> Settings:
        return Settings(
            _env_file=None, database_url="sqlite://", llm_provider="fake", daily_message_limit=1
        )

    def test_ac22_3_daily_limit_is_429_before_the_stream(self, client, fake_llm):
        cid = _conv(client)
        sse.stream_events(client, cid, "첫")
        r = _post_stream(client, cid, "둘")
        assert (r.status_code, r.json()["error"]["code"]) == (429, "DAILY_LIMIT_EXCEEDED")
        assert not r.headers["content-type"].startswith("text/event-stream")
        assert len(fake_llm.calls) == 1


# ---------------------------------------------------------------- AC22-4


def test_ac22_4_llm_failure_ends_with_error_and_saves_nothing(client, fake_llm):
    fake_llm.extend([FakeStep(error=TimeoutError())])
    cid = _conv(client)
    events = sse.stream_events(client, cid, "안녕")
    assert sse.order_problems(events) == []
    error = LlmUnavailableError()
    assert events[-1] == sse.SseEvent(
        "error", {"seq": len(events), "error": {"code": error.code, "message": error.message}}
    )
    assert _messages(client, cid) == []
    assert sse.stream_events(client, cid, "다시")[-1].name == "done"  # 다음 전송 가능


def test_ac22_4_failure_after_a_tool_round_keeps_no_todo(client, container, fake_llm):
    fake_llm.queue(_tool("add_todo", {"title": "우유 사기"}))
    fake_llm.extend([FakeStep(error=TimeoutError())])
    cid = _conv(client)
    events = sse.stream_events(client, cid, "추가해줘")
    assert "writing" in sse.statuses(events)
    assert events[-1].data["error"]["code"] == "LLM_UNAVAILABLE"
    assert _messages(client, cid) == [] and _todos(client) == []
    assert _lease_count(container) == 0


def test_domain_error_in_run_becomes_its_code(client, container, monkeypatch):
    # 6.4: ③에서 한도를 다시 셀 때 넘으면 DAILY_LIMIT_EXCEEDED (같은 코드의 HTTP 문장)
    def run(_prep, _sink):
        raise DailyLimitExceededError()

    monkeypatch.setattr(container.chat, "run", run)
    events = sse.stream_events(client, _conv(client), "안녕")
    error = DailyLimitExceededError()
    assert events == [
        sse.SseEvent("error", {"seq": 1, "error": {"code": error.code, "message": error.message}})
    ]


def test_unexpected_error_becomes_internal_error_and_logs_type_only(
    client, container, monkeypatch, caplog
):
    def run(_prep, _sink):
        raise ValueError("비밀-본문")

    monkeypatch.setattr(container.chat, "run", run)
    with caplog.at_level(logging.INFO, logger="app.stream"):
        events = sse.stream_events(client, _conv(client), "안녕")
    assert events[-1].data["error"] == {"code": "INTERNAL_ERROR", "message": INTERNAL_MESSAGE}
    assert "stream worker failed type=ValueError" in caplog.text
    assert "비밀-본문" not in caplog.text and "안녕" not in caplog.text


# ---------------------------------------------------------------- 작업자 시작 실패 (2a 리뷰)


def test_worker_start_failure_releases_the_lease_at_once(client, container, app, monkeypatch):
    # prepare가 표시를 잡은 뒤 작업자를 못 시작하면 그 자리에서 푼다(만료 90초를 기다리지 않음)
    def broken(_target):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(app.state.stream_runner, "start", broken)
    cid = _conv(client)
    r = _post_stream(client, cid)
    assert (r.status_code, r.json()["error"]["code"]) == (500, "INTERNAL_ERROR")
    assert _lease_count(container) == 0
    monkeypatch.undo()
    sync = client.post(
        f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "다시"}
    )
    assert sync.status_code == 201


def test_abandon_releases_only_its_own_lease(client, container):
    cid = _conv(client)
    prep = container.chat.prepare("alice", cid, "안녕")
    container.chat.abandon(prep)
    assert _lease_count(container) == 0
    other = container.chat.prepare("alice", cid, "또")  # 새 표시
    container.chat.abandon(prep)  # 이전 lease_id: 남의 표시는 지우지 않는다
    assert _lease_count(container) == 1
    container.chat.abandon(other)


# ---------------------------------------------------------------- AC22-5, 409


def test_ac22_3_send_in_flight_makes_stream_409(client, container):
    # 다른 전송(동기·스트림)이 표시를 잡고 답을 기다리는 중: prepare로 같은 상태를 만든다
    cid = _conv(client)
    held = container.chat.prepare("alice", cid, "첫")
    r = _post_stream(client, cid, "둘")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "SEND_IN_PROGRESS")
    assert not r.headers["content-type"].startswith("text/event-stream")
    container.chat.abandon(held)


class TestDisconnect:
    """파일 SQLite: 작업자와 다른 요청이 따로 연결을 쓴다 (CLAUDE.md 가짜 어댑터 표)."""

    @pytest.fixture
    def settings(self, tmp_path) -> Settings:
        return Settings(
            _env_file=None, database_url=f"sqlite:///{tmp_path}/app.db", llm_provider="fake"
        )

    def test_ac22_5_disconnect_keeps_working_and_saves_answer(self, client, app, fake_llm, caplog):
        gate = threading.Event()
        fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="끝까지 만든 답"))])
        cid = _conv(client)
        path, body = sse.stream_path(cid), {"content": "안녕"}
        with caplog.at_level(logging.INFO, logger="app.stream"):
            with client.stream("POST", path, headers=headers(), json=body) as r:
                first = next(sse.iter_events(r))  # LLM이 막힌 채 첫 이벤트를 받는다
            assert first == sse.SseEvent("status", {"seq": 1, "phase": "thinking"})
            sync = client.post(
                f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "또"}
            )
            assert (sync.status_code, sync.json()["error"]["code"]) == (409, "SEND_IN_PROGRESS")
            again = _post_stream(client, cid, "또")  # 스트림도 열기 전에 409 (6.2)
            assert again.status_code == 409
            gate.set()
            assert app.state.stream_runner.join_all(JOIN_S)
        assert [m["content"] for m in _messages(client, cid)] == ["안녕", "끝까지 만든 답"]
        line = next(rec.getMessage() for rec in caplog.records if rec.name == "app.stream")
        assert "outcome=done" in line and "detached=true" in line and "user_id=alice" in line
        assert "끝까지" not in caplog.text
        after = client.post(
            f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": "셋"}
        )
        assert after.status_code == 201  # 작업자가 ③에서 표시를 풀었다


# ---------------------------------------------------------------- AC22-7, 로그


def test_ac22_7_events_carry_no_system_prompt_or_thinking(client, container, fake_llm):
    fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[ToolCall("c1", "list_todos", {})],
            provider_content=("THINK",),
        ),
        "목록이 비었어요",
    )
    with client.stream(
        "POST", sse.stream_path(_conv(client)), headers=headers(), json={"content": "목록"}
    ) as r:
        body = r.read().decode()
    prompt_lines = [ln for ln in fake_llm.calls[0].system.splitlines() if ln.strip()]
    assert prompt_lines
    for ln in prompt_lines:
        assert ln not in body
    assert "THINK" not in body


def test_stream_end_log_has_counts_only(app, client, fake_llm, caplog):
    fake_llm.queue("비밀스러운 답")
    with caplog.at_level(logging.INFO, logger="app.stream"):
        events = sse.stream_events(client, _conv(client), "비밀 질문")
        # 준비 바뀜(KAN-59): 끝 로그는 `done`을 큐에 넣은 뒤에 남으므로 작업자를 기다린다
        assert app.state.stream_runner.join_all(JOIN_S)
    line = next(rec.getMessage() for rec in caplog.records if rec.name == "app.stream")
    assert line.startswith("stream end user_id=alice outcome=done error_code=- llm_rounds=1 ")
    assert f"events={len(events)} " in line and line.endswith("detached=false")
    assert "비밀" not in caplog.text


def test_streaming_module_keeps_keepalive_at_15_seconds():
    assert streaming.KEEPALIVE_S == 15.0


def test_request_log_for_stream_is_status_200_without_llm_rounds(client, fake_llm, caplog):
    # spec 9장 app.request: 스트림 경로는 응답 머리를 보낼 때 남아 status=200, llm_rounds 없음
    fake_llm.queue("비밀스러운 답")
    cid = _conv(client)
    with caplog.at_level(logging.INFO, logger="app.request"):
        sse.stream_events(client, cid, "비밀 질문")
        _post_stream(client, "no-such-conversation", "또")
    lines = [r.getMessage() for r in caplog.records if r.name == "app.request"]
    path = "path=/v1/conversations/{conversation_id}/messages/stream"
    assert lines[-2].startswith(f"method=POST {path} status=200 duration_ms=")
    assert "user_id=alice content_length=5" in lines[-2] and "llm_rounds" not in lines[-2]
    assert f"{path} status=404 " in lines[-1] and "error_code=CONVERSATION_NOT_FOUND" in lines[-1]
    assert "비밀" not in caplog.text
