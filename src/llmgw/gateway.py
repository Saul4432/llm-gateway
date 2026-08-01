"""The gateway: guardrails → cache → route → budget → execute with fallback.

One request flows through six stages, each independently tested:

1. **Input guardrails** — injection blocked, PII redacted before any model
   or cache sees the prompt (so PII never even becomes a cache key).
2. **Cache** — exact-match on (chosen model, screened prompt).
3. **Routing** — strategy-ordered eligible models; position 0 is the pick,
   the rest are the fallback chain *in routing order* (a cost-routed request
   fails over to the next-cheapest model, not to a random one).
4. **Budget** — the estimated cost of the chosen model is checked against
   the client's cap before the call; actual spend is recorded after.
5. **Execution with failover** — transient provider errors move down the
   chain; non-retryable errors and exhausted chains raise ``AllProvidersFailed``.
6. **Output guardrails + accounting** — output PII redacted, metrics recorded.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from llmgw.budget import BudgetLedger
from llmgw.cache import ResponseCache, cache_key
from llmgw.guardrails import Action, GuardrailViolation, screen_input, screen_output
from llmgw.metrics import GatewayMetrics
from llmgw.models import ModelProfile, Request, Response, Usage
from llmgw.providers import Provider, ProviderError
from llmgw.router import Router


class AllProvidersFailed(Exception):
    def __init__(self, attempts: list[tuple[str, str]]) -> None:
        detail = "; ".join(f"{model}: {error}" for model, error in attempts)
        super().__init__(f"all providers failed ({len(attempts)} attempt(s)): {detail}")
        self.attempts = attempts


class Gateway:
    def __init__(
        self,
        router: Router,
        providers: dict[str, Provider],
        budget: BudgetLedger | None = None,
        cache: ResponseCache | None = None,
        metrics: GatewayMetrics | None = None,
        max_fallbacks: int = 2,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        missing = sorted({p.provider for p in router.profiles} - set(providers))
        if missing:
            raise ValueError(f"router references providers without implementation: {missing}")
        self.router = router
        self.providers = providers
        self.budget = budget if budget is not None else BudgetLedger()
        self.cache = cache if cache is not None else ResponseCache()
        self.metrics = metrics if metrics is not None else GatewayMetrics()
        self.max_fallbacks = max_fallbacks
        self.clock = clock

    def complete(self, request: Request) -> Response:
        started = self.clock()

        # 1. input guardrails
        verdict = screen_input(request.prompt)
        for flag in verdict.flags:
            self.metrics.guardrail_hits.inc(flag=flag)
        if verdict.action is Action.block:
            self.metrics.requests.inc(model="-", outcome="blocked")
            raise GuardrailViolation(verdict.flags)
        screened = request.model_copy(update={"prompt": verdict.text})

        # 2-3. route (position 0 = pick, rest = fallback order)
        chain = self.router.route(screened)[: self.max_fallbacks + 1]

        # cache lookup on the primary choice
        key = cache_key(chain[0].name, screened.prompt)
        cached = self.cache.get(key)
        if cached is not None:
            self.metrics.requests.inc(model=cached.model, outcome="cache_hit")
            return cached.model_copy(update={"cached": True})

        # 4. budget pre-check on the primary choice
        estimate = chain[0].estimate_cost_usd(screened.est_input_tokens, screened.est_output_tokens)
        self.budget.check(screened.client_id, estimate)

        # 5. execute with failover along the routing order
        attempts: list[tuple[str, str]] = []
        for position, profile in enumerate(chain):
            provider = self.providers[profile.provider]
            try:
                raw = provider.complete(profile.name, screened)
            except ProviderError as exc:
                attempts.append((profile.name, f"{type(exc).__name__}"))
                if not exc.retryable:
                    break
                if position < len(chain) - 1:
                    self.metrics.fallbacks.inc(model=profile.name)
                continue
            return self._finish(screened, profile, raw.text, raw.usage, started, len(attempts), key)

        self.metrics.requests.inc(model="-", outcome="failed")
        raise AllProvidersFailed(attempts)

    def _finish(
        self,
        request: Request,
        profile: ModelProfile,
        text: str,
        usage: Usage,
        started: float,
        fallbacks_used: int,
        key: str,
    ) -> Response:
        # 6. output guardrails + accounting
        out = screen_output(text)
        for flag in out.flags:
            self.metrics.guardrail_hits.inc(flag=flag)

        cost = profile.estimate_cost_usd(usage.input_tokens, usage.output_tokens)
        usage = usage.model_copy(update={"cost_usd": round(cost, 8)})
        self.budget.record(request.client_id, cost)

        latency_ms = (self.clock() - started) * 1000
        self.metrics.requests.inc(model=profile.name, outcome="ok")
        self.metrics.cost.inc(cost, client=request.client_id)
        self.metrics.latency.observe(latency_ms)

        response = Response(
            text=out.text,
            model=profile.name,
            provider=profile.provider,
            usage=usage,
            latency_ms=latency_ms,
            fallbacks_used=fallbacks_used,
            guardrail_flags=out.flags,
        )
        self.cache.put(key, response)
        return response
