"""Assessment report endpoints.

Reports are assembled from persisted analysis, pathway, scenario and evidence
records. PDF export is handled by the browser print pipeline so the server
never needs a document-rendering dependency.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Analysis,
    ComparisonRun,
    Document,
    Pathway,
    Relationship,
    ResearchRun,
    ScenarioRun,
)
from ..schemas import (
    AlternativeResult,
    ComparisonResponse,
    IndicatorResult,
    ReportEvidenceGroup,
    ReportListResponse,
    ReportResponse,
    ReportSummary,
    ScenarioHistoryItem,
)
from ..services.risk import summarise_risk
from ..services.research import research_payload
from ..services.simulation import (
    ALTERNATIVES,
    IMPLEMENTATION_LIMITS,
    category_for_analysis,
)
from ..services.upd import pathway_to_schema
from .analyses import _analysis_out

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _scenario_item(run: ScenarioRun) -> ScenarioHistoryItem:
    inputs = run.inputs or {}
    results = run.results or {}
    alternative = str(inputs.get("resolved_alternative") or inputs.get("alternative") or "")
    profile = ALTERNATIVES.get(alternative, {})
    indicators = [
        IndicatorResult(**indicator)
        for indicator in results.get("indicators", [])
        if isinstance(indicator, dict)
    ]
    return ScenarioHistoryItem(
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


def _comparison_item(run: ComparisonRun) -> ComparisonResponse:
    results = run.results or {}
    alternatives = [
        AlternativeResult(**item)
        for item in results.get("alternatives", [])
        if isinstance(item, dict)
    ]
    return ComparisonResponse(
        id=run.id,
        analysis_id=run.analysis_id,
        alternatives=alternatives,
        pareto_keys=results.get("pareto_keys", []),
        objective_labels=results.get("objective_labels", {}),
        trade_off_summary=results.get("trade_off_summary", ""),
        assumptions=run.assumptions or [],
        created_at=run.created_at,
    )


def _evidence_groups(
    db: Session, pathways: list[Pathway]
) -> list[ReportEvidenceGroup]:
    edge_ids = {edge_id for pathway in pathways for edge_id in (pathway.edge_ids or [])}
    if not edge_ids:
        return []
    relationships = (
        db.query(Relationship).filter(Relationship.id.in_(edge_ids)).all()
    )
    cited_counts: dict[str, set[str]] = {}
    pathway_ids_by_edge: dict[str, set[str]] = {}
    for pathway in pathways:
        for edge_id in pathway.edge_ids or []:
            pathway_ids_by_edge.setdefault(edge_id, set()).add(pathway.id)
    for relationship in relationships:
        if relationship.document_id:
            cited_counts.setdefault(relationship.document_id, set()).add(relationship.id)

    groups: list[ReportEvidenceGroup] = []
    for document_id, cited_edges in cited_counts.items():
        document = db.get(Document, document_id)
        if document is None:
            continue
        pathway_usage: set[str] = set()
        for edge_id in cited_edges:
            pathway_usage |= pathway_ids_by_edge.get(edge_id, set())
        coverage = (document.document_metadata or {}).get("geographic_coverage")
        groups.append(
            ReportEvidenceGroup(
                document_id=document.id,
                title=document.title,
                authors=document.authors or [],
                year=document.year,
                venue=document.venue,
                doi=document.doi,
                source_type=document.source_type,
                geographic_coverage=(
                    coverage if isinstance(coverage, str) and coverage else "Not stated"
                ),
                data_type=document.source_type.replace("_", " ").title(),
                cited_edges=len(cited_edges),
                used_by_pathway_count=len(pathway_usage),
            )
        )
    groups.sort(key=lambda group: (-group.cited_edges, group.title))
    return groups


@router.get("", response_model=ReportListResponse)
def list_reports(db: Session = Depends(get_db)) -> ReportListResponse:
    analyses = db.query(Analysis).order_by(Analysis.updated_at.desc()).all()
    items: list[ReportSummary] = []
    for analysis in analyses:
        risk = summarise_risk(db, analysis)
        items.append(
            ReportSummary(
                analysis_id=analysis.id,
                title=analysis.title,
                intervention_type=analysis.intervention_type,
                location=analysis.location,
                status=analysis.status,
                created_at=analysis.created_at,
                last_run_at=analysis.last_run_at,
                pathway_count=risk.total_pathways,
                supported_count=risk.supported_pathways,
                risk_level=risk.level,
                top_outcome=risk.top_risks[0].outcome if risk.top_risks else None,
                estimated_budget_npr=analysis.estimated_budget_npr,
                target_population=analysis.target_population,
            )
        )
    return ReportListResponse(total=len(items), items=items)


@router.get("/{analysis_id}", response_model=ReportResponse)
def get_report(analysis_id: str, db: Session = Depends(get_db)) -> ReportResponse:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")

    all_pathways = (
        db.query(Pathway)
        .filter(Pathway.analysis_id == analysis_id)
        .order_by(Pathway.score.desc())
        .all()
    )
    pathways = all_pathways[:20]
    risk = summarise_risk(db, analysis)

    latest_scenario = (
        db.query(ScenarioRun)
        .filter(ScenarioRun.analysis_id == analysis_id)
        .order_by(ScenarioRun.created_at.desc())
        .first()
    )
    latest_comparison = (
        db.query(ComparisonRun)
        .filter(ComparisonRun.analysis_id == analysis_id)
        .order_by(ComparisonRun.created_at.desc())
        .first()
    )

    limitations = list(IMPLEMENTATION_LIMITS)
    limitations.append(
        f"Pathway screening uses a bounded search of the curated graph for the "
        f"{category_for_analysis(analysis).replace('_', ' ')} family; absence of a pathway is not evidence of safety."
    )
    limitations.append(
        "All budget, population and duration figures are user-supplied demo estimates unless a local source is cited."
    )
    limitations.append(
        "Graph relationships were curated from abstracts and are not expert-validated for this site."
    )

    research_run = None
    if analysis.research_run_id:
        research_run = db.get(ResearchRun, analysis.research_run_id)
    if research_run is None:
        research_run = (
            db.query(ResearchRun)
            .filter(ResearchRun.analysis_id == analysis_id)
            .order_by(ResearchRun.created_at.desc())
            .first()
        )
    research = None
    if research_run is not None:
        payload = research_payload(research_run)
        for key in ("created_at", "updated_at", "completed_at"):
            payload[key] = payload[key].isoformat() if payload.get(key) else None
        research = {
            key: value
            for key, value in payload.items()
            if key
            in {
                "id",
                "status",
                "stages",
                "draft",
                "sources",
                "evidence",
                "relationships",
                "climate",
                "simulation_inputs",
                "missing",
                "notes",
                "failures",
                "llm_mode",
                "created_at",
                "completed_at",
                "cache_hits",
            }
        }

    return ReportResponse(
        analysis=_analysis_out(
            db, analysis, risk.total_pathways, risk.supported_pathways
        ),
        generated_at=datetime.now(timezone.utc),
        risk=risk,
        pathways=[pathway_to_schema(db, pathway) for pathway in pathways],
        evidence=_evidence_groups(db, all_pathways),
        research=research,
        latest_scenario=_scenario_item(latest_scenario) if latest_scenario else None,
        latest_comparison=_comparison_item(latest_comparison) if latest_comparison else None,
        assumptions=analysis.assumptions or [],
        limitations=limitations,
    )
