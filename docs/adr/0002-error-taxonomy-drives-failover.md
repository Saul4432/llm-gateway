# ADR-0002: The error taxonomy drives failover

**Status:** accepted · **Date:** 2026-08-01

## Context

"Retry on failure" is too blunt for a cost-sensitive gateway. Retrying a
malformed request (bad schema, oversized context) on the next — usually more
expensive — model just multiplies the bill and still fails. Retrying a rate
limit, though, is exactly right. The gateway must tell these apart.

## Decision

Provider errors carry a `retryable` flag: `RateLimitError`, `ProviderTimeout`
and `ProviderServerError` are retryable; `BadRequestError` is not. The gateway
fails over **along the routing order** only on retryable errors, and fails fast
on the rest. Failover is bounded by `max_fallbacks` (unbounded retry is how
gateways turn one outage into a cost incident). Every attempt is recorded, so
`AllProvidersFailed` reports the full chain.

## Consequences

- A transient blip on the cheapest model transparently promotes the request to
  the next model in strategy order; the caller sees `fallbacks_used`, not an error.
- A genuine client bug fails immediately on one model — no cost amplification.
- New provider adapters must map their SDK's exceptions onto this taxonomy;
  that mapping is the adapter's one real responsibility.
