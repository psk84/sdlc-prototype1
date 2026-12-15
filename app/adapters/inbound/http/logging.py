"""요청 로그 (spec 11장, POL-17). 요청마다 한 줄, 본문과 내용은 남기지 않는다."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.adapters.inbound.http.errors import INTERNAL_MESSAGE

logger = logging.getLogger("app.request")

ALLOWED_FIELDS = (
    "method",
    "path",
    "status",
    "duration_ms",
    "user_id",
    "content_length",
    "error_code",
    "llm_rounds",
)


class DropQueryString(logging.Filter):
    """uvicorn 접근 로그 줄에서 질의 문자열을 뺀다 (KAN-47 spec 12장 `since`, POL-17, R-2)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


# 화면이 10초마다 부르는 알림 확인 (KAN-55 spec 5.4, `AC26-5`). 성공한 줄은 남기지 않는다
REMINDER_POLL_PATH = "/v1/reminders"


def _is_quiet_poll(method: str, path: str, status: int) -> bool:
    """성공한 `GET .../v1/reminders`. `ROOT_PATH` 앞붙이가 있어도 끝으로 본다."""
    return (
        method == "GET"
        and path.split("?", 1)[0].endswith(REMINDER_POLL_PATH)
        and 200 <= status < 400
    )


class QuietReminderPolls(logging.Filter):
    """uvicorn 접근 로그에서 성공한 알림 확인 줄을 버린다. 실패(4xx·5xx)는 남긴다 (spec 5.4).

    기록 인자 꼴이 uvicorn 접근 줄(5개)과 다르면 지우지 않고 통과시킨다.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if not (isinstance(args, tuple) and len(args) == 5):
            return True
        _, method, path, _, status = args
        if not (isinstance(method, str) and isinstance(path, str) and isinstance(status, int)):
            return True
        return not _is_quiet_poll(method, path, status)


def install_access_log_filter() -> None:
    access = logging.getLogger("uvicorn.access")
    for kind in (DropQueryString, QuietReminderPolls):
        if not any(isinstance(f, kind) for f in access.filters):
            access.addFilter(kind())


def format_line(fields: dict[str, object]) -> str:
    return " ".join(f"{k}={fields[k]}" for k in ALLOWED_FIELDS if fields.get(k) is not None)


async def request_log_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # 처리되지 않은 예외는 고정 문구 500으로 바꾼다
        logger.error("unhandled error type=%s", type(exc).__name__)
        request.state.error_code = "INTERNAL_ERROR"
        response = JSONResponse(
            status_code=500,
            content={"error": {"code": "INTERNAL_ERROR", "message": INTERNAL_MESSAGE}},
        )
    route = request.scope.get("route")
    state = request.state
    fields: dict[str, object] = {
        "method": request.method,
        "path": getattr(route, "path", None) or getattr(state, "log_path", "unmatched"),
        "status": response.status_code,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        "user_id": getattr(state, "user_id", None),
        "content_length": getattr(state, "content_length", None),
        "error_code": getattr(state, "error_code", None),
        "llm_rounds": getattr(state, "llm_rounds", None),
    }
    path = str(fields["path"])
    quiet = _is_quiet_poll(request.method, path, response.status_code)
    logger.log(logging.DEBUG if quiet else logging.INFO, format_line(fields))  # W-4
    return response
