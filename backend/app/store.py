from __future__ import annotations  # defers annotations: a class in this module defines a method named list
import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, String, UniqueConstraint, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .contracts import DomainError, Principal, Snapshot, TaskRequest, TaskView


class Base(DeclarativeBase):
    pass


class Task(Base):
    __tablename__ = "tasks_v1"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_task_tenant_key"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    caller_id: Mapped[str] = mapped_column(String(80))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    request: Mapped[dict] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    trace_id: Mapped[str] = mapped_column(String(32))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def task_view(row: Task) -> TaskView:
    return TaskView(
        id=row.id,
        request=TaskRequest.model_validate(row.request),
        snapshot=Snapshot.model_validate(row.snapshot),
        created_at=row.created_at,
        updated_at=row.updated_at,
        cancel_requested=row.cancel_requested,
        provider=row.provider,
        trace_id=row.trace_id,
        evidence_reference=f"/api/v1/tasks/{row.id}",
    )


class Store:
    def __init__(self, database_url: str):
        self.engine = create_async_engine(
            database_url,
            pool_pre_ping=True,
            pool_timeout=5,
            connect_args={"timeout": 5, "command_timeout": 5},
        )
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def initialize(self):
        async with self.engine.begin() as connection:
            # One replica only: refuse another executor against this database.
            locked = await connection.scalar(text("SELECT pg_try_advisory_lock(101001)"))
            if not locked:
                raise RuntimeError("P01 supports one executor; another instance holds its lock")
            # Retain this session-level lock outside the connection pool.
            await connection.execute(text("SELECT pg_advisory_unlock(101001)"))
            await connection.run_sync(Base.metadata.create_all)
        self.lock_connection = await self.engine.connect()
        locked = await self.lock_connection.scalar(text("SELECT pg_try_advisory_lock(101001)"))
        if not locked:
            await self.lock_connection.close()
            raise RuntimeError("Another P01 executor acquired the database lock")
        async with self.sessions() as session, session.begin():
            rows = (
                await session.scalars(select(Task).where(Task.status.in_(["queued", "running"])))
            ).all()
            for row in rows:
                snapshot = Snapshot.model_validate(row.snapshot)
                snapshot.status, snapshot.error_code = "unknown_outcome", "EXECUTOR_RESTARTED"
                row.snapshot = snapshot.model_dump(mode="json")
                row.status = snapshot.status
                row.updated_at = datetime.now(UTC)

    async def close(self):
        if hasattr(self, "lock_connection"):
            await self.lock_connection.execute(text("SELECT pg_advisory_unlock(101001)"))
            await self.lock_connection.close()
        await self.engine.dispose()

    async def ready(self):
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def create(
        self, request: TaskRequest, key: str, principal: Principal, provider: str, trace_id: str
    ) -> tuple[TaskView, bool]:
        payload = request.model_dump(mode="json", exclude={"request_id"})
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        now = datetime.now(UTC)
        row = Task(
            id=str(uuid4()),
            tenant_id=principal.tenant_id,
            caller_id=principal.caller_id,
            idempotency_key=key,
            fingerprint=fingerprint,
            request=request.model_dump(mode="json"),
            snapshot=Snapshot(value=request.start).model_dump(mode="json"),
            status="queued",
            provider=provider,
            trace_id=trace_id,
            created_at=now,
            updated_at=now,
        )
        async with self.sessions() as session:
            session.add(row)
            try:
                await session.commit()
                return task_view(row), True
            except IntegrityError:
                await session.rollback()
                previous = await session.scalar(
                    select(Task).where(
                        Task.tenant_id == principal.tenant_id,
                        Task.idempotency_key == key,
                    )
                )
                if previous is None:
                    raise
                if previous.fingerprint != fingerprint or previous.caller_id != principal.caller_id:
                    raise DomainError(
                        409,
                        "IDEMPOTENCY_CONFLICT",
                        "Key was used with a different request or caller",
                    ) from None
                return task_view(previous), False

    async def get(self, task_id: str, tenant: str) -> TaskView:
        async with self.sessions() as session:
            row = await session.scalar(
                select(Task).where(
                    Task.id == task_id,
                    Task.tenant_id == tenant,
                )
            )
            if row is None:
                raise DomainError(404, "TASK_NOT_FOUND", "Task is not available in this tenant")
            return task_view(row)

    async def list(self, tenant: str) -> list[TaskView]:
        async with self.sessions() as session:
            rows = (
                await session.scalars(
                    select(Task)
                    .where(Task.tenant_id == tenant)
                    .order_by(Task.created_at.desc())
                    .limit(50)
                )
            ).all()
            return [task_view(row) for row in rows]

    async def save(self, task_id: str, tenant: str, snapshot: Snapshot):
        async with self.sessions() as session, session.begin():
            await session.execute(
                update(Task)
                .where(
                    Task.id == task_id,
                    Task.tenant_id == tenant,
                )
                .values(
                    snapshot=snapshot.model_dump(mode="json"),
                    status=snapshot.status,
                    updated_at=datetime.now(UTC),
                )
            )

    async def cancel(self, task_id: str, tenant: str) -> TaskView:
        async with self.sessions() as session, session.begin():
            row = await session.scalar(
                select(Task)
                .where(
                    Task.id == task_id,
                    Task.tenant_id == tenant,
                )
                .with_for_update()
            )
            if row is None:
                raise DomainError(404, "TASK_NOT_FOUND", "Task is not available in this tenant")
            if row.status not in {"queued", "running"}:
                raise DomainError(409, "TASK_TERMINAL", "A terminal task cannot be cancelled")
            row.cancel_requested = True
            row.updated_at = datetime.now(UTC)
            return task_view(row)
