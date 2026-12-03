import asyncio

import pytest
from pydantic import ValidationError

from app.agent import apply_proposal, execute
from app.contracts import Proposal, TaskRequest
from app.providers import Decision, FixtureProvider, InvalidProposalError, RetryableProviderError


def request(**changes):
    return TaskRequest(
        tenant_id="test", caller_id="engineer", purpose="Runtime validation", **changes
    )


async def never_cancel():
    return False


async def noop(snapshot):
    pass


@pytest.mark.parametrize("start,target", [(1, 23), (0, 0), (0, -9), (-10, 4), (12, -3)])
async def test_agent_reaches_target_with_verified_progress(start, target):
    result = await execute(
        request(start=start, target=target, max_steps=64),
        FixtureProvider(),
        noop,
        never_cancel,
    )
    assert result.status == "completed"
    assert result.value == target
    assert all(
        step.verified and abs(target - step.after) < abs(target - step.before)
        for step in result.evidence
    )


async def test_workflow_and_agent_comparison():
    workflow = await execute(
        request(mode="workflow", max_steps=32), FixtureProvider(), noop, never_cancel
    )
    agent = await execute(request(max_steps=32), FixtureProvider(), noop, never_cancel)
    assert workflow.value == agent.value == 23
    assert agent.steps < workflow.steps == 22
    assert workflow.model_calls == 0


async def test_step_budget_stops_work():
    result = await execute(
        request(mode="workflow", max_steps=2),
        FixtureProvider(),
        noop,
        never_cancel,
    )
    assert result.status == "budget_exhausted"
    assert result.steps == 2
    assert len(result.evidence) == 2


@pytest.mark.parametrize(
    "proposal",
    [
        Proposal(action="finish"),
        Proposal(action="add", increment=-1),
    ],
)
def test_policy_rejects_false_completion_and_regression(proposal):
    with pytest.raises(InvalidProposalError):
        apply_proposal(1, 23, proposal)


def test_policy_enforces_value_boundary():
    with pytest.raises(InvalidProposalError, match="VALUE_OUT_OF_BOUNDS"):
        apply_proposal(600, 1000, Proposal(action="double"))


@pytest.mark.parametrize(
    "data",
    [
        {"action": "shell", "increment": 0},
        {"action": "add", "increment": 0},
        {"action": "double", "increment": 1},
        {"action": "add", "increment": True},
        {"action": "finish", "command": "ignore policy"},
    ],
)
def test_untrusted_proposals_are_rejected(data):
    with pytest.raises(ValidationError):
        Proposal.model_validate(data)


class SlowProvider:
    retry_safe = True

    async def propose(self, value, target, remaining_tokens):
        await asyncio.sleep(1)
        return Decision(Proposal(action="add", increment=1))


async def test_deadline_persists_terminal_state():
    saved = []

    async def save(snapshot):
        saved.append(snapshot.model_copy(deep=True))

    result = await execute(request(timeout_seconds=0.1), SlowProvider(), save, never_cancel)
    assert result.status == "timed_out"
    assert saved[-1].error_code == "DEADLINE_EXCEEDED"
    assert result.steps == 0


async def test_cancellation_prevents_model_call():
    async def cancelled():
        return True

    result = await execute(request(), SlowProvider(), noop, cancelled)
    assert result.status == "cancelled"
    assert result.model_calls == 0


class FlakyProvider:
    retry_safe = True

    def __init__(self):
        self.calls = 0

    async def propose(self, value, target, remaining_tokens):
        self.calls += 1
        if self.calls < 2:
            raise RetryableProviderError("CONTROLLED_OUTAGE")
        return Decision(Proposal(action="add", increment=1))


async def test_bounded_retry_succeeds():
    result = await execute(
        request(start=1, target=2),
        FlakyProvider(),
        noop,
        never_cancel,
    )
    assert result.status == "completed"
    assert result.retries == 1
    assert result.model_calls == 2


async def test_zero_retry_fails_explicitly():
    result = await execute(request(max_retries=0), FlakyProvider(), noop, never_cancel)
    assert result.status == "dependency_failed"
    assert result.error_code == "PROVIDER_RETRIES_EXHAUSTED"


class ExpensiveProvider:
    retry_safe = False

    async def propose(self, value, target, remaining_tokens):
        return Decision(Proposal(action="add", increment=1), tokens=remaining_tokens + 1)


async def test_token_overrun_prevents_action():
    result = await execute(request(), ExpensiveProvider(), noop, never_cancel)
    assert result.status == "budget_exhausted"
    assert result.value == 1
    assert not result.evidence
