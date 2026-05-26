"""ASGI middleware that seeds per-request observability context.

Responsibilities:
1. Generate (or accept from header) a correlation_id and bind it to the
   request context so every log line and every LangSmith run carries it.
2. Attach the correlation_id to the response as ``X-Correlation-Id`` so the
   client can quote it back when reporting a problem.
3. Emit a single ``http.request`` event with timing and status code at the
   end of each request. This is the operational record; the LLM-side detail
   lives in LangSmith.
"""

from __future__ import annotations

import time
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from .context import set_request_context, update_request_context
from .logging_config import get_logger

CORRELATION_HEADER = "X-Correlation-Id"
USER_HEADER = "X-User-Id"
ROLE_HEADER = "X-User-Role"

log = get_logger(__name__)


class ObservabilityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        correlation_id = request.headers.get(CORRELATION_HEADER) or str(uuid4())
        # In a real system these come from a verified JWT; for the showcase
        # we trust headers so demos can flip roles easily.
        user_id = request.headers.get(USER_HEADER, "anonymous")
        role = request.headers.get(ROLE_HEADER, "anonymous")

        set_request_context(
            correlation_id=correlation_id,
            user_id=user_id,
            role=role,
            path=request.url.path,
            method=request.method,
        )

        start = time.perf_counter()
        status_code = 500
        try:
            response: Response = await call_next(request)
            status_code = response.status_code
            response.headers[CORRELATION_HEADER] = correlation_id
            return response
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            update_request_context(status_code=status_code, duration_ms=round(duration_ms, 2))
            log.info(
                "http.request",
                status_code=status_code,
                duration_ms=round(duration_ms, 2),
            )
