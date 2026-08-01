"""Routing: pick the right model for a request from declared profiles.

Selection is a pure function over data — filter by hard constraints
(capabilities, context, latency, per-request cost cap), then order by
strategy. No provider-specific branches anywhere.
"""

from __future__ import annotations

from enum import Enum

from llmgw.models import ModelProfile, Request


class NoEligibleModel(Exception):
    """No registered model satisfies the request's hard constraints."""


class Strategy(str, Enum):
    cost = "cost"  # cheapest capable model
    latency = "latency"  # fastest capable model
    quality = "quality"  # best-ranked capable model


class Router:
    def __init__(self, profiles: list[ModelProfile], strategy: Strategy = Strategy.cost) -> None:
        if not profiles:
            raise ValueError("router needs at least one model profile")
        names = [p.name for p in profiles]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"duplicate model profiles: {duplicates}")
        self.profiles = list(profiles)
        self.strategy = strategy

    def eligible(self, request: Request) -> list[ModelProfile]:
        """Models that satisfy every hard constraint of the request."""
        out: list[ModelProfile] = []
        needed_context = request.est_input_tokens + request.est_output_tokens
        for profile in self.profiles:
            if not request.require <= profile.capabilities:
                continue
            if profile.context_window < needed_context:
                continue
            if request.max_latency_ms is not None and (
                profile.typical_latency_ms > request.max_latency_ms
            ):
                continue
            if request.max_cost_usd is not None and (
                profile.estimate_cost_usd(request.est_input_tokens, request.est_output_tokens)
                > request.max_cost_usd
            ):
                continue
            out.append(profile)
        return out

    def route(self, request: Request) -> list[ModelProfile]:
        """Eligible models ordered by strategy — position 0 is the pick,
        the rest is the fallback order."""
        candidates = self.eligible(request)
        if not candidates:
            raise NoEligibleModel(
                f"no model satisfies require={sorted(c.value for c in request.require)} "
                f"max_cost={request.max_cost_usd} max_latency={request.max_latency_ms}"
            )
        if self.strategy is Strategy.cost:
            key = lambda p: p.estimate_cost_usd(  # noqa: E731
                request.est_input_tokens, request.est_output_tokens
            )
        elif self.strategy is Strategy.latency:
            key = lambda p: p.typical_latency_ms  # noqa: E731
        else:
            key = lambda p: p.quality_rank  # noqa: E731
        return sorted(candidates, key=key)
