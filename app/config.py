"""환경 변수 설정 (spec 9장). 키 값은 코드와 repo에 두지 않는다."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
