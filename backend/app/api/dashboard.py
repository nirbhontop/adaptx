"""Dashboard aggregation endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Activity, Analysis, Document, Pathway, Relationship
from ..schemas import (
    DashboardActivity,
    DashboardAnalysis,
    DashboardMetric,
    DashboardPathway,
    DashboardResponse,
    NepalSite,
)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

NEPAL_SITES = [
    NepalSite(
        id="site_kavre",
        name="Kavre / Middle Hills",
        lat=27.525,
        lon=85.598,
        theme="Community forest and dry-season water",
        note="Flagship demo: contested forest-water trade-off on degraded mid-hill slopes.",
    ),
    NepalSite(
        id="site_karnali",
        name="Karnali Basin",
        lat=29.05,
        lon=82.35,
        theme="Hydropower and river connectivity",
        note="Run-of-river cascade scenario; sediment and flow regimes unmeasured locally.",
    ),
    NepalSite(
        id="site_terai",
        name="Terai floodplain",
        lat=26.65,
        lon=87.0,
        theme="Flood infrastructure and transferred risk",
        note="Embankment reinforcement scenario; downstream risk transfer is the key concern.",
    ),
    NepalSite(
        id="site_kathmandu",
        name="Kathmandu Valley",
        lat=27.7172,
        lon=85.324,
        theme="Urban heat and green infrastructure",
        note="Urban cooling scenario supported by the intervention taxonomy.",
    ),
    NepalSite(
        id="site_gandaki",
        name="Gandaki Basin",
        lat=28.1,
        lon=84.0,
        theme="Watershed restoration",
        note="Integrated watershed restoration alternative available in the scenario lab.",
    ),
]

SUPPORTED = {"directly_supported", "indirectly_supported", "partially_supported"}


@router.get("", response_model=DashboardResponse)
def dashboard(db: Session = Depends(get_db)) -> DashboardResponse:
    document_count = db.query(func.count(Document.id)).scalar() or 0
    relationship_count = db.query(func.count(Relationship.id)).scalar() or 0
    pathway_count = db.query(func.count(Pathway.id)).scalar() or 0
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
    contradicted_count = (
        db.query(func.count(Pathway.id))
        .filter(Pathway.classification == "contradicted_by_evidence")
        .scalar()
        or 0
    )

    metrics = [
        DashboardMetric(
            key="sources",
            label="Sources indexed",
            value=document_count,
            hint="Verified metadata records and user uploads with abstract-level evidence.",
            tone="neutral",
        ),
        DashboardMetric(
            key="relationships",
            label="Graph relationships",
            value=relationship_count,
            hint=f"{inferred_count} are explicitly labelled inferred bridges.",
            tone="neutral",
        ),
        DashboardMetric(
            key="pathways",
            label="Candidate pathways",
            value=pathway_count,
            hint="Evidence-linked hypotheses, never proven discoveries.",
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
            key="contradicted",
            label="Contradicted pathways",
            value=contradicted_count,
            hint="Pathways where available evidence reverses or refutes a link.",
            tone="critical",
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
            analysis_title=analysis_titles.get(pathway.analysis_id, "Unknown analysis"),
            created_at=pathway.created_at,
        )
        for pathway in discoveries
    ]

    activity = (
        db.query(Activity).order_by(Activity.created_at.desc()).limit(12).all()
    )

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
        nepal_sites=NEPAL_SITES,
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
