import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from .contracts import Evidence, Proposal, Snapshot, TaskRequest
from .providers import InvalidProposalError, Provider, RetryableProviderError, TokenReserveError
from .telemetry import tracer


class AgentState(TypedDict):
    snapshot: Snapshot


Checkpoint = Callable[[Snapshot], Awaitable[None]]
Cancellation = Callable[[], Awaitable[bool]]


def apply_proposal(value: int, target: int, proposal: Proposal) -> int:
    if proposal.action == "finish":
        if value != target:
            raise InvalidProposalError("UNVERIFIED_COMPLETION")
        return value
    candidate = value + proposal.increment if proposal.action == "add" else value * 2
    if not -1000 <= candidate <= 1000:
        raise InvalidProposalError("VALUE_OUT_OF_BOUNDS")
    if abs(target - candidate) >= abs(target - value):
        raise InvalidProposalError("NON_PROGRESSING_ACTION")
    return candidate


async def execute(
    request: TaskRequest,
    provider: Provider,
    checkpoint: Checkpoint,
    cancelled: Cancellation,
) -> Snapshot:
    snapshot = Snapshot(status="running", value=request.start)

    async def step(state: AgentState) -> AgentState:
        current = state["snapshot"]
        if await cancelled():
            current.status, current.error_code = "cancelled", "CANCELLED_BY_CALLER"
        elif current.value == request.target:
            current.status = "completed"
        elif current.steps >= request.max_steps:
            current.status, current.error_code = "budget_exhausted", "STEP_BUDGET_EXHAUSTED"
        else:
            try:
                with tracer.start_as_current_span("agent.decide"):
                    if request.mode == "workflow":
                        proposal = Proposal(
                            action="add", increment=1 if request.target > current.value else -1
                        )
                    else:
                        for attempt in range(request.max_retries + 1):
                            current.model_calls += 1
                            try:
                                decision = await provider.propose(
                                    current.value,
                                    request.target,
                                    request.token_budget - current.tokens,
                                )
                                current.tokens += decision.tokens
                                proposal = Proposal.model_validate(decision.proposal.model_dump())
                                break
                            except RetryableProviderError:
                                # An unmetered failed call may still have consumed tokens.
                                # Do not retry paid calls with unknown usage.
                                if not provider.retry_safe:
                                    current.status = "dependency_failed"
                                    current.error_code = "UNKNOWN_MODEL_USAGE"
                                    await checkpoint(current)
                                    return {"snapshot": current}
                                if attempt == request.max_retries:
                                    raise
                                current.retries += 1
                                await asyncio.sleep(0.05 * (2**attempt))
                if await cancelled():
                    current.status, current.error_code = "cancelled", "CANCELLED_BY_CALLER"
                elif current.tokens > request.token_budget:
                    current.status, current.error_code = (
                        "budget_exhausted",
                        "TOKEN_BUDGET_EXHAUSTED",
                    )
                else:
                    with tracer.start_as_current_span("agent.validate_act_verify"):
                        before = current.value
                        current.value = apply_proposal(before, request.target, proposal)
                        current.steps += 1
                        current.evidence.append(
                            Evidence(
                                sequence=current.steps,
                                action=proposal.action,
                                before=before,
                                after=current.value,
                                verified=True,
                                timestamp=datetime.now(UTC),
                            )
                        )
                        if current.value == request.target:
                            current.status = "completed"
            except TokenReserveError as exc:
                current.status, current.error_code = "budget_exhausted", str(exc)
            except InvalidProposalError as exc:
                current.status, current.error_code = "policy_denied", str(exc)
            except ValidationError:
                current.status, current.error_code = "policy_denied", "MALFORMED_PROPOSAL"
            except RetryableProviderError:
                current.status, current.error_code = (
                    "dependency_failed",
                    "PROVIDER_RETRIES_EXHAUSTED",
                )
        await checkpoint(current)
        return {"snapshot": current}

    graph = StateGraph(AgentState)
    graph.add_node("bounded_step", step)
    graph.add_edge(START, "bounded_step")
    graph.add_conditional_edges(
        "bounded_step",
        lambda state: "continue" if state["snapshot"].status == "running" else "stop",
        {"continue": "bounded_step", "stop": END},
    )
    compiled = graph.compile()
    try:
        async with asyncio.timeout(request.timeout_seconds):
            await checkpoint(snapshot)
            result = await compiled.ainvoke(
                {"snapshot": snapshot}, config={"recursion_limit": request.max_steps + 5}
            )
            return result["snapshot"]
    except TimeoutError:
        snapshot.status, snapshot.error_code = "timed_out", "DEADLINE_EXCEEDED"
        await checkpoint(snapshot)
        return snapshot
