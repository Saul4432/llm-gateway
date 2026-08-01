"""Core data models: model profiles, requests, responses.

Everything the gateway routes on is declared data (cost, latency, tags) —
never hardcoded conditionals per provider. Adding a model is adding a profile.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Capability(str, Enum):
    """What a request needs and a model offers."""

    fast = "fast"
    cheap = "cheap"
    reasoning = "reasoning"
    vision = "vision"
    long_context = "long_context"
    spanish = "spanish"


class ModelProfile(BaseModel):
    """Declarative description of one routable model."""

    name: str
    provider: str
    input_cost_per_mtok: float = Field(gt=0)  # USD per million input tokens
    output_cost_per_mtok: float = Field(gt=0)
    typical_latency_ms: float = Field(gt=0)
    context_window: int = Field(gt=0)
    capabilities: set[Capability] = Field(default_factory=set)
    quality_rank: int = Field(ge=1, description="1 = best quality in the registry")

    def estimate_cost_usd(self, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens * self.input_cost_per_mtok + output_tokens * self.output_cost_per_mtok
        ) / 1_000_000


class Request(BaseModel):
    """A completion request as the gateway sees it."""

    prompt: str
    client_id: str = "default"
    require: set[Capability] = Field(default_factory=set)
    max_cost_usd: float | None = Field(default=None, gt=0)
    max_latency_ms: float | None = Field(default=None, gt=0)
    est_input_tokens: int = Field(default=500, gt=0)
    est_output_tokens: int = Field(default=500, gt=0)


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class Response(BaseModel):
    """What the gateway returns: the text plus full accounting."""

    text: str
    model: str
    provider: str
    usage: Usage
    latency_ms: float = 0.0
    cached: bool = False
    fallbacks_used: int = 0
    guardrail_flags: list[str] = Field(default_factory=list)
