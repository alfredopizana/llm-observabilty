# Investigation Runbook

The whole observability architecture exists so that the answer to *"what
happened?"* is the same length regardless of where you start. This runbook
spells out each starting point.

## Start from: a `correlation_id` (user reports it)

1. `GET /trace/{correlation_id}` — returns the LangSmith URL and the matching
   run summaries.
2. Better Stack: search `correlation_id="<id>"`. You will see the full
   per-request log set: `http.request`, `chat.received`, every
   `tool.*` event, `chat.completed`.
3. LangSmith: open the URL from step 1. You will see the full agent run
   tree: prompts, tool calls, retrieved documents, final answer.

What you have now: the entire reasoning path *and* the entire backend
record of a single request. There is no third place to look.

## Start from: a Better Stack alert

Example alert: "user `ops_042` exceeded 50 chat requests in 5 minutes".

1. Pull the events that triggered the rule. Each carries a
   `correlation_id`.
2. Pick one (or several) and follow the steps above.
3. Patterns to look for across the burst:
   - same query repeated with small variants → enumeration / extraction;
   - increasing PII counts in outputs → retriever leak or system-prompt
     drift;
   - mix of `tool.access_denied` events → role-mismatch test.

## Start from: a LangSmith run that "looks wrong"

Example: the agent answered with information that isn't in the dataset.

1. Read the `metadata.correlation_id` from the run.
2. Better Stack: pivot on it. Was the user authorized? Did
   `client.queried` return what `client.result_returned` claims it did?
   Was there a `tool.access_denied` upstream?
3. The discrepancy between what the tool returned (LangSmith tool span)
   and what the model said (LangSmith final LLM call) is the
   hallucination signal. Save the run to a dataset for regression.

## Start from: "the system feels slow"

1. Better Stack: aggregate `http.request` by `duration_ms` over the last
   hour. Find the P95 outliers.
2. Sample a few outlier `correlation_id`s.
3. LangSmith: look at the run tree. Where did the time go? Tool calls?
   Multiple LLM calls? Model latency? The waterfall view answers this
   without code-level profiling.

## Start from: a compliance/audit request

Example: "list everyone who accessed the record for RUT 18.456.789-2 last
month".

1. Better Stack: search `event="client.queried" AND
   result_ruts CONTAINS "18.456.789-2"` over the date range.
2. Each result gives you `user_id`, `role`, `correlation_id`, timestamp.
3. If you need to show *what* each access actually returned (not just
   that it happened), follow the correlation_id into LangSmith.

Notice that the audit query lives entirely in Better Stack — exactly the
shape you want for compliance, because long-retention is cheap there and
queries are SQL-like.

## Standing operating procedure

Whenever you are about to add a new tool, log event, or model parameter,
write down which of the questions above it helps answer. If the answer is
"none of them", reconsider whether the change is worth the noise.
