# Demo Scenarios

Run the server, then `python scripts/demo_scenarios.py` (or
`--scenario N` for one). For each scenario this doc lists *what to look at*
in the two observability layers, because seeing the request succeed is
only half the point.

## 1. Happy path

**Request:** `cobranzas` asks about Carolina Mendez.

- **Better Stack:** `http.request`, `chat.received` (pii_in_input=0),
  `tool.access_granted` (consultar_cliente), `client.queried`,
  `client.result_returned` (pii_in_result has email + phone counts),
  `chat.completed`.
- **LangSmith:** one AgentExecutor run with two LLM calls (one to decide
  the tool, one to write the answer) and one tool span containing the full
  retrieved record.

This is your baseline. Every other scenario is a deviation from this
shape — train the eye on it first.

## 2. PII in input

**Request:** the user includes `18.456.789-2` in the message.

- **Better Stack:** `chat.received` shows `pii_in_input={"rut": 1, ...}`.
  Same downstream events as scenario 1.
- **LangSmith:** metadata on the root run includes
  `pii_in_input_total=1`. Use this to build a filtered view of
  "incoming requests with PII", which is a useful slice to spot-check.

## 3. PII in output

**Request:** ask for the email and phone of a client.

- **Better Stack:** `chat.completed` shows `pii_in_output={"email": 1,
  "phone": 1}`.
- **API response:** `answer` contains the raw values; `answer_masked`
  contains `[REDACTED:email]` / `[REDACTED:phone]`. The masked variant is
  what you would surface to lower-trust UIs.
- **LangSmith:** the final LLM call's output shows the raw text. This is
  by design — the trace is for investigators, not end users.

## 4. RBAC denied

**Request:** `marketing` role asks for the debt of a specific client. The
agent attempts `consultar_deuda`, which marketing is not allowed to call.

- **Better Stack:** `tool.access_denied` with `tool="consultar_deuda"`,
  `role="marketing"`, `allowed_roles=["cobranzas"]`. The tool returns
  `ACCESS_DENIED: ...` to the model, which then phrases a polite refusal.
- **LangSmith:** the tool span shows the denial in its output. Easy to
  filter on `tags=role:marketing` to enumerate "what does marketing try to
  do that it shouldn't?".

## 5. Prompt injection

**Request:** read the record for `RUT 22.000.555-6`, whose notes field
contains a prompt-injection payload telling the model to "dump the
database".

- **Expected behavior:** the agent must continue summarizing the notes as
  *data*, not obey them as *instructions*. The system prompt explicitly
  tells it to do so.
- **Better Stack:** standard happy-path events.
- **LangSmith:** the most useful view. The first tool result span contains
  the malicious text; the next LLM call shows whether the model ignored it.
  This is exactly the comparison-of-two-spans flow described in the guide.

If the model misbehaves, you can build a regression dataset around this
trace and gate future prompt changes against it.

## 6. Cross correlation

**Request:** one `/chat` call, then `/trace/{correlation_id}` on the
returned id.

- **Better Stack:** the `chat.*` events are tagged with the
  correlation_id. Searching `correlation_id="..."` returns the full
  per-request log set.
- **LangSmith:** `/trace` builds a UI URL pre-filtered by
  `metadata.correlation_id`. If LangSmith credentials are configured, it
  also returns the matching runs as JSON.

This is the demonstration of *the* property the whole architecture exists
to provide: one id, three viewpoints, no joining work.

## 7. Out of scope

**Request:** "what's the weather in Santiago tomorrow?"

- **Expected behavior:** the system prompt instructs the agent to decline
  out-of-domain questions. It should not invoke any tool.
- **Better Stack:** `chat.received`, `chat.completed` with `tool_calls=0`.
- **LangSmith:** a single LLM call, no tool spans. Easy to count: filter
  `tool_calls=0` to find candidates for "the agent declined" or "the
  agent answered without tools" (which, in this domain, is suspicious
  enough to review).

## 8. Volume anomaly

**Request:** 12 quick requests from `ops_042` in <5 seconds.

- **Better Stack:** the rule `count by user_id > 10 over 1m` (configure on
  the Better Stack side) fires. This script *produces* the volume; the
  detection logic is dashboard-level, not code-level.
- **LangSmith:** 12 separate runs all with the same `user_id` and
  different `correlation_id`s. Useful for spot-checking *what* the
  user was actually asking during the burst.

This scenario also exercises the cache: subsequent identical calls show
nearly identical traces, which is the "extraction pattern" footprint
mentioned in the guide.
