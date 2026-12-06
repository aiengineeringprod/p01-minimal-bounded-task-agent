# Verification evidence

## Committed-checkout reproduction (2026-12-06)

A [fresh local committed clone](../../../quality/clean-checkout-checks/20261206T073952Z-efda9f/p01/results.json)
passed **34 backend, 2 frontend and 1 browser tests**, with zero skips.
The checkout matched the recorded release fingerprint, installed locked frontend
dependencies without copying local caches or `.env`, and remained clean after
fixture CI. Owned Compose resources and the temporary checkout were removed.
This is not remote-fetch, hosted Actions, cold-cache or live Azure evidence.

Recorded on 2026-12-03, macOS 27.2.1 / Apple Silicon.

## Verified

- Python 3.11 isolated virtualenv; PostgreSQL 17.11 isolated loopback cluster.
- **34 passing backend tests:** unit and PostgreSQL API/contract tests, including adversarial input
  rejection, authentication, tenant isolation, duplicate submission, owner-only
  cancellation, timeout, retry and executor-restart uncertainty.
- **2 passing React quiz tests:** scoring/reset and incorrect-answer handling.
  TypeScript check and Vite production build also passed.
- Chromium actual HTTP end-to-end flow against the production frontend preview
  and real FastAPI/PostgreSQL services. Both strategies completed target 23.
  The test also exercised knowledge menus, live source, embedded Swagger,
  reduced-motion rendering, seven questions in each of all four learning tracks,
  mobile overflow and disconnect; no page errors.
- Five screenshots persisted under `docs/screenshots/`.
- `docker compose --profile test config --quiet` passed.
- Azure Bicep template compiled successfully with the official standalone compiler.
- Frontend dependency installation reported zero audit findings.
- Actual OpenAPI exported to `api/openapi.json`.

See test source for executable assertions, rather than treating this report as
a substitute for rerunning tests.

## Declared fixture benchmark

[Raw results](../eval/results.json) were produced by `eval/benchmark.py`.
Start value 1; targets 9,17,23,31; workflow and fixture agent; four repetitions per
mode/target; 32 total requests; four concurrent clients; 20 ms polling; max 64
steps; no live inference. Client timing includes HTTP and polling overhead.

| Metric | Measured |
|---|---:|
| Completed | 32 / 32 |
| p50 | 0.155 s |
| p95 | 0.381 s |
| p99 | 0.408 s |
| Throughput | 21.07 tasks/s |

This small local sample is reproducible teaching evidence, not a scalability
claim, model-quality evaluation or statistically rigorous tail-latency guarantee.
Fixture provider decisions use zero paid tokens. No cloud cost is estimated.

## Blocked / not verified

- **Docker runtime:** Desktop's API timed out. Normal and user-approved forced
  restarts did not restore it. No successful container build/start is claimed.
  Compose targets PostgreSQL 16/pgvector; native validation used PostgreSQL 17
  and did not verify the container's pgvector extension.
- **Jaeger/OTLP:** Compose config includes the collector, but querying exported
  traces was blocked by Docker. Persisted action receipts were verified instead.
- **Azure:** no subscription resources created, no deployment, no paid inference
  or embedding calls. Provider contract tests are mocked adapter tests only.
- **Cloud Bicep:** compilation is not an Azure what-if, ARM policy check,
  networking test, RBAC propagation test or real cloud deployment.

The native fallback cluster, virtualenv and colon-free UI-test workspace were
isolated under the Copilot session folder. They are validation infrastructure,
not part of the submitted project. Temporary services are stopped after checking.
