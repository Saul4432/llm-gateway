# ADR-0001: Routing is data, not code

**Status:** accepted · **Date:** 2026-08-01

## Context

The naive LLM gateway grows a tangle of `if provider == "openai"` branches:
adding a model means editing the router, and the routing logic becomes
untestable in isolation. But 75%+ of production teams run several models and
re-route constantly as prices and capabilities change — the thing that changes
most must be the thing that is cheapest to change.

## Decision

A model is a `ModelProfile`: declared cost/Mtok, latency, context window,
capability set and quality rank. Routing is a pure function — hard constraints
(`require`, context, `max_latency_ms`, `max_cost_usd`) *filter*; the `Strategy`
(`cost`/`latency`/`quality`) *orders*. Adding, repricing or retiring a model is
editing data, never control flow. The router imports no provider SDK.

## Consequences

- New model = one profile literal; the router's tests don't change.
- The routing order doubles as the fallback order (see ADR-0002) for free.
- Cost/latency numbers live in config and can drift from reality — they are
  estimates for *routing*, not billing; actual spend is always computed from
  real usage returned by the provider.
