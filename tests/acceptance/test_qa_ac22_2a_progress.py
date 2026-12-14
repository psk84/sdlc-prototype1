"""KAN-50 PR 2a 인수 테스트: 서비스 층 진행 상태 (스트림 경로 전).

기준: 기획서 S22 `AC22-1`·`AC22-2`·`AC22-4`·`AC22-7`, 정책서 POL-8·49, spec
`docs/specs/KAN-46/spec.md` 3.3·4.3·4.6·5.2·5.3·5.4·6.5. PR 2a에는 HTTP 스트림 경로가 없어
(spec 13장 분할) `container.chat.run(container.chat.prepare(...), sink)`로 진행 상태를 받는다
(CLAUDE.md "가짜 어댑터 사용법" 진행 상태 받기). `seq`, SSE 형식, `done`·`error` 이벤트,
`AC22-3`·`AC22-5`는 PR 2b의 HTTP 인수 테스트 몫이다.

QA는 애플리케이션 코드를 읽지 않았다. 공개 이름은 spec과 CLAUDE.md에 적힌 것만 쓴다.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock, VirtualMonotonic
from app.adapters.outbound.llm.fake import FakeLlm, FakeStep
from app.application.harness.policy import DECISIONS, Decision
from app.application.ports import LlmDelta, LlmResponse, ProgressPhase
from app.config import Settings
from app.main import create_app
from tests import llm_wire as w
from tests.acceptance.helpers import create_conversation, history, send, todos, tool_call
from tests.acceptance.helpers import tool_response as tools_only

PHASES = {"thinking", "reading", "writing", "approval", "answering"}  # spec 5.3


class Sink:
    """ProgressSink(spec 5.3): status(phase), text(delta). 받은 차례대로 남긴다."""

    def __init__(self) -> None:
        self.events: list[tuple[str, Any]] = []

    def status(self, phase: ProgressPhase) -> None:
        self.events.append(("status", phase))

    def text(self, delta: str) -> None:
        self.events.append(("text", delta))

    def statuses(self) -> list[str]:
        return [str(v) for k, v in self.events if k == "status"]

    def texts(self) -> list[str]:
        return [v for k, v in self.events if k == "text"]

    def collapsed(self) -> list[str]:
        """status는 단계 값, 이어지는 text는 'text' 하나로 줄인 순서."""
        out: list[str] = []
        for kind, value in self.events:
            item = str(value) if kind == "status" else "text"
            if item == "text" and out and out[-1] == "text":
                continue
            out.append(item)
        return out

    def dump(self) -> str:
        return "\n".join(f"{k}:{v}" for k, v in self.events)


@pytest.fixture
def settings() -> Settings:
    # 하루 한도 2: 실패 뒤 한도가 그대로인지(AC22-4) 보려고 작게 둔다
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", daily_message_limit=2
    )


def seed_todo(container, title: str, user: str = "alice") -> str:
    with container.uow_factory() as uow:
        todo = container.todo_service.add(uow, user, title, None)
        uow.commit()
        return todo.id


def run_with_sink(container, conv_id: str, content: str = "부탁해", user: str = "alice"):
    sink = Sink()
    result = container.chat.run(container.chat.prepare(user, conv_id, content), sink)
    return sink, result


def assert_only_known_phases(sink: Sink) -> None:
    for kind, value in sink.events:
        if kind == "status":
            assert isinstance(value, ProgressPhase), value
            assert str(value) in PHASES, value


def last_assistant(client: TestClient, conv_id: str) -> dict[str, Any]:
    items = [m for m in history(client, conv_id) if m["role"] == "assistant"]
    assert items, "비서 답이 저장되지 않았다"
    return items[-1]


# ---------------------------------------------------------------- AC22-1 (서비스 층)


def test_ac22_1_no_tool_answer_reports_thinking_then_answering_then_text_chunks(
    client, container, fake_llm
):
    """spec 11.2 AC22-1 준비 그대로. seq·done 이벤트는 PR 2b(HTTP)."""
    reply = "안녕하세요 반가워요"
    fake_llm.queue(reply)
    conv = create_conversation(client)

    sink, _ = run_with_sink(container, conv, "안녕")

    assert sink.collapsed() == ["thinking", "answering", "text"], sink.dump()
    assert sink.events[0] == ("status", "thinking")  # 6.5 규칙 1: 첫 상태는 thinking
    assert len(sink.texts()) >= 2  # "text 여러 개"
    assert "".join(sink.texts()) == reply  # 이으면 답
    assert last_assistant(client, conv)["content"] == reply  # 저장된 최종 메시지
    assert_only_known_phases(sink)


# ---------------------------------------------------------------- AC22-2


def test_ac22_2_read_write_ask_tools_report_phases_in_order_each_after_thinking(
    client, container, fake_llm
):
    """spec 11.2 AC22-2: 할 일 '보고서', 각본 list_todos → add_todo → delete_todo → text."""
    tid = seed_todo(container, "보고서")
    final = "정리했어요."
    fake_llm.queue(
        tools_only(tool_call("list_todos")),
        tools_only(tool_call("add_todo", title="우유 사기")),
        tools_only(tool_call("delete_todo", todo_id=tid)),
        final,
    )
    conv = create_conversation(client)

    sink, result = run_with_sink(container, conv, "정리해줘")

    # 5.3: 왕복마다 thinking, 도구마다 판단 직후 한 번, 첫 답 글자 앞 answering
    assert sink.statuses() == [
        "thinking",
        "reading",
        "thinking",
        "writing",
        "thinking",
        "approval",
        "thinking",
        "answering",
    ], sink.dump()
    assert "".join(sink.texts()) == final
    assert_only_known_phases(sink)
    # 끝 이벤트 칸이 될 값(spec 5.2, 6.4 done)
    assert result.todos_changed is True
    assert result.approvals_created == 1
    # 실제로 쓰기는 적용되고 삭제는 승인 대기(할 일 그대로)
    titles = sorted(t["title"] for t in todos(client))
    assert titles == ["보고서", "우유 사기"]


def test_ac22_2_progress_carries_no_tool_name_input_or_result(client, container, fake_llm):
    """AC22-2 '도구 입력·결과 원문은 받지 않는다', spec 5.3 마지막 줄."""
    tid = seed_todo(container, "보고서")
    fake_llm.queue(
        tools_only(tool_call("list_todos")),
        tools_only(tool_call("add_todo", title="우유 사기", due_date="2026-12-20")),
        tools_only(tool_call("delete_todo", todo_id=tid)),
        "끝났어요.",
    )
    conv = create_conversation(client)

    sink, _ = run_with_sink(container, conv)

    dump = sink.dump()
    forbidden = [
        "list_todos",
        "add_todo",
        "delete_todo",
        "우유 사기",
        "보고서",
        "2026-12-20",
        tid,
        '"items"',
        "items",
        "approval_required",
        "todo_id",
        "{",
    ]
    for needle in forbidden:
        assert needle not in dump, f"진행 상태에 {needle!r}: {dump}"
    # status는 단계 값만, text는 마지막 답 글자뿐
    assert "".join(sink.texts()) == "끝났어요."


def test_ac22_2_same_phase_is_reported_once_per_tool(client, container, fake_llm):
    """spec 5.3 '같은 단계가 이어져도 도구마다 한 번씩'(AC22-2 '도구가 시작될 때마다')."""
    fake_llm.queue(
        tools_only(tool_call("add_todo", title="우유"), tool_call("add_todo", title="빵")),
        "둘 다 추가했어요.",
    )
    conv = create_conversation(client)

    sink, result = run_with_sink(container, conv)

    assert sink.statuses() == ["thinking", "writing", "writing", "thinking", "answering"]
    assert result.todos_changed is True
    assert result.approvals_created == 0


def test_ac22_2_text_before_tool_matches_spec_example_order(client, container, fake_llm):
    """spec 6.5 '도구 하나를 쓰는 답의 예'의 상태·글자 순서(seq 빼고)."""
    fake_llm.queue(
        LlmResponse(text="확인해 볼게요", tool_calls=[tool_call("add_todo", title="우유 사기")]),
        "우유 사기를 추가했어요.",
    )
    conv = create_conversation(client)

    sink, result = run_with_sink(container, conv, "우유 사기 추가해줘")

    assert sink.collapsed() == [
        "thinking",
        "answering",
        "text",
        "writing",
        "thinking",
        "answering",
        "text",
    ], sink.dump()
    i_writing = sink.events.index(("status", "writing"))
    before = "".join(v for k, v in sink.events[:i_writing] if k == "text")
    after = "".join(v for k, v in sink.events[i_writing:] if k == "text")
    assert before == "확인해 볼게요"
    assert after == "우유 사기를 추가했어요."
    # 6.5 규칙 4: 저장되는 답은 마지막 LLM 호출의 글자
    assert last_assistant(client, conv)["content"] == "우유 사기를 추가했어요."
    assert result.todos_changed is True


def test_ac22_2_read_only_answer_says_todos_not_changed(client, container, fake_llm):
    seed_todo(container, "보고서")
    fake_llm.queue(tools_only(tool_call("list_todos")), "보고서가 있어요.")
    conv = create_conversation(client)

    sink, result = run_with_sink(container, conv)

    assert sink.statuses() == ["thinking", "reading", "thinking", "answering"]
    assert result.todos_changed is False
    assert result.approvals_created == 0


def test_ac22_2_ask_only_answer_creates_approval_and_changes_no_todo(client, container, fake_llm):
    tid = seed_todo(container, "보고서")
    fake_llm.queue(tools_only(tool_call("delete_todo", todo_id=tid)), "지워도 될지 물어볼게요.")
    conv = create_conversation(client)

    sink, result = run_with_sink(container, conv)

    assert sink.statuses() == ["thinking", "approval", "thinking", "answering"]
    assert result.todos_changed is False  # 할 일은 그대로(승인 대기)
    assert result.approvals_created == 1
    assert [t["title"] for t in todos(client)] == ["보고서"]


def test_ac22_2_unknown_tool_reports_no_tool_phase(client, container, fake_llm):
    """W-2: 등록 안 된 도구는 진행 상태를 보내지 않는다."""
    fake_llm.queue(tools_only(tool_call("no_such_tool")), "그건 못 해요.")
    conv = create_conversation(client)

    sink, result = run_with_sink(container, conv)

    assert sink.statuses() == ["thinking", "thinking", "answering"]
    assert result.todos_changed is False
    assert result.approvals_created == 0


def test_ac22_2_denied_tool_reports_no_tool_phase(monkeypatch, settings, clock, monotonic):
    """W-2: 판단 DENY는 진행 상태를 보내지 않는다(앱을 만들기 전에 판단표를 바꿈)."""
    monkeypatch.setitem(DECISIONS, "add_todo", Decision.DENY)
    llm = FakeLlm(monotonic=monotonic)
    app = create_app(settings=settings, llm=llm, clock=clock, monotonic=monotonic)
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            container = app.state.container
            llm.queue(tools_only(tool_call("add_todo", title="우유")), "추가할 수 없어요.")
            conv = create_conversation(c)

            sink, result = run_with_sink(container, conv)

            assert sink.statuses() == ["thinking", "thinking", "answering"]
            assert result.todos_changed is False
            assert todos(c) == []
    finally:
        app.state.container.engine.dispose()


def test_ac22_2_refusal_after_write_reports_no_change(client, container, fake_llm):
    """spec 5.2: 거절이면 todos_changed False, approvals_created 0(모아 둔 변경 버림)."""
    tid = seed_todo(container, "보고서")
    fake_llm.queue(
        tools_only(tool_call("add_todo", title="우유"), tool_call("delete_todo", todo_id=tid)),
        LlmResponse(text=None, refused=True),
    )
    conv = create_conversation(client)

    sink, result = run_with_sink(container, conv)

    assert sink.statuses() == ["thinking", "writing", "approval", "thinking"], sink.dump()
    assert sink.texts() == []  # 6.5 규칙 5: 거절 문장은 저장된 답(done)으로만
    assert result.todos_changed is False
    assert result.approvals_created == 0
    assert [t["title"] for t in todos(client)] == ["보고서"]


# ---------------------------------------------------------------- 다시 시도 (restart)


def test_ac22_restart_from_fake_resets_answer_and_saves_last_text(client, container, fake_llm):
    """spec 5.3: restart면 thinking을 보내고 '첫 글자' 표시를 되돌린다. 5.4 deltas 각본."""
    fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="다시"),
                deltas=[LlmDelta("text", "부분"), LlmDelta("restart"), LlmDelta("text", "다시")],
            )
        ]
    )
    conv = create_conversation(client)

    sink, _ = run_with_sink(container, conv)

    assert sink.events == [
        ("status", "thinking"),
        ("status", "answering"),
        ("text", "부분"),
        ("status", "thinking"),
        ("status", "answering"),
        ("text", "다시"),
    ], sink.dump()
    assert last_assistant(client, conv)["content"] == "다시"


def test_ac22_restart_twice_in_one_call_reports_answering_after_each(client, container, fake_llm):
    fake_llm.extend(
        [
            FakeStep(
                response=LlmResponse(text="셋째"),
                deltas=[
                    LlmDelta("text", "첫"),
                    LlmDelta("restart"),
                    LlmDelta("text", "둘"),
                    LlmDelta("restart"),
                    LlmDelta("text", "셋째"),
                ],
            )
        ]
    )
    conv = create_conversation(client)

    sink, _ = run_with_sink(container, conv)

    assert sink.collapsed() == [
        "thinking",
        "answering",
        "text",
        "thinking",
        "answering",
        "text",
        "thinking",
        "answering",
        "text",
    ]
    assert last_assistant(client, conv)["content"] == "셋째"


def test_ac22_empty_text_delta_is_not_a_first_letter(client, container, fake_llm):
    """spec 5.3 'answering: 첫 답변 글자 바로 앞'. 글자 없는 조각만 있는 도구 왕복에는 answering이
    없고, 다음 호출의 첫 글자 앞에는 한 번만 온다(PR 본문 '빈 text 조각' 처리와 같은 읽기)."""
    fake_llm.extend(
        [
            FakeStep(
                response=tools_only(tool_call("add_todo", title="우유")),
                deltas=[LlmDelta("text", "")],
            ),
            FakeStep(
                response=LlmResponse(text="추가했어요"),
                deltas=[LlmDelta("text", ""), LlmDelta("text", "추가했어요")],
            ),
        ]
    )
    conv = create_conversation(client)

    sink, _ = run_with_sink(container, conv)

    assert sink.statuses() == ["thinking", "writing", "thinking", "answering"], sink.dump()
    i_answering = sink.events.index(("status", "answering"))
    non_empty = [i for i, (k, v) in enumerate(sink.events) if k == "text" and v]
    assert non_empty and non_empty[0] == i_answering + 1  # 첫 글자 바로 앞
    assert "".join(sink.texts()) == "추가했어요"


@pytest.fixture
def real_app(settings, clock: FixedClock, monotonic: VirtualMonotonic):
    """실제 어댑터(MockTransport) 앱을 만드는 함수. CLAUDE.md '실제 어댑터를 키 없이'."""
    made: list[Any] = []

    def make(script: list[Any]):
        wire = w.Wire(script)
        app = create_app(settings=settings, llm=wire.llm(), clock=clock, monotonic=monotonic)
        made.append(app)
        return wire, app

    yield make
    for app in made:
        app.state.container.engine.dispose()


def test_ac22_restart_from_real_adapter_mid_stream_error_then_new_text(real_app):
    """spec 4.6: 시도 중 글자를 이미 보냈으면 다시 하기 전에 restart → 하네스가 thinking(W-8)."""
    wire, app = real_app(
        [w.stream(w.text("버릴 글자"), error_after=1), w.stream(w.text("새 글자"))]
    )
    with TestClient(app, raise_server_exceptions=False) as c:
        conv = create_conversation(c)

        sink, _ = run_with_sink(app.state.container, conv)

        assert sink.collapsed() == [
            "thinking",
            "answering",
            "text",
            "thinking",
            "answering",
            "text",
        ]
        i_restart = [i for i, e in enumerate(sink.events) if e == ("status", "thinking")][1]
        assert "".join(v for k, v in sink.events[:i_restart] if k == "text") == "버릴 글자"
        assert "".join(v for k, v in sink.events[i_restart:] if k == "text") == "새 글자"
        assert last_assistant(c, conv)["content"] == "새 글자"
        assert len(wire.requests) == 2


def test_ac22_restart_not_sent_when_retry_happens_before_any_text(real_app):
    """spec 4.6: restart는 '글자를 이미 흘려 보냈다면'만. 529 → 200은 thinking 한 번."""
    wire, app = real_app([w.error(529), w.stream(w.text("안녕하세요"))])
    with TestClient(app, raise_server_exceptions=False) as c:
        conv = create_conversation(c)

        sink, _ = run_with_sink(app.state.container, conv)

        assert sink.collapsed() == ["thinking", "answering", "text"]
        assert "".join(sink.texts()) == "안녕하세요"
        assert len(wire.requests) == 2


# ---------------------------------------------------------------- AC22-4 (서비스 층)


def assert_nothing_saved_and_can_send_again(client: TestClient, container, fake_llm, conv: str):
    assert history(client, conv) == []
    assert todos(client) == []
    # 하루 한도 2가 그대로: 두 번 더 보낼 수 있고 셋째는 429
    fake_llm.queue("하나", "둘")
    assert send(client, conv, "다시 1").status_code == 201
    assert send(client, conv, "다시 2").status_code == 201
    third = send(client, conv, "다시 3")
    assert third.status_code == 429, third.text
    assert third.json()["error"]["code"] == "DAILY_LIMIT_EXCEEDED"


def test_ac22_4_llm_failure_during_run_saves_nothing_and_releases_send(client, container, fake_llm):
    """spec 11.2 AC22-4 각본 1: FakeStep(error=TimeoutError())."""
    fake_llm.extend([FakeStep(error=TimeoutError())])
    conv = create_conversation(client)
    sink = Sink()
    prep = container.chat.prepare("alice", conv, "안녕")

    with pytest.raises(Exception) as excinfo:
        container.chat.run(prep, sink)

    assert type(excinfo.value).__name__ == "LlmUnavailableError"  # spec 3.3
    assert sink.statuses() == ["thinking"]  # 6.5 규칙 1: LLM 부르기 전 thinking
    assert sink.texts() == []
    # 다음 전송 가능(전송 표시 풀림), 메시지·할 일 0, 한도 그대로
    assert_nothing_saved_and_can_send_again(client, container, fake_llm, conv)


def test_ac22_4_failure_after_successful_tool_round_drops_prepared_change(
    client, container, fake_llm
):
    """spec 11.2 AC22-4 각본 2: 첫 왕복 성공(add_todo) 뒤 실패."""
    fake_llm.queue(tools_only(tool_call("add_todo", title="우유 사기")))
    fake_llm.extend([FakeStep(error=TimeoutError())])
    conv = create_conversation(client)
    sink = Sink()

    with pytest.raises(Exception) as excinfo:
        container.chat.run(container.chat.prepare("alice", conv, "우유 추가"), sink)

    assert type(excinfo.value).__name__ == "LlmUnavailableError"
    assert sink.statuses() == ["thinking", "writing", "thinking"]
    assert_nothing_saved_and_can_send_again(client, container, fake_llm, conv)


def test_ac22_4_failure_after_streamed_text_saves_nothing(real_app):
    """실제 어댑터: 글자를 흘린 뒤 스트림 중간 오류가 세 번 → 실패. 흘린 글자는 저장되지 않는다."""
    _, app = real_app(
        [
            w.stream(w.text("버릴 글자 하나"), error_after=1),
            w.stream(w.text("버릴 글자 둘"), error_after=1),
            w.stream(w.text("버릴 글자 셋"), error_after=1),
            w.stream(w.text("다음 답")),
        ]
    )
    container = app.state.container
    with TestClient(app, raise_server_exceptions=False) as c:
        conv = create_conversation(c)
        sink = Sink()

        with pytest.raises(Exception) as excinfo:
            container.chat.run(container.chat.prepare("alice", conv, "안녕"), sink)

        assert type(excinfo.value).__name__ == "LlmUnavailableError"
        assert "버릴 글자 하나" in "".join(sink.texts())
        assert history(c, conv) == []
        assert todos(c) == []
        # 전송 표시가 풀려 다음 전송이 된다
        ok = send(c, conv, "다시")
        assert ok.status_code == 201, ok.text
        assert [m["content"] for m in history(c, conv)] == ["다시", "다음 답"]


# ---------------------------------------------------------------- AC22-7 (서비스 층)


def prompt_lines(system: str) -> list[str]:
    return [line.strip() for line in system.splitlines() if len(line.strip()) >= 6]


def test_ac22_7_progress_has_no_system_prompt_or_thinking_from_fake(client, container, fake_llm):
    """spec 11.2 AC22-7: 도구 왕복, provider_content=("THINK",)."""
    fake_llm.queue(
        LlmResponse(
            text=None,
            tool_calls=[tool_call("add_todo", title="우유")],
            provider_content=("THINK",),
        ),
        LlmResponse(text="추가했어요.", provider_content=("THINK",)),
    )
    conv = create_conversation(client)

    sink, _ = run_with_sink(container, conv)

    dump = sink.dump()
    assert "THINK" not in dump
    lines = prompt_lines(fake_llm.calls[0].system)
    assert lines, "지시문 줄을 읽지 못했다"
    for line in lines:
        assert line not in dump, f"진행 상태에 지시문 줄: {line!r}"
    assert "".join(sink.texts()) == "추가했어요."


def test_ac22_7_progress_has_no_thinking_signature_or_tool_input_from_real_adapter(real_app):
    """spec 4.3 2: text_delta만 알린다(thinking·signature·input_json 조각은 안 알림)."""
    wire, app = real_app(
        [
            w.stream(
                w.thinking("생각-표시", "sig-1"),
                w.tool("tu1", "add_todo", {"title": "우유 사기"}),
                stop_reason="tool_use",
            ),
            w.stream(w.thinking("생각-둘", "sig-2"), w.text("추가했어요")),
        ]
    )
    with TestClient(app, raise_server_exceptions=False) as c:
        conv = create_conversation(c)

        sink, _ = run_with_sink(app.state.container, conv)

        dump = sink.dump()
        for needle in ["생각-표시", "생각-둘", "sig-1", "sig-2", "tu1", "add_todo", "우유 사기"]:
            assert needle not in dump, f"진행 상태에 {needle!r}: {dump}"
        system_text = "\n".join(b["text"] for b in wire.bodies[0]["system"])
        for line in prompt_lines(system_text):
            assert line not in dump, f"진행 상태에 지시문 줄: {line!r}"
        assert sink.statuses() == ["thinking", "writing", "thinking", "answering"]
        assert "".join(sink.texts()) == "추가했어요"
        assert [t["title"] for t in todos(c)] == ["우유 사기"]
