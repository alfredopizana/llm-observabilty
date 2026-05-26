"""structlog configuration with optional Better Stack sink.

Design notes:
- A single structlog pipeline produces both human-readable console output
  (when ``LOG_PRETTY=true``) and JSON for Better Stack.
- The ``inject_request_context`` processor pulls correlation_id / user_id /
  role from the contextvars set by the ASGI middleware so every event has them.
- Better Stack is reached via the official ``logtail-python`` handler attached
  to the stdlib root logger; structlog's ``ProcessorFormatter`` renders the
  final event into the JSON line that Better Stack ingests.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

from .config import get_settings
from .context import get_request_context


def _inject_request_context(
    logger: logging.Logger, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Merge per-request context (correlation_id, user_id, role) into the event."""
    ctx = get_request_context()
    for key, value in ctx.items():
        event_dict.setdefault(key, value)
    return event_dict


def _attach_betterstack_handler(root: logging.Logger) -> None:
    settings = get_settings()
    if not settings.betterstack_enabled:
        return

    try:
        from logtail import LogtailHandler  # type: ignore
    except ImportError:
        root.warning("logtail-python not installed; Better Stack sink disabled")
        return

    handler = LogtailHandler(
        source_token=settings.betterstack_source_token,
        host=f"https://{settings.betterstack_ingest_host}",
    )
    # structlog already produced a JSON string in `msg`; pass it through as-is.
    handler.setFormatter(logging.Formatter("%(message)s"))
    root.addHandler(handler)


def configure_logging() -> None:
    """Configure structlog + stdlib logging. Safe to call multiple times."""
    settings = get_settings()

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _inject_request_context,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if settings.log_pretty:
        renderer: structlog.types.Processor = structlog.dev.ConsoleRenderer(colors=True)
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(settings.log_level)
        ),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )

    # Stdlib root: used by Better Stack handler and by libraries that don't
    # use structlog directly (httpx, uvicorn, langchain).
    root = logging.getLogger()
    root.setLevel(logging.getLevelName(settings.log_level))
    # Avoid duplicate handlers on hot reload.
    root.handlers = [h for h in root.handlers if not getattr(h, "_observability_owned", False)]

    _attach_betterstack_handler(root)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name) if name else structlog.get_logger()
