import pytest

from llmgw import Capability, ModelProfile, NoEligibleModel, Request, Router, Strategy
from tests.conftest import profiles


def test_cost_strategy_picks_cheapest(router: Router) -> None:
    chain = router.route(Request(prompt="hola"))
    assert [p.name for p in chain] == ["nano", "medio", "grande"]


def test_quality_strategy_picks_best_ranked() -> None:
    router = Router(profiles(), strategy=Strategy.quality)
    chain = router.route(Request(prompt="hola", require={Capability.reasoning}))
    assert chain[0].name == "grande"


def test_latency_strategy_orders_by_speed() -> None:
    router = Router(profiles(), strategy=Strategy.latency)
    assert router.route(Request(prompt="hola"))[0].name == "nano"


def test_capability_filter_excludes_incapable_models(router: Router) -> None:
    chain = router.route(Request(prompt="analiza esta imagen", require={Capability.vision}))
    assert [p.name for p in chain] == ["grande"]


def test_latency_cap_is_a_hard_constraint(router: Router) -> None:
    chain = router.route(Request(prompt="hola", max_latency_ms=500))
    assert all(p.typical_latency_ms <= 500 for p in chain)
    assert "grande" not in [p.name for p in chain]


def test_cost_cap_is_a_hard_constraint(router: Router) -> None:
    request = Request(
        prompt="hola", est_input_tokens=1000, est_output_tokens=1000, max_cost_usd=0.001
    )
    assert [p.name for p in router.route(request)] == ["nano"]


def test_context_window_excludes_small_models(router: Router) -> None:
    request = Request(prompt="hola", est_input_tokens=150_000, est_output_tokens=1000)
    assert [p.name for p in router.route(request)] == ["grande"]


def test_no_eligible_model_raises_with_readable_message(router: Router) -> None:
    with pytest.raises(NoEligibleModel, match="vision"):
        router.route(Request(prompt="x", require={Capability.vision}, max_latency_ms=100))


def test_router_rejects_duplicate_profiles() -> None:
    duplicated = [*profiles(), profiles()[0]]
    with pytest.raises(ValueError, match="duplicate"):
        Router(duplicated)


def test_router_rejects_empty_registry() -> None:
    with pytest.raises(ValueError, match="at least one"):
        Router([])


def test_estimate_cost_math() -> None:
    profile = ModelProfile(
        name="m",
        provider="p",
        input_cost_per_mtok=2.0,
        output_cost_per_mtok=10.0,
        typical_latency_ms=100,
        context_window=1000,
        quality_rank=1,
    )
    assert profile.estimate_cost_usd(500_000, 100_000) == pytest.approx(1.0 + 1.0)
