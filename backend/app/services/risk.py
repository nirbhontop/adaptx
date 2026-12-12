"""Deterministic risk summarisation over pathway records.

The score is an explainable screening index, not a probability or a modelled
impact. It combines the strength of the strongest adverse pathways with the
share of pathways that carry documented support.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Analysis, Pathway, ScenarioRun
from ..schemas import RiskItem, RiskSummary

SUPPORTED = {
    "directly_supported",
    "indirectly_supported",
    "partially_supported",
}

LIKELIHOOD_LABELS = {
    "directly_supported": "Documented direct link",
    "indirectly_supported": "Documented indirect chain",
    "partially_supported": "Partially supported",
    "hypothesis_requiring_verification": "Unverified hypothesis",
    "contradicted_by_evidence": "Contradicted by evidence",
    "insufficient_evidence": "Insufficient evidence",
}

LEVELS = [
    (75.0, "critical", "Critical"),
    (55.0, "high", "High"),
    (32.0, "moderate", "Moderate"),
    (0.0, "low", "Low"),
]

CLASSIFICATION_LABELS = {
    "directly_supported": "directly supported",
    "indirectly_supported": "indirectly supported",
    "partially_supported": "partially supported",
    "hypothesis_requiring_verification": "requiring verification",
    "contradicted_by_evidence": "contradicted by evidence",
    "insufficient_evidence": "insufficient evidence",
}


def _level(score: float) -> tuple[str, str]:
    for threshold, key, label in LEVELS:
        if score >= threshold:
            return key, label
    return "low", "Low"


def _outcome(pathway: Pathway) -> str:
    sequence = pathway.node_sequence or []
    if sequence:
        return str(sequence[-1].get("label") or "Adverse outcome")
    return "Adverse outcome"


def summarise_risk(db: Session, analysis: Analysis) -> RiskSummary:
    pathways = (
        db.query(Pathway)
        .filter(Pathway.analysis_id == analysis.id)
        .order_by(Pathway.score.desc())
        .all()
    )
    total = len(pathways)
    supported = [p for p in pathways if p.classification in SUPPORTED]
    verification = [
        p for p in pathways if p.classification == "hypothesis_requiring_verification"
    ]
    contradicted = [
        p for p in pathways if p.classification == "contradicted_by_evidence"
    ]
    insufficient = [
        p for p in pathways if p.classification == "insufficient_evidence"
    ]

    top_score = pathways[0].score if pathways else 0.0
    coverage = (len(supported) / total * 100.0) if total else 0.0
    risk_score = round(0.65 * top_score + 0.35 * coverage, 1) if total else 0.0
    level, label = _level(risk_score)

    top_outcome = _outcome(pathways[0]) if pathways else None
    if not total:
        headline = "No consequence pathways generated yet"
        narrative = (
            "Run pathway discovery to scan the evidence graph for adverse consequence "
            "chains. A missing pathway is not evidence of safety."
        )
    elif level in {"critical", "high"}:
        headline = f"{label} screening concern — {top_outcome}"
        narrative = (
            f"{total} candidate adverse pathways were found; {len(supported)} carry documented "
            f"support across their links and {len(verification)} depend on inferred bridges. "
            f"The strongest pathway reaches {top_outcome} with a composite ranking index of "
            f"{top_score:.1f}/100. The level reflects pathway strength and evidence coverage, "
            "not a modelled probability of harm."
        )
    elif level == "moderate":
        headline = f"Moderate screening concern — {top_outcome}"
        narrative = (
            f"{total} adverse pathways were identified with mixed evidence. {len(supported)} are "
            f"supported across their links, {len(verification)} require verification and "
            f"{len(insufficient)} lack enough evidence for inference. Review the top pathways "
            "before drawing conclusions about the proposal."
        )
    else:
        headline = f"Low screening signal — {top_outcome or 'no clear adverse chain'}"
        narrative = (
            f"{total} candidate pathways were found, but evidence quality or specificity is "
            "currently weak. This does not clear the intervention; it means the current graph "
            "cannot support a strong adverse inference."
        )

    top_risks = [
        RiskItem(
            pathway_id=pathway.id,
            name=pathway.name,
            outcome=_outcome(pathway),
            classification=pathway.classification,
            score=pathway.score,
            likelihood=LIKELIHOOD_LABELS.get(
                pathway.classification, "Unclassified"
            ),
            evidence_gap_count=len(pathway.unsupported_edges or []),
            review_status=pathway.review_status,
        )
        for pathway in pathways[:6]
    ]

    constraints: list[str] = []
    for pathway in pathways[:10]:
        for key in ("hard_constraints",):
            for constraint in (pathway.explanation or {}).get(key, []) or []:
                if constraint not in constraints:
                    constraints.append(str(constraint))
    key_uncertainties = constraints[:8] or [
        "No documented conditions were attached to the generated pathways."
    ]
    if contradicted:
        key_uncertainties.insert(
            0,
            f"{len(contradicted)} pathway(s) are contradicted or reversed by available evidence.",
        )

    recommended_checks = [
        "Verify spatial transferability of each cited source to the proposed location.",
        "Replace generic evidence with local hydrological, ecological or geotechnical measurements.",
        "Ask a domain expert to review every inferred bridge in the top pathways.",
        "Check contradictory evidence and design conditions before treating a pathway as actionable.",
    ]
    if verification:
        recommended_checks.insert(
            0,
            f"Prioritise field verification for {len(verification)} pathway(s) that depend on inferred links.",
        )

    latest_scenario = (
        db.query(ScenarioRun)
        .filter(ScenarioRun.analysis_id == analysis.id)
        .order_by(ScenarioRun.created_at.desc())
        .first()
    )
    scenario_note = None
    if latest_scenario is not None:
        scenario_note = (
            f"Latest scenario run: {latest_scenario.name}. Scenario outputs are demo Monte Carlo "
            "estimates and are reported separately from pathway evidence."
        )

    return RiskSummary(
        analysis_id=analysis.id,
        generated_at=datetime.now(timezone.utc),
        level=level,
        label=label,
        score=risk_score,
        headline=headline,
        narrative=narrative,
        total_pathways=total,
        supported_pathways=len(supported),
        verification_pathways=len(verification),
        contradicted_pathways=len(contradicted),
        evidence_coverage_pct=round(coverage, 1),
        top_risks=top_risks,
        key_uncertainties=key_uncertainties,
        recommended_checks=recommended_checks,
        scenario_note=scenario_note,
    )
