# Architecture and decisions

## ADR 001: the smallest complete control boundary

P01 compares a deterministic unit-step workflow with a provider-selected arithmetic
agent. The goal is to reach an integer, not solve arbitrary natural-language tasks.
Both paths use the same policy and evidence store. The agent occupies one file,
`backend/app/agent.py`, and uses a single bounded LangGraph node with a conditional
back edge. Model providers are adapters, not additional agents.

```mermaid
flowchart LR
  React -->|same-origin HTTP| Nginx
  Nginx --> FastAPI
  FastAPI -->|credential-derived tenant| Runtime
  Runtime --> Workflow
  Runtime --> LangGraph
  LangGraph --> Fixture
  LangGraph -->|LangChain structured output| AzureOpenAI
  Workflow --> Policy
  LangGraph --> Policy
  Policy --> Verify
  Verify --> PostgreSQL
  Runtime --> OpenTelemetry
  Runtime --> Prometheus
```

Proposal schema validation precedes execution. Add permits only +1/-1; double
has no arguments. Values must stay in [-1000, 1000], and distance to the target
must strictly decrease. Target equality, not the model's finish statement, proves
completion. The fixed workflow never invokes a provider.

## ADR 002: explicit fixture versus live Azure

`MODEL_PROVIDER=fixture` is reproducible and offline: it doubles when that reduces
distance more than standing still, otherwise takes a unit step. This is a
deterministic teaching fixture, not an LLM or an optimal planner.

`MODEL_PROVIDER=azure` uses AzureChatOpenAI with typed output and no SDK retries.
Endpoint and deployment configuration are mandatory. There is no automatic
fixture fallback. Managed identity is preferred; a local development key is
optional. Deployment must support structured tool output and `max_tokens`.
No monetary cost is invented: token consumption is exposed, but pricing depends
on the selected deployment.

The adapter reserves 1,536 tokens before a call for its small fixed prompt,
schema and capped response. Usage metadata is required. An over-budget result is
not executed. A paid call whose usage is unknown is not retried, because retrying
would hide potential spend. This is a conservative teaching guard, **not an
Azure billing/spend cap**; enforce an Azure quota and budget separately.

## ADR 003: PostgreSQL durability without pretending to be distributed

The API persists queued state before scheduling, then saves snapshots after
steps. Unique `(tenant_id, idempotency_key)` prevents duplicate admission.
The same key with changed request content (excluding correlation request_id)
returns 409. Two callers cannot reuse one another's key inside a tenant.
The local executor supports eight active jobs and one API process/replica.
An advisory lock rejects a second executor against the same database.
On restart, unfinished work becomes `unknown_outcome`: it is not replayed or
reported as successful. Read-only arithmetic has no remote business side effects.

An ungraceful exit can lose the last uncommitted action receipt. A graceful
shutdown cancels local tasks and attempts to persist cancellation. A database
outage may prevent that final write; logs expose the persistence failure and
startup reconciliation records uncertainty. Do not retry unknown outcomes as if
they were confirmed failures.

Schema v1 is created at first start using SQLAlchemy metadata. There are no
historical migrations yet; incompatible changes require an explicit migration
before upgrading. PostgreSQL stores minimized task inputs and action evidence.
No prompts, private reasoning or raw model output are retained.

## ADR 004: use applicable technologies, not decorative dependencies

React, Python, PostgreSQL, Docker Compose, LangGraph, LangChain and Azure OpenAI
have real roles. pgvector is enabled, but P01 has no vector data.
Embeddings and ingestion belong to P11-P13; MCP/A2A are separate later PRDs.
No fake ingestion pipeline or noncompliant custom MCP endpoint is introduced.
Azure deployment assets target Container Apps with an existing secured database.

## Telemetry and evidence

The evidence UI queries the persisted API receipts. `/metrics` exposes
Prometheus outcome counters and a latency histogram to operators only.
Configure `OTEL_EXPORTER_OTLP_ENDPOINT` to export content-minimized spans
(`task.accept`, `task.execute`, `agent.decide`, validation and persistence).
Without a collector, trace IDs exist but spans are not durably queryable.
Metrics reset on restart; deploy a Prometheus scraper for retention.
Do not treat tutorial telemetry as an immutable compliance audit.
