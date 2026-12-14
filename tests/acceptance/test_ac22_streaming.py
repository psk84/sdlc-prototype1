"""S22 답하는 동안 진행 상태 보기 (KAN-50, F18) 인수 테스트 — PR 2b 범위 (HTTP 스트림 경로).

기대값: 기획서 docs/planning/01-requirements.md S22 `AC22-1`부터 `AC22-7`까지(화면 부분 빼고),
정책서 POL-8·9·16·17·39·44·49와 8장 에러 코드 표, spec docs/specs/KAN-46/spec.md 6장(스트리밍
전송 계약 6.1~6.6), 7장(서버 쪽 구현: 작업자, `join_all`), 9장(`app.stream` 끝 로그),
11.2 `AC22` 행, 11.4(확인 스크립트 (3) 스트림 단계),
KAN-4 spec 3장(`X-User-Id` 형식)·4장(동기 전송 201 모양).

하네스: PR #42 "QA에 넘길 것"과 CLAUDE.md "가짜 어댑터 사용법" 표 "스트림 전송 읽기"의 방법만 쓴다.
- `from tests import sse`: `stream_events`, `iter_events`, `parse`, `stream_path`, `names`,
  `statuses`, `answer_text`, `order_problems`.
- 작업자 기다리기: `app.state.stream_runner.join_all(10)`.
- LLM에서 막아 두기: `FakeStep(wait=Gate())`. `Gate`는 `threading.Event`이고, 가짜 LLM이 `wait`를
  부르면 `reached`를 켠다(막힌 지점에 닿았는지를 실제 기다림·폴링 없이 안다).
- 409·끊김은 파일 SQLite(`settings` 덮기). 실제 sleep 없음.

QA는 애플리케이션 코드(`app/**`, `scripts/**`)와 Dev 테스트(`tests/api/test_stream_messages.py`
등)를 읽지 않았다. 화면 부분(`AC22-4`·`AC22-6` 화면)은 KAN-48 화면 PR 몫이다.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock, VirtualMonotonic
from app.adapters.outbound.llm.fake import FakeLlm, FakeStep
from app.application.ports import LlmDelta, LlmResponse
from app.config import Settings
from app.main import create_app
from tests import llm_wire as w
from tests import sse
from tests.acceptance.helpers import (
    assert_error,
    create_conversation,
    h,
    history,
    send,
    todos,
    tool_call,
    tool_response,
)
from tests.acceptance.test_ac18_fallback_and_local_check import _run_checks
from tests.acceptance.test_ac18_real_model import REFUSAL_REPLY, real_app
from tests.conftest import DEFAULT_NOW

PHASES = {"thinking", "reading", "writing", "approval", "answering"}  # spec 5.3, 6.4
MESSAGE_KEYS = {"id", "role", "content", "created_at", "ai_generated"}  # spec 6.4 MessageOut
DONE_KEYS = {"seq", "user_message", "assistant_message", "todos_changed", "approvals_created"}
WAIT_S = 5.0  # 스레드 대기 상한. FakeStep 자체 상한(10초)보다 짧다
TOOL_NAMES = ("list_todos", "add_todo", "delete_todo", "complete_todo", "update_todo")


class Gate(threading.Event):
    """`FakeStep(wait=...)`에 넘기는 Event. 가짜 LLM이 기다리기 시작하면 `reached`가 켜진다."""

    def __init__(self) -> None:
        super().__init__()
        self.reached = threading.Event()

    def wait(self, timeout: float | None = None) -> bool:
        self.reached.set()
        return super().wait(timeout)


class Background:
    """요청 하나를 다른 스레드에서 보낸다. join은 시간 제한이 있다."""

    def __init__(self, fn) -> None:
        self.result: Any = None
        self.error: BaseException | None = None

        def run() -> None:
            try:
                self.result = fn()
            except BaseException as exc:  # pragma: no cover - 실패 진단용
                self.error = exc

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def join(self) -> Any:
        self.thread.join(WAIT_S)
        assert not self.thread.is_alive(), "백그라운드 요청이 시간 안에 끝나지 않았다"
        if self.error is not None:
            raise self.error
        return self.result


# --- 도우미 -------------------------------------------------------------------


def stream_post(client: TestClient, conv_id: str, content: str = "안녕", user: str = "alice"):
    """스트림 경로에 보통 POST(4xx JSON을 볼 때, spec 6.2)."""
    return client.post(sse.stream_path(conv_id), headers=h(user), json={"content": content})


def raw_stream(client: TestClient, conv_id: str, content: str = "안녕", user: str = "alice"):
    """(응답 머리, 본문 줄 전체)를 돌려준다. 200이 아니면 AssertionError."""
    with client.stream(
        "POST", sse.stream_path(conv_id), headers=h(user), json={"content": content}
    ) as response:
        assert response.status_code == 200, response.read().decode()
        return response.headers, list(response.iter_lines())


def all_data_text(events: list[sse.SseEvent]) -> str:
    return "\n".join(json.dumps(e.data, ensure_ascii=False) for e in events)


def last(events: list[sse.SseEvent]) -> sse.SseEvent:
    return events[-1]


def assert_error_event(events: list[sse.SseEvent], code: str) -> None:
    assert sse.order_problems(events) == [], sse.order_problems(events)
    end = last(events)
    assert end.name == "error", sse.names(events)
    assert set(end.data) == {"seq", "error"}, end.data
    assert end.data["error"]["code"] == code, end.data
    assert isinstance(end.data["error"]["message"], str) and end.data["error"]["message"]


def seed_todo(container, title: str, user: str = "alice") -> str:
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
    return todo.id


def stream_end_lines(caplog) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.name == "app.stream" and r.getMessage().startswith("stream end")
    ]


@pytest.fixture
def file_settings(tmp_path) -> Settings:
    # CLAUDE.md "파일 SQLite (동시성)": 메모리 SQLite는 동시 요청을 재현하지 못한다
    return Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path}/app.db", llm_provider="fake"
    )


@pytest.fixture
def file_app(file_settings, fake_llm, clock, monotonic) -> Iterator[Any]:
    application = create_app(settings=file_settings, llm=fake_llm, clock=clock, monotonic=monotonic)
    try:
        yield application
    finally:
        application.state.stream_runner.join_all(10)
        application.state.container.engine.dispose()


@pytest.fixture
def file_client(file_app) -> Iterator[TestClient]:
    with TestClient(file_app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def conv(client) -> str:
    return create_conversation(client)


def limited_app(limit: int) -> tuple[Any, FakeLlm]:
    fake = FakeLlm(monotonic=VirtualMonotonic())
    application = create_app(
        settings=Settings(
            _env_file=None, database_url="sqlite://", llm_provider="fake", daily_message_limit=limit
        ),
        llm=fake,
        clock=FixedClock(DEFAULT_NOW),
        monotonic=VirtualMonotonic(),
    )
    return application, fake


# --- AC22-1 도구 없는 답: 생각하는 중 → 글자 조각 → 저장된 최종 메시지, 차례 번호 ----------


def test_ac22_1_no_tool_answer_streams_thinking_text_chunks_then_done(client, fake_llm, conv):
    # Given spec 11.2 각본 "안녕하세요 반가워요"
    fake_llm.queue("안녕하세요 반가워요")

    # When 스트림 전송하고 이벤트를 모두 읽으면
    events = sse.stream_events(client, conv, "안녕")

    # Then status thinking, status answering, text 여러 개, done 순서 (6.5 규칙 1·2·3)
    assert sse.order_problems(events) == [], sse.order_problems(events)
    names = sse.names(events)
    assert names[:2] == ["status", "status"], names
    assert sse.statuses(events) == ["thinking", "answering"]
    assert names[2:-1] == ["text"] * (len(names) - 3) and len(names) - 3 >= 2, names
    assert names[-1] == "done"
    # 각 이벤트에 차례 번호: 1부터 빈틈없이 (6.4)
    assert [e.data["seq"] for e in events] == list(range(1, len(events) + 1))
    # 글자 조각을 이으면 답, 저장된 최종 메시지와 같다
    done = last(events).data
    assert sse.answer_text(events) == "안녕하세요 반가워요"
    assert done["assistant_message"]["content"] == "안녕하세요 반가워요"
    assert done["user_message"]["content"] == "안녕"
    assert done["todos_changed"] is False and done["approvals_created"] == 0


def test_ac22_1_done_messages_are_the_saved_messages(client, fake_llm, conv):
    fake_llm.queue("반가워요")
    events = sse.stream_events(client, conv, "  안녕  ")
    done = last(events).data

    # done 칸은 spec 6.4 그대로, MessageOut은 GET …/messages 항목과 같은 모양·같은 값
    assert set(done) == DONE_KEYS, done
    saved = history(client, conv)
    assert [m["role"] for m in saved] == ["user", "assistant"]
    assert set(done["user_message"]) == MESSAGE_KEYS == set(saved[0])
    assert done["user_message"] == saved[0]
    assert done["assistant_message"] == saved[1]
    # 앞뒤 공백을 뺀 본문(6.1 검사는 동기와 같음), AI 답변 표시(POL-40)
    assert saved[0]["content"] == "안녕"
    assert saved[1]["ai_generated"] is True and saved[0]["ai_generated"] is False


def test_ac22_1_success_response_head_and_sse_line_format(client, fake_llm, conv):
    fake_llm.queue("한글 답이에요")
    head, lines = raw_stream(client, conv)

    # spec 6.3: 200, 머리 세 개
    assert head["content-type"] == "text/event-stream; charset=utf-8"
    assert head["cache-control"] == "no-cache"
    assert head["x-accel-buffering"] == "no"
    # 줄은 event:/data:/빈 줄(/주석)뿐, id:·retry: 없음, data는 한 줄 JSON, UTF-8 그대로
    assert lines, "본문 없음"
    for line in lines:
        assert line == "" or line.startswith(("event: ", "data: ", ":")), repr(line)
        assert not line.startswith(("id:", "retry:")), line
    data_lines = [line[len("data: ") :] for line in lines if line.startswith("data: ")]
    event_lines = [line for line in lines if line.startswith("event: ")]
    assert len(data_lines) == len(event_lines) > 0
    for data in data_lines:
        assert isinstance(json.loads(data), dict)
        assert "\\u" not in data, data  # ensure_ascii=False
    assert any("한글" in data for data in data_lines)
    # 이벤트는 "event:" 줄, "data:" 줄, 빈 줄 차례 (`event: <이름>\ndata: <JSON>\n\n`)
    events = [e for e in sse.parse(lines) if isinstance(e, sse.SseEvent)]
    assert sse.order_problems(events) == []


def test_ac22_1_send_is_released_after_done(client, fake_llm, conv):
    # 끝나면 전송 표시가 풀려 동기·스트림 어느 쪽으로든 곧바로 다시 보낼 수 있다(POL-39)
    sse.stream_events(client, conv, "하나")
    assert send(client, conv, "둘").status_code == 201
    events = sse.stream_events(client, conv, "셋")
    assert last(events).name == "done"
    assert [m["content"] for m in history(client, conv) if m["role"] == "user"] == [
        "하나",
        "둘",
        "셋",
    ]


def test_ac22_1_restart_clears_collected_text_and_done_is_last_call_text(client, fake_llm, conv):
    # 다시 시도로 버린 글자: restart → status thinking, 화면은 모은 글자를 지운다(6.5 규칙 4, W-8)
    fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="다시"),
                deltas=[LlmDelta("text", "부분"), LlmDelta("restart"), LlmDelta("text", "다시")],
            )
        ]
    )
    events = sse.stream_events(client, conv, "안녕")

    assert sse.order_problems(events) == []
    assert sse.statuses(events) == ["thinking", "answering", "thinking", "answering"]
    assert [e.data["delta"] for e in events if e.name == "text"] == ["부분", "다시"]
    assert sse.answer_text(events) == "다시"
    assert last(events).data["assistant_message"]["content"] == "다시"


def test_ac22_1_done_content_wins_over_streamed_text_on_refusal(client, fake_llm, conv):
    # 6.5 규칙 5: 흘려 받은 글자와 저장된 답이 다르면(거절) done의 저장된 답이 기준(POL-49·47)
    fake_llm.extend(
        [FakeStep(response=LlmResponse(text=None, refused=True), deltas=[LlmDelta("text", "부분")])]
    )
    events = sse.stream_events(client, conv, "안녕")

    assert sse.order_problems(events) == []
    assert sse.answer_text(events) == "부분"
    done = last(events)
    assert done.name == "done"
    assert done.data["assistant_message"]["content"] == REFUSAL_REPLY
    assert history(client, conv)[-1]["content"] == REFUSAL_REPLY


# --- AC22-2 도구를 쓰는 답: 도구마다 단계, 원문 없음, 끝 이벤트에 할 일 바뀜 여부 -------------


def test_ac22_2_read_write_ask_tools_stream_phases_and_done_flags(
    client, fake_llm, container, conv
):
    # Given spec 11.2: 할 일 "보고서", 각본 list_todos → add_todo → delete_todo → text
    report_id = seed_todo(container, "보고서")
    fake_llm.queue(
        tool_response(tool_call("list_todos")),
        tool_response(tool_call("add_todo", title="우유 사기", due_date="2026-12-20")),
        tool_response(tool_call("delete_todo", todo_id=report_id)),
        "처리했어요.",
    )

    # When 스트림 전송하면
    events = sse.stream_events(client, conv, "정리해줘")

    # Then reading, writing, approval이 그 순서로, 각각 thinking 뒤 (5.3: 왕복마다 thinking)
    assert sse.order_problems(events) == [], sse.order_problems(events)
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
    # status 칸은 seq·phase뿐
    for event in events:
        if event.name == "status":
            assert set(event.data) == {"seq", "phase"}, event.data
    # 끝 이벤트에 할 일이 바뀌었는지, 승인 요청 수
    done = last(events)
    assert done.name == "done"
    assert done.data["todos_changed"] is True
    assert done.data["approvals_created"] == 1
    assert {t["title"] for t in todos(client)} == {"보고서", "우유 사기"}


def test_ac22_2_events_carry_no_tool_name_input_or_result(client, fake_llm, container, conv):
    report_id = seed_todo(container, "보고서")
    fake_llm.queue(
        tool_response(tool_call("list_todos")),
        tool_response(tool_call("add_todo", title="우유 사기", due_date="2026-12-20")),
        tool_response(tool_call("delete_todo", todo_id=report_id)),
        "처리했어요.",
    )
    events = sse.stream_events(client, conv, "정리해줘")

    # done을 뺀 이벤트(진행 상태와 글자)에 도구 이름·입력·결과 원문이 없다(AC22-2, 6.5 규칙 7)
    progress = all_data_text([e for e in events if e.name != "done"])
    forbidden = (
        *TOOL_NAMES,
        "우유 사기",
        "2026-12-20",
        report_id,
        "보고서",
        '"items"',
        "approval_required",
        "todo_id",
        "tool",
    )
    for word in forbidden:
        assert word not in progress, (word, progress)
    # done에도 도구 결과 JSON 칸은 없다(저장된 메시지와 두 표시뿐)
    done_text = json.dumps(last(events).data, ensure_ascii=False)
    for word in (*TOOL_NAMES, '"items"', "approval_required", "todo_id", report_id):
        assert word not in done_text, (word, done_text)


def test_ac22_2_read_only_answer_says_todos_not_changed(client, fake_llm, container, conv):
    seed_todo(container, "보고서")
    fake_llm.queue(tool_response(tool_call("list_todos")), "하나 있어요.")
    events = sse.stream_events(client, conv, "뭐 있어?")

    assert sse.statuses(events) == ["thinking", "reading", "thinking", "answering"]
    done = last(events).data
    assert done["todos_changed"] is False and done["approvals_created"] == 0


def test_ac22_2_ask_only_answer_creates_approval_without_changing_todos(
    client, fake_llm, container, conv
):
    report_id = seed_todo(container, "보고서")
    fake_llm.queue(tool_response(tool_call("delete_todo", todo_id=report_id)), "승인해 주세요.")
    events = sse.stream_events(client, conv, "지워줘")

    assert sse.statuses(events) == ["thinking", "approval", "thinking", "answering"]
    done = last(events).data
    assert done["todos_changed"] is False and done["approvals_created"] == 1
    assert [t["title"] for t in todos(client)] == ["보고서"]


def test_ac22_2_text_before_tool_matches_spec_example(client, fake_llm, conv):
    # spec 6.5의 예: 도구 앞 짧은 말 → writing → thinking → answering → 답 → done
    fake_llm.queue(
        LlmResponse(text="확인해 볼게요", tool_calls=[tool_call("add_todo", title="우유 사기")]),
        "우유 사기를 추가했어요.",
    )
    events = sse.stream_events(client, conv, "우유 사기 추가해줘")

    assert sse.order_problems(events) == []
    assert sse.statuses(events) == [
        "thinking",
        "answering",
        "writing",
        "thinking",
        "answering",
    ]
    writing_at = next(i for i, e in enumerate(events) if e.data.get("phase") == "writing")
    before = "".join(e.data["delta"] for e in events[:writing_at] if e.name == "text")
    assert before == "확인해 볼게요"
    assert sse.answer_text(events) == "우유 사기를 추가했어요."
    done = last(events).data
    assert done["assistant_message"]["content"] == "우유 사기를 추가했어요."
    assert done["todos_changed"] is True and done["approvals_created"] == 0


# --- AC22-3 스트림을 열기 전의 오류: 보통 JSON 에러, 저장 없음 ------------------------------


def assert_plain_error(resp, status: int, code: str) -> None:
    assert_error(resp, status, code)
    assert not resp.headers.get("content-type", "").startswith("text/event-stream"), resp.headers
    assert resp.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize(
    "headers",
    [{}, {"X-User-Id": ""}, {"X-User-Id": "bad id!"}, {"X-User-Id": "a" * 65}],
    ids=["no-header", "empty", "bad-chars", "too-long"],
)
def test_ac22_3_missing_or_bad_user_id_is_401_json(client, fake_llm, conv, headers):
    resp = client.post(sse.stream_path(conv), headers=headers, json={"content": "안녕"})
    assert_plain_error(resp, 401, "UNAUTHORIZED")
    assert fake_llm.calls == []
    assert history(client, conv) == []


@pytest.mark.parametrize(
    "body",
    [
        {"content": ""},
        {"content": "   \n\t "},
        {"content": "가" * 4001},
        {},
        {"content": 123},
        {"content": None},
    ],
    ids=["empty", "blank", "4001-chars", "no-content", "number", "null"],
)
def test_ac22_3_invalid_body_is_400_json(client, fake_llm, conv, body):
    resp = client.post(sse.stream_path(conv), headers=h(), json=body)
    assert_plain_error(resp, 400, "INVALID_REQUEST")
    assert fake_llm.calls == []
    assert history(client, conv) == []


def test_ac22_3_not_json_body_is_400_json(client, fake_llm, conv):
    resp = client.post(
        sse.stream_path(conv),
        headers={**h(), "Content-Type": "application/json"},
        content=b"{not json",
    )
    assert_plain_error(resp, 400, "INVALID_REQUEST")
    assert fake_llm.calls == []


def test_ac22_3_4000_chars_is_accepted(client, fake_llm, conv):
    # 경계값: 4,000자는 받는다(POL-4)
    events = sse.stream_events(client, conv, "가" * 4000)
    assert last(events).name == "done"


def test_ac22_3_missing_or_other_users_conversation_is_404_json(client, fake_llm, conv):
    assert_plain_error(
        stream_post(client, "00000000-0000-4000-8000-000000000000"), 404, "CONVERSATION_NOT_FOUND"
    )
    # 다른 사용자의 대화
    assert_plain_error(stream_post(client, conv, user="bob"), 404, "CONVERSATION_NOT_FOUND")
    assert fake_llm.calls == []
    assert history(client, conv) == []


def test_ac22_3_daily_limit_exceeded_is_429_json():
    application, fake = limited_app(2)
    try:
        with TestClient(application, raise_server_exceptions=False) as client:
            conv = create_conversation(client)
            # 동기 하나, 스트림 하나로 한도 2를 다 쓴다(한도는 둘이 같이 센다, 6.1)
            assert send(client, conv, "하나").status_code == 201
            assert last(sse.stream_events(client, conv, "둘")).name == "done"
            calls = len(fake.calls)

            resp = stream_post(client, conv, "셋")
            assert_plain_error(resp, 429, "DAILY_LIMIT_EXCEEDED")
            assert len(fake.calls) == calls
            assert len(history(client, conv)) == 4
    finally:
        application.state.container.engine.dispose()


def test_ac22_3_answer_in_progress_on_stream_is_409_json(file_client, file_app, fake_llm):
    # Given 첫 스트림 요청을 LLM에서 막아 둠 (spec 11.2 AC22-3, 파일 SQLite)
    conv = create_conversation(file_client)
    gate = Gate()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="첫 답"))])
    with file_client.stream(
        "POST", sse.stream_path(conv), headers=h(), json={"content": "첫째"}
    ) as first:
        assert first.status_code == 200
        events = sse.iter_events(first)
        assert next(events).data == {"seq": 1, "phase": "thinking"}
        assert gate.reached.wait(WAIT_S)

        # When 같은 사용자가 다른 대화로 스트림 전송하면 (전송 표시는 사용자 단위, POL-39)
        other = create_conversation(file_client)
        resp = stream_post(file_client, other, "둘째")

        # Then 스트림을 열지 않고 409 JSON, 둘째는 저장되지 않음
        assert_plain_error(resp, 409, "SEND_IN_PROGRESS")
        assert history(file_client, other) == []

        gate.set()
        rest = list(events)
    assert rest[-1].name == "done"
    file_app.state.stream_runner.join_all(10)
    assert [m["content"] for m in history(file_client, conv)] == ["첫째", "첫 답"]


def test_ac22_3_answer_in_progress_on_sync_is_409_json(file_client, file_app, fake_llm):
    # 동기 전송이 답을 기다리는 중이어도 스트림은 409 (6.2 "동기·스트림 어느 쪽이든")
    conv = create_conversation(file_client)
    gate = Gate()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="동기 답"))])
    pending = Background(lambda: send(file_client, conv, "동기"))
    assert gate.reached.wait(WAIT_S)

    resp = stream_post(file_client, conv, "스트림")
    assert_plain_error(resp, 409, "SEND_IN_PROGRESS")

    gate.set()
    assert pending.join().status_code == 201
    assert [m["content"] for m in history(file_client, conv)] == ["동기", "동기 답"]


# --- AC22-4 답하는 중 LLM 실패: error 이벤트, 저장 없음, 사용량 안 셈 -------------------------


def _assert_nothing_saved_and_limit_kept(client, fake, conv) -> None:
    assert history(client, conv) == []
    assert todos(client) == []
    # 한도 2: 실패는 세지 않으므로 두 번 더 보낼 수 있고 셋째가 429 (POL-8·16)
    fake.queue("하나", "둘")
    assert last(sse.stream_events(client, conv, "하나")).name == "done"
    assert send(client, conv, "둘").status_code == 201
    assert_plain_error(stream_post(client, conv, "셋"), 429, "DAILY_LIMIT_EXCEEDED")


def test_ac22_4_llm_failure_ends_with_llm_unavailable_and_saves_nothing():
    application, fake = limited_app(2)
    try:
        with TestClient(application, raise_server_exceptions=False) as client:
            conv = create_conversation(client)
            # Given spec 11.2 각본 FakeStep(error=TimeoutError())
            fake.extend([FakeStep(error=TimeoutError())])

            events = sse.stream_events(client, conv, "안녕")

            # Then 첫 이벤트 thinking, 마지막 error LLM_UNAVAILABLE (6.4·6.5)
            assert sse.names(events) == ["status", "error"]
            assert_error_event(events, "LLM_UNAVAILABLE")
            assert last(events).data["seq"] == 2
            _assert_nothing_saved_and_limit_kept(client, fake, conv)
    finally:
        application.state.container.engine.dispose()


def test_ac22_4_error_message_is_the_same_sentence_as_the_http_error(client, fake_llm, conv):
    # 6.4: message는 같은 코드의 HTTP 에러 응답과 같은 문장(화면 문구는 코드로 정함, POL-23)
    fake_llm.extend([FakeStep(error=TimeoutError()), FakeStep(error=TimeoutError())])
    events = sse.stream_events(client, conv, "안녕")
    sync = send(client, conv, "안녕")
    assert_error(sync, 503, "LLM_UNAVAILABLE")
    assert last(events).data["error"]["message"] == sync.json()["error"]["message"]


def test_ac22_4_failure_after_successful_tool_round_drops_prepared_change():
    application, fake = limited_app(2)
    try:
        with TestClient(application, raise_server_exceptions=False) as client:
            conv = create_conversation(client)
            # Given 첫 왕복 add_todo 성공 뒤 실패 (spec 11.2 AC22-4 둘째 준비)
            fake.extend(
                [
                    FakeStep(response=tool_response(tool_call("add_todo", title="우유 사기"))),
                    FakeStep(error=TimeoutError()),
                ]
            )
            events = sse.stream_events(client, conv, "우유 사기 추가해줘")

            assert sse.statuses(events) == ["thinking", "writing", "thinking"]
            assert_error_event(events, "LLM_UNAVAILABLE")
            _assert_nothing_saved_and_limit_kept(client, fake, conv)
    finally:
        application.state.container.engine.dispose()


def test_ac22_4_failure_after_streamed_text_saves_nothing():
    # 실제 어댑터(MockTransport): 글자를 흘린 뒤 스트림 중간 오류가 다시 시도까지 이어짐 → error
    broken = [w.stream(w.text("버릴 글자"), error_after=1) for _ in range(3)]
    with real_app(broken) as real:
        conv = create_conversation(real.client)
        events = sse.stream_events(real.client, conv, "안녕")

        assert_error_event(events, "LLM_UNAVAILABLE")
        assert any(e.name == "text" and "버릴" in e.data["delta"] for e in events)
        assert history(real.client, conv) == []
        assert len(real.wire.bodies) == 3  # 첫 시도 + 다시 시도 2번 (POL-47)
        # 다음 전송 가능, 흘린 글자는 저장되지 않았다
        real.wire.script.append(w.stream(w.text("새 답")))
        again = sse.stream_events(real.client, conv, "안녕")
        assert last(again).name == "done"
        assert [m["content"] for m in history(real.client, conv)] == ["안녕", "새 답"]


def test_ac22_4_lost_send_lease_before_apply_is_llm_unavailable(
    file_client, file_app, fake_llm, clock
):
    # 6.4: 적용 직전 전송 표시를 잃으면 LLM_UNAVAILABLE, 아무것도 저장하지 않음
    conv = create_conversation(file_client)
    gate = Gate()
    fake_llm.extend(
        [
            FakeStep(
                wait=gate,
                response=tool_response(tool_call("add_todo", title="늦은 할 일")),
            )
        ]
    )
    with file_client.stream(
        "POST", sse.stream_path(conv), headers=h(), json={"content": "늦은 요청"}
    ) as first:
        events = sse.iter_events(first)
        first_event = next(events)
        assert gate.reached.wait(WAIT_S)
        # 전송 표시(SEND_LEASE_SECONDS 90초)가 만료되어 다른 요청이 표시를 잡고 끝냄
        clock.advance(seconds=91)
        fake_llm.queue("새 답")  # 각본은 차례대로: 막힌 첫 단계 다음은 동기 요청 몫
        assert send(file_client, conv, "새 요청").status_code == 201
        fake_llm.queue("늦은 답")  # 막힌 스트림의 둘째 왕복
        gate.set()
        streamed = [first_event, *events]

    assert_error_event(streamed, "LLM_UNAVAILABLE")
    file_app.state.stream_runner.join_all(10)
    assert [m["content"] for m in history(file_client, conv)] == ["새 요청", "새 답"]
    assert todos(file_client) == []


# --- AC22-5 끊김: 서버는 끝까지 저장, 그동안 409 -------------------------------------------


def test_ac22_5_disconnected_stream_still_saves_answer_and_blocks_new_sends(
    file_client, file_app, fake_llm, caplog
):
    conv = create_conversation(file_client)
    # 승인 결정 409 확인용 승인 요청 하나 (6.6 "승인 결정도 409", POL-44)
    report_id = seed_todo(file_app.state.container, "보고서")
    fake_llm.queue(tool_response(tool_call("delete_todo", todo_id=report_id)), "승인해 주세요.")
    assert send(file_client, conv, "보고서 지워줘").status_code == 201
    approval_id = file_client.get("/v1/approvals", headers=h()).json()["items"][0]["id"]

    gate = Gate()
    fake_llm.extend([FakeStep(wait=gate, response=LlmResponse(text="끊긴 뒤 답"))])
    caplog.set_level(logging.INFO, logger="app.stream")

    # When 스트림을 열고 첫 이벤트만 읽고 닫음 (끊김)
    with file_client.stream(
        "POST", sse.stream_path(conv), headers=h(), json={"content": "끊을 요청"}
    ) as r:
        first = next(sse.iter_events(r))
    assert first.name == "status" and first.data == {"seq": 1, "phase": "thinking"}
    assert gate.reached.wait(WAIT_S)

    # Then 그동안 같은 사용자의 새 전송(동기·스트림)과 승인 결정은 409
    assert_error(send(file_client, conv, "동기"), 409, "SEND_IN_PROGRESS")
    assert_plain_error(stream_post(file_client, conv, "스트림"), 409, "SEND_IN_PROGRESS")
    assert_error(
        file_client.post(
            f"/v1/approvals/{approval_id}/decision", headers=h(), json={"choice": "ONCE"}
        ),
        409,
        "SEND_IN_PROGRESS",
    )

    # When 서버가 답을 마치면
    gate.set()
    file_app.state.stream_runner.join_all(10)

    # Then 답은 저장되어 메시지 목록에 보인다(진행 상태는 남지 않음)
    contents = [m["content"] for m in history(file_client, conv)]
    assert contents[-2:] == ["끊을 요청", "끊긴 뒤 답"]
    assert "동기" not in contents and "스트림" not in contents
    # 끝 로그 한 줄: detached=true (spec 9장, 11.2 AC22-5)
    ends = stream_end_lines(caplog)
    assert len(ends) == 1, ends
    assert "outcome=done" in ends[0] and "detached=true" in ends[0], ends[0]
    # 끝난 뒤 다시 보낼 수 있다
    assert send(file_client, conv, "다시").status_code == 201


def test_ac22_5_stream_end_log_has_counts_but_no_content(client, app, fake_llm, conv, caplog):
    caplog.set_level(logging.INFO, logger="app.stream")
    fake_llm.queue(tool_response(tool_call("add_todo", title="비밀 제목")), "비밀 답 글자")
    events = sse.stream_events(client, conv, "비밀 본문")
    app.state.stream_runner.join_all(10)

    ends = stream_end_lines(caplog)
    assert len(ends) == 1, ends
    line = ends[0]
    # spec 9장 칸: user_id, outcome, error_code, llm_rounds, events, duration_ms, detached
    for key in ("user_id=alice", "outcome=done", "detached=false", f"events={len(events)}"):
        assert key in line, (key, line)
    for key in ("error_code=", "llm_rounds=", "duration_ms="):
        assert key in line, (key, line)
    # 본문·답 글자·도구 입력은 남기지 않는다(POL-17)
    for word in ("비밀 본문", "비밀 답", "비밀 제목", "add_todo"):
        assert word not in caplog.text, word


def test_ac22_5_error_stream_end_log_has_error_code(client, app, fake_llm, conv, caplog):
    caplog.set_level(logging.INFO, logger="app.stream")
    fake_llm.extend([FakeStep(error=TimeoutError())])
    sse.stream_events(client, conv, "안녕")
    app.state.stream_runner.join_all(10)

    ends = stream_end_lines(caplog)
    assert len(ends) == 1, ends
    assert "outcome=error" in ends[0] and "error_code=LLM_UNAVAILABLE" in ends[0], ends[0]


# --- AC22-6 (API) 기존 동기 전송은 그대로 ---------------------------------------------------


def test_ac22_6_sync_send_still_returns_201_with_both_messages(client, fake_llm, conv):
    # KAN-4 spec 4장: 201 {"user_message", "assistant_message"} (스트림이 생겨도 그대로)
    fake_llm.queue("동기 답")
    resp = send(client, conv, "동기 질문")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert set(body) == {"user_message", "assistant_message"}
    assert body["assistant_message"]["content"] == "동기 답"
    assert set(body["assistant_message"]) == MESSAGE_KEYS
    # 동기 전송 뒤 스트림, 다시 동기: 같은 대화에 차례대로 쌓인다
    fake_llm.queue("스트림 답", "동기 답 2")
    assert last(sse.stream_events(client, conv, "스트림 질문")).name == "done"
    assert send(client, conv, "동기 질문 2").status_code == 201
    assert [m["content"] for m in history(client, conv)] == [
        "동기 질문",
        "동기 답",
        "스트림 질문",
        "스트림 답",
        "동기 질문 2",
        "동기 답 2",
    ]


def test_ac22_6_stream_answer_is_in_llm_context_of_next_sync_send(client, fake_llm, conv):
    # 스트림으로 저장된 답은 동기 전송의 맥락(최근 메시지, POL-5)에 보통 답처럼 들어간다
    fake_llm.queue("스트림 답이에요", "동기 답")
    sse.stream_events(client, conv, "첫 질문")
    assert send(client, conv, "둘째 질문").status_code == 201
    contents = [m.content for m in fake_llm.calls[-1].messages]
    assert "첫 질문" in contents and "스트림 답이에요" in contents and "둘째 질문" in contents


# --- AC22-7 지시문과 생각 내용 없음 --------------------------------------------------------


def test_ac22_7_events_have_no_system_prompt_or_thinking_from_fake(client, fake_llm, conv):
    fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[tool_call("add_todo", title="우유 사기")],
            provider_content=("THINK",),
        ),
        LlmResponse(text="추가했어요.", provider_content=("THINK",)),
    )
    head, lines = raw_stream(client, conv, "우유 사기 추가해줘")
    body = "\n".join(lines)

    assert "THINK" not in body
    system_lines = [s.strip() for s in fake_llm.calls[0].system.splitlines() if len(s.strip()) >= 6]
    assert system_lines, "지시문 줄을 못 찾음"
    for s in system_lines:
        assert s not in body, s
    events = [e for e in sse.parse(lines) if isinstance(e, sse.SseEvent)]
    assert sse.order_problems(events) == []


def test_ac22_7_events_have_no_thinking_or_signature_from_real_adapter():
    # spec 11.2 AC22-7 "MockTransport 판도 같이": 생각 내용·서명이 이벤트에 없다(4.3, POL-47·49)
    script = [
        w.stream(w.thinking("생각-표시", "sig-1"), w.tool("tu1", "add_todo", {"title": "우유"})),
        w.stream(w.thinking("생각-표시", "sig-2"), w.text("추가했어요.")),
    ]
    with real_app(script) as real:
        conv = create_conversation(real.client)
        head, lines = raw_stream(real.client, conv, "우유 추가해줘")
        body = "\n".join(lines)

        for word in ("생각-표시", "sig-1", "sig-2", "tu1", "add_todo"):
            assert word not in body, word
        for block in real.wire.bodies[0]["system"]:
            for s in block["text"].splitlines():
                if len(s.strip()) >= 6:
                    assert s.strip() not in body, s
        events = [e for e in sse.parse(lines) if isinstance(e, sse.SseEvent)]
        assert sse.order_problems(events) == []
        assert last(events).data["assistant_message"]["content"] == "추가했어요."


# --- 확인 스크립트 (3) 스트림 단계 (spec 11.4) ----------------------------------------------


def _script_ok_first_two() -> list[Any]:
    return [
        w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"}), use=w.usage(400, 30, 0, 300)),
        w.stream(w.text("우유 사기를 추가했어요."), use=w.usage(410, 12, 0, 0)),
        w.stream(w.text("할 일은 우유 사기 하나예요."), use=w.usage(1234, 56, 789, 0)),
    ]


def test_ac22_1_check_script_stream_step_prints_event_names_in_order():
    wire = w.Wire([*_script_ok_first_two(), w.stream(w.text("스트림 답이에요."))])
    code, output = _run_checks(wire)

    assert code == 0, output
    assert len(wire.bodies) == 4  # (1) 도구 왕복 2 + (2) 1 + (3) 스트림 1
    lines = [line for line in output.splitlines() if "done" in line and "status" in line]
    assert lines, output
    line = lines[-1]
    assert line.index("status") < line.index("text") < line.index("done"), line
    assert w.TEST_MODEL not in output and w.TEST_KEY not in output


def test_ac22_4_check_script_fails_when_stream_step_ends_with_error():
    # (3) 스트림이 error 이벤트로 끝나면 종료 코드 1 (11.4 "하나라도 실패하면")
    wire = w.Wire([*_script_ok_first_two(), *[w.error(529) for _ in range(3)]])
    code, output = _run_checks(wire)

    assert code == 1, output
    assert "LLM_UNAVAILABLE" in output, output
    assert w.TEST_MODEL not in output and w.TEST_KEY not in output
