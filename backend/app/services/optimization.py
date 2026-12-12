"""Pareto alternative comparison over transparent scenario outputs.

Objectives are derived from the Monte Carlo medians. Directions follow the
indicator definitions for the intervention family. Pareto efficiency here
means "not dominated on these demo objectives", not "socially optimal".
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..models import Analysis, ComparisonRun
from ..schemas import (
    AlternativeResult,
    ComparisonRequest,
    ComparisonResponse,
    CounterfactualRequest,
    CounterfactualResponse,
    CounterfactualRow,
    SimulationOptions,
)
from .simulation import (
    ALTERNATIVES,
    CATEGORY_LABELS,
    alternatives_for_category,
    category_for_analysis,
    ensure_supported_category,
    simulate_scenario,
)

OBJECTIVES_BY_CATEGORY: dict[str, dict[str, dict[str, str]]] = {
    "forest": {
        "carbon_gain_tc_ha": {"label": "Carbon gain (tC/ha)", "direction": "max"},
        "dry_season_flow_change_pct": {
            "label": "Dry-season flow change (%)",
            "direction": "max",
        },
        "flood_peak_reduction_pct": {
            "label": "Flood peak reduction (%)",
            "direction": "max",
        },
        "biodiversity_delta": {"label": "Biodiversity index change", "direction": "max"},
        "cost_index": {"label": "Implementation cost index", "direction": "min"},
    },
    "flood": {
        "flood_peak_reduction_pct": {
            "label": "Flood peak reduction (%)",
            "direction": "max",
        },
        "population_exposure_change_pct": {
            "label": "Exposure change (%)",
            "direction": "max",
        },
        "downstream_risk_transfer_index": {
            "label": "Downstream risk transfer",
            "direction": "min",
        },
        "floodplain_connectivity_delta": {
            "label": "Floodplain connectivity",
            "direction": "max",
        },
        "habitat_quality_delta": {"label": "Habitat quality", "direction": "max"},
        "maintenance_cost_index": {"label": "Maintenance cost index", "direction": "min"},
    },
    "urban": {
        "runoff_reduction_pct": {"label": "Runoff reduction (%)", "direction": "max"},
        "peak_discharge_reduction_pct": {
            "label": "Peak discharge reduction (%)",
            "direction": "max",
        },
        "heat_reduction_c": {"label": "Heat reduction", "direction": "max"},
        "green_space_delta_pct": {"label": "Green-space change (%)", "direction": "max"},
        "water_quality_delta": {"label": "Water quality", "direction": "max"},
        "lifecycle_cost_index": {"label": "Lifecycle cost index", "direction": "min"},
    },
    "roads": {
        "market_access_gain_pct": {"label": "Market access (%)", "direction": "max"},
        "landslide_risk_delta": {"label": "Landslide risk", "direction": "min"},
        "sediment_yield_change_pct": {"label": "Sediment yield (%)", "direction": "min"},
        "habitat_fragmentation_delta": {
            "label": "Habitat fragmentation",
            "direction": "min",
        },
        "connectivity_gain_index": {"label": "Connectivity gain", "direction": "max"},
        "maintenance_cost_index": {"label": "Maintenance cost index", "direction": "min"},
    },
    "hydro": {
        "firm_generation_index": {"label": "Firm generation", "direction": "max"},
        "dry_flow_change_pct": {"label": "Dry-season flow (%)", "direction": "max"},
        "sediment_trapping_pct": {"label": "Sediment trapping", "direction": "min"},
        "fish_connectivity_delta": {"label": "Fish connectivity", "direction": "max"},
        "methane_index": {"label": "Methane index", "direction": "min"},
        "cost_index": {"label": "Capital cost index", "direction": "min"},
    },
    "agriculture": {
        "soil_carbon_gain_tc_ha": {"label": "Soil carbon gain", "direction": "max"},
        "yield_gain_pct": {"label": "Yield gain (%)", "direction": "max"},
        "water_use_change_pct": {"label": "Water-use change (%)", "direction": "max"},
        "income_gain_pct": {"label": "Income gain (%)", "direction": "max"},
        "adoption_index": {"label": "Adoption feasibility", "direction": "max"},
        "input_cost_index": {"label": "Input cost index", "direction": "min"},
    },
    "wetland": {
        "flood_peak_reduction_pct": {
            "label": "Flood peak reduction (%)",
            "direction": "max",
        },
        "carbon_gain_tc_ha": {"label": "Carbon gain", "direction": "max"},
        "methane_index": {"label": "Methane index", "direction": "min"},
        "water_quality_delta": {"label": "Water quality", "direction": "max"},
        "biodiversity_delta": {"label": "Biodiversity", "direction": "max"},
        "cost_index": {"label": "Implementation cost", "direction": "min"},
    },
    "solar": {
        "generation_index": {"label": "Generation", "direction": "max"},
        "land_use_change_pct": {"label": "Land-use conversion", "direction": "min"},
        "habitat_delta": {"label": "Habitat quality", "direction": "max"},
        "carbon_benefit_tc_ha": {"label": "Avoided carbon", "direction": "max"},
        "energy_access_gain": {"label": "Energy access", "direction": "max"},
        "cost_index": {"label": "Cost index", "direction": "min"},
    },
    "restoration": {
        "soil_organic_carbon_gain_tc_ha": {
            "label": "Soil organic carbon gain",
            "direction": "max",
        },
        "soil_retention_delta_pct": {
            "label": "Soil retention improvement",
            "direction": "max",
        },
        "contaminant_load_reduction_pct": {
            "label": "Contaminant load reduction",
            "direction": "max",
        },
        "vegetation_cover_delta_pct": {
            "label": "Vegetation cover",
            "direction": "max",
        },
        "biodiversity_delta": {"label": "Biodiversity", "direction": "max"},
        "cost_index": {"label": "Implementation cost index", "direction": "min"},
    },
    "wastewater": {
        "pollutant_load_reduction_pct": {
            "label": "Pollutant load reduction",
            "direction": "max",
        },
        "treatment_reliability_index": {
            "label": "Treatment reliability",
            "direction": "max",
        },
        "water_quality_delta": {"label": "Water quality", "direction": "max"},
        "downstream_exposure_reduction_pct": {
            "label": "Downstream exposure reduction",
            "direction": "max",
        },
        "energy_demand_index": {"label": "Energy demand", "direction": "min"},
        "lifecycle_cost_index": {"label": "Lifecycle cost", "direction": "min"},
    },
}


def _objectives_for(category: str) -> dict[str, dict[str, str]]:
    return OBJECTIVES_BY_CATEGORY.get(category, OBJECTIVES_BY_CATEGORY["forest"])


# ---------------------------------------------------------------------------
# Counterfactual framing
# ---------------------------------------------------------------------------

CLIMATE_PRESETS: dict[str, dict[str, Any]] = {
    "current": {
        "label": "Current climate",
        "rainfall_factor": 1.0,
        "description": "No additional climate stress beyond the baseline assumption.",
    },
    "wet_extreme": {
        "label": "Wet extreme",
        "rainfall_factor": 1.35,
        "description": "Heavier monsoon rainfall and flood peaks in the demo stress frame.",
    },
    "dry_extreme": {
        "label": "Dry extreme",
        "rainfall_factor": 0.70,
        "description": "Drier monsoon and lower dry-season flows in the demo stress frame.",
    },
}

# Screening-level no-intervention offsets under a stress climate, expressed in
# the same indicator units as the simulation outputs and relative to the
# current-climate, no-intervention baseline. DEMO estimates only: they show the
# direction a stress test should explore, not a downscaled climate projection.
CATEGORY_CLIMATE_BASELINE: dict[str, dict[str, dict[str, float]]] = {
    "forest": {
        "wet_extreme": {
            "carbon_gain_tc_ha": -4.0,
            "dry_season_flow_change_pct": 6.0,
            "flood_peak_reduction_pct": -18.0,
            "soil_retention_delta_pct": -8.0,
            "biodiversity_delta": -3.0,
            "cost_index": 0.0,
        },
        "dry_extreme": {
            "carbon_gain_tc_ha": -6.0,
            "dry_season_flow_change_pct": -15.0,
            "flood_peak_reduction_pct": 8.0,
            "soil_retention_delta_pct": -12.0,
            "biodiversity_delta": -5.0,
            "cost_index": 0.0,
        },
    },
    "flood": {
        "wet_extreme": {
            "flood_peak_reduction_pct": -22.0,
            "population_exposure_change_pct": 26.0,
            "downstream_risk_transfer_index": 12.0,
            "floodplain_connectivity_delta": -6.0,
            "habitat_quality_delta": -8.0,
            "maintenance_cost_index": 15.0,
        },
        "dry_extreme": {
            "flood_peak_reduction_pct": 10.0,
            "population_exposure_change_pct": -6.0,
            "downstream_risk_transfer_index": -2.0,
            "floodplain_connectivity_delta": -10.0,
            "habitat_quality_delta": -6.0,
            "maintenance_cost_index": 5.0,
        },
    },
    "urban": {
        "wet_extreme": {
            "runoff_reduction_pct": -20.0,
            "peak_discharge_reduction_pct": -18.0,
            "heat_reduction_c": 0.0,
            "green_space_delta_pct": 0.0,
            "water_quality_delta": -12.0,
            "lifecycle_cost_index": 8.0,
        },
        "dry_extreme": {
            "runoff_reduction_pct": -4.0,
            "peak_discharge_reduction_pct": -2.0,
            "heat_reduction_c": -10.0,
            "green_space_delta_pct": 0.0,
            "water_quality_delta": -8.0,
            "lifecycle_cost_index": 6.0,
        },
    },
    "roads": {
        "wet_extreme": {
            "market_access_gain_pct": -8.0,
            "landslide_risk_delta": 25.0,
            "sediment_yield_change_pct": 22.0,
            "habitat_fragmentation_delta": 0.0,
            "connectivity_gain_index": -6.0,
            "maintenance_cost_index": 15.0,
        },
        "dry_extreme": {
            "market_access_gain_pct": -3.0,
            "landslide_risk_delta": -5.0,
            "sediment_yield_change_pct": 6.0,
            "habitat_fragmentation_delta": 0.0,
            "connectivity_gain_index": -2.0,
            "maintenance_cost_index": 5.0,
        },
    },
    "hydro": {
        "wet_extreme": {
            "firm_generation_index": 6.0,
            "dry_flow_change_pct": 4.0,
            "sediment_trapping_pct": 15.0,
            "fish_connectivity_delta": -4.0,
            "methane_index": 4.0,
            "cost_index": 8.0,
        },
        "dry_extreme": {
            "firm_generation_index": -18.0,
            "dry_flow_change_pct": -20.0,
            "sediment_trapping_pct": 4.0,
            "fish_connectivity_delta": -8.0,
            "methane_index": -2.0,
            "cost_index": 4.0,
        },
    },
    "agriculture": {
        "wet_extreme": {
            "soil_carbon_gain_tc_ha": -2.0,
            "yield_gain_pct": -12.0,
            "water_use_change_pct": -8.0,
            "income_gain_pct": -10.0,
            "adoption_index": -4.0,
            "input_cost_index": 6.0,
        },
        "dry_extreme": {
            "soil_carbon_gain_tc_ha": -4.0,
            "yield_gain_pct": -20.0,
            "water_use_change_pct": 15.0,
            "income_gain_pct": -16.0,
            "adoption_index": -6.0,
            "input_cost_index": 10.0,
        },
    },
    "wetland": {
        "wet_extreme": {
            "flood_peak_reduction_pct": -12.0,
            "carbon_gain_tc_ha": 3.0,
            "methane_index": 10.0,
            "water_quality_delta": -6.0,
            "biodiversity_delta": 2.0,
            "cost_index": 6.0,
        },
        "dry_extreme": {
            "flood_peak_reduction_pct": 6.0,
            "carbon_gain_tc_ha": -4.0,
            "methane_index": -6.0,
            "water_quality_delta": -10.0,
            "biodiversity_delta": -8.0,
            "cost_index": 4.0,
        },
    },
    "solar": {
        "wet_extreme": {
            "generation_index": -15.0,
            "land_use_change_pct": 0.0,
            "habitat_delta": -2.0,
            "carbon_benefit_tc_ha": -6.0,
            "energy_access_gain": -8.0,
            "cost_index": 4.0,
        },
        "dry_extreme": {
            "generation_index": -5.0,
            "land_use_change_pct": 0.0,
            "habitat_delta": -3.0,
            "carbon_benefit_tc_ha": -2.0,
            "energy_access_gain": -3.0,
            "cost_index": 3.0,
        },
    },
    "restoration": {
        "wet_extreme": {
            "soil_organic_carbon_gain_tc_ha": -1.5,
            "soil_retention_delta_pct": -14.0,
            "contaminant_load_reduction_pct": -18.0,
            "vegetation_cover_delta_pct": -10.0,
            "biodiversity_delta": -4.0,
            "cost_index": 6.0,
        },
        "dry_extreme": {
            "soil_organic_carbon_gain_tc_ha": -2.5,
            "soil_retention_delta_pct": -6.0,
            "contaminant_load_reduction_pct": -8.0,
            "vegetation_cover_delta_pct": -16.0,
            "biodiversity_delta": -6.0,
            "cost_index": 10.0,
        },
    },
    "wastewater": {
        "wet_extreme": {
            "pollutant_load_reduction_pct": -18.0,
            "treatment_reliability_index": -12.0,
            "water_quality_delta": -14.0,
            "downstream_exposure_reduction_pct": -16.0,
            "energy_demand_index": 8.0,
            "lifecycle_cost_index": 10.0,
        },
        "dry_extreme": {
            "pollutant_load_reduction_pct": -10.0,
            "treatment_reliability_index": -6.0,
            "water_quality_delta": -12.0,
            "downstream_exposure_reduction_pct": -6.0,
            "energy_demand_index": 5.0,
            "lifecycle_cost_index": 6.0,
        },
    },
}


def _climate_values(
    category: str, preset: str, objective_keys: list[str]
) -> dict[str, float]:
    if preset == "current":
        return {key: 0.0 for key in objective_keys}
    effects = CATEGORY_CLIMATE_BASELINE.get(category, {}).get(preset, {})
    return {key: round(float(effects.get(key, 0.0)), 2) for key in objective_keys}



def _dominates(
    a: dict[str, float], b: dict[str, float], objectives: dict[str, dict[str, str]]
) -> bool:
    at_least_as_good = True
    strictly_better = False
    for key, definition in objectives.items():
        av, bv = a[key], b[key]
        if definition["direction"] == "min":
            av, bv = -av, -bv
        if av < bv:
            at_least_as_good = False
            break
        if av > bv:
            strictly_better = True
    return at_least_as_good and strictly_better


def _uncertainty_summary(indicators: list[Any]) -> dict[str, dict[str, float]]:
    return {
        indicator.key: {
            "median": indicator.delta_median,
            "p05": indicator.delta_p05,
            "p95": indicator.delta_p95,
        }
        for indicator in indicators
    }


def _trade_off_summary(
    pareto_keys: list[str],
    objectives_by_key: dict[str, dict[str, float]],
    objectives: dict[str, dict[str, str]],
    category: str,
) -> str:
    labels = [ALTERNATIVES[key]["label"] for key in pareto_keys]
    family = CATEGORY_LABELS[category]
    if len(pareto_keys) == 1:
        return (
            f"{labels[0]} is the only non-dominated alternative across the "
            f"{len(objectives)} {family.lower()} objectives in this demo. "
            "The Pareto set is a trade-off map, not a recommendation: local costs, "
            "tenure, feasibility and governance are not modelled."
        )
    leaders = []
    for key, definition in objectives.items():
        if definition["direction"] == "min":
            best = min(pareto_keys, key=lambda item: objectives_by_key[item][key])
            leaders.append(f"{ALTERNATIVES[best]['label']} on {definition['label'].lower()}")
        else:
            best = max(pareto_keys, key=lambda item: objectives_by_key[item][key])
            leaders.append(f"{ALTERNATIVES[best]['label']} on {definition['label'].lower()}")
    return (
        f"{len(pareto_keys)} alternatives are non-dominated on these {family.lower()} "
        f"objectives: {', '.join(labels)}. The frontier leads on different goals  -  "
        f"{'; '.join(leaders[:3])}. The Pareto set is a trade-off map, not a recommendation."
    )


def compare_alternatives(
    db: Session, analysis: Analysis, request: ComparisonRequest
) -> ComparisonResponse:
    category = category_for_analysis(analysis)
    ensure_supported_category(category)
    objectives = _objectives_for(category)
    available = alternatives_for_category(category)
    requested = request.alternatives or available
    keys: list[str] = []
    for key in requested:
        normalized = key if key in available else None
        if normalized and normalized not in keys:
            keys.append(normalized)
    if len(keys) < 2:
        for key in available:
            if key not in keys:
                keys.append(key)
            if len(keys) >= 2:
                break
    keys = keys[:8]

    results: list[AlternativeResult] = []
    objectives_by_key: dict[str, dict[str, float]] = {}
    for index, key in enumerate(keys):
        scenario = simulate_scenario(
            db,
            analysis,
            SimulationOptions(
                alternative=key,
                area_ha=request.area_ha,
                years=request.years,
                iterations=max(200, min(5000, request.iterations)),
                seed=request.seed + index * 17,
                uncertainty_mode=request.uncertainty_mode,
            ),
            persist=False,
        )
        values = {indicator.key: indicator.delta_median for indicator in scenario.indicators}
        objectives_by_key[key] = values
        profile = ALTERNATIVES[key]
        results.append(
            AlternativeResult(
                key=key,
                label=profile["label"],
                description=profile["description"],
                objectives=values,
                uncertainty=_uncertainty_summary(scenario.indicators),
                is_pareto_efficient=False,
                caveats=list(profile["caveats"])
                + [
                    "Objectives are demo Monte Carlo medians over "
                    f"{request.uncertainty_mode} draws."
                ],
            )
        )

    for result in results:
        result.is_pareto_efficient = not any(
            _dominates(objectives_by_key[other.key], result.objectives, objectives)
            for other in results
            if other.key != result.key
        )

    pareto_keys = [result.key for result in results if result.is_pareto_efficient]
    if not pareto_keys:
        best = max(
            results,
            key=lambda item: sum(
                (1 if objective["direction"] == "max" else -1)
                * item.objectives[key]
                for key, objective in objectives.items()
            ),
        )
        pareto_keys = [best.key]
        best.is_pareto_efficient = True

    trade_off_summary = _trade_off_summary(
        pareto_keys, objectives_by_key, objectives, category
    )

    assumptions = [
        f"Comparison uses median Monte Carlo outcomes for a shared area, horizon and seed family.",
        f"Alternatives belong to the {CATEGORY_LABELS[category].lower()} family; cross-family options are not compared.",
        "Parameter ranges are demo estimates; ranks may change with local calibration.",
        "Feasibility, tenure, labour, governance and opportunity costs are not modelled.",
        f"Pareto efficiency is computed only over the {len(objectives)} displayed objectives.",
    ]

    run_id = f"cmp_{uuid.uuid4().hex[:16]}"
    created_at = datetime.now(timezone.utc)
    db.add(
        ComparisonRun(
            id=run_id,
            analysis_id=analysis.id,
            results={
                "category": category,
                "alternatives": [result.model_dump() for result in results],
                "pareto_keys": pareto_keys,
                "objective_labels": {
                    key: definition["label"] for key, definition in objectives.items()
                },
                "trade_off_summary": trade_off_summary,
            },
            assumptions=assumptions,
        )
    )
    db.commit()

    return ComparisonResponse(
        id=run_id,
        analysis_id=analysis.id,
        alternatives=results,
        pareto_keys=pareto_keys,
        objective_labels={key: definition["label"] for key, definition in objectives.items()},
        trade_off_summary=trade_off_summary,
        assumptions=assumptions,
        created_at=created_at,
    )


def counterfactual_analysis(
    db: Session, analysis: Analysis, request: CounterfactualRequest
) -> CounterfactualResponse:
    """Compare no-intervention, proposed, alternative and climate-stress frames."""
    category = category_for_analysis(analysis)
    ensure_supported_category(category)
    objectives = _objectives_for(category)
    objective_keys = list(objectives)
    available = alternatives_for_category(category)
    proposed = request.intervention if request.intervention in available else available[0]

    keys: list[str] = [proposed]
    for key in request.alternatives:
        if key in available and key not in keys:
            keys.append(key)
    keys = keys[:6]

    preset = CLIMATE_PRESETS[request.climate_preset]
    rainfall_factor = float(preset["rainfall_factor"])
    rows: list[CounterfactualRow] = []

    rows.append(
        CounterfactualRow(
            key="baseline_current",
            label="No intervention  -  current climate",
            kind="baseline",
            climate_preset="current",
            values=_climate_values(category, "current", objective_keys),
            uncertainty={},
            caveats=[
                "Zero change means current conditions continue unchanged. It is a reference row, not a forecast."
            ],
        )
    )
    if request.climate_preset != "current":
        rows.append(
            CounterfactualRow(
                key=f"baseline_{request.climate_preset}",
                label=f"No intervention  -  {preset['label'].lower()}",
                kind="baseline",
                climate_preset=request.climate_preset,
                values=_climate_values(category, request.climate_preset, objective_keys),
                uncertainty={},
                caveats=[
                    "Screening-level no-intervention offset under the selected stress frame.",
                    "Demo estimate, not a downscaled climate projection.",
                ],
            )
        )

    def simulated_row(key: str, label: str, kind: str, preset_key: str, factor: float) -> CounterfactualRow:
        scenario = simulate_scenario(
            db,
            analysis,
            SimulationOptions(
                alternative=key,
                area_ha=request.area_ha,
                years=request.years,
                iterations=max(200, min(5000, request.iterations)),
                seed=request.seed,
                rainfall_factor=factor,
                uncertainty_mode=request.uncertainty_mode,
            ),
            persist=False,
        )
        values = {
            indicator.key: indicator.delta_median
            for indicator in scenario.indicators
            if indicator.key in objectives
        }
        uncertainty = {
            indicator.key: {
                "p05": indicator.delta_p05,
                "p95": indicator.delta_p95,
            }
            for indicator in scenario.indicators
            if indicator.key in objectives
        }
        return CounterfactualRow(
            key=f"{key}_{preset_key}",
            label=label,
            kind=kind,  # type: ignore[arg-type]
            climate_preset=preset_key,
            values=values,
            uncertainty=uncertainty,
            caveats=list(ALTERNATIVES[key]["caveats"]),
        )

    for key in keys:
        profile = ALTERNATIVES[key]
        kind = "proposed" if key == proposed else "alternative"
        rows.append(
            simulated_row(
                key,
                f"{profile['label']}  -  current climate",
                kind,
                "current",
                1.0,
            )
        )

    if request.climate_preset != "current":
        for key in keys:
            profile = ALTERNATIVES[key]
            kind = "proposed" if key == proposed else "alternative"
            rows.append(
                simulated_row(
                    key,
                    f"{profile['label']}  -  {preset['label'].lower()}",
                    kind,
                    request.climate_preset,
                    rainfall_factor,
                )
            )

    baseline_note = (
        "No intervention is represented as the current-climate baseline (zero change) plus a "
        "screening-level stress offset when an extreme climate frame is selected. The offset is "
        "a demo framing device, not a climate projection."
    )
    assumptions = [
        f"Counterfactual frame: {preset['label']} at rainfall factor {rainfall_factor:.2f}.",
        f"Proposed design: {ALTERNATIVES[proposed]['label']}.",
        "All simulated rows share area, horizon, seed and uncertainty mode.",
        f"{request.uncertainty_mode.capitalize()} draws; parameter ranges are demo estimates.",
        "Climate baseline offsets are demo screening values applied to the no-intervention row only.",
        "Social, institutional and distributional outcomes are not modelled.",
    ]

    run_id = f"cf_{uuid.uuid4().hex[:16]}"
    created_at = datetime.now(timezone.utc)
    db.add(
        ComparisonRun(
            id=run_id,
            analysis_id=analysis.id,
            results={
                "mode": "counterfactual",
                "category": category,
                "climate_preset": request.climate_preset,
                "climate_label": preset["label"],
                "rainfall_factor": rainfall_factor,
                "rows": [row.model_dump() for row in rows],
                "objective_labels": {
                    key: definition["label"] for key, definition in objectives.items()
                },
                "baseline_note": baseline_note,
            },
            assumptions=assumptions,
        )
    )
    db.commit()

    return CounterfactualResponse(
        id=run_id,
        analysis_id=analysis.id,
        category=category,
        climate_preset=request.climate_preset,
        climate_label=str(preset["label"]),
        rainfall_factor=rainfall_factor,
        rows=rows,
        objective_labels={
            key: definition["label"] for key, definition in objectives.items()
        },
        baseline_note=baseline_note,
        assumptions=assumptions,
        created_at=created_at,
    )
