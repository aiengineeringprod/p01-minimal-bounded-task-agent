# P01 / Minimal Bounded Task Agent

A standalone learning project comparing a deterministic workflow with a
policy-gated agent. Python/FastAPI + React/TypeScript + PostgreSQL/pgvector,
orchestrated with LangGraph and an optional LangChain/Azure OpenAI adapter.

**Implementation:** P01 is standalone; the other 49 implementations are separate projects.
**Verification:** fresh Docker Compose configuration, image builds, backend and UI
tests, service readiness, HTTP contracts and browser checks are recorded in the
[portfolio registry](../project-status.json). Earlier native PostgreSQL and Bicep
compilation results remain historical evidence in [the verification report](docs/verification.md).
Live Azure inference and cloud deployment have not been performed.

![Working agent lab with completed workflow and agent](docs/screenshots/agent-lab.png)

## Run with Docker Compose

Docker Desktop / Docker Engine with Compose v2 is required. From this directory:

```sh
# Generate local-only configuration; do not overwrite an existing .env.
umask 077
test ! -e .env && printf 'P01_API_KEY=%s\nPOSTGRES_PASSWORD=%s\nMODEL_PROVIDER=fixture\n' \
  "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > .env

docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:5181/health/ready
```

Open **http://127.0.0.1:5181**. Copy `P01_API_KEY` from your local `.env` into
the connection form. Do not share that file. A private `.env` has already been
generated for this working copy; do not replace its credentials unnecessarily.

- **UI:** http://127.0.0.1:5181
- **Swagger:** http://127.0.0.1:5181/docs
- **ReDoc:** http://127.0.0.1:5181/redoc
- **OpenAPI:** http://127.0.0.1:5181/openapi.json
- **Jaeger traces:** http://127.0.0.1:16687, service `p01-bounded-agent`
- **Prometheus:** http://127.0.0.1:5181/metrics, operator API key required

Only the UI and local trace viewer publish loopback ports. PostgreSQL and
FastAPI are internal Compose services. PostgreSQL state survives restarts.
Jaeger uses ephemeral local memory. Stop with `docker compose stop`.
The generated OpenAPI snapshot is also available in [api/openapi.json](api/openapi.json).

## Try the comparison

1. Connect; keep start **1**, target **23**, step budget **32**.
2. Select **Run workflow**: a fixed +1 sequence takes 22 actions.
3. Select **Run agent**: the deterministic fixture takes 11 progressing actions.
4. Inspect the receipt, action verification, tokens, trace ID and run history.
5. Lower the budget to 2 and repeat to observe `budget_exhausted`.

These are fixture results, not LLM benchmarks or an optimal-planning claim.
The fixture doubles when doing so makes progress; otherwise it takes a unit step.
Its model-call counter counts provider decisions, while token usage remains zero.

The runtime owns authority: schema validation, credential-bound identity,
progress/range checks, step/token limits, deadlines, cancellation, bounded safe
retries, unique idempotency keys and durable evidence. No arbitrary prompts,
shell commands or unrestricted tool execution are accepted.

## Knowledge Base and learning UI

Dedicated left-navigation menus include **About this Project**, **Code Explained**
(live allowlisted backend source), **Term Glossary**, and **Tools & Frameworks**.
**Check My Understanding** is at the bottom of the navigation, with **28 questions:
seven per learning track**, scoring, explanations and reset behavior.
Infographics, a control-loop animation, responsive layouts and reduced-motion
support are included. API Explorer lists the actual running OpenAPI operations
and embeds interactive Swagger.

| Knowledge Base | API Explorer | Understanding | Mobile |
|---|---|---|---|
| [Screenshot](docs/screenshots/knowledge-base.png) | [Screenshot](docs/screenshots/api-explorer.png) | [Screenshot](docs/screenshots/understanding.png) | [Screenshot](docs/screenshots/mobile.png) |

Screenshots were captured by the passing Chromium test against the actual API
and an isolated local PostgreSQL 17 database, not mock API responses.

## API guide

Authenticate protected routes with `X-API-Key`. The local credential maps to
tenant `learning-lab`, caller `local-engineer`, role `operator`. The server
rejects mismatching identity fields and filters every task operation by tenant.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health/live` | Process liveness |
| GET | `/health/ready` | Database readiness; 503 when unavailable |
| GET | `/api/v1/session` | Authenticated principal and provider mode |
| POST | `/api/v1/tasks` | Submit; `Idempotency-Key` required |
| GET | `/api/v1/tasks` | Latest 50 tenant tasks |
| GET | `/api/v1/tasks/{id}` | Status, request, evidence and trace reference |
| POST | `/api/v1/tasks/{id}/cancel` | Owner/operator cancellation |
| GET | `/api/v1/code/{module}` | Five allowlisted learning-source modules |
| GET | `/metrics` | Operator-only Prometheus output |

Use your own `P01_API_KEY` environment variable; do not paste it into source:

```sh
curl --fail-with-body http://127.0.0.1:5181/api/v1/tasks \
  -H "X-API-Key: $P01_API_KEY" \
  -H "Idempotency-Key: $(openssl rand -hex 16)" \
  -H 'Content-Type: application/json' \
  -d '{
    "tenant_id":"learning-lab",
    "caller_id":"local-engineer",
    "purpose":"Compare bounded task execution",
    "mode":"agent",
    "start":1,
    "target":23,
    "max_steps":32,
    "timeout_seconds":20,
    "max_retries":1,
    "token_budget":4096
  }'
```

New tasks return 202 plus `Location`; same-key/same-payload replay returns 200
with the same task ID. Changed payload or caller returns 409. `request_id` is
optional (server-generated UUID) and excluded from the idempotency fingerprint.
Poll the returned evidence URL until terminal. Accepted does not mean completed.

Terminal states: `completed`, `budget_exhausted`, `timed_out`, `cancelled`,
`policy_denied`, `dependency_failed`, `failed`, `unknown_outcome`.
Errors have `{error:{code,message},request_id}`; validation errors do not echo
request contents. Correlation is returned as `X-Request-ID`.

Bounds: integer start/target [-1000,1000], steps 1-64, timeout 0.1-120 seconds,
retries 0-3, token budget 256-16384, eight concurrent jobs. Retries are allowed
only for providers whose failed calls can be safely accounted for. Paid Azure
calls with unknown usage stop without retrying.

## Tests and evaluation

```sh
docker compose --profile test run --build --rm tests
docker compose --profile test run --build --rm ui-tests
```

The backend tests use a **separate ephemeral PostgreSQL test service**, never the
application database. They cover policy boundaries, malformed/untrusted actions,
deadlines, cancellation, retries, token overrun, authentication, tenant
isolation, concurrent replay, conflicts, durable evidence, source allowlisting,
metrics permissions and restart uncertainty.

For browser tests (Node 22.12+):

```sh
cd frontend
npm ci
node node_modules/@playwright/test/cli.js install chromium
# Set P01_API_KEY to the local key before running.
npm run test:e2e
```

This refreshes the screenshots in `docs/screenshots/`. The test verifies both
strategies, source/glossary/tools pages, embedded Swagger and mobile overflow.
Native Vitest currently fails when the workspace's full path contains `:`;
the Compose UI-test service avoids that path issue. For native development,
use a colon-free workspace copy and create the Python venv outside this path.
Frontend scripts invoke Node directly to avoid npm PATH splitting.

Run the declared offline-model workload from the project root:

```sh
P01_API_KEY="$P01_API_KEY" python3 eval/benchmark.py
```

It refuses live Azure mode, sends 32 requests at concurrency 4, measures
submission-to-terminal HTTP latency, and writes [eval/results.json](eval/results.json).
See [verification evidence](docs/verification.md) for measured results and limits.

## Azure and technology applicability

Set `MODEL_PROVIDER=azure`, `AZURE_OPENAI_ENDPOINT`,
`AZURE_OPENAI_DEPLOYMENT` and the API version in `.env`, then recreate the API:

```sh
docker compose up --build -d --force-recreate api
```

For local development set `AZURE_OPENAI_API_KEY`, or use Azure credentials
available to the container. Host `az login` credentials are not automatically
mounted into Compose. Azure deployment uses managed identity, not committed keys.
See [Azure deployment instructions](deploy/azure/README.md) and the
[Bicep template](deploy/azure/main.bicep).

P01 uses LangGraph for orchestration and LangChain for Azure structured inference.
PostgreSQL's vector extension is enabled by [initialization SQL](deploy/init.sql),
but **P01 has no retrieval corpus**: ingestion/embeddings belong to P11-P13,
and MCP starts in P20. Those technologies are not faked or unnecessarily added.

## Architecture, safety and limitations

- [Original P01 specification](../PRDs/P01_minimal-bounded-task-agent_PRD.md)
- [Architecture and decisions](docs/architecture.md)
- [Threat model, residual risks and runbook](docs/security-and-runbook.md)
- [Validation and benchmark evidence](docs/verification.md)

**Single process / replica only.** A PostgreSQL advisory lock rejects overlapping
executors; interrupted work becomes `unknown_outcome`, never automatic success.
Cloud updates require a controlled executor stop and accept downtime.

This is a teaching implementation, not a certified production platform.
Enterprise OIDC, PostgreSQL RLS, immutable audits, durable distributed queues,
retention automation and production HA are explicitly deferred. Token guards are
not billing guarantees. Monetary cost, live Azure reliability and cloud network
policy require deployment-specific verification. Default API keys are local
development credentials; add identity-aware ingress before internet exposure.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This reference project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p01 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
