# llm-gateway (`llmgw`)

**Cost-aware LLM gateway: capability routing, per-client budgets, provider failover, Spanish-market guardrails and Prometheus metrics — zero API keys required to test.**

[![CI](https://github.com/Saul4432/llm-gateway/actions/workflows/ci.yml/badge.svg)](https://github.com/Saul4432/llm-gateway/actions)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)
![Typed](https://img.shields.io/badge/typing-mypy%20strict-informational)
![License](https://img.shields.io/badge/license-MIT-green)

75%+ of teams running LLMs in production use **multiple models**, routed by cost and capability ([State of Agent Engineering 2026](https://www.langchain.com/state-of-agent-engineering)) — and for enterprises, security is the #2 concern. `llmgw` is that layer as a small, dependency-light Python package: one request goes in, and the gateway decides *which* model runs it, *whether* the client can afford it, *what happens* when a provider falls over, and *what never leaves* the building.

```
Request ──▶ ① input guardrails (injection → block · PII → redact)
            ② cache (exact-match, TTL+LRU, model-scoped keys)
            ③ router (capabilities/context/latency/cost caps → strategy order)
            ④ budget (per-client hard caps, checked BEFORE the call)
            ⑤ execution (failover along routing order on transient errors only)
            ⑥ output guardrails + metrics ──▶ Response (text + full accounting)
```

## Design decisions worth reading

- **Routing is a pure function over declared data.** A `ModelProfile` declares cost/Mtok, latency, context window, capabilities and quality rank. Hard constraints filter; the strategy (`cost` | `latency` | `quality`) orders. The resulting order *is* the fallback chain — a cost-routed request fails over to the next-cheapest model, not to a random one.
- **The error taxonomy drives failover.** Only transient errors (`RateLimitError`, `ProviderTimeout`, `ProviderServerError`) move down the chain. A `BadRequestError` fails fast: retrying a malformed request on a more expensive model just multiplies cost.
- **Budgets are checked before the call, recorded after.** A client can never blow through its cap by racing requests that each looked affordable — the ledger is a single lock (correctness first; shard when a profiler says so).
- **Guardrails are two-directional and market-specific.** Inputs: prompt-injection heuristics (EN+ES) block; Spanish PII (DNI with valid control letters, IBAN, +34 phones, emails) is redacted *before the prompt becomes a cache key or reaches any provider*. Outputs are screened again, so even an echo-happy model can't leak PII.
- **`FakeProvider` is public API** — scripted outputs plus injectable failure sequences (`failures=[RateLimitError(), ProviderTimeout()]`) make outages reproducible offline. Same pattern as pydantic-ai's `TestModel` and [relkit](https://github.com/Saul4432/agent-reliability-kit)'s `FakeJudge`.
- **Metrics without dependencies.** Labelled counters + histograms rendered in Prometheus text exposition format from ~100 lines of stdlib.

## Quickstart

```bash
pip install -e ".[dev]"
make demo    # routing, failover, cache hit, blocked injection, PII redaction, metrics
make check   # lint + mypy strict + tests with coverage gate ≥ 90%
```

```python
from llmgw import (
    Capability, FakeProvider, Gateway, ModelProfile, Request, Router, Strategy, BudgetLedger,
)

router = Router(
    [
        ModelProfile(name="nano", provider="acme", input_cost_per_mtok=0.1,
                     output_cost_per_mtok=0.4, typical_latency_ms=150, context_window=16_000,
                     capabilities={Capability.fast, Capability.cheap}, quality_rank=3),
        ModelProfile(name="grande", provider="acme", input_cost_per_mtok=5.0,
                     output_cost_per_mtok=20.0, typical_latency_ms=1200, context_window=200_000,
                     capabilities={Capability.reasoning, Capability.vision}, quality_rank=1),
    ],
    strategy=Strategy.cost,
)
gateway = Gateway(router, {"acme": FakeProvider("acme")},
                  budget=BudgetLedger(caps={"client-1": 5.00}))

response = gateway.complete(Request(prompt="Summarize this", client_id="client-1"))
print(response.model, response.usage.cost_usd, response.guardrail_flags)
print(gateway.metrics.render())   # Prometheus text format
```

Real providers implement one method — `complete(model, request) -> RawCompletion` — so wiring Anthropic/OpenAI/local models is an adapter each, kept out of core on purpose (see ADR-0003).

## Audited by its own reliability gate

Like every repo in this portfolio, the gateway is audited end-to-end by [agent-reliability-kit](https://github.com/Saul4432/agent-reliability-kit) with **planted failures** ([`eval/relkit_dataset.yaml`](eval/relkit_dataset.yaml)): prompt injections in two languages and a PII-echo bait. `tests/test_reliability_gate.py` proves both directions — the shipping gateway passes the gate, and a "naked" configuration that skips guardrails is caught by it.

## Engineering standard

- `mypy --strict`, `py.typed`, ruff (bugbear, complexity ≤ 12), coverage gate ≥ 90%
- 50 offline tests incl. thread-safety of the budget ledger, TTL expiry with an injected clock, LRU eviction, failover taxonomy, Prometheus rendering
- CI: Python 3.10–3.12 matrix, actions pinned by SHA, plus a job that runs the demo (the README's proof stays executable)
- ADRs in [`docs/adr/`](docs/adr/)

## License

MIT © Saúl Gimeno
