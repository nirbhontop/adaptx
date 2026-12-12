"""Counterfactual frames: baseline rows, climate presets and API history."""
from __future__ import annotations

from app.models import Analysis
from app.schemas import CounterfactualRequest
from app.services.optimization import CLIMATE_PRESETS, counterfactual_analysis


def _request(**overrides) -> CounterfactualRequest:
    base = {
        "analysis_id": "ana_demo_middle_hills_forest",
        "intervention": "native_restoration",
        "alternatives": ["monoculture_plantation"],
        "climate_preset": "current",
        "area_ha": 900,
        "years": 20,
        "iterations": 200,
        "seed": 21,
        "uncertainty_mode": "correlated",
    }
    base.update(overrides)
    return CounterfactualRequest(**base)


def test_current_climate_frame_has_baseline_and_design_rows(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    result = counterfactual_analysis(db_session, analysis, _request())

    kinds = [row.kind for row in result.rows]
    assert kinds.count("baseline") == 1
    assert kinds.count("proposed") == 1
    assert kinds.count("alternative") == 1
    baseline = next(row for row in result.rows if row.kind == "baseline")
    assert baseline.key == "baseline_current"
    assert all(value == 0.0 for value in baseline.values.values())
    assert set(baseline.values) == set(result.objective_labels)
    for row in result.rows:
        assert set(row.values) == set(result.objective_labels)


def test_stress_frame_adds_baseline_offset_and_stressed_variants(
    db_session, demo_analysis_id
):
    analysis = db_session.get(Analysis, demo_analysis_id)
    wet = counterfactual_analysis(
        db_session, analysis, _request(climate_preset="wet_extreme")
    )
    dry = counterfactual_analysis(
        db_session, analysis, _request(climate_preset="dry_extreme")
    )

    wet_baselines = [row for row in wet.rows if row.kind == "baseline"]
    dry_baselines = [row for row in dry.rows if row.kind == "baseline"]
    assert {row.key for row in wet_baselines} == {"baseline_current", "baseline_wet_extreme"}
    assert wet.rainfall_factor == CLIMATE_PRESETS["wet_extreme"]["rainfall_factor"]
    assert dry.rainfall_factor == CLIMATE_PRESETS["dry_extreme"]["rainfall_factor"]
    assert wet.rows[-1].climate_preset == "wet_extreme"
    assert dry.rows[-1].climate_preset == "dry_extreme"

    wet_stress = next(row for row in wet_baselines if row.key == "baseline_wet_extreme")
    dry_stress = next(row for row in dry_baselines if row.key == "baseline_dry_extreme")
    assert wet_stress.values != dry_stress.values, "climate frames must not collapse"
    assert any(value != 0.0 for value in wet_stress.values.values())

    proposed = [row for row in wet.rows if row.kind == "proposed"]
    assert len(proposed) == 2, "proposed design appears under current and stress climate"
    assert {row.climate_preset for row in proposed} == {"current", "wet_extreme"}


def test_counterfactual_is_seeded(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    first = counterfactual_analysis(db_session, analysis, _request())
    second = counterfactual_analysis(db_session, analysis, _request())
    for a, b in zip(first.rows, second.rows):
        assert a.values == b.values
    assert first.rows[0].key == second.rows[0].key


def test_counterfactual_api_persists_history(client, demo_analysis_id):
    response = client.post(
        f"/api/analyses/{demo_analysis_id}/counterfactuals",
        json={
            "analysis_id": demo_analysis_id,
            "intervention": "native_restoration",
            "alternatives": ["assisted_regeneration"],
            "climate_preset": "dry_extreme",
            "iterations": 120,
            "seed": 8,
            "uncertainty_mode": "independent",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["climate_preset"] == "dry_extreme"
    assert payload["id"].startswith("cf_")
    assert any(row["kind"] == "baseline" for row in payload["rows"])

    history = client.get(f"/api/analyses/{demo_analysis_id}/counterfactuals")
    assert history.status_code == 200
    assert any(item["id"] == payload["id"] for item in history.json())
