"""ChatService 준비 → 루프 → 적용 (KAN-23 spec 4.2~4.5, H-8·H-9·H-10)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

import pytest

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.persistence.migrate import run_migrations
from app.adapters.outbound.persistence.orm import MessageRow, SendLeaseRow, TodoRow
from app.adapters.outbound.persistence.repositories import (
    SqlMessageRepository,
    SqlUnitOfWorkFactory,
    build_engine,
)
from app.application.assistant_tools import AssistantTools
from app.application.chat_service import ChatService
from app.application.conversation_service import ConversationService
from app.application.ports import LlmResponse, SeqConflictError, ToolCall
from app.application.todo_service import TodoService
from app.domain.errors import DailyLimitExceededError
from app.domain.models import Message, Role

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def env():
    engine = build_engine("sqlite://")
    run_migrations(engine)
    clock = FixedClock(NOW)
    uow = SqlUnitOfWorkFactory(engine)
    llm = FakeLlm()
    chat = ChatService(uow, llm, AssistantTools(TodoService(clock)), clock, 100, 30.0, lambda: 0.0)
    conv = ConversationService(uow, clock).create("a", None)
    yield chat, llm, uow, conv.id
    engine.dispose()


def rows(uow_factory, row) -> int:
    with uow_factory() as uow:
        return uow.session.query(row).count()


def user_message(cid: str, seq: int) -> Message:
    return Message(f"m{seq}", cid, "a", Role.USER, "x", seq, NOW)


def test_h8_limit_is_counted_again_at_apply(env):
    chat, _, uow_factory, cid = env
    with uow_factory() as uow:
        for i in range(99):
            uow.messages.add(user_message(cid, i + 1))
        uow.commit()

    class SneakyLlm(FakeLlm):
        def complete(self, system, messages, tools, timeout_s):
            # 준비를 통과한 뒤 LLM 대기 중에 같은 사용자의 다른 메시지가 저장된다.
            if not self.calls:
                self.calls.append(None)
                with uow_factory() as uow:
                    uow.messages.add(user_message(cid, 100))
                    uow.commit()
                return LlmResponse(
                    text=None, tool_calls=[ToolCall("c1", "add_todo", {"title": "t"})]
                )
            return LlmResponse(text="추가했어요.")

    chat._loop._llm = SneakyLlm()
    with pytest.raises(DailyLimitExceededError):
        chat.send("a", cid, "안녕")
    assert rows(uow_factory, MessageRow) == 100  # 이 요청의 메시지는 저장 안 됨
    assert rows(uow_factory, TodoRow) == 0
    assert rows(uow_factory, SendLeaseRow) == 0


def test_h9_seq_conflict_retries_once(env, monkeypatch, caplog):
    chat, _, uow_factory, cid = env
    chat.send("a", cid, "첫째")  # seq 1, 2
    real = SqlMessageRepository.next_seq
    calls = {"n": 0}

    def stale_first(self, conversation_id):
        calls["n"] += 1
        value = real(self, conversation_id)
        return value - 1 if calls["n"] == 1 else value  # 첫 호출은 이미 쓰인 값

    monkeypatch.setattr(SqlMessageRepository, "next_seq", stale_first)
    caplog.set_level(logging.WARNING, logger="app.chat")
    result = chat.send("a", cid, "둘째")
    assert (result.user_message.seq, result.assistant_message.seq) == (3, 4)
    assert calls["n"] == 2
    assert [r.getMessage() for r in caplog.records] == ["apply retry reason=seq_conflict"]
    assert rows(uow_factory, MessageRow) == 4
    assert rows(uow_factory, SendLeaseRow) == 0


def test_h9_second_seq_conflict_fails_and_saves_nothing(env, monkeypatch):
    chat, llm, uow_factory, cid = env
    chat.send("a", cid, "첫째")
    real = SqlMessageRepository.next_seq
    monkeypatch.setattr(SqlMessageRepository, "next_seq", lambda s, c: real(s, c) - 1)
    llm.queue(LlmResponse(text=None, tool_calls=[ToolCall("c1", "add_todo", {"title": "t"})]))
    with pytest.raises(SeqConflictError):
        chat.send("a", cid, "둘째")
    assert rows(uow_factory, MessageRow) == 2
    assert rows(uow_factory, TodoRow) == 0
    assert rows(uow_factory, SendLeaseRow) == 0


def test_h10_list_in_same_message_sees_staged_todo(env):
    chat, llm, uow_factory, cid = env
    seen_in_db: list[int] = []

    class Peeking(FakeLlm):
        def complete(self, system, messages, tools, timeout_s):
            seen_in_db.append(rows(uow_factory, TodoRow))
            return super().complete(system, messages, tools, timeout_s)

    peeking = Peeking()
    peeking.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "add_todo", {"title": "우유"})]),
        LlmResponse(text=None, tool_calls=[ToolCall("c2", "list_todos", {})]),
        "추가하고 목록을 봤어요.",
    )
    chat._loop._llm = peeking
    chat.send("a", cid, "우유 추가하고 목록 보여줘")
    listed = json.loads(peeking.calls[2].messages[-1].content)
    assert [t["title"] for t in listed["items"]] == ["우유"]
    assert seen_in_db == [0, 0, 0]  # 루프 중에는 DB에 쓰지 않았다
    assert rows(uow_factory, TodoRow) == 1


def test_lease_release_failure_keeps_original_error(env, caplog):
    chat, llm, uow_factory, cid = env
    llm.queue(LlmResponse(text="  "))  # 빈 답변 → 503
    real_factory = chat._uow
    calls = {"n": 0}

    def flaky_factory(write=False):
        calls["n"] += 1
        if calls["n"] == 2:  # 준비 다음, 실패 뒤 표시 풀기
            raise RuntimeError("db down")
        return real_factory(write)

    chat._uow = flaky_factory
    caplog.set_level(logging.WARNING, logger="app.chat")
    from app.domain.errors import LlmUnavailableError

    with pytest.raises(LlmUnavailableError):
        chat.send("a", cid, "안녕")
    assert "send lease release failed" in [r.getMessage() for r in caplog.records]
    assert rows(uow_factory, SendLeaseRow) == 1  # 60초 뒤 만료에 맡긴다
