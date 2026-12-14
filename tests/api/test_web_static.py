"""웹 화면 서버 테스트 (KAN-10 spec 4장, 7장). 화면 동작은 tests/ui의 몫이다."""

from __future__ import annotations

import logging
import re

import pytest

from app.adapters.inbound.web.mount import SECURITY_HEADERS, STATIC_DIR

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)


def assert_security_headers(r) -> None:
    assert r.headers["content-security-policy"] == CSP
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_index_served_without_user_header(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/html; charset=utf-8"
    assert r.headers["cache-control"] == "no-cache"
    assert "<!doctype html>" in r.text.lower()
    assert_security_headers(r)


def test_index_links_only_local_assets(client):
    html = client.get("/").text
    # 상대 경로: /<서비스>/ 접두사 아래에서도 같은 출처의 자산을 쓴다 (docs/deploy.md)
    assert 'src="static/app.js"' in html
    assert 'href="static/styles.css"' in html
    assert "<style" not in html
    assert "style=" not in html


def test_static_css_served(client):
    r = client.get("/static/styles.css")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/css")


def test_static_js_served_with_js_type(client):
    r = client.get("/static/app.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert_security_headers(r)


def test_missing_static_file_uses_error_format(client):
    r = client.get("/static/nope.js")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "NOT_FOUND", "message": "경로를 찾을 수 없어요."}}
    assert_security_headers(r)


def test_static_path_traversal_is_not_served(client):
    for path in ("/static/../mount.py", "/static/%2e%2e/mount.py"):
        assert client.get(path).status_code == 404


def test_static_requests_are_logged_with_mount_path_only(client, caplog):
    caplog.set_level(logging.INFO, logger="app")
    client.get("/static/app.js")
    client.get("/static/nope.js")
    client.get("/")
    lines = [r.getMessage() for r in caplog.records if r.name == "app.request"]
    assert lines[0].startswith("method=GET path=/static status=200")
    assert lines[1].startswith("method=GET path=/static status=404")
    assert "error_code=NOT_FOUND" in lines[1]
    assert lines[2].startswith("method=GET path=/ status=200")
    assert not any("app.js" in line or "nope.js" in line for line in lines)


def test_api_paths_do_not_get_web_headers(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers


def test_api_still_requires_user_header(client):
    assert client.get("/v1/conversations").status_code == 401


def test_web_paths_not_in_openapi(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/" not in paths
    assert not any(p.startswith("/static") for p in paths)


def test_security_header_constant_matches_spec():
    assert SECURITY_HEADERS["Content-Security-Policy"] == CSP


STATIC_FILES = sorted(p for p in STATIC_DIR.iterdir() if p.is_file())
FORBIDDEN = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "@import")
# 외부 주소: http(s)://, 그리고 프로토콜을 뺀 //host 형태(src, href, url(), import from)
EXTERNAL = re.compile(r"https?://|(?:src|href)\s*=\s*[\"']?//|url\(\s*[\"']?//|from\s+[\"']//")


@pytest.mark.parametrize("path", STATIC_FILES, ids=lambda p: p.name)
def test_static_files_have_no_html_injection_or_external_urls(path):
    text = path.read_text(encoding="utf-8")
    for word in FORBIDDEN:
        assert word not in text, f"{path.name} contains {word}"
    assert not EXTERNAL.search(text), f"{path.name} refers to an external URL"


@pytest.mark.parametrize(
    "text",
    [
        '<script src="https://cdn.example/x.js">',
        '<link href="//fonts.example/a.css">',
        "body { background: url(//cdn.example/a.png); }",
        "import x from '//cdn.example/x.js';",
    ],
)
def test_external_url_pattern_catches_cdn_forms(text):
    assert EXTERNAL.search(text)


POLICY = STATIC_DIR.parents[4] / "docs" / "planning" / "01-policy.md"
ROW = re.compile(r"^\| `(?P<code>[A-Z_]+)` \| \d{3} \|.*\| (?P<text>[^|]+?) \|$")


def policy_screen_texts() -> dict[str, str]:
    texts = {}
    for line in POLICY.read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m and not m["text"].startswith("("):
            texts[m["code"]] = m["text"]
    return texts


def test_screen_texts_match_policy_table():
    texts = policy_screen_texts()
    assert set(texts) == {
        "UNAUTHORIZED",
        "INVALID_REQUEST",
        "CONVERSATION_NOT_FOUND",
        "TODO_NOT_FOUND",
        "DAILY_LIMIT_EXCEEDED",
        "SEND_IN_PROGRESS",
        "LLM_UNAVAILABLE",
        "INTERNAL_ERROR",
        "APPROVAL_NOT_FOUND",
        "APPROVAL_ALREADY_DECIDED",
    }
    js = (STATIC_DIR / "messages.js").read_text(encoding="utf-8")
    for code, text in texts.items():
        assert f'{code}: "{text}"' in js, code


def test_api_wrapper_sends_user_header():
    js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert '"X-User-Id": getUserId()' in js


def test_app_keeps_user_id_under_spec_key():
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert 'const USER_ID_KEY = "aibo.userId";' in js
    assert "const USER_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;" in js


def test_api_wrapper_has_todo_update_delete():
    js = (STATIC_DIR / "api.js").read_text(encoding="utf-8")
    assert 'request("PATCH", `v1/todos/${encodeURIComponent(todoId)}`, changes)' in js
    assert 'request("DELETE", `v1/todos/${encodeURIComponent(todoId)}`)' in js
