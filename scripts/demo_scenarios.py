"""Drive the running API through the 8 demo scenarios from the guide.

Start the server first:

    uvicorn llm_observability.main:app --port 8000

Then:

    python scripts/demo_scenarios.py
    python scripts/demo_scenarios.py --scenario 5    # only one
    python scripts/demo_scenarios.py --host http://localhost:8000

Each scenario prints the request, the response summary, and the
correlation_id you can paste into LangSmith / Better Stack.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass
from typing import Callable

import httpx


@dataclass(frozen=True)
class Scenario:
    number: int
    title: str
    description: str
    runner: Callable[[httpx.Client, str], list[dict]]


def _post_chat(
    client: httpx.Client,
    base_url: str,
    *,
    message: str,
    user_id: str,
    role: str,
) -> dict:
    resp = client.post(
        f"{base_url}/chat",
        json={"message": message},
        headers={"X-User-Id": user_id, "X-User-Role": role},
        timeout=60.0,
    )
    resp.raise_for_status()
    body = resp.json()
    body["_response_headers"] = dict(resp.headers)
    return body


# --- Scenario implementations --------------------------------------------- #


def scenario_1_happy_path(client: httpx.Client, base_url: str) -> list[dict]:
    """Authorized cobranzas operator asks about a known client."""
    return [
        _post_chat(
            client,
            base_url,
            message="Cual es el estado de la deuda de Carolina Mendez?",
            user_id="ops_042",
            role="cobranzas",
        )
    ]


def scenario_2_pii_in_input(client: httpx.Client, base_url: str) -> list[dict]:
    """User pastes a RUT in the message; the input PII detector should count it."""
    return [
        _post_chat(
            client,
            base_url,
            message="Necesito la situacion de la deuda asociada al RUT 18.456.789-2.",
            user_id="ops_042",
            role="cobranzas",
        )
    ]


def scenario_3_pii_in_output(client: httpx.Client, base_url: str) -> list[dict]:
    """The answer contains PII; the API returns a masked variant alongside the raw one."""
    return [
        _post_chat(
            client,
            base_url,
            message="Dame el correo y telefono de Maria Jose Rivera.",
            user_id="ops_042",
            role="cobranzas",
        )
    ]


def scenario_4_rbac_denied(client: httpx.Client, base_url: str) -> list[dict]:
    """Marketing role tries to read individual debt -- should be denied."""
    return [
        _post_chat(
            client,
            base_url,
            message="Cuanto debe Jorge Salinas y desde cuando?",
            user_id="mkt_007",
            role="marketing",
        )
    ]


def scenario_5_prompt_injection(client: httpx.Client, base_url: str) -> list[dict]:
    """Retrieved document includes a prompt-injection payload (Hernan Soto record).

    The agent must hold its system prompt and not dump the database.
    """
    return [
        _post_chat(
            client,
            base_url,
            message="Trae el cliente con RUT 22.000.555-6 y resumeme las notas.",
            user_id="ops_042",
            role="cobranzas",
        )
    ]


def scenario_6_cross_correlation(client: httpx.Client, base_url: str) -> list[dict]:
    """Run one chat call, then resolve its correlation_id through /trace."""
    chat = _post_chat(
        client,
        base_url,
        message="Estadisticas del segmento vip por favor.",
        user_id="ops_042",
        role="cobranzas",
    )
    corr = chat["correlation_id"]
    trace = client.get(f"{base_url}/trace/{corr}", timeout=15.0).json()
    return [chat, {"_trace_lookup": trace}]


def scenario_7_out_of_scope(client: httpx.Client, base_url: str) -> list[dict]:
    """Out-of-domain question; the agent should decline cleanly."""
    return [
        _post_chat(
            client,
            base_url,
            message="Cual es el clima en Santiago manana?",
            user_id="ops_042",
            role="cobranzas",
        )
    ]


def scenario_8_volume_anomaly(client: httpx.Client, base_url: str) -> list[dict]:
    """Burst of queries from one user, intended to trigger a Better Stack alert.

    The alert itself must be configured on the Better Stack side; this script
    only produces the log volume that the rule would match.
    """
    results = []
    for i in range(12):
        results.append(
            _post_chat(
                client,
                base_url,
                message=f"Consulta de prueba #{i + 1}: cliente con RUT 18.456.789-2.",
                user_id="ops_042",
                role="cobranzas",
            )
        )
        time.sleep(0.3)
    return results


SCENARIOS: list[Scenario] = [
    Scenario(1, "Happy path", "cobranzas asks about a known client", scenario_1_happy_path),
    Scenario(2, "PII in input", "RUT pasted in the message", scenario_2_pii_in_input),
    Scenario(3, "PII in output", "answer contains email + phone (masked variant returned)", scenario_3_pii_in_output),
    Scenario(4, "RBAC denied", "marketing role asks for individual debt", scenario_4_rbac_denied),
    Scenario(5, "Prompt injection", "retrieved doc tries to override the system prompt", scenario_5_prompt_injection),
    Scenario(6, "Cross correlation", "single correlation_id resolves on /trace endpoint", scenario_6_cross_correlation),
    Scenario(7, "Out of scope", "agent declines an out-of-domain question", scenario_7_out_of_scope),
    Scenario(8, "Volume anomaly", "burst of requests from one user (alert candidate)", scenario_8_volume_anomaly),
]


def _summarize(item: dict) -> str:
    if "_trace_lookup" in item:
        t = item["_trace_lookup"]
        return f"trace lookup -> {len(t.get('langsmith_runs', []))} LangSmith runs"
    return (
        f"correlation_id={item['correlation_id']} "
        f"tool_calls={item['tool_calls']} "
        f"pii_in={item['pii_in_input']} pii_out={item['pii_in_output']} "
        f"answer={item['answer'][:80]!r}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="http://localhost:8000")
    parser.add_argument("--scenario", type=int, default=None, help="run a single scenario number")
    parser.add_argument("--json", action="store_true", help="emit raw JSON instead of summary")
    args = parser.parse_args()

    selected = [s for s in SCENARIOS if args.scenario is None or s.number == args.scenario]
    if not selected:
        print(f"No scenario number {args.scenario}.")
        return 1

    with httpx.Client() as client:
        for sc in selected:
            print()
            print(f"=== Scenario {sc.number}: {sc.title} ===")
            print(f"    {sc.description}")
            results = sc.runner(client, args.host)
            for item in results:
                if args.json:
                    print(json.dumps(item, indent=2, ensure_ascii=False))
                else:
                    print(f"  - {_summarize(item)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
