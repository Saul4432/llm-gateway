"""Provider protocol, error taxonomy and the first-class fake.

The error taxonomy is the contract the fallback chain is built on: only
*transient* errors (rate limit, timeout, 5xx) trigger failover — a
``BadRequestError`` fails fast on every model, so retrying it elsewhere
would just multiply cost.

``FakeProvider`` is public API (pattern: pydantic-ai's TestModel, relkit's
FakeJudge): scripted outputs and injectable failures make every gateway
behaviour — including outages — reproducible offline.
"""

from __future__ import annotations

from collections import deque
from typing import Protocol

from llmgw.models import Request, Usage


class ProviderError(Exception):
    """Base class for provider failures."""

    retryable = False


class RateLimitError(ProviderError):
    retryable = True


class ProviderTimeout(ProviderError):
    retryable = True


class ProviderServerError(ProviderError):
    retryable = True


class BadRequestError(ProviderError):
    """Malformed request — no amount of failover fixes this."""

    retryable = False


class RawCompletion:
    """Plain result a provider hands back (kept dependency-free on purpose)."""

    def __init__(self, text: str, usage: Usage) -> None:
        self.text = text
        self.usage = usage


class Provider(Protocol):
    """Anything that can execute a completion for a given model name."""

    name: str

    def complete(self, model: str, request: Request) -> RawCompletion: ...


class FakeProvider:
    """Deterministic offline provider.

    Args:
        name: provider name reported in responses.
        script: optional queue of texts returned in order (defaults to an
            echo of the model + prompt head).
        failures: exceptions raised (in order) before starting to succeed —
            e.g. ``[RateLimitError(), ProviderTimeout()]`` simulates two
            transient failures then recovery.
    """

    def __init__(
        self,
        name: str = "fake",
        script: list[str] | None = None,
        failures: list[ProviderError] | None = None,
    ) -> None:
        self.name = name
        self._script = deque(script or [])
        self._failures = deque(failures or [])
        self.calls: list[tuple[str, str]] = []  # (model, prompt)

    def complete(self, model: str, request: Request) -> RawCompletion:
        self.calls.append((model, request.prompt))
        if self._failures:
            raise self._failures.popleft()
        text = self._script.popleft() if self._script else f"[{model}] {request.prompt[:60]}"
        return RawCompletion(
            text=text,
            usage=Usage(
                input_tokens=request.est_input_tokens,
                output_tokens=max(1, len(text) // 4),
            ),
        )
