"""환경 변수 설정 (spec 9장, KAN-46 spec 8장). 키 값은 코드와 repo에 두지 않는다."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # 설정 오류 문장에 입력값(키 포함)을 넣지 않는다 (KAN-46 spec 4.8, AC18-2)
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    llm_provider: Literal["fake", "anthropic"] = "fake"
    assistant_llm_model: str | None = None
    anthropic_api_key: str | None = Field(default=None, repr=False)
    # 요청 하나의 전체 마감 (POL-8 보완, Q-24)
    llm_timeout_seconds: float = 60.0
    llm_max_tokens: int = Field(default=4096, ge=1)
    # 생각 깊이 (Q-25). 없으면 모델 기본값. 다른 값이면 시작하지 않는다
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    # 서버 쪽 대체 (Q-26, SQ-2). "default"만 받는다
    llm_refusal_fallback: Literal["default"] | None = None
    daily_message_limit: int = 100
    database_url: str = "sqlite:///./data/app.db"
    log_level: str = "INFO"
    # 경로 접두사 뒤에서 서비스할 때 (예: ALB가 /assistant/* 를 그대로 넘김). 비우면 루트.
    root_path: str = ""
    # 사용자별 전송 표시 만료 (KAN-23 spec 4.2, POL-39). LLM 마감보다 길어야 한다.
    send_lease_seconds: float = 90.0
    # 목록 도구 결과 상한 (KAN-23 spec 5.1, DH-7)
    tool_result_cap: int = Field(default=50, ge=1)
    # 도구 활동 기록 보관 일수 (KAN-23 spec 5.3, DH-5)
    activity_retention_days: int = Field(default=90, ge=1)
    # 승인 요청 만료 시간과 사용자별 대기 상한 (KAN-36 spec 9장, POL-43)
    approval_ttl_hours: int = Field(default=24, ge=1)
    approval_pending_max: int = Field(default=20, ge=1)
    # 사용자별 보내기 전 알림 상한 (KAN-47 spec 11장, POL-50)
    reminder_pending_max: int = Field(default=50, ge=1)
    # 리마인더 확인 간격. 0이면 확인 작업을 시작하지 않는다(테스트) (KAN-47 spec 11장, DS-4)
    reminder_check_interval_seconds: float = Field(default=15, ge=0)
    # 통화 스위치, 기본 꺼짐 (KAN-56 spec 12장, POL-64)
    calling_enabled: bool = False
    # 통화 작업 간격. 0이면 돌지 않는다(30일 지우기도 멈추므로 운영에서는 0으로 두지 않음)
    call_tick_seconds: float = Field(default=1, ge=0)
    # 웹 푸시 VAPID 키 (KAN-54 spec 11장). 셋 다 있고 맞아야 켜짐, 아니면 앱은 뜨고 푸시만 꺼짐
    web_push_vapid_public_key: str | None = None
    web_push_vapid_private_key: str | None = Field(default=None, repr=False)
    web_push_subject: str | None = None
    web_push_timeout_seconds: float = Field(default=5, gt=0, le=30)

    @field_validator(
        "llm_effort",
        "llm_refusal_fallback",
        "web_push_vapid_public_key",
        "web_push_vapid_private_key",
        "web_push_subject",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _lease_longer_than_llm_timeout(self) -> Settings:
        if self.send_lease_seconds <= self.llm_timeout_seconds:
            raise ValueError("SEND_LEASE_SECONDS must be greater than LLM_TIMEOUT_SECONDS")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
