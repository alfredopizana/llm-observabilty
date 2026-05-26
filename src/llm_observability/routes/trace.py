"""GET /trace/{correlation_id} -- one-click bridge between the two layers.

Given a correlation_id (returned in every response header), this endpoint:

- returns a deep link to LangSmith filtered by the metadata.correlation_id;
- if the LangSmith API key is available, also returns the list of runs that
  matched, so an operator can see counts and statuses without leaving the API.

Better Stack does not expose a stable filter URL the same way, so we return
the field name the operator should search on and let them paste the
correlation_id into the Better Stack UI.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..config import get_settings
from ..observability.langsmith_link import project_filter_url, query_runs

router = APIRouter()


class TraceResponse(BaseModel):
    correlation_id: str
    langsmith_url: str | None
    langsmith_runs: list[dict]
    betterstack_search_hint: str
    notes: list[str]


@router.get("/trace/{correlation_id}", response_model=TraceResponse)
async def trace(correlation_id: str) -> TraceResponse:
    settings = get_settings()
    notes: list[str] = []

    if not settings.langsmith_enabled:
        notes.append("LangSmith is disabled (set LANGCHAIN_TRACING_V2=true and LANGCHAIN_API_KEY).")

    if not settings.betterstack_enabled:
        notes.append("Better Stack is disabled (set BETTERSTACK_SOURCE_TOKEN).")

    return TraceResponse(
        correlation_id=correlation_id,
        langsmith_url=project_filter_url(correlation_id),
        langsmith_runs=query_runs(correlation_id),
        betterstack_search_hint=f'correlation_id="{correlation_id}"',
        notes=notes,
    )
