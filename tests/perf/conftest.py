"""p95 측정 픽스처 (KAN-24 spec 2.1). 요청 로그 미들웨어가 잰 duration_ms를 모은다."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock, VirtualMonotonic
from app.adapters.outbound.llm.fake import FakeLlm
from app.config import Settings
from app.main import create_app
from tests.conftest import DEFAULT_NOW
from tests.perf.stats import parse_log_line


class RequestLogCollector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.lines: list[dict[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(parse_log_line(record.getMessage()))

    def durations(self, method: str, path: str) -> list[float]:
        return [
            float(f["duration_ms"])
            for f in self.lines
            if f.get("method") == method and f.get("path") == path
        ]

    def clear(self) -> None:
        self.lines.clear()


@pytest.fixture
def perf_env() -> Iterator[tuple[TestClient, FakeLlm, RequestLogCollector, object]]:
    # 하루 한도에 걸리지 않게 크게 둔다 (spec 2.2).
    settings = Settings(
        _env_file=None, database_url="sqlite://", llm_provider="fake", daily_message_limit=100000
    )
    monotonic = VirtualMonotonic()
    fake_llm = FakeLlm(monotonic=monotonic)
    app = create_app(
        settings=settings, llm=fake_llm, clock=FixedClock(DEFAULT_NOW), monotonic=monotonic
    )
    collector = RequestLogCollector()
    logger = logging.getLogger("app.request")
    logger.addHandler(collector)
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, fake_llm, collector, app.state.container
    finally:
        logger.removeHandler(collector)
        app.state.container.engine.dispose()
