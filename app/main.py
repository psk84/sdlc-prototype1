"""FastAPI 앱 진입점. `uvicorn app.main:app`으로 실행한다."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from app.adapters.inbound.http.errors import install_error_handlers
from app.adapters.inbound.http.logging import request_log_middleware
from app.adapters.inbound.http.routers import health_router, v1
from app.adapters.inbound.web.mount import register_web
from app.application.ports import Clock, LlmPort
from app.config import Settings, get_settings
from app.container import build_container


def create_app(
    settings: Settings | None = None,
    llm: LlmPort | None = None,
    clock: Clock | None = None,
    monotonic: Callable[[], float] | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("app").setLevel(settings.log_level.upper())

    app = FastAPI(title="AI 비서 API", version="0.1.0", root_path=settings.root_path.rstrip("/"))
    app.state.container = build_container(settings, llm=llm, clock=clock, monotonic=monotonic)
    install_error_handlers(app)
    app.middleware("http")(request_log_middleware)
    app.include_router(health_router)
    app.include_router(v1)
    register_web(app)
    return app


_app: FastAPI | None = None


def __getattr__(name: str) -> Any:
    # `app`은 처음 접근할 때 만든다. 테스트가 이 모듈을 import해도 DB 파일이 생기지 않는다.
    global _app
    if name == "app":
        if _app is None:
            _app = create_app()
        return _app
    raise AttributeError(name)
