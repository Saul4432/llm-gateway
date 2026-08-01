# ADR-0003: Guardrails at the gateway, and offline-first providers

**Status:** accepted · **Date:** 2026-08-01

## Context

Two forces meet at the gateway boundary. First, security is the #2 concern for
enterprise LLM adopters, and it is the *gateway* — not each caller — that should
guarantee no injection reaches a model and no PII leaves the building. Second,
a gateway whose tests need real API keys can't be tested in CI, and its outage
behaviour (the whole point of failover) can't be exercised at all.

## Decision

**Guardrails live at the gateway, two-directional.** Inputs: prompt-injection
heuristics (EN+ES) block the request before routing; Spanish-market PII (DNI
with valid control letters, IBAN, +34 phones, emails) is redacted *before the
prompt becomes a cache key or reaches any provider*. Outputs are screened again
so an echo-happy model still cannot leak PII. Redaction is preferred over
blocking for PII (the request usually stays useful); blocking is reserved for
injection.

**Providers are offline-first.** The `Provider` protocol is one method; core
imports no vendor SDK. `FakeProvider` is public API with scripted outputs and
an injectable failure queue, so routing, budgets, cache TTL and every failover
path are covered deterministically with zero keys. Real adapters (Anthropic,
OpenAI, local) live outside core.

## Consequences

- PII exposure is closed by construction at one choke point, not per caller.
- The full test suite — including outages — runs in CI with no secrets.
- Heuristic guardrails have false negatives; they are a safety net, not a
  compliance product. The Transparency-Card-style honest-limitations note in
  the README says so.
