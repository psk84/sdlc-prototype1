"""배포 확인 스크립트 (KAN-53 spec 5장, 14.1). 표준 라이브러리 가짜 HTTP 서버로 돈다.

`scripts/check_deploy.py`는 패키지가 아니라 경로로 불러온다. 가짜 서버는 경로별
`(상태, 헤더, 본문)` 표를 받고(기본값은 정상 앱과 같은 응답), 받은 요청을 목록에 남긴다(14.2).
"""

from __future__ import annotations

import ast
import importlib.util
import io
import json
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check_deploy.py"
PREFIX = "/assistant"
TIME_LINE = re.compile(r"^배포 확인 check-deploy/1 \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
APP_JS_BODY = b"console.log('app');\n"

Route = tuple[int, dict[str, str], bytes]


def _json_route(status: int, data: object) -> Route:
    return status, {"Content-Type": "application/json"}, json.dumps(data).encode()


def _index(text: str) -> Route:
    return 200, {"Content-Type": "text/html; charset=utf-8"}, text.encode("utf-8")


GOOD_INDEX = (
    '<p data-testid="ai-notice">답변은 AI가 만들어요</p><script src="static/app.js"></script>'
)
UNAUTHORIZED = _json_route(401, {"error": {"code": "UNAUTHORIZED", "message": "X-User-Id 필요"}})


def default_routes(mode: str = "practice") -> dict[str, Route]:
    return {
        "/health": _json_route(200, {"status": "ok", "llm_mode": mode}),
        "/": _index(GOOD_INDEX),
        "/static/app.js": (200, {"Content-Type": "text/javascript"}, APP_JS_BODY),
        "/v1/todos": _json_route(200, {"items": []}),
        "/v1/todos#anon": UNAUTHORIZED,
    }


class FakeServer:
    """정해진 응답을 주는 서버. `/v1/todos`는 `X-User-Id`가 없으면 `#anon` 항목으로 답한다."""

    def __init__(self, routes: dict[str, Route]):
        self.routes = routes
        self.requests: list[tuple[str, str, dict[str, str]]] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self) -> None:
                server.requests.append((self.command, self.path, dict(self.headers.items())))
                path = self.path[len(PREFIX) :] if self.path.startswith(PREFIX) else "#miss"
                path = path or "/"
                if path == "/v1/todos" and "X-User-Id" not in self.headers:
                    path = "/v1/todos#anon"
                status, headers, body = server.routes.get(
                    path, _json_route(404, {"error": {"code": "NOT_FOUND", "message": "없음"}})
                )
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = _answer
            do_HEAD = _answer
            do_POST = _answer

            def log_message(self, *args) -> None:  # 테스트 출력을 조용히
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}{PREFIX}"

    def __enter__(self) -> FakeServer:
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture(scope="module")
def check_deploy():
    spec = importlib.util.spec_from_file_location("check_deploy", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass가 주석을 풀 때 모듈을 찾는다
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.modules.pop(spec.name, None)


def run(check_deploy, argv: list[str], environ: dict[str, str] | None = None):
    out, err = io.StringIO(), io.StringIO()
    code = check_deploy.main(argv, out=out, err=err, environ=environ or {})
    return code, out.getvalue().splitlines(), err.getvalue()


def run_against(check_deploy, routes: dict[str, Route], *extra: str):
    with FakeServer(routes) as server:
        code, lines, err = run(check_deploy, [server.base, *extra])
    return code, lines, err, server


def line(lines: list[str], n: int) -> str:
    """검사 줄 `[n] …`에서 끝의 소요 ms를 뗀 값."""
    found = [x for x in lines if x.startswith(f"[{n}] ")]
    assert len(found) == 1, lines
    return re.sub(r" \d+ms$", "", found[0])


def closed_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# ---- 정상 경로 (5.2, 5.3)


def test_all_pass_prints_fixed_lines(check_deploy):
    code, lines, err, server = run_against(check_deploy, default_routes())
    assert code == 0 and err == ""
    assert len(lines) == 8
    assert TIME_LINE.match(lines[0])
    assert lines[1] == "주소: http://(호스트 생략)/assistant"
    assert line(lines, 1) == "[1] 상태 확인: 성공 200 llm_mode=practice"
    assert line(lines, 2) == "[2] 첫 화면: 성공 200 AI 고지 있음"
    assert line(lines, 3) == f"[3] 정적 파일: 성공 200 static/app.js {len(APP_JS_BODY)}B"
    assert line(lines, 4) == "[4] API 읽기: 성공 200 /v1/todos (X-User-Id deploy-check)"
    assert line(lines, 5) == "[5] 사용자 ID 없음: 성공 401 UNAUTHORIZED"
    assert all(re.search(r" \d+ms$", x) for x in lines[2:7])
    assert lines[7] == "결과: 모두 성공 5/5"
    assert [path for _, path, _ in server.requests] == [
        "/assistant/health",
        "/assistant/",
        "/assistant/static/app.js",
        "/assistant/v1/todos",
        "/assistant/v1/todos",
    ]


def test_expect_mode_match_passes(check_deploy):
    code, lines, _, _ = run_against(check_deploy, default_routes("real"), "--expect-mode", "real")
    assert code == 0
    assert line(lines, 1) == "[1] 상태 확인: 성공 200 llm_mode=real"


def test_expect_mode_mismatch_fails(check_deploy):
    code, lines, _, _ = run_against(check_deploy, default_routes(), "--expect-mode", "real")
    assert code == 1
    assert line(lines, 1) == "[1] 상태 확인: 실패 200 llm_mode=practice (기대 real)"
    assert lines[-1] == "결과: 실패 있음 4/5"


def test_url_from_env_and_arg_wins(check_deploy):
    with FakeServer(default_routes()) as server:
        code, lines, _ = run(check_deploy, [], {"DEPLOY_CHECK_URL": f"  {server.base}  "})
        assert code == 0 and lines[-1] == "결과: 모두 성공 5/5"
        env = {"DEPLOY_CHECK_URL": f"http://127.0.0.1:{closed_port()}/assistant"}
        code, lines, _ = run(check_deploy, [server.base], env)
        assert code == 0 and lines[-1] == "결과: 모두 성공 5/5"


# ---- 주소 검사 (5.1): 종료 코드 2, 요청 없음


def test_no_url_exit_2(check_deploy):
    code, lines, err = run(check_deploy, [], {"DEPLOY_CHECK_URL": "   "})
    assert code == 2 and lines == []
    assert err == "주소 오류: 주소가 없어요. 인자나 DEPLOY_CHECK_URL로 주세요.\n"


@pytest.mark.parametrize("url", ["ftp://example.test/x", "example.test/assistant", "http:///x"])
def test_bad_scheme_exit_2(check_deploy, url):
    code, lines, err = run(check_deploy, [url])
    assert code == 2 and lines == []
    assert err == "주소 오류: http 또는 https 주소여야 해요.\n"


@pytest.mark.parametrize("url", ["http://[::1/pw-kan53", "http://pw-kan53]/assistant"])
def test_malformed_url_exit_2_without_traceback(check_deploy, url):
    """`urlsplit`이 ValueError를 내는 주소도 사용법 오류 2이고 주소를 되풀이하지 않는다(R-1)."""
    code, lines, err = run(check_deploy, [url])
    assert code == 2 and lines == []
    assert err == "주소 오류: http 또는 https 주소여야 해요.\n"


@pytest.mark.parametrize(
    "suffix", ["/assistant?token=pw-kan53", "/assistant#pw-kan53", "/assistant/?", "/#"]
)
def test_query_or_fragment_exit_2(check_deploy, suffix):
    with FakeServer(default_routes()) as server:
        code, lines, err = run(check_deploy, [server.base.removesuffix(PREFIX) + suffix])
        assert server.requests == []
    assert code == 2 and lines == []
    assert err == "주소 오류: 주소에 사용자 정보, 질의 문자열, 조각은 넣지 마세요.\n"
    assert "pw-kan53" not in err


def test_userinfo_exit_2_without_echo(check_deploy):
    code, lines, err = run(check_deploy, ["http://u:pw-kan53@127.0.0.1:1/"])
    assert code == 2 and lines == []
    assert err == "주소 오류: 주소에 사용자 정보, 질의 문자열, 조각은 넣지 마세요.\n"


def test_usage_error_does_not_echo_arguments(check_deploy):
    code, lines, err = run(check_deploy, ["http://a.test/", "http://u:pw-kan53@b.test/"])
    assert code == 2 and lines == []
    assert "pw-kan53" not in err and err.startswith("사용법 오류:")


@pytest.mark.parametrize("value", ["0", "61", "abc", "1.5"])
def test_timeout_out_of_range_exit_2(check_deploy, value):
    with FakeServer(default_routes()) as server:
        code, lines, err = run(check_deploy, [server.base, "--timeout", value])
        assert server.requests == []
    assert code == 2 and lines == []
    assert err == "사용법 오류: --timeout은 1~60 사이 정수여야 해요.\n"


def test_trailing_slash_normalized(check_deploy):
    with FakeServer(default_routes()) as server:
        run(check_deploy, [server.base])
        first = [path for _, path, _ in server.requests]
        server.requests.clear()
        code, lines, _ = run(check_deploy, [server.base + "//"])
        assert [path for _, path, _ in server.requests] == first
    assert code == 0
    assert lines[1] == "주소: http://(호스트 생략)/assistant"


def test_root_path_less_base_prints_slash(check_deploy):
    out = check_deploy.address_line("https://example.test:8443")
    assert out == "주소: https://(호스트 생략)/"


# ---- 실패 꼴 (5.3)


def test_one_failure_runs_all_and_exit_1(check_deploy):
    routes = default_routes()
    del routes["/static/app.js"]
    code, lines, _, server = run_against(check_deploy, routes)
    assert code == 1
    assert line(lines, 3) == "[3] 정적 파일: 실패 404 NOT_FOUND"
    assert all(" 성공 " in line(lines, n) for n in (1, 2, 4, 5))
    assert lines[-1] == "결과: 실패 있음 4/5"
    assert len(server.requests) == 5


def test_health_unknown_mode_fails(check_deploy):
    routes = default_routes()
    routes["/health"] = _json_route(200, {"status": "ok", "llm_mode": "<b>other</b>"})
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 1) == "[1] 상태 확인: 실패 200 llm_mode=알 수 없음"
    assert "other" not in "\n".join(lines)


def test_health_not_json_fails(check_deploy):
    routes = default_routes()
    routes["/health"] = (200, {"Content-Type": "text/plain"}, b"ok")
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 1) == "[1] 상태 확인: 실패 200 JSON 아님"


def test_health_503_without_code(check_deploy):
    routes = default_routes()
    routes["/health"] = (503, {"Content-Type": "text/html"}, b"<h1>Service Unavailable</h1>")
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 1) == "[1] 상태 확인: 실패 503 -"


def test_index_without_notice_fails(check_deploy):
    routes = default_routes()
    routes["/"] = _index('<script src="static/app.js"></script>')
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 2) == "[2] 첫 화면: 실패 200 AI 고지 없음"


def test_index_without_app_js_fails(check_deploy):
    routes = default_routes()
    routes["/"] = _index("<p>답변은 AI가 만들어요</p>")
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 2) == "[2] 첫 화면: 실패 200 static/app.js 없음"


def test_index_not_html_fails(check_deploy):
    routes = default_routes()
    routes["/"] = (200, {"Content-Type": "application/json"}, GOOD_INDEX.encode())
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 2) == "[2] 첫 화면: 실패 200 HTML 아님"


def test_static_wrong_type_or_empty_fails(check_deploy):
    routes = default_routes()
    routes["/static/app.js"] = (200, {"Content-Type": "text/html"}, b"<html></html>")
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 3) == "[3] 정적 파일: 실패 200 javascript 아님"
    routes["/static/app.js"] = (200, {"Content-Type": "text/javascript"}, b"")
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 3) == "[3] 정적 파일: 실패 200 본문 없음"


def test_api_500_shows_code(check_deploy):
    routes = default_routes()
    routes["/v1/todos"] = _json_route(500, {"error": {"code": "INTERNAL_ERROR", "message": "x"}})
    code, lines, _, _ = run_against(check_deploy, routes)
    assert code == 1
    assert line(lines, 4) == "[4] API 읽기: 실패 500 INTERNAL_ERROR"


def test_api_without_items_fails(check_deploy):
    routes = default_routes()
    routes["/v1/todos"] = _json_route(200, {"todos": []})
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 4) == "[4] API 읽기: 실패 200 items 없음"
    routes["/v1/todos"] = _json_route(200, [])
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 4) == "[4] API 읽기: 실패 200 JSON 아님"


@pytest.mark.parametrize("bad", ["<script>alert(1)</script>", "lower_case_code", "A" * 41, 7])
def test_api_bad_code_not_echoed(check_deploy, bad):
    routes = default_routes()
    routes["/v1/todos"] = _json_route(500, {"error": {"code": bad, "message": "본문 비밀"}})
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 4) == "[4] API 읽기: 실패 500 -"
    text = "\n".join(lines)
    assert "script" not in text and "본문 비밀" not in text


def test_missing_header_not_401_fails(check_deploy):
    routes = default_routes()
    routes["/v1/todos#anon"] = _json_route(200, {"items": []})
    code, lines, _, _ = run_against(check_deploy, routes)
    assert code == 1
    assert line(lines, 5) == "[5] 사용자 ID 없음: 실패 200 401이 아님"


def test_missing_header_other_code_fails(check_deploy):
    routes = default_routes()
    routes["/v1/todos#anon"] = _json_route(401, {"error": {"code": "FORBIDDEN"}})
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 5) == "[5] 사용자 ID 없음: 실패 401 FORBIDDEN"
    routes["/v1/todos#anon"] = (403, {"Content-Type": "text/html"}, b"<h1>403 Forbidden</h1>")
    _, lines, _, _ = run_against(check_deploy, routes)
    assert line(lines, 5) == "[5] 사용자 ID 없음: 실패 403 -"


def test_redirect_not_followed(check_deploy):
    routes = default_routes()
    routes["/"] = (302, {"Location": "http://elsewhere/login"}, b"")
    code, lines, _, server = run_against(check_deploy, routes)
    assert code == 1
    assert line(lines, 2) == "[2] 첫 화면: 실패 302 다른 곳으로 보냄"
    assert "elsewhere" not in "\n".join(lines)
    assert len(server.requests) == 5  # 따라간 요청이 없다


def test_runs_against_closed_port_within_timeout(check_deploy):
    started = time.monotonic()
    code, lines, _ = run(
        check_deploy, [f"http://127.0.0.1:{closed_port()}/assistant", "--timeout", "1"]
    )
    assert time.monotonic() - started < 7
    assert code == 1
    for n in range(1, 6):
        assert re.fullmatch(rf"\[{n}\] .+: 실패 연결 오류 \([A-Za-z]+\)", line(lines, n)), lines
    assert lines[-1] == "결과: 실패 있음 0/5"


def test_unencodable_host_is_connection_error(check_deploy):
    """IDNA로 바꿀 수 없는 호스트(63자 넘는 이름표)는 ValueError 계열이다. 추적 없이 다섯 줄 모두
    연결 오류로 끝까지 돈다(W-5, R-1). DNS에 닿기 전에 실패한다."""
    code, lines, err = run(check_deploy, [f"http://{'a' * 70}.test/assistant", "--timeout", "1"])
    assert code == 1 and err == ""
    for n in range(1, 6):
        assert re.fullmatch(rf"\[{n}\] .+: 실패 연결 오류 \(\w+\)", line(lines, n)), lines
    assert "a" * 70 not in "\n".join(lines)
    assert lines[-1] == "결과: 실패 있음 0/5"


def test_read_timeout_is_connection_error(check_deploy):
    """응답을 주지 않는 서버: 요청마다 `--timeout`에서 끊긴다(예외 메시지는 찍지 않음)."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(10)
        port = sock.getsockname()[1]
        started = time.monotonic()
        code, lines, _ = run(check_deploy, [f"http://127.0.0.1:{port}", "--timeout", "1"])
    assert time.monotonic() - started < 7
    assert code == 1
    # 5.3 예 그대로 `TimeoutError`(3.9의 `socket.timeout`도 같은 이름으로 찍는다, R-2)
    assert line(lines, 1) == "[1] 상태 확인: 실패 연결 오류 (TimeoutError)"


# ---- 비밀값과 요청 (5.2, 5.5, 13장)


def test_output_has_no_host_port_or_body(check_deploy):
    routes = default_routes()
    routes["/v1/todos"] = _json_route(200, {"items": [{"title": "본문-kan53"}]})
    with FakeServer(routes) as server:
        port = str(server.httpd.server_address[1])
        code, lines, err = run(check_deploy, [server.base])
    text = "\n".join(lines) + err
    assert code == 0
    assert "127.0.0.1" not in text and port not in text and "본문-kan53" not in text


def test_sends_only_get_and_fixed_headers(check_deploy):
    _, _, _, server = run_against(check_deploy, default_routes())
    assert len(server.requests) == 5
    for number, (method, _, headers) in enumerate(server.requests, start=1):
        names = {name.lower() for name in headers}
        assert method == "GET"
        assert headers["User-Agent"] == "check-deploy/1"
        assert "cookie" not in names and "authorization" not in names
        assert ("x-user-id" in names) == (number == 4)
    assert server.requests[3][2]["X-User-Id"] == "deploy-check"
    accepts = [headers.get("Accept") for _, _, headers in server.requests]
    assert accepts[0] == accepts[3] == accepts[4] == "application/json"
    assert accepts[1] == "text/html"


def test_reads_only_deploy_check_url_from_environ(check_deploy):
    source = SCRIPT.read_text(encoding="utf-8")
    assert re.findall(r"environ(?:\.get)?\(\s*\"([A-Z_]+)\"", source) == ["DEPLOY_CHECK_URL"]
    assert ".env" not in source.replace("os.environ", "")


def test_imports_standard_library_only():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            names.add(node.module.split(".")[0])
    assert names, "import가 하나도 없음"
    assert names <= set(sys.stdlib_module_names), names - set(sys.stdlib_module_names)
    assert "app" not in names


def test_deploy_doc_example_matches_script(check_deploy):
    """`docs/deploy.md` 배포 확인 절의 예시 줄이 스크립트의 검사 이름·순서·옵션과 맞는다."""
    doc = (REPO / "docs" / "deploy.md").read_text(encoding="utf-8")
    section = doc.split("## 배포 확인 (KAN-53)", 1)[1]
    names = [name for name, _, _, _ in check_deploy._checks(None)]
    shown = re.findall(r"^\[(\d)\] ([^:]+): 성공 ", section, flags=re.MULTILINE)
    assert shown == [(str(n), name) for n, name in enumerate(names, start=1)]
    for word in ("DEPLOY_CHECK_URL", "--expect-mode real", "--timeout", 'echo "exit=$?"'):
        assert word in section
