"""S1 대화 시작과 목록 (KAN-5): AC1-1 ~ AC1-4."""

from __future__ import annotations

import pytest

from tests.acceptance.helpers import (
    assert_error,
    create_conversation,
    h,
    history,
    parse_utc,
    send,
    todos,
)
from tests.conftest import DEFAULT_NOW


def _list(client, user="alice", **params):
    resp = client.get("/v1/conversations", params=params, headers=h(user))
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_ac1_1_create_without_title_defaults_to_new_conversation(client):
    # Given 올바른 사용자 ID, When 제목 없이 대화를 만들면
    resp = client.post("/v1/conversations", json={}, headers=h())

    # Then 제목 "새 대화"인 대화가 만들어지고 ID를 돌려받는다
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["id"]
    assert body["title"] == "새 대화"
    # spec 3장: last_message_at은 생성 시 created_at과 같다. 시각은 UTC (POL-18)
    assert parse_utc(body["created_at"]) == DEFAULT_NOW
    assert parse_utc(body["last_message_at"]) == parse_utc(body["created_at"])
    # 저장됐는지 목록으로 확인
    items = _list(client)["items"]
    assert [c["id"] for c in items] == [body["id"]]
    assert items[0]["title"] == "새 대화"


def test_ac1_2_title_of_101_chars_is_invalid_request(client):
    # Given 101자 제목, When 대화를 만들면
    resp = client.post("/v1/conversations", json={"title": "가" * 101}, headers=h())

    # Then INVALID_REQUEST(400), 저장되지 않는다
    assert_error(resp, 400, "INVALID_REQUEST")
    assert _list(client)["items"] == []


def test_ac1_2_title_of_100_chars_is_accepted(client):
    # 경계값: POL-3 제목 1~100자
    resp = client.post("/v1/conversations", json={"title": "가" * 100}, headers=h())
    assert resp.status_code == 201, resp.text
    assert resp.json()["title"] == "가" * 100


def test_ac1_3_list_shows_only_own_conversations_by_last_message_desc(client, fake_llm, clock):
    # Given 사용자 A의 대화 3개와 사용자 B의 대화 1개 (FixedClock으로 시각 차이)
    a1 = create_conversation(client, "alice", "첫째")
    clock.advance(minutes=1)
    a2 = create_conversation(client, "alice", "둘째")
    clock.advance(minutes=1)
    a3 = create_conversation(client, "alice", "셋째")
    clock.advance(minutes=1)
    b1 = create_conversation(client, "bob", "B의 대화")
    clock.advance(minutes=1)
    # a1에 메시지를 보내 마지막 메시지 시각을 가장 최근으로 만든다
    assert send(client, a1, "안녕").status_code == 201

    # When A가 목록을 조회하면
    body = _list(client, "alice")

    # Then A의 대화 3개만, 마지막 메시지 시각이 최근인 순서로 온다
    ids = [c["id"] for c in body["items"]]
    assert ids == [a1, a3, a2]
    assert b1 not in ids
    times = [parse_utc(c["last_message_at"]) for c in body["items"]]
    assert times == sorted(times, reverse=True)
    assert body["next_offset"] is None
    # B는 자기 대화 1개만 본다
    assert [c["id"] for c in _list(client, "bob")["items"]] == [b1]


def test_ac1_3_list_pagination_default_20_max_100(client, clock):
    # POL-6: 한 번에 기본 20개, 최대 100개. spec 4장 next_offset
    for i in range(21):
        create_conversation(client, "alice", f"대화 {i}")
        clock.advance(seconds=1)

    first = _list(client)
    assert len(first["items"]) == 20
    assert first["next_offset"] == 20
    second = _list(client, offset=20)
    assert len(second["items"]) == 1
    assert second["next_offset"] is None

    assert_error(
        client.get("/v1/conversations", params={"limit": 101}, headers=h()),
        400,
        "INVALID_REQUEST",
    )
    assert_error(
        client.get("/v1/conversations", params={"limit": 0}, headers=h()),
        400,
        "INVALID_REQUEST",
    )


def test_ac1_4_every_v1_route_without_user_header_is_unauthorized(client):
    conv_id = create_conversation(client, "alice")

    # Given 사용자 ID 헤더 없음, When 어떤 요청이든 보내면, Then UNAUTHORIZED(401)
    calls = [
        ("POST", "/v1/conversations", {}),
        ("GET", "/v1/conversations", None),
        ("GET", f"/v1/conversations/{conv_id}/messages", None),
        ("POST", f"/v1/conversations/{conv_id}/messages", {"content": "안녕"}),
        ("GET", "/v1/todos", None),
    ]
    for method, path, body in calls:
        resp = client.request(method, path, json=body)
        assert_error(resp, 401, "UNAUTHORIZED")

    # 아무것도 저장되지 않았다
    assert len(_list(client)["items"]) == 1
    assert history(client, conv_id) == []
    assert todos(client) == []


@pytest.mark.parametrize("bad", ["", "has space", "dot.name", "a" * 65, "semi;colon"])
def test_ac1_4_malformed_user_header_is_unauthorized(client, bad):
    # POL-1: 1~64자 영문, 숫자, -, _ 가 아니면 401
    resp = client.post("/v1/conversations", json={}, headers={"X-User-Id": bad})
    assert_error(resp, 401, "UNAUTHORIZED")


def test_ac1_4_valid_header_edge_formats_are_accepted(client):
    for ok in ["a", "A-b_9", "x" * 64]:
        resp = client.post("/v1/conversations", json={}, headers={"X-User-Id": ok})
        assert resp.status_code == 201, (ok, resp.text)


def test_ac1_4_health_needs_no_header(client):
    # spec 4장: GET /health 헤더 불필요
    resp = client.get("/health")
    assert resp.status_code == 200
    # KAN-46 spec 4.8: 연습 모드 표시 llm_mode가 더해졌다 (가짜 LLM이면 practice)
    assert resp.json() == {"status": "ok", "llm_mode": "practice"}
