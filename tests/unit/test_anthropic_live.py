"""실제 API 테스트 (KAN-46 spec 11.4, AC18-1). 사람 로컬에서 `uv run pytest -m live`로 돌린다.

`.env`(또는 환경 변수)에 `ANTHROPIC_API_KEY`와 `ASSISTANT_LLM_MODEL`이 둘 다 있을 때만 돈다.
없으면 빠진 이름을 이유로 적고 건너뛴다. 클라우드 CI에는 키가 없어 늘 건너뛴다.
실제 호출이라 비용이 든다.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.application.ports import LlmMessage, SystemPrompt
from app.config import Settings
from app.container import build_llm
from app.main import create_app
from tests import sse
from tests.unit.tool_helpers import tool_specs


def live_settings() -> tuple[Settings | None, str]:
    """`.env`를 읽은 설정과 건너뛸 이유. 공급자는 anthropic, DB는 메모리로 고정한다."""
    try:
        settings = Settings(llm_provider="anthropic", database_url="sqlite://")
    except ValidationError as exc:  # 오류 문장에는 칸 이름만 있다(hide_input_in_errors)
        return None, f"설정을 읽지 못해 건너뜀: {exc.error_count()}개 칸 오류"
    missing = [
        name
        for name, value in (
            ("ANTHROPIC_API_KEY", settings.anthropic_api_key),
            ("ASSISTANT_LLM_MODEL", settings.assistant_llm_model),
        )
        if not (value and value.strip())
    ]
    if missing:
        return None, f"실제 API 키·모델이 없어 건너뜀 (.env 또는 환경 변수): {', '.join(missing)}"
    return settings, ""


LIVE_SETTINGS, SKIP_REASON = live_settings()

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(LIVE_SETTINGS is None, reason=SKIP_REASON or "live"),
]


def test_live_round_trip():
    llm = build_llm(LIVE_SETTINGS)
    out = llm.complete(
        SystemPrompt("짧게 답해.", "오늘은 2026-12-12 (토요일), 한국 시간 기준이야."),
        [LlmMessage(role="user", content="안녕이라고만 답해")],
        tool_specs(),
        30,
    )
    assert out.refused is False
    assert out.text or out.tool_calls


def test_live_tool_round_trip():
    # AC18-1: 실제 모델이 할 일 도구를 불러 할 일이 생긴다. 모델 답이라 제목 포함 여부로만 본다
    app = create_app(settings=LIVE_SETTINGS)
    headers = {"X-User-Id": "live-alice"}
    try:
        with TestClient(app) as client:
            created = client.post("/v1/conversations", headers=headers, json={})
            conversation_id = created.json()["id"]
            response = client.post(
                f"/v1/conversations/{conversation_id}/messages",
                headers=headers,
                json={"content": "우유 사기 할 일 추가해줘"},
            )
            assert response.status_code == 201, response.json()
            assert response.json()["assistant_message"]["content"]
            titles = [t["title"] for t in client.get("/v1/todos", headers=headers).json()["items"]]
            assert any("우유" in t for t in titles), titles
    finally:
        app.state.container.engine.dispose()


def test_live_stream_events():
    # KAN-50 spec 11.4: 실제 모델로 스트림 전송. 이벤트 순서가 6.5를 지키고 done으로 끝난다
    app = create_app(settings=LIVE_SETTINGS)
    try:
        with TestClient(app) as client:
            created = client.post("/v1/conversations", headers={"X-User-Id": "live-alice"}, json={})
            events = sse.stream_events(
                client, created.json()["id"], "안녕이라고만 답해", "live-alice"
            )
            assert sse.order_problems(events) == [], sse.names(events)
            assert events[-1].name == "done", events[-1]
            assert events[-1].data["assistant_message"]["content"]
            assert sse.statuses(events)[-1] == "answering"
    finally:
        app.state.container.engine.dispose()
