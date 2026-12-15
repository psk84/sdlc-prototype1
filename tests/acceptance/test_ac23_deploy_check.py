"""QA 인수 테스트: KAN-53 PR 5 배포 확인 스크립트와 절차 문서 (`AC23-1`, `AC23-2`).

기준: 기획서 S23 `AC23-1`·`AC23-2`, spec `docs/specs/KAN-53/spec.md` 4장(읽는 계약), 5.1(주소 검사
문장), 5.2(검사 다섯 개), 5.3(결과 줄 꼴), 6장(`docs/deploy.md` 절의 소제목과 기록 규칙), 14장 매핑,
14.2(가짜 HTTP 서버). 스크립트는 공개 명령줄(`python scripts/check_deploy.py …`, 종료 코드, 표준
출력·오류)로만 본다. 로컬 앱은 spec 14장 준비 그대로 uvicorn 스레드 서버(`ROOT_PATH=/assistant`,
가짜 LLM)로 띄운다. 실패 경우는 이 파일 안의 표준 라이브러리 가짜 HTTP 서버로 만든다(폴더끼리
import하지 않는 규칙). 배포 주소에는 닿지 않는다(사람 맥북 몫).

QA는 `scripts/check_deploy.py`와 Dev 단위 테스트(`tests/unit/test_check_deploy.py`)를 읽지 않았다.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn

from app.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_deploy.py"
DEPLOY_DOC = ROOT / "docs" / "deploy.md"

NAMES = {1: "상태 확인", 2: "첫 화면", 3: "정적 파일", 4: "API 읽기", 5: "사용자 ID 없음"}
MS = r" \d+ms$"
HEADER_LINE = re.compile(r"^배포 확인 check-deploy/1 \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

# 사용법 오류 문장 (spec 5.1, 고정)
NO_URL = "주소 오류: 주소가 없어요. 인자나 DEPLOY_CHECK_URL로 주세요."
USERINFO = "주소 오류: 주소에 사용자 정보, 질의 문자열, 조각은 넣지 마세요."

PROXY_VARS = {"http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}


# ---------------------------------------------------------------- 실행 도우미


def _child_env(**extra: str) -> dict[str, str]:
    """자식 프로세스 환경. 프록시와 `DEPLOY_CHECK_URL`은 빼고 테스트가 준 값만 더한다."""
    env = {k: v for k, v in os.environ.items() if k not in PROXY_VARS and k != "DEPLOY_CHECK_URL"}
    env.update(extra)
    return env


def _run(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=ROOT,
        env=env if env is not None else _child_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def _lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    return result.stdout.splitlines()


def _check_line(lines: list[str], n: int) -> str:
    found = [line for line in lines if line.startswith(f"[{n}] ")]
    assert len(found) == 1, lines
    return found[0]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---------------------------------------------------------------- 로컬 앱 (spec 14장 준비)


@pytest.fixture
def local_app(tmp_path: Path) -> Iterator[int]:
    """`ROOT_PATH=/assistant`, 파일 SQLite, 가짜 LLM으로 띄운 실제 앱. 포트를 돌려준다."""
    settings = Settings(
        _env_file=None,
        root_path="/assistant",
        database_url=f"sqlite:///{tmp_path}/app.db",
        llm_provider="fake",
        reminder_check_interval_seconds=0,
        log_level="WARNING",
    )
    app = create_app(settings=settings)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("local app did not start")
        time.sleep(0.05)
    try:
        yield port
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        app.state.container.engine.dispose()


# ---------------------------------------------------------------- 가짜 HTTP 서버 (spec 14.2)

Response = tuple[int, dict[str, str], bytes]

INDEX_HTML = (
    "<!doctype html><html><body><p>답변은 AI가 만들어요</p>"
    '<script src="static/app.js"></script></body></html>'
).encode()


def _json(status: int, body: object) -> Response:
    return status, {"Content-Type": "application/json"}, json.dumps(body).encode()


def normal_app(path: str, headers: dict[str, str], llm_mode: str = "practice") -> Response:
    """spec 4장 계약대로 답하는 정상 앱 (경로 접두사 없음)."""
    if path == "/health":
        return _json(200, {"status": "ok", "llm_mode": llm_mode})
    if path == "/":
        return 200, {"Content-Type": "text/html; charset=utf-8"}, INDEX_HTML
    if path == "/static/app.js":
        return 200, {"Content-Type": "text/javascript"}, b"console.log('app');\n"
    if path == "/v1/todos":
        if headers.get("x-user-id"):
            return _json(200, {"items": []})
        return _json(401, {"error": {"code": "UNAUTHORIZED", "message": "사용자 ID가 없어요."}})
    return _json(404, {"error": {"code": "NOT_FOUND", "message": "없음"}})


Route = Callable[[str, dict[str, str]], Response]


class FakeServer:
    def __init__(self, route: Route) -> None:
        self.requests: list[tuple[str, str, dict[str, str]]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self) -> None:
                headers = {k.lower(): v for k, v in self.headers.items()}
                outer.requests.append((self.command, self.path, headers))
                status, resp_headers, body = route(self.path, headers)
                self.send_response(status)
                for k, v in resp_headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = _answer
            do_HEAD = _answer
            do_POST = _answer

            def log_message(self, *args: object) -> None:  # 테스트 출력 조용히
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def __enter__(self) -> FakeServer:
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


# ---------------------------------------------------------------- AC23-1


def test_ac23_1_local_server_all_pass(local_app: int):
    """Given 로컬 앱(`/assistant`), When 주소를 인자로 실행, Then 8줄·다섯 검사 성공·종료 코드 0."""
    result = _run(f"http://127.0.0.1:{local_app}/assistant")

    assert result.returncode == 0, (result.stdout, result.stderr)
    lines = _lines(result)
    assert len(lines) == 8, lines
    assert HEADER_LINE.match(lines[0]), lines[0]
    assert lines[1] == "주소: http://(호스트 생략)/assistant", lines[1]
    assert re.match(r"^\[1\] 상태 확인: 성공 200 llm_mode=practice" + MS, lines[2]), lines[2]
    assert re.match(r"^\[2\] 첫 화면: 성공 200 AI 고지 있음" + MS, lines[3]), lines[3]
    assert re.match(r"^\[3\] 정적 파일: 성공 200 static/app\.js \d+B" + MS, lines[4]), lines[4]
    assert re.match(
        r"^\[4\] API 읽기: 성공 200 /v1/todos \(X-User-Id deploy-check\)" + MS, lines[5]
    ), lines[5]
    assert re.match(r"^\[5\] 사용자 ID 없음: 성공 401 UNAUTHORIZED" + MS, lines[6]), lines[6]
    assert lines[7] == "결과: 모두 성공 5/5"
    assert result.stderr == ""


def test_ac23_1_trailing_slash_is_same_address(local_app: int):
    """주소 끝의 `/`는 뗀다(spec 5.1 끝 문장, 4장 `{base}`): `…/assistant/`도 모두 성공."""
    result = _run(f"http://127.0.0.1:{local_app}/assistant/")

    assert result.returncode == 0, result.stdout
    lines = _lines(result)
    assert lines[1] == "주소: http://(호스트 생략)/assistant", lines[1]
    assert lines[-1] == "결과: 모두 성공 5/5"


def test_ac23_1_url_from_env_and_arg_wins(local_app: int):
    """주소는 인자나 `DEPLOY_CHECK_URL`로만. 둘 다 있으면 인자(spec 1장, 5.1 순서 1)."""
    url = f"http://127.0.0.1:{local_app}/assistant"

    from_env = _run(env=_child_env(DEPLOY_CHECK_URL=url))
    assert from_env.returncode == 0, (from_env.stdout, from_env.stderr)
    assert _lines(from_env)[-1] == "결과: 모두 성공 5/5"

    closed = f"http://127.0.0.1:{_free_port()}/assistant"
    arg_wins = _run(url, "--timeout", "2", env=_child_env(DEPLOY_CHECK_URL=closed))
    assert arg_wins.returncode == 0, arg_wins.stdout
    assert _lines(arg_wins)[-1] == "결과: 모두 성공 5/5"

    # 반대로 인자가 닫힌 포트면 환경 변수가 열려 있어도 실패해야 인자를 쓴 것이다.
    arg_closed = _run(closed, "--timeout", "2", env=_child_env(DEPLOY_CHECK_URL=url))
    assert arg_closed.returncode == 1, arg_closed.stdout
    assert _lines(arg_closed)[-1] == "결과: 실패 있음 0/5"


def test_ac23_1_no_url_exit_2_without_request():
    """인자도 환경 변수도 없으면 종료 코드 2, 표준 오류에 5.1 문장 한 줄, 검사 없음."""
    result = _run(env=_child_env())

    assert result.returncode == 2
    assert result.stderr.strip() == NO_URL
    assert not [line for line in _lines(result) if line.startswith("[")]

    blank = _run(env=_child_env(DEPLOY_CHECK_URL="   "))
    assert blank.returncode == 2
    assert blank.stderr.strip() == NO_URL


def test_ac23_1_one_failure_exit_1():
    """[3]만 404면 종료 코드 1, 나머지 넷은 끝까지 돌아 성공, 끝 줄 `실패 있음 4/5`."""

    def route(path: str, headers: dict[str, str]) -> Response:
        if path == "/static/app.js":
            return _json(404, {"error": {"code": "NOT_FOUND", "message": "없음"}})
        return normal_app(path, headers)

    with FakeServer(route) as fake:
        result = _run(fake.url)
        paths = [p for _, p, _ in fake.requests]

    assert result.returncode == 1, result.stdout
    lines = _lines(result)
    assert len(lines) == 8, lines
    assert lines[1] == "주소: http://(호스트 생략)/", lines[1]
    assert re.match(r"^\[3\] 정적 파일: 실패 404 NOT_FOUND" + MS, _check_line(lines, 3))
    for n in (1, 2, 4, 5):
        assert _check_line(lines, n).startswith(f"[{n}] {NAMES[n]}: 성공 "), lines
    assert lines[-1] == "결과: 실패 있음 4/5"
    # 실패 뒤에도 [4]·[5]를 보냈다(W-5)
    assert paths.count("/v1/todos") == 2, paths


@pytest.mark.parametrize("failing", [1, 2, 4, 5])
def test_ac23_1_any_single_check_failure_exit_1(failing: int):
    """어느 검사든 하나가 503(본문 없음)이면 그 줄은 `실패 503 -`, 나머지 성공, 종료 코드 1."""

    def route(path: str, headers: dict[str, str]) -> Response:
        hit = {
            1: path == "/health",
            2: path == "/",
            4: path == "/v1/todos" and "x-user-id" in headers,
            5: path == "/v1/todos" and "x-user-id" not in headers,
        }[failing]
        if hit:
            return 503, {}, b""
        return normal_app(path, headers)

    with FakeServer(route) as fake:
        result = _run(fake.url)

    assert result.returncode == 1, result.stdout
    lines = _lines(result)
    assert re.match(
        rf"^\[{failing}\] {NAMES[failing]}: 실패 503 -" + MS, _check_line(lines, failing)
    ), lines
    for n in {1, 2, 3, 4, 5} - {failing}:
        assert _check_line(lines, n).startswith(f"[{n}] {NAMES[n]}: 성공 "), lines
    assert lines[-1] == "결과: 실패 있음 4/5"


def test_ac23_1_expect_mode_mismatch():
    """배포가 `practice`인데 `--expect-mode real`이면 [1] 실패, 종료 코드 1(spec 5.3 꼴)."""
    with FakeServer(lambda p, h: normal_app(p, h, llm_mode="practice")) as fake:
        mismatch = _run(fake.url, "--expect-mode", "real")
        match = _run(fake.url, "--expect-mode", "practice")

    assert mismatch.returncode == 1, mismatch.stdout
    lines = _lines(mismatch)
    assert re.match(
        r"^\[1\] 상태 확인: 실패 200 llm_mode=practice \(기대 real\)" + MS, _check_line(lines, 1)
    ), lines
    assert lines[-1] == "결과: 실패 있음 4/5"

    assert match.returncode == 0, match.stdout
    assert re.match(
        r"^\[1\] 상태 확인: 성공 200 llm_mode=practice" + MS, _check_line(_lines(match), 1)
    )


def test_ac23_1_output_has_no_host_or_secret(local_app: int):
    """결과 줄·오류에 호스트·포트·비밀값이 없다. 사용자 정보가 든 주소는 2, 되풀이하지 않음."""
    # spec 14장 값. 키 이름과 값을 dict로 둬 비밀값 대입 모양(14.3)으로 보이지 않게 한다.
    planted = {
        "ANTHROPIC_API_KEY": "sk-test-secret-kan53",
        "DATABASE_URL": "postgresql://app:db-secret-kan53@db.internal:5432/app",
    }
    env = _child_env(**planted)
    result = _run(f"http://127.0.0.1:{local_app}/assistant", env=env)

    assert result.returncode == 0, result.stdout
    output = result.stdout + result.stderr
    assert "127.0.0.1" not in output
    assert not re.search(rf"\b{local_app}\b", output), output
    assert "sk-test-secret-kan53" not in output
    assert "secret" not in output
    assert "db.internal" not in output

    userinfo = _run("http://u:pw-kan53@127.0.0.1:1/", env=env)
    assert userinfo.returncode == 2
    assert userinfo.stderr.strip() == USERINFO
    assert "pw-kan53" not in userinfo.stdout + userinfo.stderr
    assert "127.0.0.1" not in userinfo.stdout + userinfo.stderr
    assert not [line for line in _lines(userinfo) if line.startswith("[")]


def test_ac23_1_failure_lines_do_not_echo_response_or_location():
    """실패 줄은 정해진 꼴만: 3xx 목적지, 응답 본문, 이상한 `error.code`를 옮기지 않음(5.3)."""

    def route(path: str, headers: dict[str, str]) -> Response:
        if path == "/":
            return 302, {"Location": "http://login.example-kan53.test/sso"}, b""
        if path == "/v1/todos" and "x-user-id" in headers:
            return _json(
                500, {"error": {"code": "<script>leak-kan53</script>", "message": "본문-kan53"}}
            )
        return normal_app(path, headers)

    with FakeServer(route) as fake:
        result = _run(fake.url)

    assert result.returncode == 1
    lines = _lines(result)
    assert re.match(r"^\[2\] 첫 화면: 실패 302 다른 곳으로 보냄" + MS, _check_line(lines, 2)), lines
    assert re.match(r"^\[4\] API 읽기: 실패 500 -" + MS, _check_line(lines, 4)), lines
    for leaked in ("example-kan53", "login", "leak-kan53", "<script>", "본문-kan53"):
        assert leaked not in result.stdout + result.stderr
    assert lines[-1] == "결과: 실패 있음 3/5"


# ---------------------------------------------------------------- AC23-2


def _deploy_check_section() -> str:
    text = DEPLOY_DOC.read_text(encoding="utf-8")
    start = text.index("## 배포 확인 (KAN-53)")
    nxt = re.search(r"^## ", text[start + 3 :], flags=re.MULTILINE)
    return text[start : start + 3 + nxt.start()] if nxt else text[start:]


def test_ac23_2_deploy_doc_has_procedure_and_record_rule():
    """`docs/deploy.md` "배포 확인 (KAN-53)" 절: 6장 소제목 여섯 개(순서대로), 명령, 기록 낱말."""
    section = _deploy_check_section()

    headings = re.findall(r"^### (.+)$", section, flags=re.MULTILINE)
    expected = ["언제", "어디서", "명령", "붙여 넣을 것", "결과 읽기", "기록"]
    assert [h.strip() for h in headings] == expected, headings

    assert "scripts/check_deploy.py" in section
    assert "DEPLOY_CHECK_URL" in section
    assert "--expect-mode real" in section
    assert "확인됨" in section
    assert "확인 못 함" in section
    assert "pytest -m live" in section
    assert "check_llm.py" in section
    # 기록은 리드가 계획서 기록 표에, 결과가 없으면 "확인 못 함 (결과 없음)"(spec 6장 기록 규칙)
    record = section[section.index("### 기록") :]
    assert "리드" in record
    assert "확인 못 함 (결과 없음)" in record
    assert "AC23-2" in record
    # 주소는 자리표시로만(실제 호스트를 문서에 쓰지 않음)
    assert "<호스트>" in section


def test_ac23_2_doc_example_output_matches_result_line_format():
    """문서의 정상 출력 예가 spec 5.3 꼴(8줄)이라 사람이 붙여 넣은 줄과 대조할 수 있다."""
    section = _deploy_check_section()
    blocks = re.findall(r"```[a-z]*\n(.*?)```", section, flags=re.DOTALL)
    example = next(b for b in blocks if b.startswith("배포 확인 check-deploy/1"))
    lines = example.strip().splitlines()

    assert len(lines) == 8, lines
    assert HEADER_LINE.match(lines[0])
    assert lines[1].startswith("주소: https://(호스트 생략)")
    for n in range(1, 6):
        assert re.match(rf"^\[{n}\] {NAMES[n]}: 성공 \d{{3}} .+" + MS, lines[n + 1]), lines[n + 1]
    assert lines[7] == "결과: 모두 성공 5/5"
