"""Monte Carlo determinism, uncertainty ordering and Pareto logic."""
from __future__ import annotations

from app.models import Analysis
from app.schemas import ComparisonRequest, SimulationOptions
from app.services.optimization import compare_alternatives
from app.services.simulation import simulate_scenario


def test_scenario_is_seeded_and_bounded(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    options = SimulationOptions(
        alternative="native_restoration", iterations=400, seed=7, years=20
    )
    first = simulate_scenario(db_session, analysis, options)
    second = simulate_scenario(db_session, analysis, options)

    assert len(first.indicators) == 6
    for a, b in zip(first.indicators, second.indicators):
        assert a.delta_median == b.delta_median
        assert a.delta_p05 == b.delta_p05
        assert a.delta_p95 == b.delta_p95
        assert a.delta_p05 <= a.delta_median <= a.delta_p95
    assert first.provenance["seed"] == 7
    assert first.limitations


def test_pareto_comparison_returns_valid_frontier(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    request = ComparisonRequest(
        analysis_id=demo_analysis_id,
        iterations=200,
        years=15,
        seed=3,
    )
    result = compare_alternatives(db_session, analysis, request)
    assert len(result.alternatives) >= 2
    assert result.pareto_keys, "at least one non-dominated alternative must exist"
    assert set(result.pareto_keys).issubset({item.key for item in result.alternatives})
    frontier = [item for item in result.alternatives if item.is_pareto_efficient]
    assert frontier
    for item in result.alternatives:
        assert "carbon_gain_tc_ha" in item.objectives
        assert "cost_index" in item.objectives
    assert "not a recommendation" in result.trade_off_summary.lower()
