"""메시지 전송의 준비·실행 나누기와 결과 칸 (KAN-50 spec 5.2)."""

from __future__ import annotations

import pytest

from app.adapters.outbound.llm.fake import FakeStep
from app.application.ports import LlmResponse, ProgressPhase, ToolCall
from app.config import Settings
from app.domain.errors import (
    ConversationNotFoundError,
    DailyLimitExceededError,
    InvalidRequestError,
    LlmUnavailableError,
    SendInProgressError,
)
from tests.conftest import headers


class Sink:
    def __init__(self) -> None:
        self.phases: list[str] = []
        self.got = ""

    def status(self, phase: ProgressPhase) -> None:
        self.phases.append(phase.value)

    def text(self, delta: str) -> None:
        self.got += delta


def _conv(client) -> str:
    return client.post("/v1/conversations", headers=headers(), json={}).json()["id"]


def _tool(name: str, args: dict) -> LlmResponse:
    return LlmResponse(text=None, tool_calls=[ToolCall(f"c-{name}", name, args)])


def test_prepare_checks_input_and_ownership_before_holding_the_lease(client, container):
    cid = _conv(client)
    with pytest.raises(InvalidRequestError):
        container.chat.prepare("alice", cid, "   ")
    with pytest.raises(ConversationNotFoundError):
        container.chat.prepare("bob", cid, "안녕")
    prep = container.chat.prepare("alice", cid, "  안녕  ")
    assert (prep.user_id, prep.conversation_id, prep.text) == ("alice", cid, "안녕")
    with pytest.raises(SendInProgressError):  # 표시를 잡은 채 run 전
        container.chat.prepare("alice", cid, "또")


def test_run_with_sink_reports_progress_and_result_fields(client, container, fake_llm):
    cid = _conv(client)
    fake_llm.queue(_tool("add_todo", {"title": "우유 사기"}), "추가했어요")
    sink = Sink()
    result = container.chat.run(container.chat.prepare("alice", cid, "우유"), sink)
    assert result.assistant_message.content == "추가했어요"
    assert (result.todos_changed, result.approvals_created, result.llm_rounds) == (True, 0, 2)
    assert sink.phases == ["thinking", "writing", "thinking", "answering"]
    assert sink.got == "추가했어요"
    assert container.chat.prepare("alice", cid, "다음")  # 표시가 풀렸다


def test_read_only_answer_changes_no_todos(client, container, fake_llm):
    cid = _conv(client)
    fake_llm.queue(_tool("list_todos", {}), "없어요")
    result = container.chat.send("alice", cid, "목록")
    assert (result.todos_changed, result.approvals_created) == (False, 0)


def test_delete_ask_counts_created_approvals(client, container, fake_llm):
    cid = _conv(client)
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    fake_llm.queue(_tool("delete_todo", {"todo_id": todo.id}), "승인해 주세요")
    result = container.chat.send("alice", cid, "지워줘")
    assert (result.todos_changed, result.approvals_created) == (False, 1)


def test_skipped_group_is_not_a_change(client, container, fake_llm, monkeypatch):
    cid = _conv(client)
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    fake_llm.queue(_tool("complete_todo", {"todo_id": todo.id}), "완료했어요")
    real = fake_llm.complete

    def complete(*args):
        if fake_llm.calls:  # 두 번째 호출 전에 화면에서 지움 → 적용 때 묶음을 건너뜀
            with container.uow_factory(write=True) as uow:
                container.todo_service.delete(uow, "alice", todo.id)
                uow.commit()
        return real(*args)

    monkeypatch.setattr(fake_llm, "complete", complete)
    result = container.chat.send("alice", cid, "완료")
    assert result.assistant_message.content == "완료했어요"
    assert result.todos_changed is False


def test_refusal_reports_no_change(client, container, fake_llm):
    cid = _conv(client)
    fake_llm.queue(
        _tool("add_todo", {"title": "a"}),
        LlmResponse(text=None, refused=True),
    )
    result = container.chat.send("alice", cid, "추가")
    assert (result.refused, result.todos_changed, result.approvals_created) == (True, False, 0)


def test_run_failure_releases_the_lease_and_raises(client, container, fake_llm):
    cid = _conv(client)
    fake_llm.queue(_tool("add_todo", {"title": "a"}))
    fake_llm.extend([FakeStep(error=TimeoutError())])
    with pytest.raises(LlmUnavailableError):
        container.chat.run(container.chat.prepare("alice", cid, "추가"), Sink())
    assert container.chat.prepare("alice", cid, "다시")
    assert client.get("/v1/todos", headers=headers()).json()["items"] == []


@pytest.mark.parametrize(
    "settings",
    [
        Settings(
            _env_file=None, database_url="sqlite://", llm_provider="fake", daily_message_limit=1
        )
    ],
)
def test_prepare_refuses_over_daily_limit_before_holding_the_lease(client, container, fake_llm):
    """spec 6.2: 하루 한도 넘음(429)도 prepare에서 도메인 오류로 끝난다. LLM은 부르지 않는다."""
    cid = _conv(client)
    container.chat.send("alice", cid, "첫 메시지")
    calls = len(fake_llm.calls)
    with pytest.raises(DailyLimitExceededError):
        container.chat.prepare("alice", cid, "둘째")
    assert len(fake_llm.calls) == calls
    assert [
        m["role"]
        for m in client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]
    ] == ["user", "assistant"]
