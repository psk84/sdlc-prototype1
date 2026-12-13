"""UI 테스트 픽스처 (KAN-10 spec 7장).

임시 SQLite, FakeLlm(각본), FixedClock으로 실제 uvicorn 서버를 별도 스레드에 띄운다.
테스트는 `live_server.fake_llm.queue(...)`로 비서 답변을 정하고 `live_server.url`을 연다.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI

from app.adapters.outbound.clock import FixedClock
from app.adapters.outbound.llm.fake import FakeLlm
from app.config import Settings
from app.main import create_app

# 2026-12-12 12:00 KST (tests/conftest.py와 같은 시각)
DEFAULT_NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)


@dataclass
class LiveServer:
    url: str
    app: FastAPI
    fake_llm: FakeLlm
    clock: FixedClock


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def live_server(tmp_path: Path) -> Iterator[LiveServer]:
    fake_llm = FakeLlm()
    clock = FixedClock(DEFAULT_NOW)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'ui.db'}",
        llm_provider="fake",
        log_level="WARNING",
    )
    app = create_app(settings=settings, llm=fake_llm, clock=clock)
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
        yield LiveServer(url=f"http://127.0.0.1:{port}", app=app, fake_llm=fake_llm, clock=clock)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        app.state.container.engine.dispose()
