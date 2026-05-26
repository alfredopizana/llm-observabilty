# Observability Design

This doc is the answer to the question *"what do we instrument, and why?"*.
It is opinionated. The choices follow the four guiding principles from the
theoretical guide:

1. **Attributes are the unit of analysis.** A field you don't put on the
   event at creation time is a question you can't answer later.
2. **Minimization applies to logs.** A log is a copy of your data; a copied
   secret is a leaked secret.
3. **Controls and their observation are inseparable.** A control without an
   audit record is not auditable.
4. **The bridge is one field, not a synchronization job.** A single
   `correlation_id` tying both layers beats any after-the-fact joining.

## Field catalog

### Always-present (from middleware → contextvars → every log)

| Field            | Source                          | Why                                            |
| ---------------- | ------------------------------- | ---------------------------------------------- |
| `correlation_id` | UUID4 minted in middleware      | bridge to LangSmith                            |
| `user_id`        | `X-User-Id` header              | per-user audit                                 |
| `role`           | `X-User-Role` header            | RBAC audit + role-based analytics              |
| `path`, `method` | request                         | basic operational                              |
| `status_code`    | response                        | basic operational                              |
| `duration_ms`    | middleware timing               | latency                                        |

### Per-event (added by individual log calls)

| Event                       | Extra fields                                                                |
| --------------------------- | --------------------------------------------------------------------------- |
| `http.request`              | `status_code`, `duration_ms`                                                |
| `chat.received`             | `message_chars`, `pii_in_input`                                             |
| `chat.completed`            | `tool_calls`, `answer_chars`, `pii_in_output`                               |
| `tool.access_granted`       | `tool`, `role`                                                              |
| `tool.access_denied`        | `tool`, `role`, `allowed_roles`                                             |
| `client.queried`            | `query_len`, `results`, `result_ruts`, `pii_in_query`                       |
| `client.result_returned`    | `result_chars`, `pii_in_result`                                             |
| `debt.queried`              | `rut_hash`, `results`                                                       |
| `segment.stats_queried`     | `segmento`, `client_count`                                                  |
| `app.started`               | `llm_provider`, `langsmith_enabled`, `betterstack_enabled`                  |

## What we deliberately do NOT log

| Data                                  | Why excluded                                                  |
| ------------------------------------- | ------------------------------------------------------------- |
| Raw user message                      | May contain PII. Logged length + PII counts instead.          |
| Raw tool output (e.g. client record)  | Same. The full text lives only in the LangSmith trace.        |
| Raw model answer                      | Same. We log length + PII counts.                              |
| The retrieved documents themselves    | Same. We log how many + their RUT metadata.                    |
| Specific RUTs of queried records      | We log the *list of RUTs returned* — that is the record we need for audit, and it is already in the system's data. For incoming RUTs we hash. |
| API keys, tokens                      | Never. Filtered in `logging_config.py` by never being placed there. |

The asymmetry is intentional: **counts in Better Stack, content in LangSmith**.
LangSmith has its own access controls and retention; Better Stack is the
broad-access log aggregator. Keeping content out of Better Stack reduces the
blast radius if log access is compromised.

## Where PII detection runs

Three points, all in `routes/chat.py` and `agent/tools.py`:

```
user input            ──► detect → pii_in_input  (chat.received)
tool result (RAG)     ──► detect → pii_in_result (client.result_returned)
final agent answer    ──► detect → pii_in_output (chat.completed + response)
```

This matches the guide's recommendation: detect at every frontier, not just
the extremes. A jump in `pii_in_result` without a corresponding jump in
`pii_in_output` means the agent filtered something; the inverse means the
agent invented or surfaced PII the RAG did not provide.

## LangSmith metadata

Every `/chat` invocation passes this metadata to `RunnableConfig`:

```python
{
    "correlation_id": "<uuid>",
    "user_id": "ops_042",
    "role": "cobranzas",
    "pii_in_input_total": 1,
}
```

Plus a tag `role:<role>` for quick filtering in the UI. Anything you add
here becomes a filterable axis in LangSmith's run list view. Resist the
temptation to add giant metadata blobs — keep it to the small set of fields
you would actually query on.

## Anomaly detection setup

Better Stack rules to consider configuring (left for the operator since
they depend on org thresholds):

| Rule                                     | Trigger                                                    |
| ---------------------------------------- | ---------------------------------------------------------- |
| Volume per user                          | `count by user_id > 50 over 5m`                            |
| Off-hours queries                        | `event="chat.received" AND hour not in business_hours`     |
| RBAC denials                             | `event="tool.access_denied" count > 5 over 10m`            |
| Output PII spike                         | `sum(pii_in_output.*) > baseline_p99 over 1h`              |
| Retrieval drought                        | `event="client.queried" AND results=0 count > N over 10m`  |

Each of these depends on fields we are already emitting. None of them
require code changes — they are dashboard work.

## Compliance posture

The instrumentation is sufficient to support, but does not by itself
satisfy, GDPR / EU AI Act logging requirements. To make it audit-grade you
would need to add: retention policy enforcement (send a copy of relevant
events to a long-retention sink), log integrity (append-only storage or
hash chains), and a documented mapping from regulator question to log
query. The current design makes those additions cheap because the data is
already structured and tagged with the right fields.
