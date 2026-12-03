from types import SimpleNamespace

import pytest

from app.agent import execute
from app.contracts import Proposal, TaskRequest
from app.providers import (
    AzureProvider,
    InvalidProposalError,
    RetryableProviderError,
    TokenReserveError,
)


@pytest.fixture
def azure(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://unit-test.openai.azure.com/")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "test-deployment")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "unit-test-placeholder-not-a-credential")
    return AzureProvider()


async def test_azure_requires_configuration_without_fixture_fallback(monkeypatch):
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_DEPLOYMENT", raising=False)
    with pytest.raises(ValueError, match="requires endpoint"):
        AzureProvider()


async def test_insufficient_azure_reserve_prevents_inference(azure):
    with pytest.raises(TokenReserveError):
        await azure.propose(1, 23, 1000)


async def test_azure_structured_contract_and_usage(azure, monkeypatch):
    updates = []

    class Model:
        def model_copy(self, *, update):
            updates.append(update)
            return self

        def with_structured_output(self, schema, *, include_raw):
            assert schema is Proposal
            assert include_raw is True
            return self

        async def ainvoke(self, messages):
            assert len(messages) == 2
            return {
                "parsed": Proposal(action="double"),
                "raw": SimpleNamespace(usage_metadata={"total_tokens": 150}),
                "parsing_error": None,
            }

    monkeypatch.setattr(azure, "model", Model())
    decision = await azure.propose(1, 23, 4096)
    assert decision.proposal.action == "double"
    assert decision.tokens == 150
    assert updates == [{"max_tokens": 128}]


async def test_azure_malformed_output_is_not_executed(azure, monkeypatch):
    class Model:
        def model_copy(self, *, update):
            return self

        def with_structured_output(self, *args, **kwargs):
            return self

        async def ainvoke(self, messages):
            return {"parsed": None, "parsing_error": ValueError("untrusted")}

    monkeypatch.setattr(azure, "model", Model())
    with pytest.raises(InvalidProposalError, match="MALFORMED_PROPOSAL"):
        await azure.propose(1, 23, 4096)


async def test_paid_unknown_usage_is_never_retried():
    class PaidFailure:
        retry_safe = False

        async def propose(self, value, target, remaining_tokens):
            raise RetryableProviderError("CONTROLLED_PAID_CALL_FAILURE")

    async def checkpoint(snapshot):
        pass

    async def cancelled():
        return False

    task = TaskRequest(
        tenant_id="test",
        caller_id="test",
        purpose="Verify paid-call limits",
        max_retries=3,
    )
    result = await execute(task, PaidFailure(), checkpoint, cancelled)
    assert result.status == "dependency_failed"
    assert result.error_code == "UNKNOWN_MODEL_USAGE"
    assert result.model_calls == 1
    assert result.retries == 0
    assert result.steps == 0
