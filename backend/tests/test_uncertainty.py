"""Correlated uncertainty: reproducibility, bounds, realised dependence."""
from __future__ import annotations

import pytest

from app.models import Analysis
from app.schemas import SimulationOptions
from app.services.simulation import (
    CATEGORY_CORRELATION_PAIRS,
    simulate_scenario,
)


def test_correlated_draws_are_seeded_and_reproducible(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    options = SimulationOptions(
        alternative="native_restoration",
        iterations=800,
        seed=11,
        years=20,
        uncertainty_mode="correlated",
    )
    first = simulate_scenario(db_session, analysis, options, persist=False)
    second = simulate_scenario(db_session, analysis, options, persist=False)

    assert first.uncertainty_mode == "correlated"
    assert first.provenance["version"] == 3
    assert first.provenance["uncertainty_mode"] == "correlated"
    assert first.provenance["correlation_pair_count"] == len(CATEGORY_CORRELATION_PAIRS["forest"])
    assert len(first.correlations) == len(CATEGORY_CORRELATION_PAIRS["forest"])
    for a, b in zip(first.indicators, second.indicators):
        assert a.delta_median == b.delta_median
        assert a.delta_p05 == b.delta_p05
        assert a.delta_p95 == b.delta_p95


def test_correlated_draws_stay_inside_triangular_bounds(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    response = simulate_scenario(
        db_session,
        analysis,
        SimulationOptions(
            alternative="native_restoration",
            iterations=600,
            seed=5,
            uncertainty_mode="correlated",
        ),
        persist=False,
    )
    for item in response.parameter_summary:
        low, high = item["range"]
        assert low <= item["sample_p05"] <= item["sample_median"] <= item["sample_p95"] <= high


def test_target_dependence_is_realised_in_correlated_mode(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    response = simulate_scenario(
        db_session,
        analysis,
        SimulationOptions(
            alternative="native_restoration",
            iterations=4000,
            seed=9,
            uncertainty_mode="correlated",
        ),
        persist=False,
    )
    strong = [
        pair
        for pair in response.correlations
        if abs(pair.target_rho) >= 0.45
    ]
    assert strong, "forest demo should declare at least one strong pair"
    for pair in strong:
        assert pair.realized_rho == pytest.approx(pair.target_rho, abs=0.18), pair


def test_independent_mode_removes_dependence(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    response = simulate_scenario(
        db_session,
        analysis,
        SimulationOptions(
            alternative="native_restoration",
            iterations=4000,
            seed=9,
            uncertainty_mode="independent",
        ),
        persist=False,
    )
    assert response.uncertainty_mode == "independent"
    assert all(pair.target_rho == 0.0 for pair in response.correlations)
    # Realised correlations should sit near zero once target dependence is off.
    for pair in response.correlations:
        assert abs(pair.realized_rho) < 0.12, pair


def test_invalid_uncertainty_mode_is_rejected():
    with pytest.raises(ValueError):
        SimulationOptions(uncertainty_mode="fitted")  # type: ignore[arg-type]


def test_simulation_api_carries_mode_and_correlations(client, demo_analysis_id):
    response = client.post(
        f"/api/analyses/{demo_analysis_id}/simulate",
        json={
            "alternative": "native_restoration",
            "iterations": 300,
            "seed": 3,
            "uncertainty_mode": "correlated",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["uncertainty_mode"] == "correlated"
    assert payload["correlations"]
    assert all("realized_rho" in pair for pair in payload["correlations"])
    assert payload["provenance"]["uncertainty_mode"] == "correlated"

    rejected = client.post(
        f"/api/analyses/{demo_analysis_id}/simulate",
        json={"alternative": "native_restoration", "uncertainty_mode": "fitted"},
    )
    assert rejected.status_code == 422
