"""Liveness/readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from ..config import get_settings

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "env": settings.app_env,
        "llm_provider": settings.llm_provider,
        "langsmith_enabled": settings.langsmith_enabled,
        "betterstack_enabled": settings.betterstack_enabled,
    }
