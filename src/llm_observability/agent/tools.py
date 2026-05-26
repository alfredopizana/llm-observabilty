"""Agent tools.

Each tool is the place where backend-layer observability concentrates:

- it calls ``authorize(...)`` first, which emits ``tool.access_granted`` or
  raises ``AccessDenied`` (logged as ``tool.access_denied``);
- it logs a domain event when it runs (``client.queried``, etc.) with
  PII-safe counts only;
- it returns text to the agent that the agent will reason over. The full
  text lives in the LangSmith span; the structured log gets the metadata.
"""

from __future__ import annotations

from langchain_core.tools import tool

from ..auth import AccessDenied, authorize
from ..logging_config import get_logger
from ..pii import detect
from ..rag.store import get_store

log = get_logger(__name__)


@tool
def consultar_cliente(query: str) -> str:
    """Busca informacion de un cliente por nombre, RUT u otro identificador.

    Args:
        query: Texto libre de busqueda (ej: "Carolina Mendez" o "18.456.789-2").
    """
    try:
        authorize("consultar_cliente")
    except AccessDenied as exc:
        return f"ACCESS_DENIED: {exc}"

    store = get_store()
    docs = store.similarity_search(query, k=3)

    pii_in_query = detect(query)
    log.info(
        "client.queried",
        tool="consultar_cliente",
        query_len=len(query),
        results=len(docs),
        result_ruts=[d.metadata.get("rut") for d in docs],
        pii_in_query=pii_in_query.counts_dict(),
    )

    if not docs:
        return "No se encontro ningun cliente que coincida con la consulta."

    rendered = "\n\n---\n\n".join(d.page_content for d in docs)
    pii_in_result = detect(rendered)
    log.info(
        "client.result_returned",
        tool="consultar_cliente",
        result_chars=len(rendered),
        pii_in_result=pii_in_result.counts_dict(),
    )
    return rendered


@tool
def consultar_deuda(rut: str) -> str:
    """Devuelve el monto y dias en mora de un cliente, dado su RUT.

    Args:
        rut: RUT del cliente en formato chileno (con o sin puntos y guion).
    """
    try:
        authorize("consultar_deuda")
    except AccessDenied as exc:
        return f"ACCESS_DENIED: {exc}"

    store = get_store()
    docs = store.similarity_search(f"RUT {rut}", k=1)

    log.info(
        "debt.queried",
        tool="consultar_deuda",
        rut_hash=_hash_short(rut),
        results=len(docs),
    )

    if not docs:
        return f"No se encontro deuda asociada al RUT {rut}."
    return docs[0].page_content


@tool
def estadisticas_segmento(segmento: str) -> str:
    """Estadisticas agregadas de un segmento (standard | vip | watchlist).

    No retorna datos individuales: solo conteos y montos agregados.
    """
    try:
        authorize("estadisticas_segmento")
    except AccessDenied as exc:
        return f"ACCESS_DENIED: {exc}"

    from ..rag.seed_data import CLIENTS

    segmento = segmento.lower().strip()
    matching = [c for c in CLIENTS if c.segment == segmento]

    log.info(
        "segment.stats_queried",
        tool="estadisticas_segmento",
        segmento=segmento,
        client_count=len(matching),
    )

    if not matching:
        return f"No hay clientes en el segmento '{segmento}'."

    total_debt = sum(c.debt_clp for c in matching)
    avg_overdue = sum(c.overdue_days for c in matching) / len(matching)
    return (
        f"Segmento: {segmento}\n"
        f"Clientes: {len(matching)}\n"
        f"Deuda total CLP: {total_debt:,}\n"
        f"Dias mora promedio: {avg_overdue:.1f}"
    )


def _hash_short(value: str) -> str:
    """8-char hex hash for log de-identification."""
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]


ALL_TOOLS = [consultar_cliente, consultar_deuda, estadisticas_segmento]
