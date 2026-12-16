"""확인 스크립트와 live 건너뛰기 조건 (KAN-46 spec 11.4). 키 없이 MockTransport로 돈다.

`scripts/check_llm.py`는 패키지가 아니라 경로로 불러온다.
"""

from __future__ import annotations

import importlib.util
import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import Settings
from tests import llm_wire as w
from tests.unit.test_anthropic_live import live_settings

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check_llm.py"
SECRET = "sk-test-secret"


@pytest.fixture(scope="module")
def check_llm():
    spec = importlib.util.spec_from_file_location("check_llm", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def no_env(monkeypatch, tmp_path):
    """`.env`가 없는 빈 폴더, LLM 환경 변수 없음 (클라우드와 같은 조건)."""
    monkeypatch.chdir(tmp_path)
    for name in ("ANTHROPIC_API_KEY", "ASSISTANT_LLM_MODEL", "LLM_PROVIDER", "DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)


def settings() -> Settings:
    return Settings(
        _env_file=None,
        llm_provider="anthropic",
        database_url="sqlite://",
        assistant_llm_model=w.TEST_MODEL,
        anthropic_api_key=w.TEST_KEY,
    )


def run(check_llm, wire: w.Wire, quiet: bool = False) -> tuple[int, str]:
    app = check_llm.build_app(settings(), llm=wire.llm())
    out = io.StringIO()
    try:
        code = check_llm.run_checks(app, out, quiet=quiet)
    finally:
        app.state.container.engine.dispose()
    return code, out.getvalue()


def happy_wire(second_cache_read: int) -> w.Wire:
    add = w.tool("tu1", "add_todo", {"title": "우유 사기"})
    return w.Wire(
        [
            w.stream(add, use=w.usage(100, 20, 0, 40)),
            w.stream(w.text("우유 사기를 추가했어요"), use=w.usage(110, 10, 40, 0)),
            w.stream(w.text("할 일은 우유 사기"), use=w.usage(120, 8, second_cache_read, 0)),
            w.stream(w.text("우유 사기 하나예요"), use=w.usage(130, 6, 40, 0)),
        ]
    )


def test_two_requests_print_stop_reason_and_usage_and_cache_hit(check_llm):
    code, text = run(check_llm, happy_wire(second_cache_read=40))
    assert code == 0
    lines = text.splitlines()
    assert lines[0] == "[0] 모드: real"
    assert lines[1] == (
        "[1] 할 일 추가: 성공 stop_reason=tool_use,end_turn input_tokens=210 output_tokens=30 "
        "cache_read=40 cache_write=40 llm_calls=2"
    )
    assert lines[2] == "    답: 우유 사기를 추가했어요"
    assert lines[3].startswith("    할 일 확인: 성공")
    assert lines[4].startswith("[2] 같은 대화 두 번째: 성공 stop_reason=end_turn input_tokens=120")
    assert lines[6] == (
        "[3] 스트림 전송: 성공 stop_reason=end_turn input_tokens=130 output_tokens=6 "
        "cache_read=40 cache_write=0 llm_calls=1"
    )
    assert lines[7] == "    이벤트: status:thinking status:answering text×1 done"
    assert lines[8] == "    답: 우유 사기 하나예요"
    assert "캐시: 캐시 적중 (둘째 요청 cache_read=40)" in lines
    assert lines[-1] == "결과: 모두 성공"
    assert w.TEST_MODEL not in text and w.TEST_KEY not in text


def test_quiet_hides_answers_and_cache_miss_is_not_a_failure(check_llm):
    code, text = run(check_llm, happy_wire(second_cache_read=0), quiet=True)
    assert code == 0
    assert "답:" not in text and "우유 사기를 추가했어요" not in text
    assert "우유 사기 하나예요" not in text and "[3] 스트림 전송: 성공" in text
    assert "캐시: 캐시 안 맞음 (SQ-3 참고)" in text


def test_failed_request_prints_code_and_exits_1(check_llm):
    wire = w.Wire([w.error(400), w.stream(w.text("두 번째 답")), w.stream(w.text("셋째"))])
    code, text = run(check_llm, wire)
    assert code == 1
    assert "[1] 할 일 추가: 실패 503 LLM_UNAVAILABLE" in text
    assert "[2] 같은 대화 두 번째: 성공" in text
    assert "test body text" not in text
    assert text.splitlines()[-1] == "결과: 실패 있음"


def test_missing_todo_is_a_failure(check_llm):
    wire = w.Wire(
        [w.stream(w.text("무엇을 추가할까요?")), w.stream(w.text("없어요")), w.stream(w.text("셋"))]
    )
    code, text = run(check_llm, wire)
    assert code == 1
    assert "할 일 확인: 실패" in text


def test_stream_error_event_is_a_failure_with_its_code(check_llm):
    # 스트림 도중 LLM 실패: 200으로 열리고 마지막 이벤트가 error
    wire = w.Wire([*happy_wire(40).script[:3], w.error(400)])
    code, text = run(check_llm, wire)
    assert code == 1
    assert "[3] 스트림 전송: 실패 error LLM_UNAVAILABLE" in text
    assert "    이벤트: status:thinking error" in text
    assert text.splitlines()[-1] == "결과: 실패 있음"


def test_order_problem_names_the_broken_rule(check_llm):
    thinking = ("status", {"seq": 1, "phase": "thinking"})
    done = ("done", {"seq": 2})
    assert check_llm.order_problem([thinking, done]) is None
    assert check_llm.order_problem([done]) == "첫 이벤트가 status thinking이 아님"
    assert check_llm.order_problem([thinking, ("done", {"seq": 3})]) == (
        "seq가 1부터 빈틈없이 늘지 않음"
    )
    text = ("text", {"seq": 2, "delta": "a"})
    assert check_llm.order_problem([thinking, text, ("done", {"seq": 3})]) == "answering 없이 text"
    early = [thinking, ("done", {"seq": 2}), ("status", {"seq": 3, "phase": "thinking"})]
    assert check_llm.order_problem(early) == "끝 이벤트가 마지막 하나가 아님"
    assert check_llm.read_events(["event: done", 'data: {"seq":1}', "", ": keepalive", ""]) == [
        ("done", {"seq": 1})
    ]


def test_practice_mode_is_a_failure(check_llm):
    app = check_llm.build_app(Settings(_env_file=None, database_url="sqlite://"))
    out = io.StringIO()
    try:
        assert check_llm.run_checks(app, out) == 1
    finally:
        app.state.container.engine.dispose()
    assert "[0] 모드: practice" in out.getvalue()


def test_default_app_turns_reminder_job_off(check_llm, no_env, monkeypatch):
    """확인 스크립트의 앱은 메모리 SQLite(연결 하나)라 확인 작업 스레드가 같은 연결로 트랜잭션을
    열면 요청이 500이 된다. `.env`가 간격 15초여도 끈다 (KAN-47 spec 6.5, Review R-1)."""
    import threading

    from fastapi.testclient import TestClient

    monkeypatch.setenv("REMINDER_CHECK_INTERVAL_SECONDS", "15")
    monkeypatch.setenv("ANTHROPIC_API_KEY", w.TEST_KEY)
    monkeypatch.setenv("ASSISTANT_LLM_MODEL", w.TEST_MODEL)
    app = check_llm.build_app()
    try:
        assert app.state.container.settings.reminder_check_interval_seconds == 0
        with TestClient(app):
            assert not [t for t in threading.enumerate() if t.name == "reminder-job"]
    finally:
        app.state.container.engine.dispose()


def test_default_app_turns_call_job_off(check_llm, no_env, monkeypatch):
    """통화 작업(KAN-56 spec 6.3)도 같은 까닭으로 끈다. `.env`가 1초여도 끈다 (Review 10a R-1)."""
    import threading

    from fastapi.testclient import TestClient

    monkeypatch.setenv("CALL_TICK_SECONDS", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", w.TEST_KEY)
    monkeypatch.setenv("ASSISTANT_LLM_MODEL", w.TEST_MODEL)
    app = check_llm.build_app()
    try:
        assert app.state.container.settings.call_tick_seconds == 0
        with TestClient(app):
            assert not [t for t in threading.enumerate() if t.name == "call-job"]
    finally:
        app.state.container.engine.dispose()


def test_main_without_key_names_missing_variables_only(check_llm, no_env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    out = io.StringIO()
    assert check_llm.main([], out=out) == 1
    text = out.getvalue()
    assert text.startswith("설정 오류: ")
    assert "ASSISTANT_LLM_MODEL" in text and SECRET not in text


def test_live_tests_skip_with_reason_when_key_and_model_absent(no_env):
    settings, reason = live_settings()
    assert settings is None
    assert reason.endswith("ANTHROPIC_API_KEY, ASSISTANT_LLM_MODEL")


def test_live_tests_skip_when_only_blank_values(no_env, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    monkeypatch.setenv("ASSISTANT_LLM_MODEL", "   ")
    settings, reason = live_settings()
    assert settings is None
    assert reason.endswith(": ASSISTANT_LLM_MODEL") and SECRET not in reason


def test_live_settings_read_dotenv_file(no_env, tmp_path):
    # spec 11.3: 건너뛰기 조건은 os.getenv가 아니라 Settings()(.env를 읽음)로 본다
    (tmp_path / ".env").write_text(
        f"ANTHROPIC_API_KEY={SECRET}\nASSISTANT_LLM_MODEL={w.TEST_MODEL}\nLLM_PROVIDER=fake\n"
    )
    settings, reason = live_settings()
    assert reason == ""
    assert settings.llm_provider == "anthropic" and settings.database_url == "sqlite://"
    assert settings.assistant_llm_model == w.TEST_MODEL


def test_live_settings_invalid_dotenv_skips_without_values(no_env, tmp_path):
    (tmp_path / ".env").write_text(f"ANTHROPIC_API_KEY={SECRET}\nLLM_EFFORT=huge\n")
    settings, reason = live_settings()
    assert settings is None
    assert "1개 칸 오류" in reason and SECRET not in reason


def _collect_live_file(tmp_path: Path, *marker: str) -> list[str]:
    """키·모델이 있는 환경에서 live 파일을 모으기만 한다(실행하지 않으므로 API 호출 없음)."""
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    env.update(ANTHROPIC_API_KEY=SECRET, ASSISTANT_LLM_MODEL=w.TEST_MODEL, PYTHONPATH=str(REPO))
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
            "--collect-only",
            "-q",
            *marker,
            str(REPO / "tests" / "unit" / "test_anthropic_live.py"),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode in (0, 5), proc.stdout + proc.stderr  # 5: 모은 테스트 없음
    return [line for line in proc.stdout.splitlines() if "::test_live_" in line]


def test_default_run_never_selects_live_tests_even_with_key(tmp_path):
    # 리뷰 R-3, spec 12장: 키가 있어도 그냥 `uv run pytest`는 유료 live 테스트를 고르지 않는다
    assert _collect_live_file(tmp_path) == []


def test_marker_live_still_selects_live_tests(tmp_path):
    # spec 11.4: `uv run pytest -m live`로만 돈다
    selected = _collect_live_file(tmp_path, "-m", "live")
    assert [line.rsplit("::", 1)[1] for line in selected] == [
        "test_live_round_trip",
        "test_live_tool_round_trip",
        "test_live_stream_events",
    ]
