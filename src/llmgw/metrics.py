"""In-process metrics with Prometheus text exposition — zero dependencies.

Only the subset the gateway needs: labelled counters and histograms with
explicit buckets, rendered in the standard text format so any Prometheus
scraper (or a human) can read ``gateway.metrics.render()``.
"""

from __future__ import annotations

import threading
from collections import defaultdict


class Counter:
    def __init__(self, name: str, help_text: str) -> None:
        self.name = name
        self.help_text = help_text
        self._values: dict[tuple[tuple[str, str], ...], float] = defaultdict(float)
        self._lock = threading.Lock()

    def inc(self, amount: float = 1.0, **labels: str) -> None:
        key = tuple(sorted(labels.items()))
        with self._lock:
            self._values[key] += amount

    def value(self, **labels: str) -> float:
        return self._values.get(tuple(sorted(labels.items())), 0.0)

    def render(self) -> str:
        lines = [f"# HELP {self.name} {self.help_text}", f"# TYPE {self.name} counter"]
        for key, value in sorted(self._values.items()):
            lines.append(f"{self.name}{_labels(key)} {_num(value)}")
        return "\n".join(lines)


class Histogram:
    def __init__(self, name: str, help_text: str, buckets: tuple[float, ...]) -> None:
        self.name = name
        self.help_text = help_text
        self.buckets = tuple(sorted(buckets))
        self._counts: dict[float, int] = dict.fromkeys(self.buckets, 0)
        self._inf_count = 0
        self._sum = 0.0
        self._lock = threading.Lock()

    def observe(self, value: float) -> None:
        with self._lock:
            self._sum += value
            self._inf_count += 1
            for bucket in self.buckets:
                if value <= bucket:
                    self._counts[bucket] += 1

    @property
    def count(self) -> int:
        return self._inf_count

    def render(self) -> str:
        lines = [f"# HELP {self.name} {self.help_text}", f"# TYPE {self.name} histogram"]
        cumulative = 0
        for bucket in self.buckets:
            cumulative = self._counts[bucket]
            lines.append(f'{self.name}_bucket{{le="{_num(bucket)}"}} {cumulative}')
        lines.append(f'{self.name}_bucket{{le="+Inf"}} {self._inf_count}')
        lines.append(f"{self.name}_sum {_num(self._sum)}")
        lines.append(f"{self.name}_count {self._inf_count}")
        return "\n".join(lines)


class GatewayMetrics:
    def __init__(self) -> None:
        self.requests = Counter("llmgw_requests_total", "Requests by model and outcome")
        self.fallbacks = Counter("llmgw_fallbacks_total", "Provider failovers by model")
        self.guardrail_hits = Counter("llmgw_guardrail_hits_total", "Guardrail flags raised")
        self.cost = Counter("llmgw_cost_usd_total", "Spend in USD by client")
        self.latency = Histogram(
            "llmgw_latency_ms",
            "End-to-end latency in ms",
            buckets=(50, 100, 250, 500, 1000, 2500, 5000),
        )

    def render(self) -> str:
        parts = [
            self.requests.render(),
            self.fallbacks.render(),
            self.guardrail_hits.render(),
            self.cost.render(),
            self.latency.render(),
        ]
        return "\n".join(parts) + "\n"


def _labels(key: tuple[tuple[str, str], ...]) -> str:
    if not key:
        return ""
    inner = ",".join(f'{name}="{value}"' for name, value in key)
    return "{" + inner + "}"


def _num(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else repr(value)
