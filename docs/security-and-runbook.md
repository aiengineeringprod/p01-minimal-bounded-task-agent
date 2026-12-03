# Security, operations and residual risk

## Threat model

| Threat | Control | Evidence / residual risk |
|---|---|---|
| Spoofed tenant/caller | API key maps to server-side principal; body must match | Contract tests reject spoofing and cross-tenant reads/cancellation |
| Malicious model output | Extra fields forbidden; narrow arithmetic tools; progress and range policy | Unit tests reject shell-like actions, false finish, regression, malformed arguments |
| Replay / duplicate action | PostgreSQL unique tenant/key; payload fingerprint | Concurrent duplicate tests; changed payload yields 409 |
| Repudiation | Timestamped request/caller/purpose, trace ID and verified actions | Persisted PostgreSQL evidence; not append-only or signed |
| Information disclosure | No raw prompt/output logs, source allowlist, tenant filters | Source route excludes environment/config; database still needs access controls and encryption |
| Denial of service | Eight active jobs, max 64 steps, deadlines, request size bound in Nginx | Rate limits are process-local; add an Azure gateway/WAF for internet exposure |
| Elevation of privilege | No arbitrary execution, operator-only metrics, owner/operator cancellation | Same-tenant engineers may read tenant tasks; credential provisioning is an operator responsibility |
| Dependency outage | Explicit failure status, bounded safe retries, fail-closed paid inference | Timeout/cancellation tests; live provider unknown usage does not retry |
| Interrupted execution | Restart reconciliation to unknown_outcome | Recovery contract test; reconciliation needs operator review |

Development API keys are not an enterprise identity system. Use random keys, TLS,
rotation and an identity-aware gateway before external exposure. The Compose UI
binds only to loopback; API and database have no host-published ports. Do not place
secrets in request purpose. The UI keeps its key in memory, never localStorage.
Swagger does not persist authorization. Learning source is intentionally available
to authenticated users; remove that route from a non-educational product.

## Operator commands

From the project directory:

```sh
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:5181/health/ready
docker compose logs --tail=80 api
docker compose --profile test run --build --rm tests
docker compose stop
```

`stop` retains the PostgreSQL volume. Do not remove the volume to troubleshoot a
live tenant. Back up with your organization's PostgreSQL backup policy. A new
volume executes the pgvector initialization SQL; an existing database needs
`CREATE EXTENSION IF NOT EXISTS vector` from an authorized database owner.

### Failure triage

- **Docker unavailable:** start Docker Desktop, then rerun Compose.
- **Unresolved interpolation:** create `.env` and set both random secrets.
- **401:** use the exact `P01_API_KEY`; refresh clears browser authentication.
- **403:** send tenant/caller matching `/api/v1/session`; metrics require operator.
- **409:** use the original payload for retries or a fresh key for genuinely new work.
- **422:** inspect the named fields; values, steps, timeout and purpose are bounded.
- **429:** wait for active jobs to finish; do not increase worker/replica count.
- **Unknown outcome:** inspect persisted evidence; rerun only with a deliberate new
  key after reviewing the original outcome.
- **Azure dependency failure:** verify RBAC, endpoint, deployment, model support
  and quota; never switch to a fixture and call it a successful live-model run.
- **Database down:** readiness fails; restore connectivity and restart the API
  to reconcile interrupted tasks. A terminal persistence failure is explicitly logged.

Cancel using `POST /api/v1/tasks/{id}/cancel`. Cancellation interrupts a pending
local model await, but cannot undo inference already accepted by Azure, guarantee
zero token charges, or undo an already committed action.

## Production controls deliberately deferred

Enterprise OIDC/JWT, PostgreSQL RLS, durable job queues, immutable audit storage,
automated retention/deletion, per-tenant quotas, CI signing, private cloud
networking, high availability and automatic disaster recovery require later PRDs.
Inputs and evidence remain until an operator applies the organization's retention
policy; do not store personal or production-sensitive data in this lab.
