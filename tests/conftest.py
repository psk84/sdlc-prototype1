"""공통 픽스처. API 키 없이 FakeLlm, 메모리 SQLite, 고정 시계로 돈다."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock, VirtualMonotonic
from app.adapters.outbound.llm.fake import FakeLlm
from app.config import Settings
from app.main import create_app

# 2026-12-12 12:00 KST
DEFAULT_NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", llm_provider="fake")


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(DEFAULT_NOW)


@pytest.fixture
def monotonic() -> VirtualMonotonic:
    """LLM 총 마감용 가상 단조 시계. FakeStep(delay_s=...)는 기다리지 않고 이 시계를 움직인다."""
    return VirtualMonotonic()


@pytest.fixture
def fake_llm(monotonic: VirtualMonotonic) -> FakeLlm:
    return FakeLlm(monotonic=monotonic)


@pytest.fixture
def app(settings: Settings, fake_llm: FakeLlm, clock: FixedClock, monotonic: VirtualMonotonic):
    application = create_app(settings=settings, llm=fake_llm, clock=clock, monotonic=monotonic)
    yield application
    application.state.container.engine.dispose()


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def container(app):
    return app.state.container


def headers(user: str = "alice") -> dict[str, str]:
    return {"X-User-Id": user}
