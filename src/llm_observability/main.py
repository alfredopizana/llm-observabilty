"""FastAPI application entrypoint.

Run with:
    uvicorn llm_observability.main:app --reload
"""

from __future__ import annotations

import os

from fastapi import FastAPI

from .config import get_settings
from .logging_config import configure_logging, get_logger
from .middleware import ObservabilityMiddleware
from .routes import chat, health, trace


def _export_langchain_env() -> None:
    """LangChain reads these from os.environ; mirror our settings into them."""
    settings = get_settings()
    if settings.langsmith_enabled:
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
        os.environ["LANGCHAIN_API_KEY"] = settings.langchain_api_key
        os.environ["LANGCHAIN_PROJECT"] = settings.langchain_project
        os.environ["LANGCHAIN_ENDPOINT"] = settings.langchain_endpoint


def create_app() -> FastAPI:
    configure_logging()
    _export_langchain_env()

    app = FastAPI(
        title="LLM Observability Showcase",
        description=(
            "Two-layer observability: LangSmith for the agent, "
            "Better Stack for the backend, bridged by correlation_id."
        ),
        version="0.1.0",
    )
    app.add_middleware(ObservabilityMiddleware)
    app.include_router(health.router, tags=["meta"])
    app.include_router(chat.router, tags=["agent"])
    app.include_router(trace.router, tags=["observability"])

    log = get_logger(__name__)
    settings = get_settings()
    log.info(
        "app.started",
        llm_provider=settings.llm_provider,
        langsmith_enabled=settings.langsmith_enabled,
        betterstack_enabled=settings.betterstack_enabled,
    )
    return app


app = create_app()
