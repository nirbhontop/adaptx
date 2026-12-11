"""Scenario lab and alternative comparison endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Analysis
from ..schemas import (
    ComparisonRequest,
    ComparisonResponse,
    ScenarioResponse,
    SimulationOptions,
)
from ..services.optimization import compare_alternatives
from ..services.simulation import ALTERNATIVES, simulate_scenario
import uuid

router = APIRouter(prefix="/api", tags=["simulation"])


@router.get("/simulations/alternatives")
def list_alternatives() -> dict:
    return {
        "alternatives": [
            {
                "key": key,
                "label": profile["label"],
                "description": profile["description"],
                "caveats": profile["caveats"],
            }
            for key, profile in ALTERNATIVES.items()
        ],
        "notice": "Parameter ranges are demo estimates, not local measurements.",
    }


@router.post("/analyses/{analysis_id}/simulate", response_model=ScenarioResponse)
def simulate(
    analysis_id: str, options: SimulationOptions, db: Session = Depends(get_db)
) -> ScenarioResponse:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    result = simulate_scenario(db, analysis, options)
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
    result = compare_alternatives(db, analysis, request)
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
