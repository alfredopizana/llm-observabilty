# Architecture

## Goals

1. Demonstrate that the four observability dimensions for an LLM system
   (operational, quality, cost, security) require *deliberate*
   instrumentation, not a single dashboard.
2. Make the **bridge** between LLM-side telemetry (LangSmith) and
   backend-side telemetry (Better Stack) tangible by routing one
   `correlation_id` through both.
3. Keep the moving parts small enough that a reader can trace a request
   end-to-end without leaving the repo.

## Component map

```
              ┌──────────────────────────────────────────────────────────┐
              │                       FastAPI                            │
              │                                                          │
   Request    │  ObservabilityMiddleware                                 │
   ──────────►│   • mint/accept X-Correlation-Id                         │
              │   • bind correlation_id / user_id / role to contextvars  │
              │   • emit http.request on completion                      │
              │                                                          │
              │  Routes                                                  │
              │   /chat ──► chat.received log                            │
              │           ──► run_agent(metadata={correlation_id, ...})  │
              │                                                          │
              │  Agent (LangChain AgentExecutor)                         │
              │   • create_tool_calling_agent                            │
              │   • tools: consultar_cliente, consultar_deuda,           │
              │             estadisticas_segmento                        │
              │   • each tool: authorize() → emit log → query RAG        │
              │                                                          │
              │  RAG (Chroma local + sentence-transformers)              │
              │   • CLIENTS seed list → Documents → Chroma collection    │
              └───────────────────┬──────────────────────────────────────┘
                                  │
                ┌─────────────────┴─────────────────────┐
                ▼                                       ▼
        Better Stack                              LangSmith
        (logs sink)                               (LLM-side traces)
```

## Request lifecycle

1. **Middleware** runs first. If the client sent `X-Correlation-Id`, we keep
   it; otherwise we mint a UUID4. We bind it (and `user_id`, `role`) into a
   contextvars dict. This dict is what `structlog`'s `merge_contextvars`
   processor reads on every log call, so every log line is correlation-tagged
   automatically.
2. **Route handler** (`/chat`) runs PII detection on the input, emits
   `chat.received`, then invokes the agent. The metadata it passes via
   `RunnableConfig` is exactly the set of fields we want indexable in
   LangSmith: `correlation_id`, `user_id`, `role`, `pii_in_input_total`.
3. **Agent loop** is driven by LangChain's `create_tool_calling_agent`. The
   model decides whether to call a tool. Each tool call:
   - hits `authorize(tool_name)` which logs `tool.access_granted` or raises
     `AccessDenied` (logged as `tool.access_denied`);
   - logs a domain event (`client.queried`, `debt.queried`, …) with
     **counts** of PII detected, never the raw values;
   - returns text to the agent. The agent reasons again, possibly calls
     another tool, eventually answers.
4. **Response** is built. We compute PII counts on the answer and return
   both the raw and the masked version. We log `chat.completed`. The
   middleware appends `X-Correlation-Id` to the response and emits
   `http.request` with the duration and status.

## The two layers, side by side

| Aspect                | LangSmith                                      | Better Stack                                    |
| --------------------- | ---------------------------------------------- | ----------------------------------------------- |
| Unit of observation   | `run` (a span)                                 | log event (a structured record)                 |
| Scope                 | Inside the agent (prompts, tools, retrieval)   | Outside the agent (HTTP, auth, anomaly counts)  |
| Indexed by            | `run_type`, `metadata.*`, `tags`               | any JSON field                                  |
| Identity field        | `metadata.correlation_id`                      | `correlation_id`                                |
| Strength              | Full reasoning + content of every LLM call     | Cheap, long-retention, alertable patterns       |
| Limit                 | Doesn't see your backend                        | Doesn't see the model's reasoning               |

The bridge is the single field both layers agree to carry.

## Provider abstraction

The agent factory (`agent/factory.py`) builds a `ChatAnthropic` or
`ChatOpenAI` from the same config knob (`LLM_PROVIDER`). All downstream code
uses LangChain's `BaseChatModel` interface, so the rest of the app does not
know which model is answering. This is the same abstraction that, in a
production system, would let you A/B-test models without touching tools or
observability.

## What is intentionally *not* here

- **No real auth.** Headers are trusted because flipping roles in a demo
  matters more than realistic auth flow. Replace `middleware.py` with a JWT
  verifier in production.
- **No vector DB service.** Chroma writes to `./data/chroma` so the demo is
  hermetic. Swap `rag/store.py` for Pinecone/Qdrant when ready.
- **No async tool calls.** The agent is sync because LangChain's
  `AgentExecutor` is easier to reason about that way for a teaching example.
- **No OpenTelemetry.** The instrumentation is direct-to-vendor for
  pedagogical clarity. The guide's "what comes next" section explains the
  OTel migration as the production path.
