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
    logger.info(format_line(fields))
    return response
