"""배포 확인 스크립트 (KAN-53 spec 5장). 사람이 ALB가 허용한 망의 자기 맥북에서 돌린다.

    python3 scripts/check_deploy.py [URL] [--expect-mode practice|real] [--timeout 10]
    uv run python scripts/check_deploy.py https://<호스트>/assistant --expect-mode real
    DEPLOY_CHECK_URL=https://<호스트>/assistant python3 scripts/check_deploy.py

배포된 앱에 읽기 GET 다섯 개를 보낸다: [1] 상태 확인 [2] 첫 화면 [3] 정적 파일
[4] API 읽기(시험 사용자 `deploy-check`) [5] 사용자 ID 없는 요청이 401. 실패가 있어도 끝까지 돈다.
종료 코드는 0 모두 성공, 1 하나라도 실패, 2 사용법 오류. 출력에는 호스트·포트·응답 본문·헤더·
예외 메시지를 찍지 않는다(결과 줄을 채팅과 repo 기록에 붙여 넣기 때문).

표준 라이브러리만 쓰고 `app/`을 import하지 않는다. Python 3.9 이상에서 돈다.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TextIO

TOOL = "check-deploy/1"
TEST_USER = "deploy-check"
NOTICE = "답변은 AI가 만들어요"
APP_JS = "static/app.js"
MODES = ("practice", "real")
MAX_BODY = 1024 * 1024
TIMEOUT_DEFAULT = 10
TIMEOUT_MIN = 1
TIMEOUT_MAX = 60
_CODE_RE = re.compile(r"^[A-Z_]{1,40}$")

NO_URL = "주소 오류: 주소가 없어요. 인자나 DEPLOY_CHECK_URL로 주세요."
BAD_SCHEME = "주소 오류: http 또는 https 주소여야 해요."
BAD_PARTS = "주소 오류: 주소에 사용자 정보, 질의 문자열, 조각은 넣지 마세요."
BAD_TIMEOUT = f"사용법 오류: --timeout은 {TIMEOUT_MIN}~{TIMEOUT_MAX} 사이 정수여야 해요."
USAGE = (
    "사용법 오류: python3 scripts/check_deploy.py [URL] "
    "[--expect-mode practice|real] [--timeout 10]"
)


class UsageError(Exception):
    """종료 코드 2. 메시지는 정해진 문장뿐이고 받은 값을 되풀이하지 않는다."""


@dataclass(frozen=True)
class Response:
    status: int
    content_type: str
    body: bytes


@dataclass(frozen=True)
class CheckResult:
    number: int
    name: str
    ok: bool
    status: int | None  # 연결 실패면 None
    detail: str
    elapsed_ms: int


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """3xx를 따라가지 않는다. 그대로 HTTPError가 되어 실패로 판정된다(W-6)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect())


def _fetch(url: str, headers: Mapping[str, str], timeout: float) -> Response:
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    try:
        with _OPENER.open(request, timeout=timeout) as resp:
            return Response(resp.status, resp.headers.get("Content-Type", ""), resp.read(MAX_BODY))
    except urllib.error.HTTPError as exc:  # 3xx·4xx·5xx도 상태와 본문으로 판정한다
        try:
            body = exc.read(MAX_BODY)
        finally:
            exc.close()
        return Response(exc.code, exc.headers.get("Content-Type", "") if exc.headers else "", body)


def _json(body: bytes) -> object:
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None


def _error_code(body: bytes) -> str:
    """응답의 `error.code`가 정해진 모양일 때만 옮기고, 아니면 `-`."""
    data = _json(body)
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code")
        if isinstance(code, str) and _CODE_RE.match(code):
            return code
    return "-"


def _status_mismatch(resp: Response) -> str:
    if 300 <= resp.status < 400:
        return "다른 곳으로 보냄"  # 어디로 보내는지는 찍지 않는다
    return _error_code(resp.body)


# 판정 함수: 응답 → (성공, 이유)
Judge = Callable[[Response], tuple[bool, str]]


def _judge_health(expect_mode: str | None) -> Judge:
    def judge(resp: Response) -> tuple[bool, str]:
        if resp.status != 200:
            return False, _status_mismatch(resp)
        data = _json(resp.body)
        if not isinstance(data, dict):
            return False, "JSON 아님"
        if data.get("status") != "ok":
            return False, "status가 ok 아님"
        mode = data.get("llm_mode")
        if mode not in MODES:
            return False, "llm_mode=알 수 없음"
        if expect_mode is not None and mode != expect_mode:
            return False, f"llm_mode={mode} (기대 {expect_mode})"
        return True, f"llm_mode={mode}"

    return judge


def _judge_index(resp: Response) -> tuple[bool, str]:
    if resp.status != 200:
        return False, _status_mismatch(resp)
    if not resp.content_type.lower().startswith("text/html"):
        return False, "HTML 아님"
    text = resp.body.decode("utf-8", errors="replace")
    if NOTICE not in text:
        return False, "AI 고지 없음"
    if APP_JS not in text:
        return False, f"{APP_JS} 없음"
    return True, "AI 고지 있음"


def _judge_static(resp: Response) -> tuple[bool, str]:
    if resp.status != 200:
        return False, _status_mismatch(resp)
    if "javascript" not in resp.content_type.lower():
        return False, "javascript 아님"
    if not resp.body:
        return False, "본문 없음"
    return True, f"{APP_JS} {len(resp.body)}B"


def _judge_api(resp: Response) -> tuple[bool, str]:
    if resp.status != 200:
        return False, _status_mismatch(resp)
    data = _json(resp.body)
    if not isinstance(data, dict):
        return False, "JSON 아님"
    if not isinstance(data.get("items"), list):
        return False, "items 없음"
    return True, f"/v1/todos (X-User-Id {TEST_USER})"


def _judge_no_user(resp: Response) -> tuple[bool, str]:
    if 200 <= resp.status < 300:
        return False, "401이 아님"
    if resp.status != 401:
        return False, _status_mismatch(resp)
    if _json(resp.body) is None:
        return False, "JSON 아님"
    code = _error_code(resp.body)
    return code == "UNAUTHORIZED", code


def _checks(expect_mode: str | None) -> list[tuple[str, str, dict[str, str], Judge]]:
    """(이름, 경로, 더할 헤더, 판정) 다섯 개. 순서가 곧 번호다."""
    json_accept = {"Accept": "application/json"}
    return [
        ("상태 확인", "/health", json_accept, _judge_health(expect_mode)),
        ("첫 화면", "/", {"Accept": "text/html"}, _judge_index),
        ("정적 파일", "/static/app.js", {}, _judge_static),
        ("API 읽기", "/v1/todos", {**json_accept, "X-User-Id": TEST_USER}, _judge_api),
        ("사용자 ID 없음", "/v1/todos", json_accept, _judge_no_user),
    ]


def _run_one(
    number: int, name: str, url: str, headers: Mapping[str, str], judge: Judge, timeout: float
) -> CheckResult:
    started = time.monotonic()
    try:
        resp = _fetch(url, {"User-Agent": TOOL, **headers}, timeout)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        # URLError·TimeoutError·ConnectionError·ssl.SSLError는 모두 OSError. ValueError는 호스트를
        # IDNA로 바꾸지 못할 때(UnicodeError) 등. 메시지는 찍지 않는다
        reason = getattr(exc, "reason", None)
        cause = reason if isinstance(reason, BaseException) else exc
        # 3.9의 socket.timeout은 TimeoutError가 아니다. 판마다 같은 줄이 되게 이름을 맞춘다(R-2)
        kind = "TimeoutError" if isinstance(cause, socket.timeout) else type(cause).__name__
        elapsed = _ms(started)
        return CheckResult(number, name, False, None, f"연결 오류 ({kind})", elapsed)
    ok, detail = judge(resp)
    return CheckResult(number, name, ok, resp.status, detail, _ms(started))


def _ms(started: float) -> int:
    return int(round((time.monotonic() - started) * 1000))


def format_result(result: CheckResult) -> str:
    verdict = "성공" if result.ok else "실패"
    head = f"[{result.number}] {result.name}: {verdict}"
    if result.status is None:
        return f"{head} {result.detail} {result.elapsed_ms}ms"
    return f"{head} {result.status} {result.detail} {result.elapsed_ms}ms"


def address_line(base: str) -> str:
    """scheme과 경로만 찍는다. 호스트·포트는 `(호스트 생략)`(SQ-2)."""
    parts = urllib.parse.urlsplit(base)
    return f"주소: {parts.scheme}://(호스트 생략){parts.path or '/'}"


def run_checks(base: str, out: TextIO, timeout: float, expect_mode: str | None) -> int:
    """`base`(끝 `/` 없음)에 다섯 검사를 순서대로 모두 돌려 결과 줄을 쓰고 종료 코드를 돌려준다."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: UP017 (3.9)
    print(f"배포 확인 {TOOL} {now}", file=out)
    print(address_line(base), file=out)
    passed = 0
    checks = _checks(expect_mode)
    for number, (name, path, headers, judge) in enumerate(checks, start=1):
        result = _run_one(number, name, base + path, headers, judge, timeout)
        passed += result.ok
        print(format_result(result), file=out)
    if passed == len(checks):
        print(f"결과: 모두 성공 {passed}/{len(checks)}", file=out)
        return 0
    print(f"결과: 실패 있음 {passed}/{len(checks)}", file=out)
    return 1


def normalize_url(arg: str | None, environ: Mapping[str, str]) -> str:
    """인자 > `DEPLOY_CHECK_URL`. 5.1 규칙을 어기면 UsageError. 끝 `/`를 모두 뗀 주소를 돌려준다."""
    raw = (arg or "").strip() or environ.get("DEPLOY_CHECK_URL", "").strip()
    if not raw:
        raise UsageError(NO_URL)
    try:
        parts = urllib.parse.urlsplit(raw)
        hostname = parts.hostname
    except ValueError:  # 예: 닫히지 않은 `[` (R-1). 메시지에 주소가 들 수 있어 버린다
        raise UsageError(BAD_SCHEME) from None
    if parts.scheme not in ("http", "https") or not hostname:
        raise UsageError(BAD_SCHEME)
    if "@" in parts.netloc or "?" in raw or "#" in raw:
        raise UsageError(BAD_PARTS)
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # 받은 값을 되풀이하지 않는다
        raise UsageError(USAGE)


def _timeout(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise UsageError(BAD_TIMEOUT) from None
    if not TIMEOUT_MIN <= number <= TIMEOUT_MAX:
        raise UsageError(BAD_TIMEOUT)
    return number


def main(
    argv: list[str] | None = None,
    out: TextIO = sys.stdout,
    err: TextIO = sys.stderr,
    environ: Mapping[str, str] = os.environ,
) -> int:
    parser = _Parser(prog="check_deploy.py", description="배포된 앱에 읽기 GET 다섯 개를 보낸다")
    parser.add_argument("url", nargs="?", help="서비스 주소. 없으면 DEPLOY_CHECK_URL")
    parser.add_argument("--expect-mode", choices=MODES, help="상태 확인의 llm_mode 기대값")
    parser.add_argument("--timeout", type=str, default=str(TIMEOUT_DEFAULT), help="요청마다 초")
    try:
        args = parser.parse_args(argv)
        timeout = _timeout(args.timeout)
        base = normalize_url(args.url, environ)
    except UsageError as exc:
        print(str(exc), file=err)
        return 2
    return run_checks(base, out, timeout, args.expect_mode)


if __name__ == "__main__":
    sys.exit(main())
