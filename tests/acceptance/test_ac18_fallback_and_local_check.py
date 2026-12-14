"""S18 실제 모델로 답 받기 (KAN-46, F14) 인수 테스트 — PR 1b 범위.

기대값: 기획서 docs/planning/01-requirements.md S18 `AC18-5`(거절)·`AC18-7`(사용량), Q-26,
정책서 POL-47, spec docs/specs/KAN-46/spec.md 4.3(응답 해석), 4.5(서버 쪽 대체·경계 규칙),
4.7(`usage.iterations` 합), 9장(`fallback=` 로그), 11.2 `AC18-5`(대체 켬·답 도중 대체),
11.3(live 테스트 건너뛰기 조건), 11.4(확인 스크립트).

하네스: PR #39 "QA에 넘길 것"과 CLAUDE.md "가짜 어댑터 사용법"의 방법만 쓴다.
- 대체 켬: `wire.llm(refusal_fallback="default")`. 블록 `w.fallback(from_model=, to_model=)`,
  `w.redacted_thinking(data)`. 앱은 PR 1a 인수 테스트의 `real_app`으로 만든다.
- 확인 스크립트: 키 없는 경우는 하위 프로세스로 실행하고, 가짜 응답은 `importlib`로 불러
  `build_app(settings, llm=wire.llm())` + `run_checks(app, out, quiet)`.
- live 테스트: 하위 프로세스 `pytest -m live`. 키·모델을 공백으로 덮어 `.env`에 키가 있어도
  실제 호출을 하지 않는다(spec 4.8 W-17: 공백뿐인 값은 없음).

범위 밖: `AC18-1` 실제 모델·`AC18-8` 캐시 적중(사람 로컬), 스트리밍과 이미 흘려 보낸 글자(PR 2).
"""

from __future__ import annotations

import importlib.util
import io
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeLlm
from app.adapters.outbound.persistence.orm import ActivityRecordRow
from app.domain.models import TokenUsage
from tests import llm_wire as w
from tests.acceptance.helpers import create_conversation, history, send, todos
from tests.acceptance.test_ac18_real_model import (
    REFUSAL_REPLY,
    SECRET,
    assistant_blocks,
    base_settings,
    real_app,
    role_of,
)

REPO = Path(__file__).resolve().parents[2]
FALLBACK_BETA = "server-side-fallback-2026-07-01"  # spec 4.5
FALLBACK_MODEL = "test-fallback"  # 각본 안의 가짜 대체 모델 값
ON = {"refusal_fallback": "default"}


# --- 도우미 -------------------------------------------------------------------


def beta_header(request: Any) -> str | None:
    return request.headers.get("anthropic-beta")


UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def without_ids(body: dict[str, Any]) -> str:
    """도구 결과의 할 일 id(uuid4)만 앱마다 다르므로 지운 JSON 문자열."""
    return UUID.sub("<id>", json.dumps(body, ensure_ascii=False, sort_keys=True))


def strip(block: dict[str, Any]) -> dict[str, Any]:
    return block["start"]


def types_of(blocks: list[dict[str, Any]]) -> list[str]:
    return [b["type"] for b in blocks]


def tool_results(body: dict[str, Any]) -> list[str]:
    ids = []
    for m in body["messages"]:
        if m["role"] == "user" and isinstance(m["content"], list):
            ids += [b["tool_use_id"] for b in m["content"] if b.get("type") == "tool_result"]
    return ids


def llm_ok_lines(caplog) -> list[str]:
    return [
        x.getMessage()
        for x in caplog.records
        if x.name == "app.llm" and "llm call ok" in x.getMessage()
    ]


def activity_states(r) -> list[str]:
    with r.container.uow_factory() as uow:
        rows = uow.session.query(ActivityRecordRow).filter_by(user_id="alice").all()
        states = [row.state for row in rows]
        uow.session.expunge_all()
    return states


def tool_round_script() -> list[Any]:
    return [
        w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"})),
        w.stream(w.text("추가했어요.")),
    ]


# --- AC18-5 대체 켬: 요청 모양 (spec 4.5 표, 11.2) ----------------------------


def test_ac18_5_fallback_on_adds_only_beta_header_and_fallbacks_body():
    # Given 같은 각본(도구 왕복)을 대체 꺼짐·켬 앱에 각각
    with real_app(tool_round_script()) as off:
        conv = create_conversation(off.client)
        assert send(off.client, conv, "우유 사기 할 일 추가해줘").status_code == 201
        off_requests, off_bodies = list(off.wire.requests), off.wire.bodies
    with real_app(tool_round_script(), **ON) as on:
        conv = create_conversation(on.client)

        # When 전송하면
        resp = send(on.client, conv, "우유 사기 할 일 추가해줘")

        assert resp.status_code == 201, resp.text
        assert [t["title"] for t in todos(on.client)] == ["우유 사기"]
        on_requests, on_bodies = list(on.wire.requests), on.wire.bodies

    # Then 켬: 모든 요청에 헤더 anthropic-beta와 본문 fallbacks "default"
    assert len(on_requests) == len(off_requests) == 2
    for req, body in zip(on_requests, on_bodies, strict=True):
        assert beta_header(req) == FALLBACK_BETA
        assert body["fallbacks"] == "default"
    # 꺼짐: 둘 다 없음
    for req, body in zip(off_requests, off_bodies, strict=True):
        assert beta_header(req) is None
        assert "fallbacks" not in body
    # 나머지 칸(모델, 지시문, 도구, 캐시 표시, 메시지, 최대 토큰)과 주소는 꺼짐과 같다
    for on_req, off_req, on_body, off_body in zip(
        on_requests, off_requests, on_bodies, off_bodies, strict=True
    ):
        on_rest = {k: v for k, v in on_body.items() if k != "fallbacks"}
        assert without_ids(on_rest) == without_ids(off_body)
        assert on_req.method == off_req.method == "POST"
        assert on_req.url.path == off_req.url.path == "/v1/messages"
        assert str(on_req.url) == str(off_req.url)


def test_ac18_5_fallback_on_keeps_effort_unchanged():
    # Given 생각 깊이 설정이 있는 서버, 대체 켬
    with real_app([w.stream(w.text("네."))], effort="low", **ON) as r:
        conv = create_conversation(r.client)
        assert send(r.client, conv, "안녕").status_code == 201
        body = r.wire.bodies[0]

    # Then output_config는 꺼짐과 같은 모양, 보내지 않는 칸은 여전히 없다 (spec 4.1·4.5)
    assert body["output_config"] == {"effort": "low"}
    assert body["fallbacks"] == "default"
    for name in ("thinking", "temperature", "top_p", "top_k", "tool_choice"):
        assert name not in body


# --- AC18-5 서버가 대체 모델로 다시 돌린 응답 (spec 4.5 첫 항목, 4.7) -----------


def test_ac18_5_fallback_rerun_answer_is_saved_as_normal_reply_with_iteration_usage(caplog):
    caplog.set_level(logging.INFO)
    # Given 대체 켬. 첫 모델이 거절하고 서버가 대체 모델로 다시 돌려 보통 답이 옴(경계 블록 없음)
    iterations = [
        {
            "type": "message",
            "input_tokens": 100,
            "output_tokens": 0,
            "cache_read_input_tokens": 30,
            "cache_creation_input_tokens": 40,
        },
        {
            "type": "fallback_message",
            "input_tokens": 50,
            "output_tokens": 20,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 10,
        },
    ]
    script = [
        w.stream(
            w.tool("tu1", "add_todo", {"title": "우유 사기"}),
            use=w.usage(50, 20, 0, 10, iterations=iterations),
        ),
        w.stream(w.text("추가했어요."), use=w.usage(7, 3, 1, 0)),
    ]
    with real_app(script, **ON) as r:
        conv = create_conversation(r.client)

        # When 처리하면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")

        # Then 거절 문장이 아니라 보통 답으로 해석되고 도구도 실행된다
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == "추가했어요."
        assert [t["title"] for t in todos(r.client)] == ["우유 사기"]
        assert activity_states(r) != ["CANCELLED"]

        # 사용량: 대체 호출은 iterations 네 칸 합(최상위 usage가 아님), 그 뒤 왕복과 더함
        assistant = [m for m in r.messages(conv) if role_of(m) == "assistant"]
        assert assistant[0].usage == TokenUsage(157, 23, 31, 50)

    # 로그는 대체 호출만 fallback=true, 수만 남는다 (spec 9장)
    ok = llm_ok_lines(caplog)
    assert len(ok) == 2
    assert "fallback=true" in ok[0], ok[0]
    assert "input_tokens=150" in ok[0] and "cache_write=50" in ok[0], ok[0]
    assert "fallback=false" in ok[1], ok[1]


# --- AC18-5 답 도중 대체: 경계 규칙 (spec 4.5 둘째 항목, W-9, 11.2) --------------


def test_ac18_5_mid_answer_fallback_runs_only_tools_after_boundary_and_resends_kept_blocks(
    caplog,
):
    caplog.set_level(logging.INFO)
    # Given 대체 켬. 각본 내용 text, thinking, tool_use(앞), fallback, text, tool_use(뒤) 순
    lead = w.text("확인해 볼게요. ")
    boundary = w.fallback(to_model=FALLBACK_MODEL)
    after_text = w.text("우유 사기를 추가할게요.")
    after_tool = w.tool("tu-after", "add_todo", {"title": "우유 사기"})
    script = [
        w.stream(
            lead,
            w.thinking("앞-생각-내용", "sig-before"),
            w.tool("tu-before", "add_todo", {"title": "경계 앞 할 일"}),
            boundary,
            after_text,
            after_tool,
        ),
        w.stream(w.text("추가했어요.")),
    ]
    with real_app(script, **ON) as r:
        conv = create_conversation(r.client)

        # When 해석하면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")
        assert resp.status_code == 201, resp.text

        # Then 도구 호출은 fallback 뒤 것만 실행된다
        assert [t["title"] for t in todos(r.client)] == ["우유 사기"]
        assert len(activity_states(r)) == 1  # 경계 앞 도구 호출은 시도도 기록되지 않음
        assert resp.json()["assistant_message"]["content"] == "추가했어요."

        # 다음 왕복 요청: 경계 앞 thinking·tool_use 없음, fallback 블록 그대로,
        # 앞쪽 text와 뒤 블록은 남음
        assert len(r.wire.bodies) == 2
        second = r.wire.bodies[1]
        blocks = assistant_blocks(second)
        assert len(blocks) == 1
        kept = blocks[0]
        assert types_of(kept) == ["text", "fallback", "text", "tool_use"]
        assert kept[0]["text"] == "확인해 볼게요. "
        assert kept[1] == strip(boundary)
        assert kept[2]["text"] == "우유 사기를 추가할게요."
        assert (kept[3]["id"], kept[3]["name"], kept[3]["input"]) == (
            "tu-after",
            "add_todo",
            {"title": "우유 사기"},
        )
        assert tool_results(second) == ["tu-after"]
        raw = str(second)
        for gone in ("앞-생각-내용", "sig-before", "tu-before", "경계 앞 할 일"):
            assert gone not in raw, gone
        # 대체 켬은 다음 왕복에도 그대로
        assert second["fallbacks"] == "default"
        assert beta_header(r.wire.requests[1]) == FALLBACK_BETA

        # 대체 모델 이름은 응답·목록·화면 어디에도 없다 (AC18-3)
        page = r.client.get("/")
        for text in (resp.text, str(history(r.client, conv)), str(todos(r.client)), page.text):
            assert FALLBACK_MODEL not in text
            assert w.TEST_MODEL not in text

    # 로그에 fallback=true, 모델 이름·생각 없음 (spec 9장)
    ok = llm_ok_lines(caplog)
    assert "fallback=true" in ok[0], ok[0]
    logs = "\n".join(x.getMessage() for x in caplog.records)
    for forbidden in (FALLBACK_MODEL, "앞-생각-내용", "sig-before"):
        assert forbidden not in logs, forbidden


def test_ac18_5_mid_answer_fallback_reply_joins_text_before_and_after_boundary():
    # Given 대체 켬. 내용 text, thinking, fallback, text (도구 없음, end_turn)
    script = [
        w.stream(
            w.text("우유 사기를 "),
            w.thinking("앞-생각", "sig-x"),
            w.fallback(to_model=FALLBACK_MODEL),
            w.text("기억해 둘게요."),
        )
    ]
    with real_app(script, **ON) as r:
        conv = create_conversation(r.client)

        # When 해석하면
        resp = send(r.client, conv, "우유 사기 기억해줘")

        # Then 답 글자는 경계 앞뒤 text를 이어 붙인 것 (W-9), 저장된 답도 같다
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == "우유 사기를 기억해 둘게요."
        assert [m["content"] for m in history(r.client, conv)] == [
            "우유 사기 기억해줘",
            "우유 사기를 기억해 둘게요.",
        ]
        assert "앞-생각" not in resp.text


def test_ac18_5_only_last_boundary_counts_and_redacted_thinking_before_it_is_dropped():
    # Given 대체 켬. 경계가 둘: 마지막 fallback 앞의 redacted_thinking·thinking·tool_use는 모두 버림
    first_boundary = w.fallback(to_model="test-fallback-1")
    last_boundary = w.fallback(from_model="test-fallback-1", to_model="test-fallback-2")
    script = [
        w.stream(
            w.text("잠시만요. "),
            w.redacted_thinking("R-before"),
            w.tool("tu-a", "add_todo", {"title": "첫 할 일"}),
            first_boundary,
            w.thinking("중간-생각", "sig-mid"),
            w.tool("tu-b", "add_todo", {"title": "중간 할 일"}),
            last_boundary,
            w.redacted_thinking("R-after"),
            w.tool("tu-c", "add_todo", {"title": "우유 사기"}),
        ),
        w.stream(w.text("추가했어요.")),
    ]
    with real_app(script, **ON) as r:
        conv = create_conversation(r.client)

        # When 해석하면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")
        assert resp.status_code == 201, resp.text

        # Then 마지막 경계 뒤 도구만 실행된다
        assert [t["title"] for t in todos(r.client)] == ["우유 사기"]
        assert len(activity_states(r)) == 1

        # 다음 왕복: 마지막 경계 앞의 생각·암호화 생각·도구 호출은 빠지고,
        # 그 밖의 블록은 순서대로 남는다
        second = r.wire.bodies[1]
        kept = assistant_blocks(second)[0]
        assert types_of(kept) == ["text", "fallback", "fallback", "redacted_thinking", "tool_use"]
        assert kept[1] == strip(first_boundary)
        assert kept[2] == strip(last_boundary)
        assert kept[3] == {"type": "redacted_thinking", "data": "R-after"}
        assert kept[4]["id"] == "tu-c"
        assert tool_results(second) == ["tu-c"]
        raw = str(second)
        for gone in ("R-before", "tu-a", "첫 할 일", "중간-생각", "sig-mid", "tu-b", "중간 할 일"):
            assert gone not in raw, gone


def test_ac18_5_fallback_answer_without_boundary_is_plain_answer():
    # Given 대체 켬, 경계 블록 없는 보통 답(thinking + text)
    script = [w.stream(w.thinking("생각", "sig-1"), w.text("안녕하세요."))]
    with real_app(script, **ON) as r:
        conv = create_conversation(r.client)

        # When 해석하면
        resp = send(r.client, conv, "안녕")

        # Then 꺼짐과 같은 보통 답
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == "안녕하세요."


def test_ac18_5_next_user_message_does_not_resend_fallback_blocks():
    # Given 대체 켬. 첫 턴이 답 도중 대체 (spec 4.4: 다음 요청부터는 DB의 글자 답변만)
    script = [
        w.stream(
            w.text("앞 "),
            w.thinking("앞-생각", "sig-old"),
            w.fallback(to_model=FALLBACK_MODEL),
            w.text("뒤"),
        ),
        w.stream(w.text("두 번째 답")),
    ]
    with real_app(script, **ON) as r:
        conv = create_conversation(r.client)
        assert send(r.client, conv, "첫 질문").status_code == 201

        # When 같은 대화에 다음 사용자 메시지
        assert send(r.client, conv, "둘째 질문").status_code == 201

        # Then 다음 요청에는 앞 턴의 fallback 블록·생각이 없다
        second = r.wire.bodies[1]
        raw = str(second["messages"])
        for gone in ("fallback", FALLBACK_MODEL, "앞-생각", "sig-old"):
            assert gone not in raw, gone


# --- AC18-5 대체 모델도 거절 (spec 4.5, 5.1) -----------------------------------


@pytest.mark.parametrize("mid_answer", [False, True], ids=["rerun-refused", "mid-answer-refused"])
def test_ac18_5_fallback_model_refusal_is_still_refusal(mid_answer):
    # Given 대체 켬. 첫 왕복 add_todo 준비, 둘째 응답에서 대체 모델도 거절(stop_reason refusal)
    iterations = [
        {
            "type": "message",
            "input_tokens": 9,
            "output_tokens": 0,
            "cache_read_input_tokens": 2,
            "cache_creation_input_tokens": 1,
        },
        {
            "type": "fallback_message",
            "input_tokens": 9,
            "output_tokens": 4,
            "cache_read_input_tokens": 2,
            "cache_creation_input_tokens": 0,
        },
    ]
    blocks = (w.text("부분 답"), w.fallback(to_model=FALLBACK_MODEL)) if mid_answer else ()
    script = [
        w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"}), use=w.usage(11, 2, 3, 4)),
        w.stream(
            *blocks,
            stop_reason="refusal",
            use=w.usage(9, 4, 2, 0, iterations=iterations),
        ),
    ]
    with real_app(script, **ON) as r:
        conv = create_conversation(r.client)

        # When 처리하면
        resp = send(r.client, conv, "우유 사기 할 일 추가해줘")

        # Then 정해진 거절 문장이 비서 답변으로 저장되고 (부분 답 글자가 아님)
        assert resp.status_code == 201, resp.text
        assert resp.json()["assistant_message"]["content"] == REFUSAL_REPLY
        items = history(r.client, conv)
        assert [(m["role"], m["content"]) for m in items] == [
            ("user", "우유 사기 할 일 추가해줘"),
            ("assistant", REFUSAL_REPLY),
        ]
        # 도구로 준비한 할 일 변경은 반영되지 않는다
        assert todos(r.client) == []
        assert activity_states(r) == ["CANCELLED"]
        assert r.container.approvals.list_pending("alice") == []
        # 사용량을 센다: 첫 왕복 + 거절 응답의 iterations 합
        assistant = [m for m in r.messages(conv) if role_of(m) == "assistant"]
        assert assistant[0].usage == TokenUsage(29, 6, 7, 5)


# --- 확인 스크립트 (spec 11.4) --------------------------------------------------


def _clean_env(**extra: str) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"ANTHROPIC_API_KEY", "ASSISTANT_LLM_MODEL", "LLM_PROVIDER"}
        and not k.startswith("LLM_")
    }
    env["PYTHONPATH"] = str(REPO)
    env.update(extra)
    return env


def _run_check_script(tmp_path: Path, **env: str) -> subprocess.CompletedProcess:
    # 빈 임시 폴더를 cwd로: 사람의 .env를 읽지 않는다
    return subprocess.run(
        [sys.executable, str(REPO / "scripts" / "check_llm.py")],
        cwd=tmp_path,
        env=_clean_env(**env),
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_ac18_1_check_script_without_key_and_model_names_both_and_exits_1(tmp_path):
    proc = _run_check_script(tmp_path)
    output = proc.stdout + proc.stderr
    assert proc.returncode == 1, output
    assert "ANTHROPIC_API_KEY" in output
    assert "ASSISTANT_LLM_MODEL" in output
    assert "Traceback" not in output


def test_ac18_1_check_script_names_only_missing_model_and_hides_key_value(tmp_path):
    proc = _run_check_script(tmp_path, ANTHROPIC_API_KEY=SECRET)
    output = proc.stdout + proc.stderr
    assert proc.returncode == 1, output
    assert "ASSISTANT_LLM_MODEL" in output
    assert "ANTHROPIC_API_KEY" not in output  # 빠진 변수 이름만
    assert SECRET not in output
    assert "Traceback" not in output


def test_ac18_1_check_script_names_only_missing_key_and_hides_model_value(tmp_path):
    model_value = "secret-model-id-123"
    proc = _run_check_script(tmp_path, ASSISTANT_LLM_MODEL=model_value)
    output = proc.stdout + proc.stderr
    assert proc.returncode == 1, output
    assert "ANTHROPIC_API_KEY" in output
    assert "ASSISTANT_LLM_MODEL" not in output
    assert model_value not in output
    assert "Traceback" not in output


def test_ac18_1_check_script_treats_blank_values_as_missing(tmp_path):
    proc = _run_check_script(tmp_path, ANTHROPIC_API_KEY="   ", ASSISTANT_LLM_MODEL=" ")
    output = proc.stdout + proc.stderr
    assert proc.returncode == 1, output
    assert "ANTHROPIC_API_KEY" in output and "ASSISTANT_LLM_MODEL" in output
    assert "Traceback" not in output


def _check_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_llm_qa", REPO / "scripts" / "check_llm.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_checks(wire_or_llm: Any, quiet: bool = False) -> tuple[int, str]:
    module = _check_module()
    llm = wire_or_llm.llm() if isinstance(wire_or_llm, w.Wire) else wire_or_llm
    app = module.build_app(base_settings(), llm=llm)
    out = io.StringIO()
    try:
        code = module.run_checks(app, out, quiet)
    finally:
        app.state.container.engine.dispose()
    return code, out.getvalue()


def _check_script_responses(second_cache_read: int) -> list[Any]:
    return [
        w.stream(w.tool("tu1", "add_todo", {"title": "우유 사기"}), use=w.usage(400, 30, 0, 300)),
        w.stream(w.text("우유 사기를 추가했어요."), use=w.usage(410, 12, 0, 0)),
        w.stream(
            w.text("할 일은 우유 사기 하나예요."), use=w.usage(1234, 56, second_cache_read, 0)
        ),
        # (3) 스트림 전송 (KAN-50 spec 11.4, PR 2b에서 준비만 더함)
        w.stream(w.text("우유 사기만 남았어요."), use=w.usage(1300, 9, 789, 0)),
    ]


def test_ac18_8_check_script_with_wire_mock_reports_steps_usage_and_cache_hit():
    # Given 가짜 응답: 첫 요청 add_todo → 답, 둘째 요청 답(cache_read 789)
    wire = w.Wire(_check_script_responses(789))

    # When 확인을 돌리면
    code, output = _run_checks(wire)

    # Then 모두 성공(0), 줄마다 stop_reason과 사용량, 캐시 적중 표시. 키·모델 이름은 찍지 않는다
    assert code == 0, output
    assert len(wire.bodies) == 4
    assert "tool_use" in output and "end_turn" in output
    for number in ("1234", "56", "789"):
        assert number in output, number
    assert "캐시 적중" in output
    assert w.TEST_MODEL not in output
    assert w.TEST_KEY not in output
    # 답 글자는 자기 터미널이라 찍어도 된다
    assert "할 일은 우유 사기 하나예요." in output


def test_ac18_1_check_script_quiet_hides_reply_text():
    code, output = _run_checks(w.Wire(_check_script_responses(789)), quiet=True)
    assert code == 0, output
    assert "할 일은 우유 사기 하나예요." not in output
    assert "우유 사기를 추가했어요." not in output


def test_ac18_8_check_script_cache_miss_is_not_failure():
    # SQ-3: 둘째 요청 cache_read 0이면 "캐시 안 맞음", 실패가 아니다
    code, output = _run_checks(w.Wire(_check_script_responses(0)))
    assert code == 0, output
    assert "캐시 안 맞음" in output
    assert "캐시 적중" not in output


def test_ac18_1_check_script_fails_when_first_request_adds_no_todo():
    # AC18-1 흐름: 첫 요청 뒤 "우유" 할 일이 없으면 실패
    wire = w.Wire([w.stream(w.text("알겠어요.")), w.stream(w.text("네."))])
    code, output = _run_checks(wire)
    assert code == 1, output


def test_ac18_1_check_script_fails_and_shows_code_when_model_unavailable():
    wire = w.Wire([w.error(529) for _ in range(6)])
    code, output = _run_checks(wire)
    assert code == 1, output
    assert "LLM_UNAVAILABLE" in output or "503" in output


def test_ac18_1_check_script_fails_in_practice_mode():
    # /health가 practice이면 실패 (가짜 LLM으로 만든 앱)
    code, output = _run_checks(FakeLlm())
    assert code == 1, output


# --- live 테스트 건너뛰기 (spec 11.3, 10장 키 없는 CI) ----------------------------


def test_ac18_1_live_tests_skip_cleanly_without_key_and_model(tmp_path):
    # 키·모델을 공백으로 덮는다: .env에 키가 있어도 실제 호출 없음 (W-17)
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-c",
            str(REPO / "pyproject.toml"),
            "--rootdir",
            str(REPO),
            "-p",
            "no:cacheprovider",
            "-m",
            "live",
            "-rs",
            "-q",
            str(REPO / "tests"),
        ],
        cwd=tmp_path,
        env=_clean_env(ANTHROPIC_API_KEY=" ", ASSISTANT_LLM_MODEL=" "),
        capture_output=True,
        text=True,
        timeout=300,
    )
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output
    summary = output.strip().splitlines()[-1]
    # 실제 호출 없이 모두 건너뜀: 요약 줄이 "N skipped, M deselected"뿐
    assert re.fullmatch(r"\d+ skipped, \d+ deselected in [\d.]+s", summary), summary
    skip_lines = [line for line in output.splitlines() if line.startswith("SKIPPED")]
    assert skip_lines, output
    for line in skip_lines:
        assert "ANTHROPIC_API_KEY" in line and "ASSISTANT_LLM_MODEL" in line, line
