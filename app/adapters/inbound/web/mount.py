"""웹 화면 등록 (KAN-10 spec 4장).

`/`는 index.html, `/static`은 정적 파일. 두 경로에는 보안 헤더를 붙이고 `X-User-Id`를 받지 않는다.
`/v1` API는 건드리지 않는다.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"

SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def route_path(request: Request) -> str:
    """root_path(경로 접두사)를 뺀 앱 기준 경로. 접두사가 없으면 그대로."""
    path = request.url.path
    root = request.scope.get("root_path", "")
    if root and (path == root or path.startswith(root + "/")):
        return path[len(root) :] or "/"
    return path


def is_web_path(path: str) -> bool:
    return path == "/" or path == "/static" or path.startswith("/static/")


async def security_headers_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    root = request.scope.get("root_path", "")
    if root and request.url.path == root:
        # 화면은 상대 경로(static/, v1/)를 쓰므로 접두사 끝에 / 가 있어야 한다.
        return RedirectResponse(f"{root}/", status_code=308)
    path = route_path(request)
    if path.startswith("/static/"):
        # 정적 파일은 마운트라 요청 로그에 라우트 경로가 없다. 마운트 경로만 남긴다 (spec 4장).
        request.state.log_path = "/static"
    response = await call_next(request)
    if is_web_path(path):
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
    return response


def register_web(app: FastAPI) -> None:
    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(
            INDEX_FILE,
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.middleware("http")(security_headers_middleware)
