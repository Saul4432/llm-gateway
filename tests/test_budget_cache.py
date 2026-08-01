import threading

import pytest

from llmgw import BudgetExceeded, BudgetLedger, Response, ResponseCache, Usage, cache_key


def response(text: str = "hola") -> Response:
    return Response(text=text, model="nano", provider="acme", usage=Usage())


# ── budget ──────────────────────────────────────────────────────────────────


def test_budget_blocks_before_spending() -> None:
    ledger = BudgetLedger(caps={"luzel": 1.0})
    ledger.record("luzel", 0.95)
    with pytest.raises(BudgetExceeded, match="luzel"):
        ledger.check("luzel", 0.10)


def test_budget_allows_within_cap_and_tracks_remaining() -> None:
    ledger = BudgetLedger(caps={"luzel": 1.0})
    ledger.check("luzel", 0.5)
    ledger.record("luzel", 0.5)
    assert ledger.remaining("luzel") == pytest.approx(0.5)


def test_unknown_client_uses_default_cap() -> None:
    ledger = BudgetLedger(default_cap=0.10)
    with pytest.raises(BudgetExceeded):
        ledger.check("nuevo", 0.11)


def test_no_cap_means_unlimited() -> None:
    ledger = BudgetLedger()
    ledger.check("libre", 1e9)  # must not raise
    assert ledger.remaining("libre") is None


def test_budget_is_thread_safe_under_concurrent_records() -> None:
    ledger = BudgetLedger()
    threads = [
        threading.Thread(target=lambda: [ledger.record("c", 0.001) for _ in range(1000)])
        for _ in range(8)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert ledger.spent("c") == pytest.approx(8.0, abs=1e-6)


# ── cache ───────────────────────────────────────────────────────────────────


def test_cache_roundtrip_and_hit_counters() -> None:
    cache = ResponseCache()
    key = cache_key("nano", "hola")
    assert cache.get(key) is None
    cache.put(key, response())
    assert cache.get(key) is not None
    assert cache.hits == 1 and cache.misses == 1


def test_cache_ttl_expiry_with_injected_clock() -> None:
    now = [0.0]
    cache = ResponseCache(ttl_seconds=10, clock=lambda: now[0])
    key = cache_key("nano", "hola")
    cache.put(key, response())
    now[0] = 9.9
    assert cache.get(key) is not None
    now[0] = 10.1
    assert cache.get(key) is None  # expired


def test_cache_evicts_least_recently_used() -> None:
    cache = ResponseCache(max_entries=2)
    cache.put("a", response("a"))
    cache.put("b", response("b"))
    assert cache.get("a") is not None  # refresh a
    cache.put("c", response("c"))  # evicts b
    assert cache.get("b") is None
    assert cache.get("a") is not None and cache.get("c") is not None


def test_cache_key_is_model_scoped() -> None:
    assert cache_key("nano", "hola") != cache_key("medio", "hola")


def test_cache_rejects_nonpositive_size() -> None:
    with pytest.raises(ValueError):
        ResponseCache(max_entries=0)
