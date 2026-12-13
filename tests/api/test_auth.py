import pytest

from tests.conftest import headers

V1_CALLS = [
    ("post", "/v1/conversations", {}),
    ("get", "/v1/conversations", None),
    ("get", "/v1/conversations/x/messages", None),
    ("post", "/v1/conversations/x/messages", {"content": "hi"}),
    ("get", "/v1/todos", None),
    ("get", "/v1/todos/briefing", None),
    ("get", "/v1/todos/upcoming", None),
]


@pytest.mark.parametrize(("method", "path", "body"), V1_CALLS)
def test_missing_header_is_401(client, method, path, body):
    r = client.request(method, path, json=body)
    assert r.status_code == 401
    assert r.json() == {
        "error": {
            "code": "UNAUTHORIZED",
            "message": "사용자 식별 헤더가 없거나 형식이 맞지 않아요.",
        }
    }


@pytest.mark.parametrize("bad", ["", "a b", "한글".encode(), "x" * 65, "a/b", "a.b"])
def test_malformed_header_is_401(client, bad):
    r = client.get("/v1/todos", headers={"X-User-Id": bad})
    assert r.status_code == 401


@pytest.mark.parametrize("good", ["a", "user_1", "A-b_9", "x" * 64])
def test_valid_header_passes(client, good):
    assert client.get("/v1/todos", headers=headers(good)).status_code == 200
