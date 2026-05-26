from fastapi import FastAPI
from fastapi.testclient import TestClient

from llm_observability.context import get_correlation_id
from llm_observability.middleware import CORRELATION_HEADER, ObservabilityMiddleware


def _make_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(ObservabilityMiddleware)

    @app.get("/peek")
    def peek():
        return {"correlation_id": get_correlation_id()}

    return app


def test_middleware_mints_correlation_id_when_absent():
    client = TestClient(_make_app())
    resp = client.get("/peek")
    assert resp.status_code == 200
    body_id = resp.json()["correlation_id"]
    header_id = resp.headers[CORRELATION_HEADER]
    assert body_id == header_id
    assert len(body_id) == 36  # uuid4 string length


def test_middleware_honors_inbound_correlation_id():
    client = TestClient(_make_app())
    resp = client.get("/peek", headers={CORRELATION_HEADER: "fixed-id-123"})
    assert resp.json()["correlation_id"] == "fixed-id-123"
    assert resp.headers[CORRELATION_HEADER] == "fixed-id-123"


def test_correlation_id_is_per_request_independent():
    client = TestClient(_make_app())
    a = client.get("/peek").json()["correlation_id"]
    b = client.get("/peek").json()["correlation_id"]
    assert a != b
