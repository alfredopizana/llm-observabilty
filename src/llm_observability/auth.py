"""Tiny authorization shim used by the agent tools.

This is *not* a real auth system. The showcase reads the caller's role from
the request context (which the ASGI middleware set from a header). What we
*are* modeling is the authorization decision and its observability:

- each access decision goes through ``authorize`` and produces a log event;
- a denial raises ``AccessDenied``, which the tool catches and emits as a
  ``tool.access_denied`` event before returning a user-safe error.

The role-to-domain mapping is the policy under audit.
"""

from __future__ import annotations

from dataclasses import dataclass

from .context import get_role, get_user_id
from .logging_config import get_logger

log = get_logger(__name__)


# Policy: which roles may invoke which tool.
# Aligned with the showcase domain (Chilean debt collection):
#   - cobranzas: full access to client + debt data
#   - ops: read-only on client metadata, no debt amounts
#   - marketing: aggregated stats only, no individual records
#   - anonymous: no access
TOOL_POLICY: dict[str, frozenset[str]] = {
    "consultar_cliente": frozenset({"cobranzas", "ops"}),
    "consultar_deuda": frozenset({"cobranzas"}),
    "estadisticas_segmento": frozenset({"cobranzas", "marketing"}),
}


@dataclass(frozen=True)
class AccessDenied(Exception):
    tool: str
    role: str
    user_id: str

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"role '{self.role}' is not authorized to call '{self.tool}'"


def authorize(tool_name: str) -> None:
    """Raise ``AccessDenied`` if the current request's role can't call ``tool_name``."""
    role = get_role() or "anonymous"
    user_id = get_user_id() or "anonymous"
    allowed = TOOL_POLICY.get(tool_name, frozenset())
    if role not in allowed:
        log.warning(
            "tool.access_denied",
            tool=tool_name,
            role=role,
            allowed_roles=sorted(allowed),
        )
        raise AccessDenied(tool=tool_name, role=role, user_id=user_id)
    log.info("tool.access_granted", tool=tool_name, role=role)
