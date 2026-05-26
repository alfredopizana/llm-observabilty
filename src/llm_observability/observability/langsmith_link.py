"""Build deep links to LangSmith for a given correlation_id.

The /trace/{correlation_id} route returns a URL like:

    https://smith.langchain.com/o/<org>/projects/p/<project>?filter=...

filtered by ``metadata.correlation_id``. We can't construct the org-id without
calling the LangSmith API, so we expose two helpers:

- ``project_filter_url``  : a UI URL with the metadata filter pre-applied.
- ``query_runs``          : fetches runs via the SDK so the API can return
                            structured info even if the user doesn't open the UI.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from ..config import get_settings


def project_filter_url(correlation_id: str) -> str | None:
    """Return the LangSmith UI URL filtered by ``correlation_id``, or None if disabled."""
    settings = get_settings()
    if not settings.langsmith_enabled:
        return None
    # LangSmith accepts a `filter` query param using its expression language.
    expr = f'eq(metadata_key, "correlation_id"), eq(metadata_value, "{correlation_id}")'
    return (
        "https://smith.langchain.com/projects/p/"
        f"{quote(settings.langchain_project)}"
        f"?filter={quote(expr)}"
    )


def query_runs(correlation_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """Fetch runs tagged with the given correlation_id via the LangSmith SDK."""
    settings = get_settings()
    if not settings.langsmith_enabled:
        return []
    try:
        from langsmith import Client  # type: ignore
    except ImportError:
        return []

    client = Client(api_key=settings.langchain_api_key, api_url=settings.langchain_endpoint)
    runs = client.list_runs(
        project_name=settings.langchain_project,
        filter=f'eq(metadata_key, "correlation_id"), eq(metadata_value, "{correlation_id}")',
        limit=limit,
    )
    result = []
    for run in runs:
        result.append(
            {
                "id": str(run.id),
                "name": run.name,
                "run_type": run.run_type,
                "start_time": run.start_time.isoformat() if run.start_time else None,
                "end_time": run.end_time.isoformat() if run.end_time else None,
                "status": run.status,
                "error": run.error,
            }
        )
    return result
