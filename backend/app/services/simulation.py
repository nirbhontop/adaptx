"""Transparent Monte Carlo scenario engine.

The engine is intentionally simple and auditable: triangular distributions for
bounded uncertain parameters, independent draws, seeded reproducibility. All
parameter ranges are DEMO ESTIMATES assembled for pathway exploration. They are
not calibrated to a specific site and must be replaced with local measurements
before any decision use.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from ..models import Analysis, ScenarioRun
from ..schemas import (
    IndicatorResult,
    ScenarioResponse,
    SensitivityItem,
    SimulationOptions,
)

ALTERNATIVES: dict[str, dict[str, Any]] = {
    "monoculture_plantation": {
        "label": "Monoculture plantation",
        "description": "Fast-growing single-species plantation targeted at timber and carbon.",
        "parameters": {
            "carbon_rate_tc_ha_yr": (2.4, 1.6, 3.4),
            "flow_change_pct": (-30.0, -50.0, -15.0),
            "flood_reduction_pct": (6.0, 0.0, 14.0),
            "soil_retention_pct": (15.0, 2.0, 30.0),
            "biodiversity_delta": (-10.0, -22.0, 2.0),
            "cost_index": (35.0, 22.0, 55.0),
        },
        "caveats": [
            "Water-yield reduction is the largest among alternatives in this demo framing.",
            "Biodiversity and soil outcomes depend strongly on species and rotation length.",
        ],
    },
    "native_restoration": {
        "label": "Native forest restoration",
        "description": "Mixed native species restoration of degraded forest land.",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.8, 0.9, 3.2),
            "flow_change_pct": (-18.0, -35.0, -8.0),
            "flood_reduction_pct": (12.0, 2.0, 24.0),
            "soil_retention_pct": (35.0, 15.0, 55.0),
            "biodiversity_delta": (22.0, 8.0, 38.0),
            "cost_index": (55.0, 38.0, 78.0),
        },
        "caveats": [
            "Carbon accrual is slower than monoculture but more persistent in this framing.",
            "Dry-season flow effects remain contested; local hydrological measurement is required.",
        ],
    },
    "assisted_regeneration": {
        "label": "Assisted natural regeneration",
        "description": "Protection and light silvicultural treatment of existing regeneration.",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.0, 0.4, 2.1),
            "flow_change_pct": (-8.0, -20.0, -2.0),
            "flood_reduction_pct": (10.0, 2.0, 20.0),
            "soil_retention_pct": (30.0, 12.0, 50.0),
            "biodiversity_delta": (18.0, 6.0, 32.0),
            "cost_index": (25.0, 12.0, 42.0),
        },
        "caveats": [
            "Outcomes depend on existing regeneration density, grazing control and fire management.",
            "Lowest cost assumption is a demo estimate, not a budget.",
        ],
    },
    "watershed_restoration": {
        "label": "Integrated watershed restoration",
        "description": "Combination of reforestation, gully treatment, terracing and water harvesting.",
        "parameters": {
            "carbon_rate_tc_ha_yr": (1.2, 0.5, 2.4),
            "flow_change_pct": (-12.0, -28.0, -3.0),
            "flood_reduction_pct": (28.0, 12.0, 45.0),
            "soil_retention_pct": (45.0, 25.0, 68.0),
            "biodiversity_delta": (15.0, 4.0, 30.0),
            "cost_index": (70.0, 50.0, 92.0),
        },
        "caveats": [
            "Flood reduction benefits are highly scale- and design-dependent.",
            "Highest implementation cost in this demo framing.",
        ],
    },
    "agricultural_adaptation": {
        "label": "Climate-smart agriculture",
        "description": "Conservation agriculture, agroforestry and water harvesting on farmland.",
        "parameters": {
            "carbon_rate_tc_ha_yr": (0.6, 0.2, 1.2),
            "flow_change_pct": (-5.0, -14.0, 1.0),
            "flood_reduction_pct": (8.0, 0.0, 18.0),
            "soil_retention_pct": (40.0, 20.0, 62.0),
            "biodiversity_delta": (10.0, 0.0, 22.0),
            "cost_index": (30.0, 16.0, 48.0),
        },
        "caveats": [
            "Farm-level adoption and extension capacity drive most of the uncertainty.",
            "Carbon effects are small per hectare but may be widespread.",
        ],
    },
}

DEFAULT_ALTERNATIVE = "native_restoration"

PARAMETER_LABELS = {
    "carbon_rate_tc_ha_yr": "Carbon accrual rate (tC/ha/yr)",
    "flow_change_pct": "Dry-season streamflow change (%)",
    "flood_reduction_pct": "Flood peak reduction (%)",
    "soil_retention_pct": "Soil retention improvement (%)",
    "biodiversity_delta": "Biodiversity index change (points)",
    "cost_index": "Relative implementation cost index",
}

INDICATOR_DEFS = {
    "carbon_gain_tc_ha": {
        "label": "Carbon gain over horizon",
        "unit": "tC/ha",
        "direction_good": "higher",
        "provenance": "Demo carbon accrual range informed by forest carbon synthesis literature; not site-calibrated.",
    },
    "dry_season_flow_change_pct": {
        "label": "Dry-season streamflow change",
        "unit": "% of baseline",
        "direction_good": "higher",
        "provenance": "Demo flow-change range informed by Jackson et al. 2005 streamflow-loss synthesis and regional reviews.",
    },
    "flood_peak_reduction_pct": {
        "label": "Flood peak reduction",
        "unit": "%",
        "direction_good": "higher",
        "provenance": "Demo range informed by watershed-restoration and floodplain literature; design-specific.",
    },
    "soil_retention_delta_pct": {
        "label": "Soil retention improvement",
        "unit": "%",
        "direction_good": "higher",
        "provenance": "Demo range informed by erosion-control syntheses; slope and soil dependent.",
    },
    "biodiversity_delta": {
        "label": "Biodiversity index change",
        "unit": "points (0-100 scale)",
        "direction_good": "higher",
        "provenance": "Demo composite index; not a measured species metric.",
    },
    "cost_index": {
        "label": "Relative implementation cost",
        "unit": "index (0-100)",
        "direction_good": "lower",
        "provenance": "Demo ordinal cost estimate, not a monetary budget.",
    },
}

IMPLEMENTATION_LIMITS = [
    "Parameter ranges are demo estimates assembled from literature directions, not local measurements.",
    "Monte Carlo draws are independent; real biophysical variables are correlated.",
    "Indicators are simple deterministic formulas, not a calibrated ecosystem model.",
    "The horizon is treated as a single endpoint; no interannual climate variability is simulated.",
    "Outcomes should be reviewed by domain experts before informing policy or investment.",
]


def _parameter_triplet(alternative: str, name: str) -> tuple[float, float, float]:
    profile = ALTERNATIVES.get(alternative) or ALTERNATIVES[DEFAULT_ALTERNATIVE]
    return profile["parameters"][name]  # type: ignore[return-value]


def _rank(values: np.ndarray) -> np.ndarray:
    order = values.argsort()
    ranks = np.empty_like(order, dtype=np.float64)
    ranks[order] = np.arange(len(values), dtype=np.float64)
    return ranks


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3:
        return 0.0
    ra, rb = _rank(a), _rank(b)
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    denominator = float(np.sqrt((ra**2).sum() * (rb**2).sum()))
    if denominator == 0.0:
        return 0.0
    return float((ra * rb).sum() / denominator)


def _draw(
    rng: np.random.Generator, triplets: dict[str, tuple[float, float, float]], iterations: int
) -> dict[str, np.ndarray]:
    draws: dict[str, np.ndarray] = {}
    for name, (mode, low, high) in triplets.items():
        draws[name] = rng.triangular(low, mode, high, size=iterations)
    return draws


def _indicators(
    draws: dict[str, np.ndarray],
    *,
    years: int,
    area_ha: float,
    rainfall_factor: float,
) -> dict[str, np.ndarray]:
    carbon = draws["carbon_rate_tc_ha_yr"] * years
    flow = draws["flow_change_pct"] * rainfall_factor
    flood = np.clip(draws["flood_reduction_pct"] * rainfall_factor, -10.0, 85.0)
    soil = np.clip(draws["soil_retention_pct"], 0.0, 95.0)
    biodiversity = draws["biodiversity_delta"]
    cost = draws["cost_index"]
    # Area enters as a mild scale-efficiency term for per-hectare indicators.
    scale = np.clip((area_ha / 1000.0) ** -0.05, 0.85, 1.10)
    return {
        "carbon_gain_tc_ha": carbon * scale,
        "dry_season_flow_change_pct": flow,
        "flood_peak_reduction_pct": flood,
        "soil_retention_delta_pct": soil,
        "biodiversity_delta": biodiversity,
        "cost_index": cost,
    }


def _indicator_results(
    values: dict[str, np.ndarray],
) -> list[IndicatorResult]:
    results: list[IndicatorResult] = []
    for key, definition in INDICATOR_DEFS.items():
        sample = values[key]
        median = float(np.median(sample))
        results.append(
            IndicatorResult(
                key=key,
                label=definition["label"],
                unit=definition["unit"],
                baseline_median=0.0,
                intervention_median=round(median, 2),
                delta_median=round(median, 2),
                delta_p05=round(float(np.percentile(sample, 5)), 2),
                delta_p95=round(float(np.percentile(sample, 95)), 2),
                provenance=definition["provenance"],
                direction_good=definition["direction_good"],
                note=f"Demo Monte Carlo estimate, {len(sample)} draws.",
            )
        )
    return results


def _sensitivity(
    draws: dict[str, np.ndarray], values: dict[str, np.ndarray]
) -> list[SensitivityItem]:
    composites = np.mean(
        [
            values["carbon_gain_tc_ha"],
            -values["dry_season_flow_change_pct"],
            values["flood_peak_reduction_pct"],
            values["soil_retention_delta_pct"],
            values["biodiversity_delta"],
            -values["cost_index"],
        ],
        axis=0,
    )
    items: list[SensitivityItem] = []
    for name, sample in draws.items():
        rho = _spearman(sample, composites)
        items.append(
            SensitivityItem(
                parameter=name,
                label=PARAMETER_LABELS.get(name, name),
                rank_correlation=round(rho, 3),
                importance=round(abs(rho), 3),
            )
        )
    items.sort(key=lambda item: item.importance, reverse=True)
    return items


def _parameter_summary(
    draws: dict[str, np.ndarray], triplet_spec: dict[str, tuple[float, float, float]]
) -> list[dict[str, Any]]:
    summary = []
    for name, (mode, low, high) in triplet_spec.items():
        sample = draws[name]
        summary.append(
            {
                "parameter": name,
                "label": PARAMETER_LABELS.get(name, name),
                "mode": mode,
                "range": [low, high],
                "sample_median": round(float(np.median(sample)), 3),
                "sample_p05": round(float(np.percentile(sample, 5)), 3),
                "sample_p95": round(float(np.percentile(sample, 95)), 3),
            }
        )
    return summary


def simulate_scenario(
    db: Session,
    analysis: Analysis,
    options: SimulationOptions,
    *,
    persist: bool = True,
) -> ScenarioResponse:
    alternative = options.alternative if options.alternative in ALTERNATIVES else DEFAULT_ALTERNATIVE
    profile = ALTERNATIVES[alternative]
    triplet_spec: dict[str, tuple[float, float, float]] = dict(profile["parameters"])
    for name, override in options.parameter_overrides.items():
        if name in triplet_spec:
            mode, low, high = triplet_spec[name]
            triplet_spec[name] = (override, min(low, override), max(high, override))

    rng = np.random.default_rng(options.seed)
    draws = _draw(rng, triplet_spec, options.iterations)
    values = _indicators(
        draws,
        years=options.years,
        area_ha=options.area_ha,
        rainfall_factor=options.rainfall_factor,
    )
    indicators = _indicator_results(values)
    sensitivity = _sensitivity(draws, values)
    parameter_summary = _parameter_summary(draws, triplet_spec)
    assumptions = [
        f"Alternative: {profile['label']} — {profile['description']}",
        f"Area: {options.area_ha:,.0f} ha; horizon: {options.years} years; rainfall factor: {options.rainfall_factor:.2f}.",
        f"{options.iterations} independent triangular draws with seed {options.seed}.",
        "Baseline is current land use with zero net change on each indicator.",
        "Area scaling factor ranges from 0.85 to 1.10 for per-hectare outcomes.",
    ]
    provenance = {
        "engine": "paradox-demo-monte-carlo",
        "version": 1,
        "seed": options.seed,
        "iterations": options.iterations,
        "alternative": alternative,
        "baseline": "current land use (zero delta)",
        "indicator_formulas": {
            "carbon_gain_tc_ha": "carbon_rate_tc_ha_yr × years × area_scale",
            "dry_season_flow_change_pct": "flow_change_pct × rainfall_factor",
            "flood_peak_reduction_pct": "clip(flood_reduction_pct × rainfall_factor, -10, 85)",
            "soil_retention_delta_pct": "clip(soil_retention_pct, 0, 95)",
            "biodiversity_delta": "triangular draw",
            "cost_index": "triangular draw",
        },
        "data_status": "demo ranges; replace with local measurements before decision use",
    }

    run_id = f"scn_{uuid.uuid4().hex[:16]}"
    created_at = datetime.now(timezone.utc)
    if persist:
        db.add(
            ScenarioRun(
                id=run_id,
                analysis_id=analysis.id,
                name=f"{profile['label']} — {options.years}y",
                kind="monte_carlo",
                inputs=options.model_dump(),
                results={
                    "indicators": [indicator.model_dump() for indicator in indicators],
                    "sensitivity": [item.model_dump() for item in sensitivity],
                },
                uncertainty={"parameter_summary": parameter_summary},
                assumptions=assumptions,
                provenance=provenance,
            )
        )
        db.commit()

    return ScenarioResponse(
        id=run_id,
        analysis_id=analysis.id,
        scenario=alternative,
        scenario_label=profile["label"],
        indicators=indicators,
        sensitivity=sensitivity,
        parameter_summary=parameter_summary,
        assumptions=assumptions,
        limitations=IMPLEMENTATION_LIMITS + list(profile["caveats"]),
        provenance=provenance,
        created_at=created_at,
    )
