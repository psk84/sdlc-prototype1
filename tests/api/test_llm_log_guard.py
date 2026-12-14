"""SDK 로거가 메시지 본문·생각·지시문을 찍지 않게 막는다 (POL-17·47, KAN-46 spec 9장, 리뷰 R-1).

SDK 로거 `anthropic._base_client`는 DEBUG에서 요청 옵션 전체(지시문, 메시지 본문, 앞 왕복의 생각
블록, 모델 이름)를 찍는다. 루트 로그 수준을 DEBUG로 두거나 SDK 환경 변수 `ANTHROPIC_LOG=debug`를
켜도 앱을 만들 때 `anthropic` 로거를 WARNING으로 고정해 이 줄이 나오지 않아야 한다.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from anthropic._utils._logs import setup_logging
from fastapi.testclient import TestClient

from app.adapters.outbound.clock import FixedClock
from app.config import Settings
from app.main import create_app
from tests import llm_wire as w

NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
SECRET_BODY = "비밀본문-a91c 견적서 보내기 추가해줘"
SECRET_THOUGHT = "비밀생각-5e2d"
SECRET_SIGNATURE = "sig-secret-77"
SECRETS = (SECRET_BODY, SECRET_THOUGHT, SECRET_SIGNATURE, "너는 사용자의 할 일", w.TEST_MODEL)


@pytest.fixture
def sdk_logger_level() -> Iterator[None]:
    # create_app·setup_logging이 바꾼 SDK 로거 수준을 테스트 뒤에 되돌린다
    loggers = [logging.getLogger(name) for name in ("anthropic", "httpx2")]
    before = [lg.level for lg in loggers]
    yield
    for lg, level in zip(loggers, before, strict=True):
        lg.setLevel(level)


def _send_two_rounds() -> int:
    wire = w.Wire(
        [
            w.stream(
                w.thinking(SECRET_THOUGHT, SECRET_SIGNATURE),
                w.tool("tu1", "add_todo", {"title": "견적서"}),
            ),
            w.stream(w.text("추가했어요.")),
        ]
    )
    settings = Settings(_env_file=None, database_url="sqlite://", llm_provider="fake")
    app = create_app(settings, llm=wire.llm(), clock=FixedClock(NOW))
    with TestClient(app) as c:
        conv = c.post("/v1/conversations", json={}, headers={"X-User-Id": "alice"}).json()
        r = c.post(
            f"/v1/conversations/{conv['id']}/messages",
            json={"content": SECRET_BODY},
            headers={"X-User-Id": "alice"},
        )
    app.state.container.engine.dispose()
    # 둘째 요청에 앞 왕복의 생각 블록이 실제로 실려 갔다(그래서 SDK DEBUG 로그라면 찍혔을 것)
    assert SECRET_THOUGHT in str(wire.bodies[1]["messages"])
    return r.status_code


def _all_log_text(caplog) -> str:
    return "\n".join(f"{r.name} {r.getMessage()} {r.args!r}" for r in caplog.records)


def test_root_debug_does_not_let_sdk_log_request_bodies(caplog, sdk_logger_level):
    caplog.set_level(logging.DEBUG)  # 루트 로거 DEBUG
    status = _send_two_rounds()
    assert status == 201
    assert logging.getLogger("anthropic").getEffectiveLevel() >= logging.WARNING
    logged = _all_log_text(caplog)
    assert "llm call ok" in logged  # 앱 로그는 그대로 남는다
    for secret in SECRETS:
        assert secret not in logged


def test_anthropic_log_env_debug_is_overridden(caplog, monkeypatch, sdk_logger_level):
    monkeypatch.setenv("ANTHROPIC_LOG", "debug")
    setup_logging()  # SDK가 import 때 하는 설정을 다시 돌린다 (anthropic 로거 DEBUG)
    assert logging.getLogger("anthropic").level == logging.DEBUG
    caplog.set_level(logging.DEBUG)
    status = _send_two_rounds()
    assert status == 201
    assert logging.getLogger("anthropic").level == logging.WARNING
    logged = _all_log_text(caplog)
    for secret in SECRETS:
        assert secret not in logged
