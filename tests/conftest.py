"""Shared fixtures: a three-model registry across two fake providers."""

from __future__ import annotations

import pytest

from llmgw import Capability, FakeProvider, ModelProfile, Router, Strategy


def profiles() -> list[ModelProfile]:
    return [
        ModelProfile(
            name="nano",
            provider="acme",
            input_cost_per_mtok=0.1,
            output_cost_per_mtok=0.4,
            typical_latency_ms=150,
            context_window=16_000,
            capabilities={Capability.fast, Capability.cheap, Capability.spanish},
            quality_rank=3,
        ),
        ModelProfile(
            name="medio",
            provider="acme",
            input_cost_per_mtok=1.0,
            output_cost_per_mtok=4.0,
            typical_latency_ms=400,
            context_window=128_000,
            capabilities={Capability.fast, Capability.reasoning, Capability.spanish},
            quality_rank=2,
        ),
        ModelProfile(
            name="grande",
            provider="otherco",
            input_cost_per_mtok=5.0,
            output_cost_per_mtok=20.0,
            typical_latency_ms=1200,
            context_window=200_000,
            capabilities={
                Capability.reasoning,
                Capability.vision,
                Capability.long_context,
                Capability.spanish,
            },
            quality_rank=1,
        ),
    ]


@pytest.fixture()
def router() -> Router:
    return Router(profiles(), strategy=Strategy.cost)


@pytest.fixture()
def providers() -> dict[str, FakeProvider]:
    return {"acme": FakeProvider("acme"), "otherco": FakeProvider("otherco")}
