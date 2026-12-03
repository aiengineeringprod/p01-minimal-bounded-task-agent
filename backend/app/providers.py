import os
from dataclasses import dataclass
from typing import Protocol

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import AzureChatOpenAI
from openai import APIConnectionError, APITimeoutError, RateLimitError
from pydantic import SecretStr, ValidationError

from .contracts import Proposal


class RetryableProviderError(Exception):
    pass


class InvalidProposalError(Exception):
    pass


class TokenReserveError(Exception):
    pass


@dataclass(frozen=True)
class Decision:
    proposal: Proposal
    tokens: int = 0


class Provider(Protocol):
    retry_safe: bool

    async def propose(self, value: int, target: int, remaining_tokens: int) -> Decision: ...


class FixtureProvider:
    """A transparent, deterministic test fixture; this is not LLM inference."""

    retry_safe = True

    async def propose(self, value: int, target: int, remaining_tokens: int) -> Decision:
        if value == target:
            return Decision(Proposal(action="finish"))
        if value != 0 and abs(target - 2 * value) < abs(target - value):
            return Decision(Proposal(action="double"))
        return Decision(Proposal(action="add", increment=1 if target > value else -1))


class AzureProvider:
    retry_safe = False

    def __init__(self):
        endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
        deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT")
        if not endpoint or not deployment:
            raise ValueError("Azure provider requires endpoint and deployment; no fixture fallback")
        key = os.getenv("AZURE_OPENAI_API_KEY")
        self.credential = None if key else DefaultAzureCredential()
        token_provider = (
            get_bearer_token_provider(
                self.credential, "https://cognitiveservices.azure.com/.default"
            )
            if self.credential
            else None
        )
        self.model = AzureChatOpenAI(
            azure_endpoint=endpoint,
            azure_deployment=deployment,
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"),
            api_key=SecretStr(key) if key else None,
            azure_ad_token_provider=token_provider,
            temperature=0,
            max_retries=0,
            timeout=10,
        )

    async def propose(self, value: int, target: int, remaining_tokens: int) -> Decision:
        # Reserve a conservative upper bound for the fixed prompt and response schema.
        if remaining_tokens < 1536:
            raise TokenReserveError("INSUFFICIENT_TOKEN_RESERVE")
        model = self.model.model_copy(update={"max_tokens": min(128, remaining_tokens - 1408)})
        structured = model.with_structured_output(Proposal, include_raw=True)
        try:
            output = await structured.ainvoke(
                [
                    SystemMessage(
                        content=(
                            "Choose one arithmetic action to reach the target. Allowed actions: "
                            "add with increment +1 or -1; double with increment 0; finish with "
                            "increment 0 only when value equals target. Return the schema only. "
                            "Do not give reasoning."
                        )
                    ),
                    HumanMessage(content=f"Current value: {value}. Target: {target}."),
                ]
            )
        except (APITimeoutError, APIConnectionError, RateLimitError) as exc:
            raise RetryableProviderError(type(exc).__name__) from exc
        except (ValidationError, OutputParserException) as exc:
            raise InvalidProposalError("MALFORMED_PROPOSAL") from exc
        if output.get("parsing_error") or not isinstance(output.get("parsed"), Proposal):
            raise InvalidProposalError("MALFORMED_PROPOSAL")
        usage = output["raw"].usage_metadata
        if usage is None:
            raise InvalidProposalError("MISSING_TOKEN_USAGE")
        return Decision(output["parsed"], usage["total_tokens"])

    def close(self):
        if self.credential:
            self.credential.close()
