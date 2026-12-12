"""Analysis creation, pathway discovery and expert review endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Analysis, ComparisonRun, Pathway, ScenarioRun
from ..schemas import (
    AnalysisCreate,
    AnalysisDraft,
    AnalysisExtractRequest,
    AnalysisListResponse,
    AnalysisOut,
    AnalysisRunResponse,
    AnalysisUpdate,
    PathwayOut,
    PathwayReviewUpdate,
)
from ..services.extraction import (
    canonical_intervention_type,
    canonical_node_for_intervention,
    classify_intervention,
    extract_analysis_draft,
)
from ..services.upd import pathway_to_schema, run_analysis

router = APIRouter(prefix="/api/analyses", tags=["analyses"])

SUPPORTED_CLASSIFICATIONS = {
    "directly_supported",
    "indirectly_supported",
    "partially_supported",
}


def _classification_view(analysis: Analysis) -> dict[str, object]:
    payload = analysis.extraction_payload or {}
    return {
        "classification_confidence": float(
            payload.get("classification_confidence") or 0.0
        ),
        "classification_requires_review": bool(
            payload.get("classification_requires_review")
        ),
        "classification_ambiguity_flags": list(
            payload.get("classification_ambiguity_flags") or []
        ),
        "supporting_activities": list(payload.get("supporting_activities") or []),
    }


def _store_classification(
    analysis: Analysis, classification: dict[str, object]
) -> None:
    payload = dict(analysis.extraction_payload or {})
    payload.update(classification)
    payload["classification"] = dict(classification)
    analysis.extraction_payload = payload


def _canonical_or_422(value: str | None) -> str:
    """Map aliases, keep unclassified explicit, reject anything unsupported."""
    if value is None or not value.strip():
        return "unclassified"
    cleaned = "_".join(value.strip().lower().replace("-", " ").split())
    if cleaned == "unclassified":
        return "unclassified"
    canonical = canonical_intervention_type(value)
    if canonical is None:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unsupported intervention category '{value}'. The user-selected "
                "category is never silently replaced; choose a supported category."
            ),
        )
    return canonical


def _analysis_out(
    db: Session, analysis: Analysis, pathway_count: int, supported_count: int
) -> AnalysisOut:
    classification = _classification_view(analysis)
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
        estimated_budget_npr=analysis.estimated_budget_npr,
        implementation_duration_years=analysis.implementation_duration_years,
        target_population=analysis.target_population,
        latitude=analysis.latitude,
        longitude=analysis.longitude,
        assumptions=analysis.assumptions or [],
        extraction_mode=analysis.extraction_mode,
        extraction_payload=analysis.extraction_payload or {},
        classification_confidence=float(classification["classification_confidence"]),
        classification_requires_review=bool(
            classification["classification_requires_review"]
        ),
        classification_ambiguity_flags=list(
            classification["classification_ambiguity_flags"]
        ),
        supporting_activities=list(classification["supporting_activities"]),
        research_run_id=analysis.research_run_id,
        status=analysis.status,
        summary=analysis.summary,
        created_at=analysis.created_at,
        updated_at=analysis.updated_at,
        last_run_at=analysis.last_run_at,
        pathway_count=pathway_count,
        supported_pathway_count=supported_count,
        pathway_diagnostics=analysis.extraction_payload.get("pathway_diagnostics", {})
        if analysis.extraction_payload
        else {},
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
    canonical = _canonical_or_422(payload.intervention_type)
    confirmed = bool(payload.classification_confirmed or payload.classification_manual_override)
    requires_review = canonical == "unclassified" or (
        payload.classification_requires_review and not confirmed
    )
    classification = {
        "intervention_type": canonical,
        "matched_intervention_node_id": canonical_node_for_intervention(canonical),
        "classification_confidence": (
            1.0 if payload.classification_manual_override and canonical != "unclassified"
            else payload.classification_confidence
        ),
        "classification_requires_review": requires_review,
        "classification_confirmed": confirmed and canonical != "unclassified",
        "classification_manual_override": payload.classification_manual_override,
        "classification_basis": payload.classification_basis,
        "classification_ambiguity_flags": payload.classification_ambiguity_flags,
        "supporting_activities": payload.supporting_activities,
        "classification_alternatives": payload.classification_alternatives,
    }
    analysis = Analysis(
        id=f"ana_{uuid.uuid4().hex[:16]}",
        title=payload.title,
        intervention_text=payload.intervention_text,
        intervention_type=canonical,
        matched_intervention_node_id=canonical_node_for_intervention(canonical),
        location=payload.location,
        country=payload.country,
        geo_scope=payload.geo_scope,
        intended_benefits=payload.intended_benefits,
        ecosystems=payload.ecosystems,
        environmental_variables=payload.environmental_variables,
        affected_populations=payload.affected_populations,
        time_horizon_years=payload.time_horizon_years,
        estimated_budget_npr=payload.estimated_budget_npr,
        implementation_duration_years=payload.implementation_duration_years,
        target_population=payload.target_population,
        latitude=payload.latitude,
        longitude=payload.longitude,
        assumptions=payload.assumptions,
        extraction_mode=payload.extraction_mode,
        extraction_payload={
            **payload.model_dump(),
            **classification,
            "classification": classification,
        },
        status="draft",
        summary=(
            "Draft created. Confirm the intervention category, then run pathway "
            "discovery, or keep it as a reviewable hypothesis record."
            if requires_review
            else "Draft created. Run pathway discovery to scan the evidence graph, "
            "or keep it as a reviewable hypothesis record."
        ),
    )
    db.add(analysis)
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="analysis_create",
            title=f"Analysis created: {analysis.title}",
            detail=f"{canonical} — {payload.location}",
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


@router.patch("/{analysis_id}", response_model=AnalysisOut)
def update_analysis(
    analysis_id: str, payload: AnalysisUpdate, db: Session = Depends(get_db)
) -> AnalysisOut:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    updates = payload.model_dump(exclude_unset=True)

    confirm_flag = updates.pop("classification_confirmed", None)
    confidence_note = updates.pop("classification_confidence", None)
    notes_patch = updates.pop("classification_notes", None)

    existing = dict(analysis.extraction_payload or {})
    type_changed = False
    text_changed = False
    classification_patch: dict[str, object] = {}

    if "intervention_type" in updates:
        canonical = _canonical_or_422(updates["intervention_type"])
        previous = analysis.intervention_type
        updates["intervention_type"] = canonical
        updates["matched_intervention_node_id"] = canonical_node_for_intervention(
            canonical
        )
        type_changed = canonical != previous
        classification_patch = {
            "classification_confidence": (
                confidence_note
                if confidence_note is not None
                else (1.0 if canonical != "unclassified" else 0.0)
            ),
            "classification_requires_review": canonical == "unclassified",
            "classification_confirmed": canonical != "unclassified",
            "classification_manual_override": True,
            "classification_basis": [f"user-selected category: {canonical}"],
            "classification_ambiguity_flags": (
                ["The user explicitly selected this category; text classification was not applied."]
                if canonical == "unclassified"
                else []
            ),
        }
    elif "intervention_text" in updates:
        text_changed = True
        result = classify_intervention(updates["intervention_text"])
        canonical = (
            result.rule["intervention_type"] if result.rule else "unclassified"
        )
        updates["intervention_type"] = canonical
        updates["matched_intervention_node_id"] = canonical_node_for_intervention(
            canonical
        )
        classification_patch = {
            "classification_confidence": result.confidence,
            "classification_requires_review": result.requires_manual_review,
            "classification_confirmed": not result.requires_manual_review,
            "classification_manual_override": False,
            "classification_basis": result.basis,
            "classification_ambiguity_flags": result.ambiguity_flags,
            "supporting_activities": result.supporting_activities,
            "classification_alternatives": result.alternatives,
        }

    if confirm_flag is not None:
        target_type = str(updates.get("intervention_type", analysis.intervention_type))
        if confirm_flag and target_type == "unclassified":
            raise HTTPException(
                status_code=422,
                detail="Select a supported category before confirming the classification.",
            )
        classification_patch["classification_confirmed"] = bool(confirm_flag)
        classification_patch["classification_requires_review"] = (
            False
            if confirm_flag
            else bool(
                classification_patch.get(
                    "classification_requires_review",
                    existing.get("classification_requires_review", True),
                )
            )
        )

    if notes_patch is not None:
        classification_patch["classification_notes"] = notes_patch

    for field, value in updates.items():
        setattr(analysis, field, value)

    if classification_patch:
        merged = dict(analysis.extraction_payload or {})
        merged.update(classification_patch)
        merged["classification"] = {
            **{k: v for k, v in existing.get("classification", {}).items()},
            **classification_patch,
        }
        analysis.extraction_payload = merged

    if type_changed or text_changed:
        removed = (
            db.query(Pathway)
            .filter(Pathway.analysis_id == analysis.id)
            .delete(synchronize_session=False)
        )
        analysis.status = "draft"
        analysis.summary = (
            "Intervention category or description changed. "
            f"{removed} stale pathway(s) removed; run pathway discovery again for the "
            "current category."
        )

    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="analysis_update",
            title=f"Assessment updated: {analysis.title}",
            detail=", ".join(sorted(updates))[:400]
            + (", classification confirmed" if confirm_flag else ""),
            entity_id=analysis.id,
        )
    )
    db.commit()
    db.refresh(analysis)
    total, supported = _counts(db, analysis_id)
    return _analysis_out(db, analysis, total, supported)


@router.delete(
    "/{analysis_id}", status_code=204, response_class=Response, response_model=None
)
def delete_analysis(analysis_id: str, db: Session = Depends(get_db)) -> None:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    db.query(ComparisonRun).filter(ComparisonRun.analysis_id == analysis_id).delete()
    db.query(ScenarioRun).filter(ScenarioRun.analysis_id == analysis_id).delete()
    db.query(Pathway).filter(Pathway.analysis_id == analysis_id).delete()
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="analysis_delete",
            title=f"Assessment deleted: {analysis.title}",
            detail=analysis.location,
            entity_id=None,
        )
    )
    db.delete(analysis)
    db.commit()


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
