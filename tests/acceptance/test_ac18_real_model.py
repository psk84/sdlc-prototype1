"""S18 실제 모델로 답 받기 (KAN-46, F14) 인수 테스트 — PR 1a 범위(대체 꺼짐).

기대값: 기획서 docs/planning/01-requirements.md S18(`AC18-1`~`AC18-8`),
정책서 POL-8·17·19·20·46·47·48, spec docs/specs/KAN-46/spec.md 3장(사용량),
4장(어댑터 요청 모양·캐시·생각 블록·거절·다시 시도·사용량·시작 검사), 5.1(거절 처리),
8장(환경 변수), 9장(로그), 11.2(AC → 테스트 매핑).

하네스: PR #37 "QA에 넘길 것"과 CLAUDE.md "가짜 어댑터 사용법"의 방법만 쓴다.
- 실제 어댑터를 키 없이: `tests/llm_wire.py`
  (`Wire`, `stream`, `error`, `text`, `thinking`, `tool`, `usage`)를
  `create_app(settings, llm=wire.llm(...), clock=..., monotonic=...)`에 넣고 공개 HTTP API로 보낸다.
- 마감: `wire.llm(monotonic=VirtualMonotonic())`과 같은 시계를 `create_app(monotonic=...)`에 넘기고,
  각본 자리에 시계를 움직이는 함수를 넣는다.
- 저장된 사용량: `uow.messages.list_all(conv_id)`의 `Message.usage`. 활동 기록: `ActivityRecordRow`.

`AC18-5` 대체 켬·답 도중 대체, 확인 스크립트, live 테스트 건너뛰기는 PR 1b(#39)에서
`test_ac18_fallback_and_local_check.py`가 덮는다(이 파일의 도우미 `real_app` 등을 같이 씀).
범위 밖: `AC18-1` 실제 모델·`AC18-8` 캐시 적중(사람 로컬), 스트리밍 전송(PR 2, `AC22-x`),
`AC18-3` 화면(KAN-48 화면 PR).
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text as sql_text

from app.adapters.outbound.clock import FixedClock, VirtualMonotonic
from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.config import Settings
from app.domain.models import TokenUsage
from app.main import create_app
from tests import llm_wire as w
from tests.acceptance.helpers import assert_error, create_conversation, h, history, send, todos

DEFAULT_NOW = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)  # 2026-12-12 12:00 KST
SECRET = "sk-test-secret"  # spec 11.2 AC18-2 준비값
REFUSAL_REPLY = "이 요청에는 답하기 어려워요. 다른 방식으로 말씀해 주세요."  # POL-47 문장 그대로
CONFIG_MSG = "LLM_PROVIDER=anthropic에 필요한 설정이 없어요: "  # spec 4.8
NOT_SENT = ("thinking", "temperature", "top_p", "top_k", "tool_choice")  # spec 4.1·11.2 AC18-8
REPO = Path(__file__).resolve().parents[2]


# --- 하네스 도우미 ---------------------------------------------------------


def base_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "database_url": "sqlite://",
        "llm_provider": "fake",
    }
    values.update(overrides)
    return Settings(**values)


class Real:
    """실제 어댑터(MockTransport) 앱 하나. `wire.requests`·`wire.bodies`로 받은 요청을 본다."""

    def __init__(self, wire: w.Wire, client: TestClient, app, clock, monotonic, sleeps):
        self.wire = wire
        self.client = client
        self.app = app
        self.clock = clock
        self.monotonic = monotonic
        self.sleeps = sleeps

    @property
    def container(self):
        return self.app.state.container

    def messages(self, conv_id: str) -> list[Any]:
        with self.container.uow_factory() as uow:
            return list(uow.messages.list_all(conv_id))


@contextmanager
def real_app(
    script: list[Any], settings: Settings | None = None, **llm_kwargs: Any
) -> Iterator[Real]:
    wire = w.Wire(list(script))
    clock = FixedClock(DEFAULT_NOW)
    monotonic = VirtualMonotonic()
    sleeps: list[float] = []
    llm = wire.llm(monotonic=monotonic, sleep=sleeps.append, **llm_kwargs)
    application = create_app(
        settings=settings or base_settings(), llm=llm, clock=clock, monotonic=monotonic
    )
    try:
        with TestClient(application, raise_server_exceptions=False) as client:
            yield Real(wire, client, application, clock, monotonic, sleeps)
    finally:
        application.state.container.engine.dispose()


def role_of(message: Any) -> str:
    return str(getattr(message.role, "value", message.role))


def assistant_blocks(body: dict[str, Any]) -> list[list[dict[str, Any]]]:
    out = []
    for m in body["messages"]:
        if m["role"] == "assistant" and isinstance(m["content"], list):
            out.append(m["content"])
    return out


def all_log_text(caplog) -> str:
    return "\n".join(r.getMessage() for r in caplog.records)


def add_milk() -> Any:
    return w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"}))


# --- AC18-1 (요청 모양, CI) --------------------------------------------------


def test_ac18_1_request_shape_tool_round_trip_runs_tool_and_saves_reply():
    # Given MockTransport 각본 tool_use → text (spec 11.2 AC18-1 요청 모양)
    with real_app([add_milk(), w.stream(w.text("추가했어요."))]) as r:
        conv = create_conversation(r.client)

        # When 메시지를 보내면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")

        # Then 도구가 실행되고 답이 저장된다
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == "추가했어요."
        assert [t["title"] for t in todos(r.client)] == ["우유 사기"]
        assert [m["content"] for m in history(r.client, conv)] == [
            "우유 사기 할 일 추가해줘",
            "추가했어요.",
        ]

        # 요청은 spec 4.1 표의 모양 (HTTP 호출 2번, 스트리밍)
        assert len(r.wire.requests) == 2
        for body in r.wire.bodies:
            assert body["model"] == "test-model"
            assert body["max_tokens"] == 4096  # LLM_MAX_TOKENS 기본(spec 8장)
            assert body.get("stream") is True  # 스트리밍 도우미(spec 1장)
            assert [b["type"] for b in body["system"]] == ["text", "text"]
            assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
            assert "cache_control" not in body["system"][1]
            assert len(body["tools"]) == 8  # 기대 바뀜 7 → 8: request_call (KAN-56 spec 16.1)
            for t in body["tools"]:
                assert {"name", "description", "input_schema"} <= set(t)
                assert "eager_input_streaming" not in t and "strict" not in t
            for key in (*NOT_SENT, "stop_sequences", "metadata", "cache_control", "output_config"):
                assert key not in body, key
        # 둘째 요청은 도구 결과를 담는다
        last_user = r.wire.bodies[1]["messages"][-1]
        assert last_user["role"] == "user"
        assert any(b.get("type") == "tool_result" for b in last_user["content"])


def test_ac18_1_request_shape_effort_goes_to_output_config_only_when_set():
    # spec 4.1: LLM_EFFORT가 있으면 output_config={"effort": 값}, thinking 인자는 보내지 않는다
    with real_app([w.stream(w.text("네"))], effort="low") as r:
        conv = create_conversation(r.client)
        assert send(r.client, conv, "안녕").status_code == 201
        body = r.wire.bodies[0]
        assert body["output_config"] == {"effort": "low"}
        assert "thinking" not in body


# --- AC18-2 시작 검사 --------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "missing"),
    [
        ({"anthropic_api_key": SECRET}, "ASSISTANT_LLM_MODEL"),
        ({"assistant_llm_model": "test-model"}, "ANTHROPIC_API_KEY"),
        ({}, "ASSISTANT_LLM_MODEL, ANTHROPIC_API_KEY"),
        # W-17: 공백뿐인 값도 없음
        ({"assistant_llm_model": "   ", "anthropic_api_key": SECRET}, "ASSISTANT_LLM_MODEL"),
        ({"assistant_llm_model": "test-model", "anthropic_api_key": "  "}, "ANTHROPIC_API_KEY"),
    ],
    ids=["no-model", "no-key", "neither", "blank-model", "blank-key"],
)
def test_ac18_2_real_mode_without_key_or_model_does_not_start_and_names_only(
    overrides, missing, caplog
):
    # Given 실제 모델을 고른 서버에 키나 모델 이름이 없음
    settings = base_settings(llm_provider="anthropic", **overrides)
    caplog.set_level(logging.DEBUG)

    # When 서버(앱)를 만들면
    with pytest.raises(Exception) as excinfo:
        create_app(settings=settings)

    # Then 시작하지 않고 빠진 설정의 이름만 알린다(값은 알리지 않는다)
    assert type(excinfo.value).__name__ == "LlmConfigError"
    message = str(excinfo.value)
    assert message == CONFIG_MSG + missing
    for value in (SECRET, "test-model"):
        assert value not in message
        assert value not in all_log_text(caplog)


def _start_server(tmp_path: Path, env_extra: dict[str, str]) -> subprocess.CompletedProcess:
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"ASSISTANT_LLM_MODEL", "ANTHROPIC_API_KEY", "LLM_PROVIDER", "DATABASE_URL"}
    }
    env.update({"PYTHONPATH": str(REPO), "LLM_PROVIDER": "anthropic", **env_extra})
    return subprocess.run(
        [sys.executable, "-c", "from app.main import app"],
        cwd=tmp_path,  # 빈 폴더: 사람의 .env를 읽지 않는다
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_ac18_2_server_start_fails_without_model_and_hides_key(tmp_path):
    # Given 키만 있고 모델 이름이 없는 실제 모델 설정 (spec 11.2 AC18-2 서버 시작)
    result = _start_server(tmp_path, {"ANTHROPIC_API_KEY": SECRET})

    # Then 시작하지 않고(0이 아닌 종료), 빠진 이름만 알리고 키 값은 없다
    assert result.returncode != 0
    assert "ASSISTANT_LLM_MODEL" in result.stderr
    assert SECRET not in result.stderr + result.stdout


def test_ac18_2_server_start_fails_without_key_and_hides_model(tmp_path):
    result = _start_server(tmp_path, {"ASSISTANT_LLM_MODEL": "test-model-name-secret"})
    assert result.returncode != 0
    assert "ANTHROPIC_API_KEY" in result.stderr
    assert "test-model-name-secret" not in result.stderr + result.stdout


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"llm_timeout_seconds": 30, "send_lease_seconds": 10}, "send_lease_seconds"),
        ({"llm_effort": "huge"}, "llm_effort"),
        ({"llm_refusal_fallback": "other"}, "llm_refusal_fallback"),
    ],
    ids=["lease-shorter-than-timeout", "bad-effort", "bad-fallback"],
)
def test_ac18_2_settings_error_names_field_without_secret_value(overrides, field):
    # spec 4.8·8장·11.2 AC18-2 설정 오류: 설정 오류 문장에 입력값(키)을 넣지 않는다
    with pytest.raises(ValidationError) as excinfo:
        base_settings(llm_provider="anthropic", anthropic_api_key=SECRET, **overrides)
    message = str(excinfo.value)
    assert SECRET not in message
    assert field in message.lower()


# --- AC18-3 연습 모드 (API) --------------------------------------------------


def test_ac18_3_practice_server_health_says_practice(client):
    # Given 연습 모드(가짜 LLM) 서버, When 상태 확인을 부르면, Then 연습 모드라고 알린다
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "llm_mode": "practice"}


def test_ac18_3_real_server_shows_no_model_name_anywhere():
    # Given 모델 "test-model"인 실제 어댑터 서버
    with real_app([add_milk(), w.stream(w.text("추가했어요."))]) as r:
        conv = create_conversation(r.client)
        bodies: list[str] = []

        health = r.client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "llm_mode": "real"}
        bodies.append(health.text)

        post = send(r.client, conv, "우유 사기 할 일 추가해줘")
        assert post.status_code == 201, post.text
        bodies.append(post.text)
        for path in (
            f"/v1/conversations/{conv}/messages",
            "/v1/conversations",
            "/v1/todos",
            "/v1/activities",
        ):
            resp = r.client.get(path, headers=h())
            assert resp.status_code == 200, (path, resp.text)
            bodies.append(resp.text)
        page = r.client.get("/")
        assert page.status_code == 200
        bodies.append(page.text)

        # Then 모델 이름은 응답 어디에도 없다
        for body in bodies:
            assert "test-model" not in body
            assert w.TEST_KEY not in body


# --- AC18-4 다시 시도와 마감 -------------------------------------------------


@pytest.mark.parametrize(
    ("script", "calls", "waits"),
    [
        ([w.error(529), w.stream(w.text("보통 답"))], 2, [0.5]),
        ([w.error(429), w.error(500), w.stream(w.text("보통 답"))], 3, [0.5, 1.0]),
    ],
    ids=["529-then-ok", "429-500-then-ok"],
)
def test_ac18_4_overload_or_rate_limit_then_success_gives_normal_reply(script, calls, waits):
    # Given 모델이 첫 시도에서 과부하나 요청 한도 오류를 냄
    with real_app(script) as r:
        conv = create_conversation(r.client)

        # When 정해진 시간 안에 다시 시도해 성공하면
        resp = send(r.client, conv, "안녕")

        # Then 사용자는 보통 답을 받는다.
        # HTTP 호출 수 = 처음 + 다시 시도(SDK가 스스로 다시 하지 않음)
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == "보통 답"
        assert len(r.wire.requests) == calls
        assert r.sleeps == waits  # spec 4.6: 0.5초, 1.0초


def test_ac18_4_retry_after_longer_than_base_wait_is_used():
    # spec 4.6: retry-after(초)가 기본 기다림보다 길면 그 값
    with real_app([w.error(429, retry_after=2), w.stream(w.text("보통 답"))]) as r:
        conv = create_conversation(r.client)
        assert send(r.client, conv, "안녕").status_code == 201
        assert r.sleeps == [2.0]


def test_ac18_4_connection_error_is_retried():
    # POL-47: 연결 오류도 다시 시도한다
    def broken(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("test connection refused", request=request)

    with real_app([broken, w.stream(w.text("보통 답"))]) as r:
        conv = create_conversation(r.client)
        resp = send(r.client, conv, "안녕")
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == "보통 답"
        assert len(r.wire.requests) == 2


def test_ac18_4_mid_stream_overload_error_is_retried_and_reply_is_second_response():
    # spec 11.2 AC18-4(스트림 중간 오류):
    # 첫 응답이 text_delta 뒤 event: error(overloaded), 둘째 정상
    first = w.stream(w.text("버려질 글자"), w.text("뒤"), error_after=1)
    with real_app([first, w.stream(w.text("다시 받은 답"))]) as r:
        conv = create_conversation(r.client)
        resp = send(r.client, conv, "안녕")
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == "다시 받은 답"
        assert len(r.wire.requests) == 2
        assert (
            "버려질 글자"
            not in r.client.get(f"/v1/conversations/{conv}/messages", headers=h()).text
        )


def test_ac18_4_three_overloads_is_503_and_nothing_saved_then_next_send_works(caplog):
    # Given 2번 다시 해도 실패
    caplog.set_level(logging.INFO)
    with real_app([w.error(529), w.error(529), w.error(529), w.stream(w.text("다음 답"))]) as r:
        conv = create_conversation(r.client)

        resp = send(r.client, conv, "안녕")

        # Then LLM_UNAVAILABLE(503)이고 아무것도 저장하지 않는다
        assert_error(resp, 503, "LLM_UNAVAILABLE")
        assert len(r.wire.requests) == 3
        assert history(r.client, conv) == []
        assert todos(r.client) == []
        assert r.messages(conv) == []

        # 다음 전송은 된다
        assert send(r.client, conv, "다시").status_code == 201

    # spec 4.9: 실패 로그에 예외 메시지·응답 본문을 남기지 않는다
    logs = all_log_text(caplog)
    assert "test body text" not in logs
    failed = [
        r for r in caplog.records if r.name == "app.llm" and "llm call failed" in r.getMessage()
    ]
    assert len(failed) == 3
    assert "status=529" in failed[0].getMessage()
    assert "attempt=1" in failed[0].getMessage()


def test_ac18_4_tool_round_then_failures_rolls_back_prepared_changes():
    # 첫 왕복(add_todo)은 성공, 둘째 왕복이 세 번 과부하 → 503, 할 일·메시지 없음(POL-8, AC18-4)
    script = [add_milk(), w.error(529), w.error(529), w.error(529)]
    with real_app(script) as r:
        conv = create_conversation(r.client)
        assert_error(send(r.client, conv, "우유 사기 할 일 추가해줘"), 503, "LLM_UNAVAILABLE")
        assert len(r.wire.requests) == 4
        assert todos(r.client) == []
        assert history(r.client, conv) == []


def test_ac18_4_non_retryable_error_fails_at_once():
    # spec 4.6: 400 등은 다시 하지 않고 바로 503
    with real_app([w.error(400)]) as r:
        conv = create_conversation(r.client)
        assert_error(send(r.client, conv, "안녕"), 503, "LLM_UNAVAILABLE")
        assert len(r.wire.requests) == 1
        assert r.sleeps == []
        assert history(r.client, conv) == []


def _slow(r_holder: list, seconds: float, response: Callable[[], Any]):
    def step(request: httpx2.Request) -> httpx2.Response:
        r_holder[0].monotonic.advance(seconds)
        return response()

    return step


def test_ac18_4_no_retry_when_wait_would_pass_deadline():
    # Given 첫 시도에 59.8초를 쓰고 529 (남은 0.2초가 0.5초 간격보다 짧음, 마감 60초)
    holder: list = [None]
    script = [_slow(holder, 59.8, lambda: w.error(529)), w.stream(w.text("늦은 답"))]
    with real_app(script) as r:
        holder[0] = r
        conv = create_conversation(r.client)

        resp = send(r.client, conv, "안녕")

        # Then 기다리지 않고 503, HTTP 호출 1번, 저장 없음
        assert_error(resp, 503, "LLM_UNAVAILABLE")
        assert len(r.wire.requests) == 1
        assert r.sleeps == []
        assert history(r.client, conv) == []


def test_ac18_4_no_retry_when_retry_after_would_pass_deadline():
    # 40초를 쓴 뒤 429 retry-after 30초 → 기다리면 마감(60초)을 넘으므로 기다리지 않고 503
    holder: list = [None]
    script = [
        _slow(holder, 40.0, lambda: w.error(429, retry_after=30)),
        w.stream(w.text("늦은 답")),
    ]
    with real_app(script) as r:
        holder[0] = r
        conv = create_conversation(r.client)
        assert_error(send(r.client, conv, "안녕"), 503, "LLM_UNAVAILABLE")
        assert len(r.wire.requests) == 1
        assert r.sleeps == []


# --- AC18-5 거절 (대체 꺼짐) -------------------------------------------------


def _refusal(use: dict[str, Any] | None = None):
    return w.stream(stop_reason="refusal", use=use or w.usage(7, 3))


def test_ac18_5_refusal_saves_fixed_reply_counts_usage_and_drops_prepared_changes():
    # Given 각본 1: add_todo tool_use, 각본 2: stop_reason refusal(빈 내용). 대체 꺼짐
    script = [
        w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"}), use=w.usage(11, 2, 3, 4)),
        _refusal(w.usage(7, 3, 1, 0)),
    ]
    with real_app(script) as r:
        conv = create_conversation(r.client)

        # When 처리하면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")

        # Then 정해진 거절 문장이 비서 답변으로 저장되고
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == REFUSAL_REPLY
        items = history(r.client, conv)
        assert [(m["role"], m["content"]) for m in items] == [
            ("user", "우유 사기 할 일 추가해줘"),
            ("assistant", REFUSAL_REPLY),
        ]
        assert items[1]["ai_generated"] is True  # W-7

        # 도구로 준비한 할 일 변경은 반영되지 않는다
        assert todos(r.client) == []

        # 사용량을 센다 (두 왕복 합, spec 3.1·4.7)
        stored = r.messages(conv)
        assistant = [m for m in stored if role_of(m) == "assistant"]
        assert assistant[0].usage == TokenUsage(18, 5, 4, 4)

        # 활동 기록은 취소됨, 승인 요청 없음 (spec 5.1, W-6)
        with r.container.uow_factory() as uow:
            rows = uow.session.query(ActivityRecordRow).filter_by(user_id="alice").all()
            states = [row.state for row in rows]
            uow.session.expunge_all()
        assert states == ["CANCELLED"]
        assert r.container.approvals.list_pending("alice") == []

        # 대체 꺼짐: beta 헤더와 fallbacks 본문이 없다 (spec 4.5)
        for req, body in zip(r.wire.requests, r.wire.bodies, strict=True):
            assert "anthropic-beta" not in {k.lower() for k in req.headers}
            assert "fallbacks" not in body
            assert "beta=true" not in str(req.url)


def test_ac18_5_refusal_with_tool_use_content_runs_no_tool():
    # spec 4.3: stop_reason을 내용보다 먼저 본다 → 같은 응답의 tool_use는 실행하지 않는다
    script = [w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"}), stop_reason="refusal")]
    with real_app(script) as r:
        conv = create_conversation(r.client)
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == REFUSAL_REPLY
        assert todos(r.client) == []
        assert len(r.wire.requests) == 1


def test_ac18_5_refusal_discards_approval_request_draft():
    # 묻기 도구(delete_todo)로 승인 요청 초안을 만든 뒤 거절 → 승인 요청은 저장되지 않는다(spec 5.1)
    holder: list = [None]

    def delete_step(request: httpx2.Request) -> httpx2.Response:
        return w.stream(w.tool("tu1", "delete_todo", {"todo_id": holder[0]}))

    with real_app([delete_step, _refusal()]) as r:
        with r.container.uow_factory() as uow:
            todo = r.container.todo_service.add(uow, "alice", "보고서", None)
            holder[0] = todo.id
            uow.commit()
        conv = create_conversation(r.client)

        resp = send(r.client, conv, "보고서 지워줘")

        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == REFUSAL_REPLY
        assert r.container.approvals.list_pending("alice") == []
        assert [t["title"] for t in todos(r.client)] == ["보고서"]


def test_ac18_5_refusal_counts_toward_daily_limit():
    # Q-27: 사용자 메시지가 저장되므로 하루 한도에 센다 (한도 2로 줄여 확인)
    settings = base_settings(daily_message_limit=2)
    with real_app([_refusal(), w.stream(w.text("두 번째"))], settings=settings) as r:
        conv = create_conversation(r.client)
        assert send(r.client, conv, "첫째").status_code == 201
        assert send(r.client, conv, "둘째").status_code == 201
        assert_error(send(r.client, conv, "셋째"), 429, "DAILY_LIMIT_EXCEEDED")
        assert len(r.wire.requests) == 2


# --- AC18-6 생각 블록 --------------------------------------------------------


def test_ac18_6_thinking_block_passes_unchanged_and_never_shows(caplog):
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.DEBUG, logger="app")
    # Given 도구를 오가는 답: 각본 1 thinking(서명 sig-1, 내용 생각-표시) + tool_use, 각본 2 text
    script = [
        w.stream(
            w.thinking("생각-표시", "sig-1"), w.tool("tu1", "add_todo", {"title": "우유 사기"})
        ),
        w.stream(w.text("추가했어요.")),
    ]
    with real_app(script) as r:
        conv = create_conversation(r.client)

        # When 모델을 다시 부르면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")
        assert resp.status_code == 201, resp.text

        # Then 앞에서 준 생각 블록이 바뀌지 않고 그대로 넘어간다
        second = r.wire.bodies[1]
        blocks = assistant_blocks(second)
        assert len(blocks) == 1
        assert [b["type"] for b in blocks[0]] == ["thinking", "tool_use"]
        think, use = blocks[0]
        assert think["thinking"] == "생각-표시"
        assert think["signature"] == "sig-1"
        assert use["id"] == "tu1"
        assert use["name"] == "add_todo"
        assert use["input"] == {"title": "우유 사기"}
        # 앞부분(지시문·도구·첫 사용자 메시지)도 그대로 (spec 4.4)
        first = r.wire.bodies[0]
        assert second["system"] == first["system"]
        assert second["tools"] == first["tools"]
        assert second["messages"][0] == first["messages"][0]

        # 화면·API·저장된 메시지·로그 어디에도 생각 내용이 없다
        texts = [resp.text]
        for path in (f"/v1/conversations/{conv}/messages", "/v1/activities", "/v1/todos"):
            texts.append(r.client.get(path, headers=h()).text)
        texts.append(r.client.get("/").text)
        for m in r.messages(conv):
            texts.append(repr(m))
        with r.container.uow_factory() as uow:
            for table in ("messages", "activity_records"):
                rows = uow.session.execute(sql_text(f"SELECT * FROM {table}")).fetchall()  # noqa: S608
                texts.append(repr(rows))
        texts.append(all_log_text(caplog))
        for t in texts:
            assert "생각-표시" not in t
            assert "sig-1" not in t


def test_ac18_6_two_tool_rounds_keep_every_earlier_block_byte_for_byte():
    # "도구를 두 번 오가는 답": 셋째 요청은 둘째 요청의 메시지를 앞부분으로 그대로 담는다
    script = [
        w.stream(
            w.thinking("생각-하나", "sig-1"), w.tool("tu1", "add_todo", {"title": "우유 사기"})
        ),
        w.stream(w.thinking("생각-둘", "sig-2"), w.tool("tu2", "list_todos", {})),
        w.stream(w.text("다 했어요.")),
    ]
    with real_app(script) as r:
        conv = create_conversation(r.client)
        assert send(r.client, conv, "우유 사기 추가하고 목록 보여줘").status_code == 201
        b1, b2, b3 = r.wire.bodies
        assert b3["messages"][: len(b2["messages"])] == b2["messages"]
        assert b2["messages"][: len(b1["messages"])] == b1["messages"]
        assert b3["system"] == b2["system"] == b1["system"]
        assert b3["tools"] == b2["tools"] == b1["tools"]
        blocks = assistant_blocks(b3)
        assert [(b["type"], b.get("signature"), b.get("id")) for bl in blocks for b in bl] == [
            ("thinking", "sig-1", None),
            ("tool_use", None, "tu1"),
            ("thinking", "sig-2", None),
            ("tool_use", None, "tu2"),
        ]


def test_ac18_6_next_user_message_does_not_resend_stored_thinking():
    # spec 4.4: 생각 블록은 저장하지 않으므로 다음 요청에는 없다
    script = [
        w.stream(w.thinking("생각-표시", "sig-1"), w.text("첫 답")),
        w.stream(w.text("둘째 답")),
    ]
    with real_app(script) as r:
        conv = create_conversation(r.client)
        assert send(r.client, conv, "첫째").status_code == 201
        assert send(r.client, conv, "둘째").status_code == 201
        later = r.wire.bodies[1]
        assert "생각-표시" not in str(later["messages"])
        assert "sig-1" not in str(later["messages"])


# --- AC18-7 사용량 -----------------------------------------------------------


def test_ac18_7_real_reply_stores_sum_of_usage_and_logs_numbers_only(caplog):
    caplog.set_level(logging.INFO)
    # Given 실제 모델 답변: 두 왕복, 각 usage 입력 100·출력 20·캐시 읽기 30·쓰기 40
    use = w.usage(100, 20, 30, 40)
    script = [
        w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"}), use=use),
        w.stream(w.text("추가했어요."), use=use),
    ]
    with real_app(script) as r:
        conv = create_conversation(r.client)

        # When 저장되면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")
        assert resp.status_code == 201, resp.text

        # Then 입력·출력·캐시 토큰 수가 함께 저장된다 (두 왕복 합). user 메시지는 없음
        stored = r.messages(conv)
        assert [role_of(m) for m in stored] == ["user", "assistant"]
        assert stored[0].usage is None
        assert stored[1].usage == TokenUsage(200, 40, 60, 80)

        # API에는 사용량을 내지 않는다 (Q-33, W-11)
        for item in [resp.json()["user_message"], resp.json()["assistant_message"]]:
            assert not any("usage" in k or "token" in k for k in item)
        for item in history(r.client, conv):
            assert not any("usage" in k or "token" in k for k in item)

    # 로그에는 본문 없이 수만 남는다
    ok = [
        x.getMessage()
        for x in caplog.records
        if x.name == "app.llm" and "llm call ok" in x.getMessage()
    ]
    assert len(ok) == 2
    for line in ok:
        for part in ("input_tokens=100", "output_tokens=20", "cache_read=30", "cache_write=40"):
            assert part in line, line
    llm_logs = "\n".join(x.getMessage() for x in caplog.records if x.name.startswith("app.llm"))
    for forbidden in (
        "우유",
        "추가했어요",
        "너는 사용자의 할 일을",
        "test-model",
        "할 일 추가해줘",
    ):
        assert forbidden not in llm_logs, forbidden


def test_ac18_7_practice_mode_usage_is_zero(client, fake_llm: FakeLlm, container):
    # Given 연습 모드, When 답변이 저장되면, Then 사용량은 0 (POL-48, SQ-8)
    conv = create_conversation(client)
    fake_llm.queue("연습 답")
    assert send(client, conv, "안녕").status_code == 201
    with container.uow_factory() as uow:
        stored = list(uow.messages.list_all(conv))
    assert [role_of(m) for m in stored] == ["user", "assistant"]
    assert stored[0].usage is None
    assert stored[1].usage == TokenUsage(0, 0, 0, 0)


# --- AC18-8 캐시 표시와 요청 비교 --------------------------------------------


def _assert_cache_shape(body: dict[str, Any]) -> None:
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in body["system"][1]
    assert body["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert all("cache_control" not in t for t in body["tools"][:-1])
    assert "cache_control" not in body
    for m in body["messages"]:
        if isinstance(m["content"], list):
            assert all("cache_control" not in b for b in m["content"])
    for key in NOT_SENT:
        assert key not in body, key


@pytest.mark.parametrize("same_conversation", [True, False], ids=["same-conv", "other-conv"])
def test_ac18_8_prompt_and_tools_identical_with_cache_marks_across_days(same_conversation):
    # Given 같은 대화를 이어가는 요청(그리고 다른 대화), 시계 하루 뒤
    with real_app([w.stream(w.text("첫 답")), w.stream(w.text("둘째 답"))]) as r:
        conv1 = create_conversation(r.client)
        assert send(r.client, conv1, "첫째").status_code == 201
        r.clock.advance(days=1)
        conv2 = conv1 if same_conversation else create_conversation(r.client)

        # When 모델을 부르면
        assert send(r.client, conv2, "둘째").status_code == 201

        # Then 지시문과 도구 목록은 매번 같은 순서·같은 내용으로 캐시 표시와 함께 보내진다
        b1, b2 = r.wire.bodies
        assert json.dumps(b1["tools"], ensure_ascii=False) == json.dumps(
            b2["tools"], ensure_ascii=False
        )
        assert json.dumps(b1["system"][0], ensure_ascii=False) == json.dumps(
            b2["system"][0], ensure_ascii=False
        )
        _assert_cache_shape(b1)
        _assert_cache_shape(b2)

        # 날짜는 system[1]에만 (W-19)
        assert "2026-12-12" in b1["system"][1]["text"]
        assert "2026-12-13" in b2["system"][1]["text"]
        for day in ("2026-12-12", "2026-12-13"):
            assert day not in b1["system"][0]["text"]
            assert day not in json.dumps(b1["tools"], ensure_ascii=False)
