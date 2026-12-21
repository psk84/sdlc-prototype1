"""통화 기록 목록·한 건 API (KAN-56 PR 10b, spec 5.3·5.4·13장). 인수 테스트는 QA 몫."""

from __future__ import annotations

import logging

import pytest
from sqlalchemy import func, select

from app.adapters.outbound.persistence.orm import CallAccessLogRow
from app.config import Settings
from tests.api.call_helpers import (
    ask_call,
    decide,
    new_conversation,
    notices_of,
    only_approval_id,
    settings_on,
)
from tests.conftest import headers

OPENING = "안녕하세요, 고객님을 대신해 전화드린 AI 비서예요."
ITEM_KEYS = {
    "id",
    "practice",
    "status",
    "end_reason",
    "callee_name",
    "purpose",
    "placed_at",
    "ended_at",
    "conversation_id",
    "content_deleted",
}
DETAIL_KEYS = {
    "id",
    "practice",
    "status",
    "end_reason",
    "phone_number",
    "callee_name",
    "purpose",
    "task",
    "share",
    "caller_name",
    "expected_minutes",
    "placed_at",
    "started_at",
    "taken_over_at",
    "ended_at",
    "lines",
    "last_seq",
    "summary",
    "content_deleted",
    "conversation_id",
    # 기대 바뀜 (KAN-62 D2, spec 4.4·6장): 한 건 응답에 두 칸을 더함
    "opening",
    "estimated_cost_won",
}


@pytest.fixture
def settings() -> Settings:
    return settings_on()


def _call(client, fake_llm) -> tuple[str, str]:
    cid = new_conversation(client)
    ask_call(client, fake_llm, cid)
    resp = decide(client, only_approval_id(client), "ONCE")
    assert resp.status_code == 200, resp.text
    return cid, resp.json()["approval"]["call"]["id"]


def _logs(container) -> int:
    with container.uow_factory() as uow:
        return uow.session.scalar(select(func.count()).select_from(CallAccessLogRow))


def _get(client, path: str, user: str = "alice"):
    return client.get(path, headers=headers(user))


def test_detail_shows_lines_and_ends_with_the_summary(client, fake_llm, container, clock):
    cid, call_id = _call(client, fake_llm)
    resp = _get(client, f"/v1/calls/{call_id}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == DETAIL_KEYS
    assert body["status"] == "IN_PROGRESS"
    assert body["phone_number"] == "010-1234-5678"
    assert body["share"] == [{"label": "차량 번호", "value": "12가 3456"}]
    assert body["lines"] == [
        {"seq": 1, "speaker": "AI", "text": OPENING, "at": "2026-12-12T03:00:00Z"}
    ]
    assert (body["last_seq"], body["summary"], body["content_deleted"]) == (1, None, False)
    assert body["conversation_id"] == cid

    clock.advance(seconds=11)
    container.calls.run_due()
    polled = _get(client, f"/v1/calls/{call_id}?after_seq=1").json()
    assert [ln["seq"] for ln in polled["lines"]] == [2, 3, 4]
    assert polled["last_seq"] == 4
    assert polled["status"] == "ENDED"
    assert polled["summary"].startswith("[연습 통화] 정비소 · 문의")
    again = _get(client, f"/v1/calls/{call_id}?after_seq=4").json()
    assert (again["lines"], again["last_seq"]) == ([], 4)


def test_each_detail_view_logs_one_access_and_the_list_logs_none(client, fake_llm, container):
    _, call_id = _call(client, fake_llm)
    assert _logs(container) == 0
    for _ in range(3):
        assert _get(client, f"/v1/calls/{call_id}").status_code == 200
    assert _logs(container) == 3
    assert _get(client, "/v1/calls").status_code == 200
    assert _logs(container) == 3
    assert _get(client, f"/v1/calls/{call_id}", user="bob").status_code == 404
    assert _logs(container) == 3


def test_list_has_no_number_task_lines_or_summary(client, fake_llm, container, clock):
    cid, call_id = _call(client, fake_llm)
    clock.advance(seconds=11)
    container.calls.run_due()
    resp = _get(client, "/v1/calls")
    assert resp.status_code == 200
    body = resp.json()
    (item,) = body["items"]
    assert set(item) == ITEM_KEYS
    assert item["id"] == call_id
    assert (item["status"], item["end_reason"]) == ("ENDED", "COMPLETED")
    assert body["next_cursor"] is None
    for secret in ("010-1234-5678", "01012345678", "수리 끝났는지", OPENING, "[연습 통화]"):
        assert secret not in resp.text


def test_list_pages_and_other_users_see_nothing(client, fake_llm, container, clock):
    _, first = _call(client, fake_llm)
    assert client.post(f"/v1/calls/{first}/hangup", headers=headers("alice")).status_code == 200
    clock.advance(seconds=1)
    _, second = _call(client, fake_llm)
    page = _get(client, "/v1/calls?limit=1").json()
    assert [i["id"] for i in page["items"]] == [second]
    rest = _get(client, f"/v1/calls?limit=1&cursor={page['next_cursor']}").json()
    assert ([i["id"] for i in rest["items"]], rest["next_cursor"]) == ([first], None)
    assert _get(client, "/v1/calls", user="bob").json() == {"items": [], "next_cursor": None}


@pytest.mark.parametrize(
    "query", ["limit=0", "limit=51", "limit=abc", "cursor=%21%21", "cursor=bm9wZQ"]
)
def test_bad_list_query_is_400(client, query):
    resp = _get(client, f"/v1/calls?{query}")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_REQUEST"


@pytest.mark.parametrize("after_seq", ["-1", "x", "1.5"])
def test_bad_after_seq_is_400(client, fake_llm, container, after_seq):
    _, call_id = _call(client, fake_llm)
    resp = _get(client, f"/v1/calls/{call_id}?after_seq={after_seq}")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_REQUEST"
    assert _logs(container) == 0


def test_unknown_or_someone_elses_call_is_404(client, fake_llm):
    _, call_id = _call(client, fake_llm)
    for user, target in (("bob", call_id), ("alice", "no-such-call")):
        resp = _get(client, f"/v1/calls/{target}", user=user)
        assert resp.status_code == 404
        assert resp.json()["error"] == {
            "code": "CALL_NOT_FOUND",
            "message": "통화 기록을 찾을 수 없어요.",
        }


def test_request_log_has_the_path_template_without_the_query(client, fake_llm, caplog):
    _, call_id = _call(client, fake_llm)
    with caplog.at_level(logging.INFO, logger="app.request"):
        _get(client, f"/v1/calls/{call_id}?after_seq=0")
    assert "path=/v1/calls/{call_id} status=200" in caplog.text
    assert call_id not in caplog.text
    assert "after_seq" not in caplog.text


def test_after_30_days_the_record_keeps_only_the_list_fields(client, fake_llm, container, clock):
    cid, call_id = _call(client, fake_llm)
    clock.advance(seconds=11)
    container.calls.run_due()
    clock.advance(days=30, minutes=1)
    container.calls.run_due()
    body = _get(client, f"/v1/calls/{call_id}").json()
    assert (body["lines"], body["summary"], body["share"]) == ([], None, [])
    assert body["content_deleted"] is True
    assert (body["status"], body["end_reason"], body["callee_name"]) == (
        "ENDED",
        "COMPLETED",
        "정비소",
    )
    assert body["phone_number"] == "010-1234-5678"
    (item,) = _get(client, "/v1/calls").json()["items"]
    assert item["content_deleted"] is True
    assert notices_of(client, cid)[-1] == "통화 요약은 30일이 지나 지웠어요."
