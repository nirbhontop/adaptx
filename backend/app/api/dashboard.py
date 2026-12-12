"""Dashboard aggregation endpoint for ADAPT-X."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Activity, Analysis, Document, Pathway, Relationship, ScenarioRun
from ..schemas import (
    AssessmentRisk,
    DashboardActivity,
    DashboardAnalysis,
    DashboardMetric,
    DashboardPathway,
    DashboardResponse,
    DashboardSimulation,
    NepalSite,
)
from ..services.risk import summarise_risk
from ..services.simulation import CATEGORY_LABELS, category_for_analysis

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

REFERENCE_SITES = [
    NepalSite(
        id="site_kavre",
        name="Kavre / Middle Hills",
        lat=27.525,
        lon=85.598,
        theme="Community forest and dry-season water",
        note="Reference site for contested forest-water trade-offs on degraded mid-hill slopes.",
    ),
    NepalSite(
        id="site_karnali",
        name="Karnali Basin",
        lat=29.05,
        lon=82.35,
        theme="Hydropower and river connectivity",
        note="Reference site for run-of-river cascade screening.",
    ),
    NepalSite(
        id="site_terai",
        name="Terai floodplain",
        lat=26.65,
        lon=87.0,
        theme="Flood infrastructure and transferred risk",
        note="Reference site for embankment reinforcement screening.",
    ),
    NepalSite(
        id="site_kathmandu",
        name="Kathmandu Valley",
        lat=27.7172,
        lon=85.324,
        theme="Urban drainage and heat",
        note="Reference site for urban drainage and green-infrastructure screening.",
    ),
    NepalSite(
        id="site_himalaya",
        name="Himalayan road corridor",
        lat=29.28,
        lon=82.18,
        theme="Road access and slope stability",
        note="Reference site for mountain-road trade-off screening.",
    ),
    NepalSite(
        id="site_gandaki",
        name="Gandaki Basin",
        lat=28.1,
        lon=84.0,
        theme="Watershed restoration",
        note="Reference site for integrated watershed restoration alternatives.",
    ),
]

SUPPORTED = {"directly_supported", "indirectly_supported", "partially_supported"}


@router.get("", response_model=DashboardResponse)
def dashboard(db: Session = Depends(get_db)) -> DashboardResponse:
    document_count = db.query(func.count(Document.id)).scalar() or 0
    relationship_count = db.query(func.count(Relationship.id)).scalar() or 0
    pathway_count = db.query(func.count(Pathway.id)).scalar() or 0
    analysis_count = db.query(func.count(Analysis.id)).scalar() or 0
    scenario_count = db.query(func.count(ScenarioRun.id)).scalar() or 0
    inferred_count = (
        db.query(func.count(Relationship.id))
        .filter(Relationship.is_inferred.is_(True))
        .scalar()
        or 0
    )
    verification_count = (
        db.query(func.count(Pathway.id))
        .filter(Pathway.classification == "hypothesis_requiring_verification")
        .scalar()
        or 0
    )
    supported_count = (
        db.query(func.count(Pathway.id))
        .filter(Pathway.classification.in_(SUPPORTED))
        .scalar()
        or 0
    )

    metrics = [
        DashboardMetric(
            key="assessments",
            label="Assessments",
            value=analysis_count,
            hint="Proposed interventions saved in this workspace.",
            tone="neutral",
        ),
        DashboardMetric(
            key="pathways",
            label="Candidate pathways",
            value=pathway_count,
            hint=f"{supported_count} carry documented support across their links.",
            tone="positive",
        ),
        DashboardMetric(
            key="verification",
            label="Awaiting verification",
            value=verification_count,
            hint="Pathways containing inferred or uncited links.",
            tone="warning",
        ),
        DashboardMetric(
            key="evidence",
            label="Evidence records",
            value=document_count,
            hint=f"{relationship_count} graph relationships; {inferred_count} inferred demo bridges.",
            tone="neutral",
        ),
        DashboardMetric(
            key="simulations",
            label="Scenario runs",
            value=scenario_count,
            hint="Seeded Monte Carlo runs stored with full inputs and provenance.",
            tone="neutral",
        ),
    ]

    analyses = db.query(Analysis).order_by(Analysis.created_at.desc()).limit(6).all()
    recent_analyses = []
    for analysis in analyses:
        total = (
            db.query(func.count(Pathway.id))
            .filter(Pathway.analysis_id == analysis.id)
            .scalar()
            or 0
        )
        supported = (
            db.query(func.count(Pathway.id))
            .filter(
                Pathway.analysis_id == analysis.id,
                Pathway.classification.in_(SUPPORTED),
            )
            .scalar()
            or 0
        )
        recent_analyses.append(
            DashboardAnalysis(
                id=analysis.id,
                title=analysis.title,
                intervention_type=analysis.intervention_type,
                location=analysis.location,
                status=analysis.status,
                created_at=analysis.created_at,
                pathway_count=total,
                supported_count=supported,
            )
        )

    discoveries = (
        db.query(Pathway)
        .join(Analysis, Pathway.analysis_id == Analysis.id)
        .order_by(Pathway.score.desc())
        .limit(8)
        .all()
    )
    analysis_titles = {
        analysis.id: analysis.title for analysis in db.query(Analysis).all()
    }
    recent_discoveries = [
        DashboardPathway(
            id=pathway.id,
            name=pathway.name,
            classification=pathway.classification,
            score=pathway.score,
            analysis_id=pathway.analysis_id,
            analysis_title=analysis_titles.get(pathway.analysis_id, "Unknown assessment"),
            created_at=pathway.created_at,
        )
        for pathway in discoveries
    ]

    activity = (
        db.query(Activity).order_by(Activity.created_at.desc()).limit(12).all()
    )

    risk_analyses = (
        db.query(Analysis)
        .order_by(Analysis.updated_at.desc())
        .limit(8)
        .all()
    )
    assessment_risks: list[AssessmentRisk] = []
    for analysis in risk_analyses:
        summary = summarise_risk(db, analysis)
        assessment_risks.append(
            AssessmentRisk(
                analysis_id=analysis.id,
                title=analysis.title,
                location=analysis.location,
                intervention_type=analysis.intervention_type,
                level=summary.level,
                score=summary.score,
                top_outcome=summary.top_risks[0].outcome if summary.top_risks else None,
                pathway_count=summary.total_pathways,
                supported_count=summary.supported_pathways,
            )
        )

    scenario_rows = (
        db.query(ScenarioRun, Analysis)
        .join(Analysis, ScenarioRun.analysis_id == Analysis.id)
        .order_by(ScenarioRun.created_at.desc())
        .limit(8)
        .all()
    )
    recent_simulations = [
        DashboardSimulation(
            id=run.id,
            analysis_id=run.analysis_id,
            analysis_title=analysis.title,
            scenario_label=run.name,
            created_at=run.created_at,
            iterations=int((run.inputs or {}).get("iterations", 0)),
            horizon_years=int(
                (run.inputs or {}).get("years", analysis.time_horizon_years)
            ),
        )
        for run, analysis in scenario_rows
    ]

    sites: list[NepalSite] = []
    for analysis in db.query(Analysis).order_by(Analysis.created_at.desc()).all():
        if analysis.latitude is None or analysis.longitude is None:
            continue
        category = category_for_analysis(analysis)
        sites.append(
            NepalSite(
                id=f"site_{analysis.id}",
                name=analysis.location.split(",")[0].strip(),
                lat=analysis.latitude,
                lon=analysis.longitude,
                theme=CATEGORY_LABELS.get(category, analysis.intervention_type),
                note=analysis.summary or "Assessment location.",
                analysis_id=analysis.id,
                category=category,
                status=analysis.status,
            )
        )
    if not sites:
        sites = list(REFERENCE_SITES)

    return DashboardResponse(
        metrics=metrics,
        recent_analyses=recent_analyses,
        recent_discoveries=recent_discoveries,
        activity=[
            DashboardActivity(
                id=item.id,
                kind=item.kind,
                title=item.title,
                detail=item.detail,
                created_at=item.created_at,
                entity_id=item.entity_id,
            )
            for item in activity
        ],
        nepal_sites=sites,
        assessment_risks=assessment_risks,
        recent_simulations=recent_simulations,
        data_notice=(
            "Demo workspace: bibliographic metadata and abstracts are real; graph relationships are curated "
            "from those abstracts and are not expert-validated. Inferred edges are labelled. "
            "Scores are ranking indices, not probabilities."
        ),
        mode={
            "extraction": settings.llm_mode,
            "llm_model": settings.llm_model or "not configured",
            "embedding": settings.embedding_mode,
            "database": "sqlite" if settings.is_sqlite else "postgresql",
            "demo_data": "enabled" if settings.demo_data_enabled else "disabled",
        },
    )
