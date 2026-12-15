"""공통 픽스처. API 키 없이 FakeLlm, 메모리 SQLite, 고정 시계로 돈다."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime

import allure
import pytest
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock, VirtualMonotonic
from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.push.fake import FakePush
from app.config import Settings
from app.main import create_app
from tests.allure_support import labels_for
from tests.pg import (  # pg_admin·pg_url: PostgreSQL fixture (KAN-55 spec 5.1.3)
    admin_url,
    pg_admin,  # noqa: F401
    pg_url,  # noqa: F401
    skips_fail_pg_run,
)

# 2026-12-12 12:00 KST
DEFAULT_NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def pytest_configure(config: pytest.Config) -> None:
    """리마인더 확인 작업(KAN-47 spec 6.5)과 통화 작업(KAN-56 spec 6.3)을 끈다. `Settings(...)`를
    직접 만드는 테스트도 환경 변수를 읽으므로 함께 꺼진다. 테스트는 `container.reminders.run_due()`,
    `container.calls.run_due()`를 직접 부른다."""
    os.environ.setdefault("REMINDER_CHECK_INTERVAL_SECONDS", "0")
    os.environ.setdefault("CALL_TICK_SECONDS", "0")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Allure 분류 (KAN-33 spec 2.1·2.2). 결과 파일은 `--alluredir`를 줄 때만 쓴다."""
    for item in items:
        rel_path = item.nodeid.split("::", 1)[0]  # rootdir(repo 루트) 기준 경로
        for name, value in labels_for(rel_path, item.name):
            if name == "issue":
                item.add_marker(allure.issue(value, name=value))
            else:
                item.add_marker(allure.label(name, value))


def pytest_sessionfinish(session: pytest.Session) -> None:
    """`TEST_PG_URL`이 있는 `-m pg` 실행은 건너뜀이 있으면 실패한다 (spec 5.1.2, 리뷰 R-1)."""
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    skipped = len(reporter.stats.get("skipped", [])) if reporter else 0
    if skips_fail_pg_run(session.config.option.markexpr, admin_url(), skipped):
        if reporter:
            reporter.write_line(f"pg 실행 건너뜀 {skipped}개: 0이어야 한다 (KAN-55 spec 5.1.2)")
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(params=["sqlite", pytest.param("pg", marks=pytest.mark.pg)])
def db(request: pytest.FixtureRequest, tmp_path) -> str:
    """DB URL. sqlite는 tmp_path 파일, pg는 테스트마다 새 데이터베이스 (KAN-55 spec 5.1.3).

    이 fixture를 쓰는 테스트는 `[sqlite]`·`[pg]` 둘로 돈다. `[pg]`는 `pg` 표시라 기본 실행에서
    빠지고 CI `pg` 잡(`-m pg`)에서 돈다.
    """
    if request.param == "sqlite":
        return f"sqlite:///{tmp_path}/app.db"
    return request.getfixturevalue("pg_url")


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
def fake_push() -> FakePush:
    """켜진 가짜 푸시 (KAN-54 spec 7.2).

    키 없음은 `create_app(..., push=FakePush(available=False))`.
    """
    return FakePush()


@pytest.fixture
def app(
    settings: Settings,
    fake_llm: FakeLlm,
    clock: FixedClock,
    monotonic: VirtualMonotonic,
    fake_push: FakePush,
):
    application = create_app(
        settings=settings, llm=fake_llm, clock=clock, monotonic=monotonic, push=fake_push
    )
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
