"""UI 테스트 픽스처 (KAN-10 spec 7장).

임시 SQLite, FakeLlm(각본), FixedClock으로 실제 uvicorn 서버를 별도 스레드에 띄운다.
테스트는 `live_server.fake_llm.queue(...)`로 비서 답변을 정하고 `live_server.url`을 연다.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import allure
import pytest
import uvicorn
from fastapi import FastAPI

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.push.fake import FakePush
from app.config import Settings
from app.main import create_app
from tests.allure_support import attach_failure_screenshot

# 2026-12-12 12:00 KST (tests/conftest.py와 같은 시각)
DEFAULT_NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


def _attach_png(png: bytes) -> None:
    allure.attach(png, name="screenshot", attachment_type=allure.attachment_type.PNG)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    """실패한 화면 테스트의 스크린샷을 Allure에 붙인다 (KAN-33 spec 2.3)."""
    outcome = yield
    page = getattr(item, "funcargs", {}).get("page")
    attach_failure_screenshot(page, outcome.get_result(), _attach_png)


@dataclass
class LiveServer:
    url: str
    app: FastAPI
    fake_llm: FakeLlm
    clock: FixedClock
    fake_push: FakePush  # KAN-54 spec 7.2


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def _serve(tmp_path: Path, fake_push: FakePush, calling: bool = False) -> Iterator[LiveServer]:
    fake_llm = FakeLlm()
    clock = FixedClock(DEFAULT_NOW)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'ui.db'}",
        llm_provider="fake",
        log_level="WARNING",
        calling_enabled=calling,
    )
    app = create_app(settings=settings, llm=fake_llm, clock=clock, push=fake_push)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("UI test server did not start")
        time.sleep(0.05)
    try:
        yield LiveServer(
            url=f"http://127.0.0.1:{port}",
            app=app,
            fake_llm=fake_llm,
            clock=clock,
            fake_push=fake_push,
        )
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        app.state.container.engine.dispose()


@pytest.fixture
def live_server(tmp_path: Path) -> Iterator[LiveServer]:
    with _serve(tmp_path, FakePush()) as server:
        yield server


@pytest.fixture
def live_server_push_off(tmp_path: Path) -> Iterator[LiveServer]:
    """웹 푸시 키가 없는 서버 (KAN-54 `AC24-5` 화면). `GET /v1/push`가 `available: false`."""
    with _serve(tmp_path, FakePush(available=False)) as server:
        yield server


@pytest.fixture
def live_server_calling(tmp_path: Path) -> Iterator[LiveServer]:
    """통화 스위치를 켠 서버 (KAN-56 화면 12a). 통화 작업은 돌지 않는다(`CALL_TICK_SECONDS=0`).

    진행은 `live_server.clock.advance(seconds=…)` 뒤
    `live_server.app.state.container.calls.run_due()`.
    """
    with _serve(tmp_path, FakePush(), calling=True) as server:
        yield server
