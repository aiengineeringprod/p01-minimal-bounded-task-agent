import asyncio
import hmac
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .agent import execute
from .config import Settings
from .contracts import (
    DomainError,
    ErrorResponse,
    Principal,
    TaskRequest,
    TaskView,
)
from .providers import AzureProvider, FixtureProvider
from .store import Store
from .telemetry import configure_tracing, latency, outcomes, tracer

logger = logging.getLogger("p01")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


Identity = Annotated[Principal, Depends(authenticate)]
IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")
]


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        app.state.settings = configured
        app.state.store = Store(configured.database_url)
        app.state.jobs = {}
        app.state.submission_lock = asyncio.Lock()
        app.state.provider = (
            AzureProvider() if configured.provider == "azure" else FixtureProvider()
        )
        tracing = configure_tracing()
        try:
            await app.state.store.initialize()
            yield
        finally:
            jobs = list(app.state.jobs.values())
            for job in jobs:
                job.cancel()
            if jobs:
                await asyncio.gather(*jobs, return_exceptions=True)
            await app.state.store.close()
            if isinstance(app.state.provider, AzureProvider):
                app.state.provider.close()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P01 | Bounded Task Agent",
        version="1.0.0",
        description=(
            "Compare a fixed arithmetic workflow with a policy-gated LangGraph agent. "
            "All task operations require X-API-Key. Tenant and caller are bound to that key. "
            "POST uses Idempotency-Key; poll the returned task until terminal. "
            "No arbitrary shell, code execution, or user-supplied prompts are accepted."
        ),
        lifespan=lifespan,
        responses={
            code: {"model": ErrorResponse} for code in (400, 401, 403, 404, 409, 422, 429, 500, 503)
        },
        swagger_ui_parameters={"persistAuthorization": False},
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Do not echo request input (which can include sensitive metadata).
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        logger.warning("validation_rejected request_id=%s", request.state.request_id)
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error(
            "request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id
        )
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": "1.0.0"}

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await request.app.state.store.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready"}

    @app.get("/api/v1/session", tags=["Session"], summary="Authenticated identity and model mode")
    async def session(request: Request, principal: Identity) -> dict:
        return {**principal.model_dump(), "provider": request.app.state.settings.provider}

    @app.get("/metrics", tags=["Operations"], summary="Operator-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        if principal.role != "operator":
            raise DomainError(403, "OPERATOR_REQUIRED", "Metrics require an operator identity")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    async def run_task(task: TaskView):
        store = app.state.store
        task_id, tenant = str(task.id), task.request.tenant_id

        async def checkpoint(snapshot):
            with tracer.start_as_current_span("task.persist"):
                await store.save(task_id, tenant, snapshot)

        async def cancelled():
            return (await store.get(task_id, tenant)).cancel_requested

        start = time.monotonic()
        status = "unknown_outcome"
        try:
            with tracer.start_as_current_span("task.execute"):
                snapshot = await execute(
                    task.request,
                    app.state.provider,
                    checkpoint,
                    cancelled,
                )
                status = snapshot.status
        except asyncio.CancelledError:
            snapshot = (await store.get(task_id, tenant)).snapshot
            snapshot.status, snapshot.error_code = "cancelled", "EXECUTION_INTERRUPTED"
            await checkpoint(snapshot)
            status = snapshot.status
        except Exception as exc:
            # Task boundary: fail visibly, without logging model input or secrets.
            logger.error("task_failed task_id=%s type=%s", task_id, type(exc).__name__)
            snapshot = (await store.get(task_id, tenant)).snapshot
            snapshot.status, snapshot.error_code = "failed", "EXECUTION_FAILED"
            await checkpoint(snapshot)
            status = snapshot.status
        finally:
            latency.observe(time.monotonic() - start)
            outcomes.labels(mode=task.request.mode, status=status).inc()
            logger.info("task_finished task_id=%s status=%s", task_id, status)
            app.state.jobs.pop(task_id, None)

    def job_done(job: asyncio.Task):
        if not job.cancelled() and job.exception():
            logger.error(
                "task_persistence_failed type=%s; reconcile after restart",
                type(job.exception()).__name__,
            )

    @app.post(
        "/api/v1/tasks",
        response_model=TaskView,
        status_code=202,
        tags=["Tasks"],
        summary="Start one bounded, idempotent task",
    )
    async def submit(
        body: TaskRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: IdempotencyKey,
    ):
        if body.tenant_id != principal.tenant_id or body.caller_id != principal.caller_id:
            raise DomainError(
                403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential"
            )
        async with request.app.state.submission_lock:
            if len(request.app.state.jobs) >= 8:
                raise DomainError(429, "CAPACITY_EXHAUSTED", "Eight tasks active; retry later")
            with tracer.start_as_current_span("task.accept") as span:
                trace_id = f"{span.get_span_context().trace_id:032x}"
                task, created = await request.app.state.store.create(
                    body,
                    idempotency_key,
                    principal,
                    request.app.state.settings.provider if body.mode == "agent" else "workflow",
                    trace_id,
                )
                if created:
                    job = asyncio.create_task(run_task(task))
                    request.app.state.jobs[str(task.id)] = job
                    job.add_done_callback(job_done)
                else:
                    response.status_code = 200
                response.headers["Location"] = task.evidence_reference
                return task

    @app.get(
        "/api/v1/tasks",
        response_model=list[TaskView],
        tags=["Tasks"],
        summary="Latest 50 tasks in the authenticated tenant",
    )
    async def list_tasks(request: Request, principal: Identity):
        return await request.app.state.store.list(principal.tenant_id)

    @app.get(
        "/api/v1/tasks/{task_id}",
        response_model=TaskView,
        tags=["Tasks"],
        summary="Task status, limits and durable action evidence",
    )
    async def get_task(task_id: UUID, request: Request, principal: Identity):
        return await request.app.state.store.get(str(task_id), principal.tenant_id)

    @app.post(
        "/api/v1/tasks/{task_id}/cancel",
        response_model=TaskView,
        status_code=202,
        tags=["Tasks"],
        summary="Request cooperative cancellation",
    )
    async def cancel_task(task_id: UUID, request: Request, principal: Identity):
        task = await request.app.state.store.get(str(task_id), principal.tenant_id)
        if task.request.caller_id != principal.caller_id and principal.role != "operator":
            raise DomainError(403, "CALLER_REQUIRED", "Only the owner or an operator may cancel")
        task = await request.app.state.store.cancel(str(task_id), principal.tenant_id)
        job = request.app.state.jobs.get(str(task_id))
        if job and task.snapshot.status == "running":
            job.cancel()
        return task

    sources = {
        name: Path(__file__).parent / f"{name}.py"
        for name in ("agent", "providers", "contracts", "store", "main")
    }

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted learning source")
    async def code(module: str, principal: Identity) -> dict[str, str]:
        if module not in sources:
            raise DomainError(
                404, "MODULE_NOT_FOUND", "Choose agent, providers, contracts, store, main"
            )
        return {"module": f"app/{module}.py", "source": sources[module].read_text()}

    return app


app = create_app()
