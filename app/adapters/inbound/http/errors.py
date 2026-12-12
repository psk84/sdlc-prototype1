"""에러 응답 변환 (spec 4.1). 스택과 내부 메시지는 응답에 넣지 않는다."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain.errors import DomainError, InvalidRequestError

INTERNAL_MESSAGE = "요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요."


def error_response(request: Request, status: int, code: str, message: str) -> JSONResponse:
    request.state.error_code = code
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(request: Request, exc: DomainError) -> JSONResponse:
        return error_response(request, exc.http_status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        # 입력값을 그대로 돌려주지 않도록 필드 위치만 알려준다.
        fields = sorted({".".join(str(p) for p in e.get("loc", ())) for e in exc.errors()})
        message = InvalidRequestError.default_message
        if fields:
            message = f"{message} ({', '.join(fields)})"
        return error_response(request, 400, InvalidRequestError.code, message)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return error_response(request, 404, "NOT_FOUND", "경로를 찾을 수 없어요.")
        if exc.status_code == 405:
            return error_response(request, 405, "METHOD_NOT_ALLOWED", "허용되지 않은 메서드예요.")
        return error_response(request, exc.status_code, "HTTP_ERROR", "요청을 처리하지 못했어요.")
