"""Scenario laboratory and alternative comparison endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Analysis, ComparisonRun, ScenarioRun
from ..schemas import (
    ComparisonRequest,
    ComparisonResponse,
    CounterfactualRequest,
    CounterfactualResponse,
    CounterfactualRow,
    IndicatorResult,
    ScenarioHistoryItem,
    ScenarioResponse,
    SimulationOptions,
)
from ..services.optimization import compare_alternatives, counterfactual_analysis
from ..services.simulation import (
    ALTERNATIVES,
    CATEGORY_LABELS,
    ALTERNATIVE_GROUPS,
    UnsupportedCategoryError,
    alternatives_for_category,
    category_for_analysis,
    ensure_supported_category,
    simulate_scenario,
)

router = APIRouter(prefix="/api", tags=["simulation"])


def _category_or_409(analysis: Analysis) -> str:
    category = category_for_analysis(analysis)
    try:
        ensure_supported_category(category)
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return category


@router.get("/simulations/alternatives")
def list_alternatives() -> dict:
    return {
        "alternatives": [
            {
                "key": key,
                "label": profile["label"],
                "description": profile["description"],
                "category": profile["category"],
                "caveats": profile["caveats"],
            }
            for key, profile in ALTERNATIVES.items()
        ],
        "categories": [
            {"key": key, "label": CATEGORY_LABELS[key], "alternatives": options}
            for key, options in ALTERNATIVE_GROUPS.items()
        ],
        "notice": (
            "Alternative parameter ranges are demo estimates, not local measurements. "
            "They are shared across assessments in the same intervention family."
        ),
    }


@router.get("/analyses/{analysis_id}/alternatives")
def analysis_alternatives(analysis_id: str, db: Session = Depends(get_db)) -> dict:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    category = _category_or_409(analysis)
    options = alternatives_for_category(category)
    return {
        "analysis_id": analysis_id,
        "category": category,
        "category_label": CATEGORY_LABELS[category],
        "alternatives": [
            {
                "key": key,
                "label": ALTERNATIVES[key]["label"],
                "description": ALTERNATIVES[key]["description"],
                "caveats": ALTERNATIVES[key]["caveats"],
            }
            for key in options
        ],
        "notice": "Parameter ranges are demo estimates, not local measurements.",
    }


@router.get(
    "/analyses/{analysis_id}/scenarios", response_model=list[ScenarioHistoryItem]
)
def scenario_history(
    analysis_id: str, db: Session = Depends(get_db)
) -> list[ScenarioHistoryItem]:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    runs = (
        db.query(ScenarioRun)
        .filter(ScenarioRun.analysis_id == analysis_id)
        .order_by(ScenarioRun.created_at.desc())
        .all()
    )
    items: list[ScenarioHistoryItem] = []
    for run in runs:
        inputs = run.inputs or {}
        results = run.results or {}
        indicators = [
            IndicatorResult(**indicator)
            for indicator in results.get("indicators", [])
            if isinstance(indicator, dict)
        ]
        alternative = str(inputs.get("resolved_alternative") or inputs.get("alternative") or "")
        profile = ALTERNATIVES.get(alternative, {})
        items.append(
            ScenarioHistoryItem(
                id=run.id,
                analysis_id=run.analysis_id,
                name=run.name,
                scenario=alternative,
                scenario_label=str(profile.get("label") or run.name),
                inputs=inputs,
                indicators=indicators,
                assumptions=run.assumptions or [],
                created_at=run.created_at,
            )
        )
    return items


@router.get("/analyses/{analysis_id}/comparisons", response_model=list[ComparisonResponse])
def comparison_history(
    analysis_id: str, db: Session = Depends(get_db)
) -> list[ComparisonResponse]:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    runs = (
        db.query(ComparisonRun)
        .filter(ComparisonRun.analysis_id == analysis_id)
        .order_by(ComparisonRun.created_at.desc())
        .limit(10)
        .all()
    )
    history: list[ComparisonResponse] = []
    for run in runs:
        results = run.results or {}
        history.append(
            ComparisonResponse(
                id=run.id,
                analysis_id=run.analysis_id,
                alternatives=results.get("alternatives", []),
                pareto_keys=results.get("pareto_keys", []),
                objective_labels=results.get("objective_labels", {}),
                trade_off_summary=results.get("trade_off_summary", ""),
                assumptions=run.assumptions or [],
                created_at=run.created_at,
            )
        )
    return history


@router.post("/analyses/{analysis_id}/simulate", response_model=ScenarioResponse)
def simulate(
    analysis_id: str, options: SimulationOptions, db: Session = Depends(get_db)
) -> ScenarioResponse:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    _category_or_409(analysis)
    try:
        result = simulate_scenario(db, analysis, options)
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="scenario_run",
            title=f"Scenario simulated: {result.scenario_label}",
            detail=f"{options.iterations} draws, {options.years}-year horizon.",
            entity_id=analysis_id,
        )
    )
    db.commit()
    return result


@router.post("/analyses/{analysis_id}/compare", response_model=ComparisonResponse)
def compare(
    analysis_id: str, request: ComparisonRequest, db: Session = Depends(get_db)
) -> ComparisonResponse:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    if request.analysis_id != analysis_id:
        request = request.model_copy(update={"analysis_id": analysis_id})
    _category_or_409(analysis)
    try:
        result = compare_alternatives(db, analysis, request)
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="comparison_run",
            title="Alternative comparison completed",
            detail=f"Pareto set: {', '.join(result.pareto_keys)}.",
            entity_id=analysis_id,
        )
    )
    db.commit()
    return result


@router.post(
    "/analyses/{analysis_id}/counterfactuals", response_model=CounterfactualResponse
)
def counterfactual(
    analysis_id: str, request: CounterfactualRequest, db: Session = Depends(get_db)
) -> CounterfactualResponse:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    if request.analysis_id != analysis_id:
        request = request.model_copy(update={"analysis_id": analysis_id})
    _category_or_409(analysis)
    try:
        result = counterfactual_analysis(db, analysis, request)
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="counterfactual_run",
            title="Counterfactual frame evaluated",
            detail=f"{result.climate_label}: {len(result.rows)} rows.",
            entity_id=analysis_id,
        )
    )
    db.commit()
    return result


@router.get(
    "/analyses/{analysis_id}/counterfactuals",
    response_model=list[CounterfactualResponse],
)
def counterfactual_history(
    analysis_id: str, db: Session = Depends(get_db)
) -> list[CounterfactualResponse]:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    runs = (
        db.query(ComparisonRun)
        .filter(ComparisonRun.analysis_id == analysis_id)
        .order_by(ComparisonRun.created_at.desc())
        .limit(20)
        .all()
    )
    history: list[CounterfactualResponse] = []
    for run in runs:
        results = run.results or {}
        if results.get("mode") != "counterfactual":
            continue
        rows = [
            CounterfactualRow(**row)
            for row in results.get("rows", [])
            if isinstance(row, dict)
        ]
        history.append(
            CounterfactualResponse(
                id=run.id,
                analysis_id=run.analysis_id,
                category=str(results.get("category", "")),
                climate_preset=str(results.get("climate_preset", "current")),
                climate_label=str(results.get("climate_label", "Current climate")),
                rainfall_factor=float(results.get("rainfall_factor", 1.0)),
                rows=rows,
                objective_labels=results.get("objective_labels", {}),
                baseline_note=str(results.get("baseline_note", "")),
                assumptions=run.assumptions or [],
                created_at=run.created_at,
            )
        )
        if len(history) >= 10:
            break
    return history
