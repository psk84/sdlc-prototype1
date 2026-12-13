"""S1 경로 수준 오류 (KAN-11): AC1-5.

기대값: 기획서 AC1-5, docs/specs/KAN-4/spec.md 4.1.1(POL-24)·8장 AC1-5 행,
docs/specs/KAN-13/spec.md 5장("/v1/todos 목록 경로는 GET만, 그대로 405").
"""

from __future__ import annotations

import pytest

from tests.acceptance.helpers import add_todo_via_chat, assert_error, create_conversation, h, todos

TEXT_NOT_FOUND = "경로를 찾을 수 없어요."
TEXT_METHOD_NOT_ALLOWED = "허용되지 않은 메서드예요."


def _assert_path_error(resp, status: int, code: str, message: str) -> None:
    assert resp.status_code == status, resp.text
    body = resp.json()
    # POL-24: 다른 에러와 같은 {"error": {"code", "message"}} 형식
    assert set(body) == {"error"}, body
    assert set(body["error"]) == {"code", "message"}, body
    assert body["error"]["code"] == code, body
    assert body["error"]["message"] == message, body


@pytest.mark.parametrize("path", ["/v1/nope", "/nope", "/v1/todos/abc/extra"])
def test_ac1_5_undefined_path_without_header_is_not_found(client, path):
    # Given 사용자 ID 헤더 없음, When 정의되지 않은 경로를 부르면, Then NOT_FOUND(404)
    resp = client.get(path)
    _assert_path_error(resp, 404, "NOT_FOUND", TEXT_NOT_FOUND)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("DELETE", "/v1/conversations"),
        ("PUT", "/v1/todos"),
        ("PATCH", "/v1/todos"),
        ("DELETE", "/v1/todos"),
    ],
)
def test_ac1_5_disallowed_method_without_header_is_method_not_allowed(client, method, path):
    # Given 사용자 ID 헤더 없음, When 정의된 경로를 허용하지 않는 메서드로 부르면
    resp = client.request(method, path)
    # Then METHOD_NOT_ALLOWED(405), 형식은 다른 에러와 같다
    _assert_path_error(resp, 405, "METHOD_NOT_ALLOWED", TEXT_METHOD_NOT_ALLOWED)


def test_ac1_5_path_errors_with_valid_header_are_the_same_and_change_nothing(client):
    # spec 4.1.1: 라우팅 단계에서 정해지므로 헤더가 있어도 같은 응답, 아무것도 바뀌지 않는다
    create_conversation(client)
    _assert_path_error(client.get("/v1/nope", headers=h()), 404, "NOT_FOUND", TEXT_NOT_FOUND)
    _assert_path_error(
        client.delete("/v1/conversations", headers=h()),
        405,
        "METHOD_NOT_ALLOWED",
        TEXT_METHOD_NOT_ALLOWED,
    )
    _assert_path_error(
        client.put("/v1/todos", json={"title": "x"}, headers=h()),
        405,
        "METHOD_NOT_ALLOWED",
        TEXT_METHOD_NOT_ALLOWED,
    )
    resp = client.get("/v1/conversations", headers=h())
    assert len(resp.json()["items"]) == 1
    assert todos(client) == []


def test_ac1_4_todo_item_routes_without_header_are_unauthorized(client, fake_llm):
    # AC1-4를 새 정의 경로로 넓힘: KAN-13 spec 5장 처리 순서 401 → 400 → 404
    conv_id = create_conversation(client)
    todo = add_todo_via_chat(client, fake_llm, conv_id, "남을 할 일")
    assert_error(client.patch(f"/v1/todos/{todo['id']}", json={"title": "x"}), 401, "UNAUTHORIZED")
    assert_error(client.patch(f"/v1/todos/{todo['id']}", json={}), 401, "UNAUTHORIZED")
    assert_error(client.delete(f"/v1/todos/{todo['id']}"), 401, "UNAUTHORIZED")
    assert [t["title"] for t in todos(client)] == ["남을 할 일"]
