"""LLM 설정과 시작 검사 (KAN-46 spec 4.8, 8장, AC18-2). 키 값이 오류 문장에 나오지 않는다."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.adapters.outbound.llm.anthropic_llm import LlmConfigError
from app.config import Settings
from app.container import build_llm
from app.main import create_app

SECRET = "sk-test-secret"


def test_defaults_follow_q24():
    s = Settings(_env_file=None)
    assert s.llm_timeout_seconds == 60
    assert s.send_lease_seconds == 90
    assert s.llm_max_tokens == 4096
    assert s.llm_effort is None
    assert s.llm_refusal_fallback is None


@pytest.mark.parametrize("value", ["low", "medium", "high", "xhigh", "max"])
def test_effort_accepts_five_values(value):
    assert Settings(_env_file=None, llm_effort=value).llm_effort == value


@pytest.mark.parametrize("value", ["", "  "])
def test_blank_effort_and_fallback_mean_none(value):
    s = Settings(_env_file=None, llm_effort=value, llm_refusal_fallback=value)
    assert s.llm_effort is None
    assert s.llm_refusal_fallback is None


def test_fallback_accepts_default_only():
    assert Settings(_env_file=None, llm_refusal_fallback="default").llm_refusal_fallback == (
        "default"
    )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_refusal_fallback="some-model")


def test_bad_effort_error_has_field_name_but_no_secret():
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, llm_effort="huge", anthropic_api_key=SECRET)
    assert "llm_effort" in str(exc.value)
    assert SECRET not in str(exc.value)


def test_lease_check_error_has_no_secret():
    # hide_input_in_errors: 모델 검사 실패 문장에 입력 dict(키 값 포함)가 찍히지 않는다
    with pytest.raises(ValidationError) as exc:
        Settings(
            _env_file=None,
            llm_timeout_seconds=30,
            send_lease_seconds=10,
            anthropic_api_key=SECRET,
        )
    assert "SEND_LEASE_SECONDS" in str(exc.value)
    assert SECRET not in str(exc.value)


def test_max_tokens_must_be_positive():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_max_tokens=0)


@pytest.mark.parametrize(
    ("model", "key", "expected"),
    [
        (None, SECRET, "ASSISTANT_LLM_MODEL"),
        ("test-model", None, "ANTHROPIC_API_KEY"),
        (None, None, "ASSISTANT_LLM_MODEL, ANTHROPIC_API_KEY"),
        ("   ", SECRET, "ASSISTANT_LLM_MODEL"),  # W-17: 공백뿐인 값도 없음
        ("test-model", "  ", "ANTHROPIC_API_KEY"),
    ],
)
def test_build_llm_names_only_missing_variables(model, key, expected):
    settings = Settings(
        _env_file=None,
        llm_provider="anthropic",
        assistant_llm_model=model,
        anthropic_api_key=key,
    )
    with pytest.raises(LlmConfigError) as exc:
        build_llm(settings)
    message = str(exc.value)
    assert message.endswith(f": {expected}")
    assert SECRET not in message


def test_create_app_stops_on_missing_model():
    settings = Settings(
        _env_file=None, database_url="sqlite://", llm_provider="anthropic", anthropic_api_key=SECRET
    )
    with pytest.raises(LlmConfigError) as exc:
        create_app(settings)
    assert "ASSISTANT_LLM_MODEL" in str(exc.value)
    assert SECRET not in str(exc.value)


def test_fake_provider_ignores_new_variables():
    settings = Settings(_env_file=None, llm_effort="high", llm_refusal_fallback="default")
    assert type(build_llm(settings)).__name__ == "FakeLlm"
