"""Pareto alternative comparison over transparent scenario outputs.

Objectives are derived from the Monte Carlo medians. Directions follow the
indicator definitions: carbon, dry-season flow, flood reduction and
biodiversity are maximised; cost is minimised. Pareto efficiency here means
"not dominated on these demo objectives", not "socially optimal".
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
    SimulationOptions,
)
from .simulation import ALTERNATIVES, DEFAULT_ALTERNATIVE, simulate_scenario

OBJECTIVES: dict[str, dict[str, Any]] = {
    "carbon_gain_tc_ha": {"label": "Carbon gain (tC/ha)", "direction": "max"},
    "dry_season_flow_change_pct": {"label": "Dry-season flow change (%)", "direction": "max"},
    "flood_peak_reduction_pct": {"label": "Flood peak reduction (%)", "direction": "max"},
    "biodiversity_delta": {"label": "Biodiversity index change", "direction": "max"},
    "cost_index": {"label": "Implementation cost index", "direction": "min"},
}


def _dominates(a: dict[str, float], b: dict[str, float]) -> bool:
    at_least_as_good = True
    strictly_better = False
    for key, definition in OBJECTIVES.items():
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


def _trade_off_summary(pareto_keys: list[str], objectives: dict[str, dict[str, float]]) -> str:
    labels = [ALTERNATIVES[key]["label"] for key in pareto_keys]
    if len(pareto_keys) == 1:
        only = pareto_keys[0]
        return (
            f"{labels[0]} is the only non-dominated alternative on these five demo objectives. "
            "That does not make it universally preferable: local costs, tenure and feasibility are not modelled."
        )
    ranking = sorted(
        pareto_keys,
        key=lambda key: objectives[key]["carbon_gain_tc_ha"] - 0.2 * objectives[key]["cost_index"],
        reverse=True,
    )
    best_carbon = max(pareto_keys, key=lambda key: objectives[key]["carbon_gain_tc_ha"])
    best_flow = max(pareto_keys, key=lambda key: objectives[key]["dry_season_flow_change_pct"])
    best_cost = min(pareto_keys, key=lambda key: objectives[key]["cost_index"])
    best_biodiversity = max(pareto_keys, key=lambda key: objectives[key]["biodiversity_delta"])
    return (
        f"{len(pareto_keys)} alternatives are non-dominated: {', '.join(labels)}. "
        f"{ALTERNATIVES[best_carbon]['label']} leads on carbon, "
        f"{ALTERNATIVES[best_flow]['label']} on dry-season flow, "
        f"{ALTERNATIVES[best_biodiversity]['label']} on biodiversity, and "
        f"{ALTERNATIVES[best_cost]['label']} on cost. "
        f"The Pareto set is a trade-off map, not a recommendation. Highest composite demo rank: "
        f"{ALTERNATIVES[ranking[0]]['label']}."
    )


def compare_alternatives(db: Session, analysis: Analysis, request: ComparisonRequest) -> ComparisonResponse:
    keys = []
    for key in request.alternatives:
        normalized = key if key in ALTERNATIVES else DEFAULT_ALTERNATIVE
        if normalized not in keys:
            keys.append(normalized)
    if len(keys) < 2:
        keys.append(next(key for key in ALTERNATIVES if key not in keys))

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
                iterations=max(200, min(20000, request.iterations)),
                seed=request.seed + index * 17,
            ),
            persist=False,
        )
        objectives = {indicator.key: indicator.delta_median for indicator in scenario.indicators}
        objectives_by_key[key] = objectives
        profile = ALTERNATIVES[key]
        results.append(
            AlternativeResult(
                key=key,
                label=profile["label"],
                description=profile["description"],
                objectives=objectives,
                uncertainty=_uncertainty_summary(scenario.indicators),
                is_pareto_efficient=False,
                caveats=list(profile["caveats"])
                + ["Objectives are demo Monte Carlo medians over independent draws."],
            )
        )

    for result in results:
        result.is_pareto_efficient = not any(
            _dominates(objectives_by_key[other.key], result.objectives)
            for other in results
            if other.key != result.key
        )

    pareto_keys = [result.key for result in results if result.is_pareto_efficient]
    trade_off_summary = _trade_off_summary(pareto_keys, objectives_by_key)

    assumptions = [
        "Comparison uses median Monte Carlo outcomes for a shared area, horizon and seed family.",
        "Parameter ranges are demo estimates; ranks may change with local calibration.",
        "Feasibility, tenure, labour, governance and opportunity costs are not modelled.",
        "Pareto efficiency is computed only over the five displayed objectives.",
    ]

    run_id = f"cmp_{uuid.uuid4().hex[:16]}"
    created_at = datetime.now(timezone.utc)
    db.add(
        ComparisonRun(
            id=run_id,
            analysis_id=analysis.id,
            results={
                "alternatives": [result.model_dump() for result in results],
                "pareto_keys": pareto_keys,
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
        objective_labels={key: definition["label"] for key, definition in OBJECTIVES.items()},
        trade_off_summary=trade_off_summary,
        assumptions=assumptions,
        created_at=created_at,
    )
