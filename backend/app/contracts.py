from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

Status = Literal[
    "queued",
    "running",
    "completed",
    "budget_exhausted",
    "timed_out",
    "cancelled",
    "policy_denied",
    "dependency_failed",
    "unknown_outcome",
    "failed",
]
TERMINAL = {
    "completed",
    "budget_exhausted",
    "timed_out",
    "cancelled",
    "policy_denied",
    "dependency_failed",
    "unknown_outcome",
    "failed",
}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Principal(Contract):
    tenant_id: str = Field(min_length=1, max_length=80)
    caller_id: str = Field(min_length=1, max_length=80)
    role: Literal["engineer", "operator"] = "engineer"


class TaskRequest(Contract):
    request_id: UUID = Field(default_factory=uuid4)
    tenant_id: str = Field(min_length=1, max_length=80)
    caller_id: str = Field(min_length=1, max_length=80)
    purpose: str = Field(min_length=5, max_length=200)
    mode: Literal["workflow", "agent"] = "agent"
    start: Annotated[int, Field(strict=True, ge=-1000, le=1000)] = 1
    target: Annotated[int, Field(strict=True, ge=-1000, le=1000)] = 23
    max_steps: int = Field(default=16, ge=1, le=64)
    timeout_seconds: float = Field(default=20, ge=0.1, le=120)
    max_retries: int = Field(default=1, ge=0, le=3)
    token_budget: int = Field(default=4096, ge=256, le=16384)


class Proposal(Contract):
    action: Literal["add", "double", "finish"]
    increment: Annotated[int, Field(strict=True, ge=-1, le=1)] = 0

    @model_validator(mode="after")
    def valid_arguments(self):
        if self.action == "add" and self.increment not in {-1, 1}:
            raise ValueError("add requires increment +1 or -1")
        if self.action != "add" and self.increment != 0:
            raise ValueError("only add accepts an increment")
        return self


class Evidence(Contract):
    sequence: int
    action: str
    before: int
    after: int
    verified: bool
    timestamp: datetime
    policy_version: str = "bounded-arithmetic/v1"


class Snapshot(Contract):
    status: Status = "queued"
    value: int
    steps: int = 0
    model_calls: int = 0
    retries: int = 0
    tokens: int = 0
    error_code: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class TaskView(Contract):
    id: UUID
    request: TaskRequest
    snapshot: Snapshot
    created_at: datetime
    updated_at: datetime
    cancel_requested: bool
    provider: str
    trace_id: str
    evidence_reference: str


class ErrorDetail(Contract):
    code: str
    message: str


class ErrorResponse(Contract):
    error: ErrorDetail
    request_id: str


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)
