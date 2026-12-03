import asyncio
import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.contracts import Principal
from app.main import create_app
from app.providers import Decision

KEY_A = "test-a-" + "a" * 40
KEY_B = "test-b-" + "b" * 40
KEY_VIEWER = "test-viewer-" + "c" * 40


@pytest.fixture
async def client():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url or not url.rsplit("/", 1)[-1].startswith("p01_test"):
        pytest.fail("Set TEST_DATABASE_URL to an isolated PostgreSQL database named p01_test*")
    tenant = f"test-{uuid4()}"
    settings = Settings(
        url,
        {
            KEY_A: Principal(tenant_id=tenant, caller_id="engineer", role="operator"),
            KEY_B: Principal(tenant_id=f"other-{tenant}", caller_id="other"),
            KEY_VIEWER: Principal(tenant_id=tenant, caller_id="viewer"),
        },
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            yield http, app, tenant


def body(tenant, **changes):
    return {
        "tenant_id": tenant,
        "caller_id": "engineer",
        "purpose": "Contract validation",
        **changes,
    }


def headers(key=KEY_A, idem=None):
    result = {"X-API-Key": key}
    if idem:
        result["Idempotency-Key"] = idem
    return result


async def terminal(http, task_id):
    for _ in range(100):
        response = await http.get(f"/api/v1/tasks/{task_id}", headers=headers())
        task = response.json()
        if task["snapshot"]["status"] not in {"queued", "running"}:
            return task
        await asyncio.sleep(0.02)
    pytest.fail("Task did not terminate within two seconds")


async def test_authentication_and_health(client):
    http, _, _ = client
    assert (await http.get("/health/ready")).status_code == 200
    response = await http.get("/api/v1/tasks")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


async def test_completion_and_durable_evidence(client):
    http, app, tenant = client
    response = await http.post("/api/v1/tasks", json=body(tenant), headers=headers(idem="complete"))
    assert response.status_code == 202
    task = await terminal(http, response.json()["id"])
    assert task["snapshot"]["status"] == "completed"
    assert task["snapshot"]["value"] == 23
    assert len(task["trace_id"]) == 32
    saved = await app.state.store.get(task["id"], tenant)
    assert len(saved.snapshot.evidence) == saved.snapshot.steps > 0


async def test_concurrent_idempotency_executes_once(client):
    http, _, tenant = client
    responses = await asyncio.gather(
        *[
            http.post("/api/v1/tasks", json=body(tenant), headers=headers(idem="duplicate"))
            for _ in range(4)
        ]
    )
    assert sorted(response.status_code for response in responses) == [200, 200, 200, 202]
    assert len({response.json()["id"] for response in responses}) == 1
    await terminal(http, responses[0].json()["id"])


async def test_idempotency_conflict(client):
    http, _, tenant = client
    await http.post("/api/v1/tasks", json=body(tenant), headers=headers(idem="conflict"))
    response = await http.post(
        "/api/v1/tasks",
        json=body(tenant, target=10),
        headers=headers(idem="conflict"),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


async def test_tenant_spoofing_and_isolation(client):
    http, _, tenant = client
    spoofed = await http.post(
        "/api/v1/tasks",
        json=body("another-tenant"),
        headers=headers(idem="spoof"),
    )
    assert spoofed.status_code == 403
    own = await http.post("/api/v1/tasks", json=body(tenant), headers=headers(idem="own"))
    task_id = own.json()["id"]
    assert (await http.get(f"/api/v1/tasks/{task_id}", headers=headers(KEY_B))).status_code == 404
    assert (await http.get("/api/v1/tasks", headers=headers(KEY_B))).json() == []
    assert (
        await http.post(
            f"/api/v1/tasks/{task_id}/cancel",
            headers=headers(KEY_B),
        )
    ).status_code == 404


async def test_validation_contract_and_allowlisted_source(client):
    http, _, tenant = client
    response = await http.post(
        "/api/v1/tasks",
        json=body(tenant, max_steps=0),
        headers=headers(idem="invalid"),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert (await http.get("/api/v1/code/config", headers=headers())).status_code == 404
    source = await http.get("/api/v1/code/agent", headers=headers())
    assert "StateGraph" in source.json()["source"]


async def test_operator_metrics_and_openapi(client):
    http, _, _ = client
    assert (await http.get("/metrics", headers=headers(KEY_VIEWER))).status_code == 403
    assert "p01_task_duration_seconds" in (await http.get("/metrics", headers=headers())).text
    schema = (await http.get("/openapi.json")).json()
    assert schema["components"]["securitySchemes"]["APIKeyHeader"]["name"] == "X-API-Key"
    assert "/api/v1/tasks/{task_id}/cancel" in schema["paths"]


async def test_cancellation_and_owner_policy(client):
    http, app, tenant = client
    from app.contracts import Proposal

    class SlowProvider:
        async def propose(self, value, target, remaining_tokens):
            await asyncio.sleep(10)
            return Decision(Proposal(action="add", increment=1))

    app.state.provider = SlowProvider()
    response = await http.post("/api/v1/tasks", json=body(tenant), headers=headers(idem="cancel"))
    task_id = response.json()["id"]
    await asyncio.sleep(0.05)
    denied = await http.post(f"/api/v1/tasks/{task_id}/cancel", headers=headers(KEY_VIEWER))
    assert denied.status_code == 403
    accepted = await http.post(f"/api/v1/tasks/{task_id}/cancel", headers=headers())
    assert accepted.status_code == 202
    result = await terminal(http, task_id)
    assert result["snapshot"]["status"] == "cancelled"
    assert (
        await http.post(
            f"/api/v1/tasks/{task_id}/cancel",
            headers=headers(),
        )
    ).status_code == 409


async def test_unknown_outcome_on_executor_restart(client):
    http, app, tenant = client
    from app.contracts import TaskRequest

    task, _ = await app.state.store.create(
        TaskRequest.model_validate(body(tenant)),
        "restart",
        app.state.settings.auth_keys[KEY_A],
        "fixture",
        "0" * 32,
    )
    await app.state.store.close()
    await app.state.store.initialize()
    result = await app.state.store.get(str(task.id), tenant)
    assert result.snapshot.status == "unknown_outcome"
    assert result.snapshot.error_code == "EXECUTOR_RESTARTED"
