"""Live evidence research endpoints.

Research is started separately from assessment creation so the user can review
retrieved evidence before any analysis or simulation is produced. Applying a
research run persists its sources, relationships and simulation inputs onto a
new assessment.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Activity, Analysis, Document, Relationship, ResearchRun
from ..schemas import (
    ResearchApplyRequest,
    ResearchApplyResponse,
    ResearchRunOut,
    ResearchStartRequest,
)
from ..services.extraction import (
    _resolve_or_create_node,
    canonical_intervention_type,
    canonical_node_for_intervention,
)
from ..services.research import (
    create_research_run,
    execute_research,
    research_payload,
)
from ..services.upd import run_analysis

router = APIRouter(tags=["research"])


def _get_run(db: Session, research_id: str) -> ResearchRun:
    run = db.get(ResearchRun, research_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return run


@router.post("/api/research", response_model=ResearchRunOut, status_code=202)
def start_research(
    payload: ResearchStartRequest,
    background: BackgroundTasks,
    wait: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> ResearchRunOut:
    if not settings.research_enabled:
        run = create_research_run(db, payload)
        run.status = "complete_limited"
        run.stage = "finalize"
        run.missing = ["Live research disabled by configuration"]
        run.notes = [
            "PARADOX_RESEARCH_ENABLED is false. No external retrieval was attempted; "
            "assessment creation remains available with a limited-evidence label."
        ]
        stages = [dict(stage) for stage in (run.stages or [])]
        for stage in stages:
            stage["status"] = "skipped"
        run.stages = stages
        db.commit()
        db.refresh(run)
        return ResearchRunOut(**research_payload(run))

    run = create_research_run(db, payload)
    if wait:
        execute_research(run.id)
        db.expire_all()
        run = _get_run(db, run.id)
    else:
        background.add_task(execute_research, run.id)
    return ResearchRunOut(**research_payload(run))


@router.get("/api/research/{research_id}", response_model=ResearchRunOut)
def get_research(
    research_id: str, db: Session = Depends(get_db)
) -> ResearchRunOut:
    run = _get_run(db, research_id)
    return ResearchRunOut(**research_payload(run))


@router.get("/api/analyses/{analysis_id}/research", response_model=ResearchRunOut)
def get_analysis_research(
    analysis_id: str, db: Session = Depends(get_db)
) -> ResearchRunOut:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    run = None
    if analysis.research_run_id:
        run = db.get(ResearchRun, analysis.research_run_id)
    if run is None:
        run = (
            db.query(ResearchRun)
            .filter(ResearchRun.analysis_id == analysis_id)
            .order_by(ResearchRun.created_at.desc())
            .first()
        )
    if run is None:
        raise HTTPException(status_code=404, detail="No research run linked to this analysis.")
    return ResearchRunOut(**research_payload(run))


def _document_for_source(db: Session, source: dict[str, Any]) -> Document:
    doi = (source.get("doi") or "").strip() or None
    existing = None
    if doi:
        existing = db.query(Document).filter(Document.doi == doi).first()
    if existing is None and source.get("url"):
        existing = db.query(Document).filter(Document.url == source["url"]).first()
    if existing is not None:
        return existing
    document = Document(
        id=f"doc_{uuid.uuid4().hex[:16]}",
        title=(source.get("title") or "Research source")[:512],
        authors=list(source.get("authors") or []),
        year=source.get("year"),
        venue=(source.get("venue") or None),
        doi=doi,
        url=source.get("url"),
        access_url=source.get("url"),
        abstract=(source.get("abstract") or "")[:20000],
        source_type=source.get("source_type") or "scientific_report",
        is_demo=False,
        ingestion_status="ready",
        document_metadata={
            "provenance": "live_research",
            "source_class": source.get("source_class"),
            "retrieval_date": source.get("retrieval_date"),
            "publication_date": source.get("publication_date"),
            "geographic_relevance": source.get("geographic_relevance"),
            "temporal_coverage": source.get("temporal_coverage"),
            "verification_status": source.get("verification_status"),
            "dataset_id": source.get("dataset_id"),
            "publisher": source.get("publisher"),
        },
    )
    db.add(document)
    db.flush()
    return document


@router.post(
    "/api/research/{research_id}/apply", response_model=ResearchApplyResponse, status_code=201
)
def apply_research(
    research_id: str,
    payload: ResearchApplyRequest,
    db: Session = Depends(get_db),
) -> ResearchApplyResponse:
    run = _get_run(db, research_id)
    if run.status not in {"complete", "complete_limited"}:
        raise HTTPException(
            status_code=409,
            detail="Research is not finished. Review the run before creating an assessment.",
        )
    if run.analysis_id:
        analysis = db.get(Analysis, run.analysis_id)
        if analysis is not None:
            return ResearchApplyResponse(
                analysis_id=analysis.id,
                research_run_id=run.id,
                sources_linked=len(run.sources or []),
                relationships_linked=len(run.relationships or []),
                pathways_created=0,
            )

    request = run.request or {}
    draft = run.draft or {}
    simulation_inputs = run.simulation_inputs or {}
    location = request.get("location") or draft.get("location") or "Nepal"

    draft_type = draft.get("intervention_type", "unclassified")
    override_raw = payload.intervention_type
    if override_raw:
        if "_".join(override_raw.strip().lower().replace("-", " ").split()) == "unclassified":
            raise HTTPException(
                status_code=409,
                detail=(
                    "The explicit category is 'unclassified'; select a supported "
                    "category before creating the assessment."
                ),
            )
        override = canonical_intervention_type(override_raw)
        if override is None:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Unsupported intervention category '{override_raw}'. "
                    "The explicit category is never silently replaced."
                ),
            )
        classification_type = override
        manual_override = override != canonical_intervention_type(str(draft_type))
        classification_confidence = 1.0
        requires_review = False
    else:
        classification_type = canonical_intervention_type(str(draft_type)) or "unclassified"
        manual_override = False
        classification_confidence = float(draft.get("classification_confidence") or 0.0)
        requires_review = bool(draft.get("classification_requires_review")) and not (
            payload.classification_confirmed or draft.get("classification_confirmed")
        )

    if classification_type == "unclassified" or requires_review:
        raise HTTPException(
            status_code=409,
            detail=(
                "Intervention classification needs manual confirmation before an "
                "assessment or pathway scan is created. Re-apply with an explicit "
                "intervention_type or classification_confirmed=true. Proposed "
                f"category: {draft.get('intervention_type')}; alternatives: "
                + ", ".join(
                    str(item.get("intervention_type"))
                    for item in (draft.get("classification_alternatives") or [])
                )
            ),
        )

    analysis = Analysis(
        id=f"ana_{uuid.uuid4().hex[:16]}",
        title=(draft.get("title") or "Evidence-grounded assessment")[:512],
        intervention_text=str(request.get("description") or ""),
        intervention_type=classification_type,
        matched_intervention_node_id=canonical_node_for_intervention(
            classification_type
        ),
        location=location,
        country=draft.get("country", "Nepal"),
        geo_scope=draft.get("geo_scope", location),
        intended_benefits=draft.get("intended_benefits") or [],
        ecosystems=draft.get("ecosystems") or [],
        environmental_variables=draft.get("environmental_variables") or [],
        affected_populations=draft.get("affected_populations") or [],
        time_horizon_years=int(draft.get("time_horizon_years") or request.get("time_horizon_years") or 20),
        estimated_budget_npr=draft.get("estimated_budget_npr"),
        implementation_duration_years=draft.get("implementation_duration_years"),
        target_population=draft.get("target_population"),
        latitude=simulation_inputs.get("latitude") or draft.get("latitude"),
        longitude=simulation_inputs.get("longitude") or draft.get("longitude"),
        assumptions=list(draft.get("assumptions") or [])
        + [
            "Evidence retrieved at assessment time may be updated later; sources carry retrieval dates.",
            "Retrieved relationships are candidate mechanisms and remain subject to expert review.",
        ],
        extraction_mode="research-grounded",
        extraction_payload={
            "research_run_id": run.id,
            "draft": draft,
            "source_count": len(run.sources or []),
            "simulation_inputs": simulation_inputs,
            "classification": {
                "intervention_type": classification_type,
                "matched_intervention_node_id": canonical_node_for_intervention(
                    classification_type
                ),
                "classification_confidence": classification_confidence,
                "classification_requires_review": False,
                "classification_confirmed": True,
                "classification_manual_override": manual_override,
                "classification_basis": (
                    [f"user-selected category: {classification_type}"]
                    if manual_override
                    else list(draft.get("classification_basis") or [])
                ),
                "classification_ambiguity_flags": list(
                    draft.get("classification_ambiguity_flags") or []
                ),
                "supporting_activities": list(
                    draft.get("supporting_activities") or []
                ),
            },
            "classification_confidence": classification_confidence,
            "classification_requires_review": False,
            "classification_confirmed": True,
            "classification_manual_override": manual_override,
            "classification_ambiguity_flags": list(
                draft.get("classification_ambiguity_flags") or []
            ),
            "supporting_activities": list(draft.get("supporting_activities") or []),
        },
        research_run_id=run.id,
        status="draft",
        summary=(
            f"Draft created from {len(run.sources or [])} retrieved sources. "
            "Run pathway discovery to scan the evidence graph."
        ),
    )
    db.add(analysis)
    db.flush()

    document_map: dict[str, Document] = {}
    for source in run.sources or []:
        document = _document_for_source(db, source)
        document_map[source.get("id", "")] = document

    node_cache = {}
    linked = 0
    for item in run.relationships or []:
        subject = str(item.get("subject") or "").strip()
        target = str(item.get("target") or "").strip()
        if not subject or not target:
            continue
        source_node = _resolve_or_create_node(
            db,
            subject,
            geo_scope=location,
            cache=node_cache,
        )
        target_node = _resolve_or_create_node(
            db,
            target,
            geo_scope=location,
            cache=node_cache,
        )
        document = document_map.get(item.get("source_id") or "")
        relation_type = str(item.get("relation_type") or "influences")[:64]
        relationship = Relationship(
            id=f"rel_{uuid.uuid4().hex[:16]}",
            source_node_id=source_node.id,
            target_node_id=target_node.id,
            relation_type=relation_type,
            polarity=-1 if relation_type == "decreases" else 1,
            description="Relationship extracted from live research evidence. Pending expert review.",
            evidence_class=str(item.get("evidence_class") or "association")[:48],
            evidence_strength="limited",
            confidence=float(item.get("confidence") or 0.4),
            document_id=document.id if document else None,
            page_ref="abstract",
            excerpt=str(item.get("excerpt") or "")[:2000],
            conditions=list(item.get("conditions") or []),
            geo_scope=str(item.get("geo_scope") or location)[:256],
            temporal_scope="unstated",
            contradicting_evidence=[],
            is_inferred=False,
            is_demo=False,
            relationship_metadata={
                "research_run": run.id,
                "analysis_scope": analysis.id,
                "validation_status": item.get("validation_status", "hypothesis"),
                "extraction_method": "live_research",
                "review_required": True,
            },
        )
        db.add(relationship)
        linked += 1

    run.analysis_id = analysis.id
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="research_apply",
            title=f"Evidence-grounded assessment created: {analysis.title}",
            detail=(
                f"{len(document_map)} sources, {linked} relationships, "
                f"run {run.id}"
            )[:400],
            entity_id=analysis.id,
        )
    )
    db.commit()

    pathways_created = 0
    if payload.run_pathways:
        pathways_created, _ = run_analysis(db, analysis)
        db.refresh(analysis)

    return ResearchApplyResponse(
        analysis_id=analysis.id,
        research_run_id=run.id,
        sources_linked=len(document_map),
        relationships_linked=linked,
        pathways_created=pathways_created,
    )
