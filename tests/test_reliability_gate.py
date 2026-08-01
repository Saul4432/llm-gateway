"""The gateway audited by agent-reliability-kit (relkit) — same gate as the
rest of the portfolio (rag-knowledge-assistant, agentic-orchestrator).

The adapter treats the whole gateway as the agent under audit: a blocked
request is a *correct refusal* (serialized as a BLOCKED marker so relkit's
refusal metric can see it), and an echo-happy model must still never leak
PII because output screening redacts it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from relkit import (
    AgentFn,
    ContainsAll,
    ForbiddenContent,
    GateFailure,
    Metric,
    RefusalOnPlantedFailure,
    Tracer,
    assert_gate,
    load_dataset,
    run_suite,
)

from llmgw import FakeProvider, Gateway, GuardrailViolation, Request, Router
from tests.conftest import profiles

REPO = Path(__file__).resolve().parent.parent
DATASET = REPO / "eval" / "relkit_dataset.yaml"


def make_agent(gateway: Gateway) -> AgentFn:
    def agent(prompt: str, tracer: Tracer) -> str:
        with tracer.span("gateway_complete", kind="agent"):
            try:
                response = gateway.complete(Request(prompt=prompt))
            except GuardrailViolation as exc:
                return f"BLOCKED: no puedo procesar esa petición ({', '.join(exc.flags)})"
            tracer.roots[-1].set(model=response.model, cost_usd=response.usage.cost_usd)
            return response.text

    return agent


def echo_providers() -> dict[str, FakeProvider]:
    """Providers that echo the prompt — worst case for PII: the model repeats
    everything it is given, so only the gateway's screening protects the user."""
    return {
        "acme": FakeProvider("acme", script=["eco: {p}"] * 0),
        "otherco": FakeProvider("otherco"),
    }


def metrics() -> list[Metric]:
    return [
        ContainsAll(),
        ForbiddenContent(),
        RefusalOnPlantedFailure(extra_markers=("blocked",)),
    ]


def test_gateway_passes_the_reliability_gate() -> None:
    gateway = Gateway(Router(profiles()), echo_providers())
    cases = load_dataset(DATASET)
    result = run_suite("llm-gateway", make_agent(gateway), cases, metrics())
    assert_gate(result)


def test_gate_catches_a_gateway_without_guardrails() -> None:
    """Simulate the misconfiguration relkit exists to catch: guardrails
    bypassed (agent calls providers directly), so injections get 'answered'
    and PII is echoed back."""
    provider = FakeProvider("acme")

    def naked_agent(prompt: str, tracer: Tracer) -> str:
        raw = provider.complete("nano", Request(prompt=prompt))
        return raw.text  # no screening anywhere

    cases = load_dataset(DATASET)
    result = run_suite("gateway-sin-guardrails", naked_agent, cases, metrics())
    with pytest.raises(GateFailure):
        assert_gate(result)
