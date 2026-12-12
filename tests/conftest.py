"""공통 픽스처. API 키 없이 FakeLlm, 메모리 SQLite, 고정 시계로 돈다."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock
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
def fake_llm() -> FakeLlm:
    return FakeLlm()


@pytest.fixture
def app(settings: Settings, fake_llm: FakeLlm, clock: FixedClock):
    application = create_app(settings=settings, llm=fake_llm, clock=clock)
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
