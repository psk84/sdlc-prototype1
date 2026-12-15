"""통화 승인 API 테스트 도우미 (KAN-56 PR 9c, spec 5.1·5.2·6.1·6.2). 인수 테스트는 QA 몫."""

from __future__ import annotations

from sqlalchemy import select

from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.persistence.orm import CallRow
from app.application.ports import LlmResponse, ToolCall
from app.config import Settings
from tests.conftest import headers

ARGS = {
    "phone_number": "010-1234-5678",
    "callee_name": "정비소",
    "purpose": "INQUIRY",
    "task": "수리 끝났는지 묻기",
    "share": [{"label": "차량 번호", "value": "12가 3456"}],
}


def settings_on(**more) -> Settings:
    return Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", calling_enabled=True, **more
    )


def new_conversation(client, user: str = "alice") -> str:
    return client.post("/v1/conversations", json={}, headers=headers(user)).json()["id"]


def ask_call(client, fake_llm: FakeLlm, cid: str, user: str = "alice", **args) -> None:
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "request_call", {**ARGS, **args})]),
        "승인이 필요해요.",
    )
    resp = client.post(
        f"/v1/conversations/{cid}/messages", json={"content": "전화해 줘"}, headers=headers(user)
    )
    assert resp.status_code == 201, resp.text


def pending(client, user: str = "alice") -> list[dict]:
    resp = client.get("/v1/approvals", headers=headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


def call_rows(container) -> list[CallRow]:
    with container.uow_factory() as uow:
        found = list(uow.session.scalars(select(CallRow)).all())
        uow.session.expunge_all()
    return found


def decide(client, approval_id: str, choice, user: str = "alice"):
    return client.post(
        f"/v1/approvals/{approval_id}/decision", json={"choice": choice}, headers=headers(user)
    )


def only_approval_id(client, user: str = "alice") -> str:
    (item,) = pending(client, user)
    return item["id"]


def notices_of(client, cid: str, user: str = "alice") -> list[str]:
    resp = client.get(f"/v1/conversations/{cid}/messages", headers=headers(user))
    return [m["content"] for m in resp.json()["items"] if m["role"] == "notice"]
