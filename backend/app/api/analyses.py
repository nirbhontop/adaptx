"""Analysis creation, pathway discovery and expert review endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Analysis, Pathway
from ..schemas import (
    AnalysisCreate,
    AnalysisDraft,
    AnalysisExtractRequest,
    AnalysisListResponse,
    AnalysisOut,
    AnalysisRunResponse,
    PathwayOut,
    PathwayReviewUpdate,
)
from ..services.extraction import extract_analysis_draft
from ..services.upd import pathway_to_schema, run_analysis

router = APIRouter(prefix="/api/analyses", tags=["analyses"])

SUPPORTED_CLASSIFICATIONS = {
    "directly_supported",
    "indirectly_supported",
    "partially_supported",
}


def _analysis_out(
    db: Session, analysis: Analysis, pathway_count: int, supported_count: int
) -> AnalysisOut:
    return AnalysisOut(
        id=analysis.id,
        title=analysis.title,
        intervention_text=analysis.intervention_text,
        intervention_type=analysis.intervention_type,
        matched_intervention_node_id=analysis.matched_intervention_node_id,
        location=analysis.location,
        country=analysis.country,
        geo_scope=analysis.geo_scope,
        intended_benefits=analysis.intended_benefits or [],
        ecosystems=analysis.ecosystems or [],
        environmental_variables=analysis.environmental_variables or [],
        affected_populations=analysis.affected_populations or [],
        time_horizon_years=analysis.time_horizon_years,
        assumptions=analysis.assumptions or [],
        extraction_mode=analysis.extraction_mode,
        extraction_payload=analysis.extraction_payload or {},
        status=analysis.status,
        summary=analysis.summary,
        created_at=analysis.created_at,
        updated_at=analysis.updated_at,
        last_run_at=analysis.last_run_at,
        pathway_count=pathway_count,
        supported_pathway_count=supported_count,
    )


def _counts(db: Session, analysis_id: str) -> tuple[int, int]:
    total = (
        db.query(func.count(Pathway.id))
        .filter(Pathway.analysis_id == analysis_id)
        .scalar()
        or 0
    )
    supported = (
        db.query(func.count(Pathway.id))
        .filter(
            Pathway.analysis_id == analysis_id,
            Pathway.classification.in_(SUPPORTED_CLASSIFICATIONS),
        )
        .scalar()
        or 0
    )
    return total, supported


@router.post("/extract", response_model=AnalysisDraft)
def extract(req: AnalysisExtractRequest) -> AnalysisDraft:
    return extract_analysis_draft(req)


@router.post("", response_model=AnalysisOut, status_code=201)
def create_analysis(payload: AnalysisCreate, db: Session = Depends(get_db)) -> AnalysisOut:
    analysis = Analysis(
        id=f"ana_{uuid.uuid4().hex[:16]}",
        title=payload.title,
        intervention_text=payload.intervention_text,
        intervention_type=payload.intervention_type,
        matched_intervention_node_id=payload.matched_intervention_node_id,
        location=payload.location,
        country=payload.country,
        geo_scope=payload.geo_scope,
        intended_benefits=payload.intended_benefits,
        ecosystems=payload.ecosystems,
        environmental_variables=payload.environmental_variables,
        affected_populations=payload.affected_populations,
        time_horizon_years=payload.time_horizon_years,
        assumptions=payload.assumptions,
        extraction_mode=payload.extraction_mode,
        extraction_payload=payload.model_dump(),
        status="draft",
        summary=(
            "Draft created. Run pathway discovery to scan the evidence graph, "
            "or keep it as a reviewable hypothesis record."
        ),
    )
    db.add(analysis)
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="analysis_create",
            title=f"Analysis created: {analysis.title}",
            detail=f"{payload.intervention_type} — {payload.location}",
            entity_id=analysis.id,
        )
    )
    db.commit()
    db.refresh(analysis)
    return _analysis_out(db, analysis, 0, 0)


@router.get("", response_model=AnalysisListResponse)
def list_analyses(db: Session = Depends(get_db)) -> AnalysisListResponse:
    analyses = db.query(Analysis).order_by(Analysis.created_at.desc()).all()
    items = []
    for analysis in analyses:
        total, supported = _counts(db, analysis.id)
        items.append(_analysis_out(db, analysis, total, supported))
    return AnalysisListResponse(total=len(items), items=items)


@router.get("/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: str, db: Session = Depends(get_db)) -> AnalysisOut:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    total, supported = _counts(db, analysis_id)
    return _analysis_out(db, analysis, total, supported)


@router.post("/{analysis_id}/run", response_model=AnalysisRunResponse)
def run(analysis_id: str, db: Session = Depends(get_db)) -> AnalysisRunResponse:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    created, message = run_analysis(db, analysis)
    db.refresh(analysis)
    total, supported = _counts(db, analysis_id)
    return AnalysisRunResponse(
        analysis=_analysis_out(db, analysis, total, supported),
        pathways_created=created,
        message=message,
        mode=analysis.extraction_mode,
    )


@router.get("/{analysis_id}/pathways", response_model=list[PathwayOut])
def list_pathways(analysis_id: str, db: Session = Depends(get_db)) -> list[PathwayOut]:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    pathways = (
        db.query(Pathway)
        .filter(Pathway.analysis_id == analysis_id)
        .order_by(Pathway.score.desc())
        .all()
    )
    return [pathway_to_schema(db, pathway) for pathway in pathways]


@router.patch("/pathways/{pathway_id}/review", response_model=PathwayOut)
def review_pathway(
    pathway_id: str, payload: PathwayReviewUpdate, db: Session = Depends(get_db)
) -> PathwayOut:
    pathway = db.get(Pathway, pathway_id)
    if pathway is None:
        raise HTTPException(status_code=404, detail="Pathway not found.")
    pathway.review_status = payload.review_status
    pathway.reviewer_note = payload.reviewer_note
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="pathway_review",
            title=f"Pathway marked {payload.review_status}",
            detail=payload.reviewer_note[:400],
            entity_id=pathway.id,
        )
    )
    db.commit()
    db.refresh(pathway)
    return pathway_to_schema(db, pathway)
