"""Per-request context propagated via contextvars.

The ASGI middleware seeds these on each request. Any code path running inside
that request (including async tasks that inherit the context) can read them
without threading them through every function signature. structlog's
``merge_contextvars`` processor pulls these into every log line automatically.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

# Single context var holding a dict, instead of one var per field, so the
# structlog processor can dump them all at once.
_request_context: ContextVar[dict[str, Any]] = ContextVar("request_context", default={})


def set_request_context(**fields: Any) -> None:
    """Replace the per-request context dict with the given fields."""
    _request_context.set(dict(fields))


def update_request_context(**fields: Any) -> None:
    """Merge fields into the current per-request context."""
    current = dict(_request_context.get())
    current.update(fields)
    _request_context.set(current)


def get_request_context() -> dict[str, Any]:
    """Return a copy of the current per-request context."""
    return dict(_request_context.get())


def get_correlation_id() -> str | None:
    return _request_context.get().get("correlation_id")


def get_user_id() -> str | None:
    return _request_context.get().get("user_id")


def get_role() -> str | None:
    return _request_context.get().get("role")
