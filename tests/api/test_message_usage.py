"""답변별 사용량 저장 (KAN-46 spec 3.1·3.2, POL-48). 연습 모드는 0, API에는 내지 않는다(Q-33)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.domain.models import Message, Role, TokenUsage
from tests.conftest import headers


def _send(client, text="안녕"):
    cid = client.post("/v1/conversations", headers=headers(), json={}).json()["id"]
    r = client.post(f"/v1/conversations/{cid}/messages", headers=headers(), json={"content": text})
    assert r.status_code == 201, r.text
    return cid, r


def test_practice_reply_saves_zero_usage_and_user_message_none(client, container, fake_llm):
    fake_llm.queue("반가워요")
    cid, r = _send(client)
    with container.uow_factory() as uow:
        user, assistant = uow.messages.list_all(cid)
    assert user.usage is None
    assert assistant.usage == TokenUsage()
    # 사용량은 API 응답에 넣지 않는다 (W-11)
    assert "usage" not in str(r.json())
    items = client.get(f"/v1/conversations/{cid}/messages", headers=headers()).json()["items"]
    assert all(set(m) == {"id", "role", "content", "created_at", "ai_generated"} for m in items)


def test_repository_round_trips_usage(container):
    cid = container.conversations.create("alice", None).id
    usage = TokenUsage(100, 20, 30, 40)
    with container.uow_factory(write=True) as uow:
        uow.messages.add(_message("m1", cid, 1, usage))
        uow.messages.add(_message("m2", cid, 2, None))
        uow.commit()
    with container.uow_factory() as uow:
        first, second = uow.messages.list_all(cid)
    assert first.usage == usage
    assert second.usage is None


def test_token_usage_adds_field_by_field():
    total = TokenUsage(1, 2, 3, 4) + TokenUsage(10, 20, 30, 40)
    assert total == TokenUsage(11, 22, 33, 44)


def _message(mid: str, cid: str, seq: int, usage: TokenUsage | None) -> Message:
    return Message(
        id=mid,
        conversation_id=cid,
        user_id="alice",
        role=Role.ASSISTANT,
        content="답",
        seq=seq,
        created_at=datetime(2026, 12, 12, 3, 0, tzinfo=UTC),
        usage=usage,
    )
