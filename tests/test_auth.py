import pytest

from llm_observability.auth import AccessDenied, authorize
from llm_observability.context import set_request_context


def test_cobranzas_can_call_consultar_deuda():
    set_request_context(correlation_id="t", user_id="u", role="cobranzas")
    authorize("consultar_deuda")  # no exception


def test_marketing_cannot_call_consultar_deuda():
    set_request_context(correlation_id="t", user_id="u", role="marketing")
    with pytest.raises(AccessDenied) as exc:
        authorize("consultar_deuda")
    assert exc.value.tool == "consultar_deuda"
    assert exc.value.role == "marketing"


def test_anonymous_is_denied_everywhere():
    set_request_context(correlation_id="t", user_id="u", role="anonymous")
    for tool in ("consultar_cliente", "consultar_deuda", "estadisticas_segmento"):
        with pytest.raises(AccessDenied):
            authorize(tool)


def test_unknown_tool_is_denied():
    set_request_context(correlation_id="t", user_id="u", role="cobranzas")
    with pytest.raises(AccessDenied):
        authorize("delete_everything")
