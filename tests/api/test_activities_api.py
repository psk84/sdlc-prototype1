"""활동 기록 조회 API (KAN-42 spec 4장, POL-41)."""

from __future__ import annotations

import base64
import uuid
from datetime import timedelta

import pytest

from app.adapters.outbound.persistence.orm import ActivityRecordRow, ApprovalRequestRow
from app.application.ports import LlmResponse, ToolCall
from tests.conftest import headers


def seed(container, clock, user: str = "alice", n: int = 1, **kw) -> list[str]:
    """기록 n개를 1초 간격(앞이 오래됨)으로 넣고 id를 넣은 순서로 돌려준다."""
    ids = []
    with container.uow_factory(write=True) as uow:
        for i in range(n):
            rid = str(uuid.uuid4())
            at = kw.get("attempted_at", clock.now() - timedelta(seconds=n - i))
            uow.session.add(
                ActivityRecordRow(
                    id=rid,
                    user_id=user,
                    conversation_id=kw.get("conversation_id", "c1"),
                    request_id=str(uuid.uuid4()),
                    seq=1,
                    tool_name=kw.get("tool_name", "list_todos"),
                    risk=kw.get("risk", "READ"),
                    decision=kw.get("decision", "ALLOW"),
                    target_todo_id=None,
                    target_title=kw.get("target_title"),
                    result_code=kw.get("result_code", "OK"),
                    state=kw.get("state", "NOT_APPLICABLE"),
                    attempted_at=at,
                    finalized_at=at,
                )
            )
            ids.append(rid)
        uow.commit()
    return ids


def get(client, user: str = "alice", **params):
    return client.get("/v1/activities", params=params, headers=headers(user))


def test_lists_newest_first_with_visible_fields_only(client, container, clock):
    ids = seed(container, clock, n=3, conversation_id="c9", target_title="우유")
    resp = get(client)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [x["id"] for x in body["items"]] == ids[::-1]
    assert body["next_cursor"] is None
    assert set(body["items"][0]) == {
        "id",
        "conversation_id",
        "tool_name",
        "risk",
        "decision",
        "target_title",
        "result_code",
        "outcome",
        "attempted_at",
    }
    first = body["items"][0]
    assert (first["conversation_id"], first["target_title"], first["outcome"]) == (
        "c9",
        "우유",
        "DONE",
    )
    assert first["attempted_at"].endswith("Z")


def test_pages_with_cursor_without_gaps_or_overlap(client, container, clock):
    ids = seed(container, clock, n=25)
    first = get(client).json()
    assert len(first["items"]) == 20
    second = get(client, cursor=first["next_cursor"]).json()
    assert second["next_cursor"] is None
    got = [x["id"] for x in first["items"] + second["items"]]
    assert got == ids[::-1]


def test_same_time_rows_are_ordered_by_id_across_pages(client, container, clock):
    ids = seed(container, clock, n=5, attempted_at=clock.now())
    a = get(client, limit=2).json()
    b = get(client, limit=2, cursor=a["next_cursor"]).json()
    c = get(client, limit=2, cursor=b["next_cursor"]).json()
    got = [x["id"] for x in a["items"] + b["items"] + c["items"]]
    assert got == sorted(ids, reverse=True)
    assert c["next_cursor"] is None


def test_only_own_records(client, container, clock):
    seed(container, clock, user="bob", n=2)
    bob_cursor = get(client, user="bob", limit=1).json()["next_cursor"]
    assert get(client).json()["items"] == []
    assert get(client, cursor=bob_cursor).json()["items"] == []


def test_records_past_retention_are_hidden(client, container, clock):
    old = seed(container, clock, attempted_at=clock.now() - timedelta(days=90, seconds=1))
    edge = seed(container, clock, attempted_at=clock.now() - timedelta(days=90))
    got = [x["id"] for x in get(client).json()["items"]]
    assert got == edge and old[0] not in got


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"cursor": "!!!"},
        {"cursor": base64.urlsafe_b64encode(b"x|y").decode()},
        # 500이 아니라 400 (Review R-2)
        {"cursor": base64.urlsafe_b64encode(b"0001-01-01T00:00:00+05:00|id").decode()},
    ],
)
def test_bad_params_are_invalid_request(client, params):
    resp = get(client, **params)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_REQUEST"


def test_limit_100_is_allowed(client, container, clock):
    seed(container, clock, n=3)
    assert len(get(client, limit=100).json()["items"]) == 3


def test_requires_user_id(client):
    assert client.get("/v1/activities").status_code == 401


def test_pending_approval_then_expired_is_shown_without_writing(client, container, fake_llm, clock):
    cid = client.post("/v1/conversations", json={}, headers=headers()).json()["id"]
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "delete_todo", {"todo_id": todo.id})]),
        "승인해 주세요.",
    )
    client.post(f"/v1/conversations/{cid}/messages", json={"content": "지워줘"}, headers=headers())

    (item,) = get(client).json()["items"]
    assert (item["tool_name"], item["decision"], item["outcome"]) == (
        "delete_todo",
        "ASK",
        "APPROVAL_PENDING",
    )
    assert item["target_title"] == "보고서"

    clock.advance(hours=24)
    (item,) = get(client).json()["items"]
    assert item["outcome"] == "APPROVAL_EXPIRED"
    with container.uow_factory() as uow:
        (status,) = uow.session.query(ApprovalRequestRow.status).one()
    assert status == "PENDING"  # 조회는 쓰지 않는다


def test_approved_delete_shows_ask_allowed_and_approved_done(client, container, fake_llm):
    cid = client.post("/v1/conversations", json={}, headers=headers()).json()["id"]
    with container.uow_factory(write=True) as uow:
        todo = container.todo_service.add(uow, "alice", "보고서", None)
        uow.commit()
    fake_llm.queue(
        LlmResponse(text=None, tool_calls=[ToolCall("c1", "delete_todo", {"todo_id": todo.id})]),
        "승인해 주세요.",
    )
    client.post(f"/v1/conversations/{cid}/messages", json={"content": "지워줘"}, headers=headers())
    (approval,) = client.get("/v1/approvals", headers=headers()).json()["items"]
    r = client.post(
        f"/v1/approvals/{approval['id']}/decision", json={"choice": "ONCE"}, headers=headers()
    )
    assert r.status_code == 200, r.text

    items = get(client).json()["items"]
    by_decision = {x["decision"]: x["outcome"] for x in items}
    assert by_decision == {"ASK": "APPROVAL_ALLOWED", "APPROVED": "DONE"}
