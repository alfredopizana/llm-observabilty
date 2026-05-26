# LLM Observability Showcase

Two-layer observability for an LLM agent with RAG, built as the practical
companion to the theoretical guide *Observability for LLM Systems — Zero to
Hero*. The agent answers debt-collection questions over a small synthetic
Chilean client dataset. The point of the project is not the agent; it is
**what you can see, audit, and correlate while it runs**.

```
                ┌─────────────────────────────────────────────────────────┐
                │                     FastAPI app                         │
                │   ┌───────────────┐    ┌──────────────────────────┐     │
   HTTP req ───►│   │ Observability │───►│  /chat  (LangChain agent │     │
                │   │  middleware   │    │   + RAG + tools)         │     │
                │   └───────┬───────┘    └────────────┬─────────────┘     │
                │           │                          │                   │
                │  correlation_id, user_id, role       │                   │
                │  bound to contextvars                │                   │
                └───────────┼──────────────────────────┼───────────────────┘
                            │                          │
                            ▼                          ▼
              ┌─────────────────────────┐   ┌──────────────────────────┐
              │   Better Stack          │   │   LangSmith              │
              │  (structured logs:      │   │  (LLM/agent traces:      │
              │   http.request,         │   │   prompts, tool calls,   │
              │   chat.received,        │   │   RAG retrieval, model   │
              │   tool.access_denied,   │   │   responses)             │
              │   client.queried, …)    │   │                          │
              └────────────┬────────────┘   └────────────┬─────────────┘
                           └────────── correlation_id ───┘
```

## Why two layers?

- **LangSmith** sees inside the agent: prompts, tool decisions, retrieved
  documents, model responses. It does *not* see your HTTP layer, your auth
  decisions, or unrelated backend services.
- **Better Stack** sees the backend: requests, structured events, RBAC
  decisions, anomaly-eligible counts. It does *not* see what the model
  reasoned with.

A single `correlation_id` is generated per request, written to every log via
`structlog.contextvars`, attached to every LangSmith run via `RunnableConfig`
metadata, and returned in the `X-Correlation-Id` response header. From any
one of the three (header, log, trace) you can pivot to the other two.

## Quick start

```bash
# 1. Install
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 2. Configure
cp .env.example .env
# edit .env: pick LLM_PROVIDER, set API keys, paste your LangSmith and
# Better Stack tokens (both optional; the app degrades gracefully without them)

# 3. Build the RAG index (one-shot, writes to ./data/chroma)
python scripts/seed_rag.py

# 4. Verify
python scripts/verify_setup.py

# 5. Run
uvicorn llm_observability.main:app --reload --port 8000

# 6. Drive the 8 demo scenarios
python scripts/demo_scenarios.py
```

## Endpoints

| Method | Path                          | Purpose                                                     |
| ------ | ----------------------------- | ----------------------------------------------------------- |
| POST   | `/chat`                       | Send a message to the agent. Body: `{"message": "..."}`.    |
| GET    | `/trace/{correlation_id}`     | Resolve a correlation_id to a LangSmith URL + run list.     |
| GET    | `/health`                     | Liveness + which integrations are enabled.                  |

Both auth and identity are header-driven for the demo:

```
X-User-Id:   ops_042
X-User-Role: cobranzas   # one of: cobranzas | ops | marketing | anonymous
```

In production these would come from a verified JWT. The role/tool policy
lives in `auth.py`.

## What lives where

| Concern                          | File                                                |
| -------------------------------- | --------------------------------------------------- |
| Request context (contextvars)    | `src/llm_observability/context.py`                  |
| Correlation-id middleware        | `src/llm_observability/middleware.py`               |
| structlog + Better Stack sink    | `src/llm_observability/logging_config.py`           |
| PII detection & masking          | `src/llm_observability/pii.py`                      |
| RBAC policy + `AccessDenied`     | `src/llm_observability/auth.py`                     |
| Agent factory (provider switch)  | `src/llm_observability/agent/factory.py`            |
| Tools (RAG + RBAC + logging)     | `src/llm_observability/agent/tools.py`              |
| Chroma index                     | `src/llm_observability/rag/store.py`                |
| Synthetic dataset                | `src/llm_observability/rag/seed_data.py`            |
| LangSmith deep links             | `src/llm_observability/observability/langsmith_link.py` |
| `/chat` route                    | `src/llm_observability/routes/chat.py`              |
| `/trace/{id}` route              | `src/llm_observability/routes/trace.py`             |

## Further reading inside the repo

- [`docs/architecture.md`](docs/architecture.md) — the overall design and the
  rationale behind every layer.
- [`docs/observability-design.md`](docs/observability-design.md) — what we
  log, what we trace, what we deliberately do *not* record, and why.
- [`docs/demo-scenarios.md`](docs/demo-scenarios.md) — what each of the 8
  scenarios proves about the system.
- [`docs/runbook.md`](docs/runbook.md) — how to investigate an incident
  starting from any of the three signals (header, log, trace).
