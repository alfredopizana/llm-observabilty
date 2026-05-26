"""Application settings loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM
    llm_provider: Literal["anthropic", "openai"] = "anthropic"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # LangSmith
    langchain_tracing_v2: bool = True
    langchain_api_key: str = ""
    langchain_project: str = "llm-observability-showcase"
    langchain_endpoint: str = "https://api.smith.langchain.com"

    # Better Stack
    betterstack_source_token: str = ""
    betterstack_ingest_host: str = "in.logs.betterstack.com"

    # App
    app_env: str = "local"
    log_level: str = "INFO"
    log_pretty: bool = True

    # RAG
    chroma_persist_dir: str = "./data/chroma"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    @property
    def langsmith_enabled(self) -> bool:
        return self.langchain_tracing_v2 and bool(self.langchain_api_key)

    @property
    def betterstack_enabled(self) -> bool:
        return bool(self.betterstack_source_token)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
