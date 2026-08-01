"""llm-gateway — cost-aware routing, budgets, failover and guardrails for LLMs."""

from llmgw.budget import BudgetExceeded, BudgetLedger
from llmgw.cache import ResponseCache, cache_key
from llmgw.gateway import AllProvidersFailed, Gateway
from llmgw.guardrails import (
    Action,
    GuardrailViolation,
    Verdict,
    screen_input,
    screen_output,
)
from llmgw.metrics import GatewayMetrics
from llmgw.models import Capability, ModelProfile, Request, Response, Usage
from llmgw.providers import (
    BadRequestError,
    FakeProvider,
    Provider,
    ProviderError,
    ProviderServerError,
    ProviderTimeout,
    RateLimitError,
    RawCompletion,
)
from llmgw.router import NoEligibleModel, Router, Strategy

__version__ = "0.1.0"

__all__ = [
    "Action",
    "AllProvidersFailed",
    "BadRequestError",
    "BudgetExceeded",
    "BudgetLedger",
    "Capability",
    "FakeProvider",
    "Gateway",
    "GatewayMetrics",
    "GuardrailViolation",
    "ModelProfile",
    "NoEligibleModel",
    "Provider",
    "ProviderError",
    "ProviderServerError",
    "ProviderTimeout",
    "RateLimitError",
    "RawCompletion",
    "Request",
    "Response",
    "ResponseCache",
    "Router",
    "Strategy",
    "Usage",
    "Verdict",
    "cache_key",
    "screen_input",
    "screen_output",
]
