"""환경 변수 설정 (spec 9장). 키 값은 코드와 repo에 두지 않는다."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: Literal["fake", "anthropic"] = "fake"
    assistant_llm_model: str | None = None
    anthropic_api_key: str | None = Field(default=None, repr=False)
    llm_timeout_seconds: float = 30.0
    llm_max_tokens: int = 1024
    daily_message_limit: int = 100
    database_url: str = "sqlite:///./data/app.db"
    log_level: str = "INFO"
    # 경로 접두사 뒤에서 서비스할 때 (예: ALB가 /assistant/* 를 그대로 넘김). 비우면 루트.
    root_path: str = ""
    # 사용자별 전송 표시 만료 (KAN-23 spec 4.2, POL-39). LLM 마감보다 길어야 한다.
    send_lease_seconds: float = 60.0
    # 목록 도구 결과 상한 (KAN-23 spec 5.1, DH-7)
    tool_result_cap: int = Field(default=50, ge=1)
    # 도구 활동 기록 보관 일수 (KAN-23 spec 5.3, DH-5)
    activity_retention_days: int = Field(default=90, ge=1)
    # 승인 요청 만료 시간과 사용자별 대기 상한 (KAN-36 spec 9장, POL-43)
    approval_ttl_hours: int = Field(default=24, ge=1)
    approval_pending_max: int = Field(default=20, ge=1)

    @model_validator(mode="after")
    def _lease_longer_than_llm_timeout(self) -> Settings:
        if self.send_lease_seconds <= self.llm_timeout_seconds:
            raise ValueError("SEND_LEASE_SECONDS must be greater than LLM_TIMEOUT_SECONDS")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
