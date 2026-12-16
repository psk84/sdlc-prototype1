"""FastAPI 앱 진입점. `uvicorn app.main:app`으로 실행한다."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from app.adapters.inbound.http.errors import install_error_handlers
from app.adapters.inbound.http.logging import install_access_log_filter, request_log_middleware
from app.adapters.inbound.http.routers import health_router, v1
from app.adapters.inbound.http.streaming import StreamRunner
from app.adapters.inbound.jobs.reminder_job import ReminderJob
from app.adapters.inbound.web.mount import register_web
from app.application.ports import Clock, LlmPort, PushPort
from app.config import Settings, get_settings
from app.container import build_container

# SDK 로거는 DEBUG·INFO에서 요청 옵션(지시문, 메시지 본문, 생각 블록, 모델 이름)을 찍는다.
# 루트 수준이나 ANTHROPIC_LOG와 상관없이 WARNING으로 고정한다 (POL-17·47, KAN-46 spec 9장, 리뷰 R-1)
SDK_LOGGER = "anthropic"


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """리마인더·아침 브리핑 확인 작업(KAN-47 spec 6.5, KAN-54 spec 6.5)과 통화 작업(KAN-56
    spec 6.3)을 켜고 끈다.

    간격이 0이면 그 작업은 켜지 않는다. 통화 작업은 같은 `ReminderJob` 꼴로 따로 하나 돈다(SQ-2,
    스레드 `call-job`, 로거 `app.call`, 예외 로그 `call job error`). 30일 지우기(spec 6.6)도
    이 작업 안이다.
    """
    container = app.state.container
    settings = container.settings
    jobs: list[ReminderJob] = []
    if settings.reminder_check_interval_seconds > 0:
        jobs.append(  # 리마인더 → 아침 브리핑 차례 (KAN-54 spec 6.5)
            ReminderJob(
                container.reminders,
                settings.reminder_check_interval_seconds,
                container.morning_briefs,
            )
        )
    if settings.call_tick_seconds > 0:  # 스레드 이름·예외 로그·로거를 따로 (G2 G-8, 리뷰 10a S-3)
        jobs.append(
            ReminderJob(
                container.calls,
                settings.call_tick_seconds,
                name="call-job",
                label="call job",
                logger_name="app.call",
            )
        )
    for job in jobs:
        job.start()
    try:
        yield
    finally:
        for job in jobs:
            job.stop()


def create_app(
    settings: Settings | None = None,
    llm: LlmPort | None = None,
    clock: Clock | None = None,
    monotonic: Callable[[], float] | None = None,
    push: PushPort | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("app").setLevel(settings.log_level.upper())
    logging.getLogger(SDK_LOGGER).setLevel(logging.WARNING)
    install_access_log_filter()

    app = FastAPI(
        title="AI 비서 API",
        version="0.1.0",
        root_path=settings.root_path.rstrip("/"),
        lifespan=_lifespan,
    )
    app.state.container = build_container(
        settings, llm=llm, clock=clock, monotonic=monotonic, push=push
    )
    app.state.stream_runner = StreamRunner()  # 스트림 작업자 (KAN-46 spec 7장)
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
