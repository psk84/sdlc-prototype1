from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.llm.fake import FakeLlm, FakeStep
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.repositories import SqlUnitOfWorkFactory, build_engine
from app.application.assistant_tools import AssistantTools
from app.application.chat_service import MAX_TOOL_ROUNDS, ChatService
from app.application.conversation_service import ConversationService
from app.application.ports import LlmResponse, ToolCall
from app.application.todo_service import TodoService
from app.domain.errors import LlmUnavailableError


class FakeMonotonic:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def svc():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(datetime(2026, 12, 12, 3, 0, tzinfo=UTC))
    uow = SqlUnitOfWorkFactory(engine)
    llm = FakeLlm()
    mono = FakeMonotonic()
    chat = ChatService(uow, llm, AssistantTools(TodoService(clock)), clock, 100, 30.0, mono)
    conv = ConversationService(uow, clock).create("a", None)
    yield chat, llm, mono, conv.id
    engine.dispose()


def tool_response(i: int = 0) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(f"t{i}", "list_todos", {})])


def test_five_tool_rounds_then_text_is_ok(svc):
    chat, llm, _, cid = svc
    llm.queue(*[tool_response(i) for i in range(MAX_TOOL_ROUNDS)], "끝")
    result = chat.send("a", cid, "hi")
    assert result.assistant_message.content == "끝"
    assert result.llm_rounds == MAX_TOOL_ROUNDS + 1
    assert result.user_message.seq == 1 and result.assistant_message.seq == 2


def test_more_than_five_tool_rounds_fails(svc):
    chat, llm, _, cid = svc
    llm.queue(*[tool_response(i) for i in range(MAX_TOOL_ROUNDS + 1)])
    with pytest.raises(LlmUnavailableError):
        chat.send("a", cid, "hi")


def test_empty_reply_fails(svc):
    chat, llm, _, cid = svc
    llm.queue(LlmResponse(text="   "))
    with pytest.raises(LlmUnavailableError):
        chat.send("a", cid, "hi")


def test_deadline_passes_remaining_time(svc):
    chat, llm, mono, cid = svc

    class Advancing(FakeLlm):
        def complete(self, system, messages, tools, timeout_s):
            mono.t += 12
            return super().complete(system, messages, tools, timeout_s)

    slow = Advancing()
    slow.queue(tool_response(), tool_response(1), "늦음")
    chat._loop._llm = slow
    with pytest.raises(LlmUnavailableError):
        chat.send("a", cid, "hi")
    assert [round(c.timeout_s) for c in slow.calls] == [30, 18, 6]


def test_deadline_already_spent_before_next_round(svc):
    chat, _, mono, cid = svc

    class Exact(FakeLlm):
        def complete(self, system, messages, tools, timeout_s):
            mono.t += timeout_s  # 정확히 마감에 도달
            return tool_response()

    chat._loop._llm = Exact()
    with pytest.raises(LlmUnavailableError):
        chat.send("a", cid, "hi")


def test_fake_delay_longer_than_timeout(svc):
    chat, llm, _, cid = svc
    llm.extend([FakeStep(delay_s=60)])
    with pytest.raises(LlmUnavailableError):
        chat.send("a", cid, "hi")


def test_fake_short_delay_and_default_reply():
    llm = FakeLlm()
    llm.extend([FakeStep(delay_s=0.01), FakeStep(error=LlmUnavailableError())])
    assert llm.complete("s", [], [], 1.0).text == "알겠어요."
    with pytest.raises(LlmUnavailableError):
        llm.complete("s", [], [], 1.0)
    assert llm.complete("s", [], [], 1.0).text == "알겠어요."


def test_virtual_monotonic_moves_only_by_advance():
    from app.adapters.outbound.clock import VirtualMonotonic

    mono = VirtualMonotonic(start=5.0)
    llm = FakeLlm(monotonic=mono)
    llm.extend([FakeStep(delay_s=2.5), FakeStep(delay_s=10)])
    assert llm.complete("s", [], [], 30.0).text == "알겠어요."
    assert mono() == 7.5
    with pytest.raises(LlmUnavailableError):
        llm.complete("s", [], [], 4.0)  # 지연이 남은 시간 이상이면 남은 시간만큼 흐르고 실패
    assert mono() == 11.5
    with pytest.raises(ValueError):
        mono.advance(-1)
