"""Independent expert validation of generated causal pathways.

The workflow is deliberately blinded: the export sent to reviewers contains the
pathway claim and citation targets but not the system classification, score or
any machine recommendation. Reviewers record supported / rejected / uncertain.
The summary then compares the system's positive calls with reviewer consensus
and reports inter-reviewer agreement.

No validation results are pre-filled or simulated. An assessment with no
uploaded reviews reports an explicit empty state.
"""
from __future__ import annotations

import csv
import io
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..models import Analysis, Pathway, ValidationReview
from ..schemas import (
    ValidationImportResult,
    ValidationMetrics,
    ValidationReviewCreate,
    ValidationReviewOut,
    ValidationSummary,
)

SUPPORTED_CLASSES = {
    "directly_supported",
    "indirectly_supported",
    "partially_supported",
}

REVIEW_DECISIONS = {"supported", "rejected", "uncertain"}

EXPORT_COLUMNS = [
    "pathway_id",
    "pathway",
    "outcome",
    "reviewer",
    "affiliation",
    "decision",
    "confidence",
    "notes",
]

METHODOLOGY_NOTES = [
    "Reviewers receive a blinded CSV: pathway claims and outcome nodes only, without the system classification or score.",
    "Each pathway is judged supported, rejected or uncertain. Supported means the causal chain is scientifically defensible given the cited evidence; rejected means it is not.",
    "The system is treated as positive when its classification is directly, indirectly or partially supported; all other classes are negative.",
    "Precision, recall and F1 compare system calls with the majority expert consensus per pathway. Uncertain consensus is reported separately and excluded from the confusion matrix.",
    "Cohen's kappa measures system-versus-consensus agreement on binary calls. Fleiss' kappa measures agreement among reviewers across supported, rejected and uncertain.",
    "Results describe the reviewed sample only and do not establish that unreviewed pathways are correct.",
]


def _system_positive(pathway: Pathway) -> bool:
    return pathway.classification in SUPPORTED_CLASSES


def _consensus(decisions: list[str]) -> str:
    if not decisions:
        return "unreviewed"
    counts = Counter(decisions)
    total = len(decisions)
    if counts["supported"] > total / 2:
        return "supported"
    if counts["rejected"] > total / 2:
        return "rejected"
    return "uncertain"


def _cohen_kappa(system: list[bool], expert: list[bool]) -> float | None:
    if not system:
        return None
    size = len(system)
    observed = sum(a == b for a, b in zip(system, expert)) / size
    system_rate = sum(system) / size
    expert_rate = sum(expert) / size
    expected = system_rate * expert_rate + (1 - system_rate) * (1 - expert_rate)
    if expected >= 1.0:
        return 1.0 if observed >= 1.0 else None
    return round((observed - expected) / (1.0 - expected), 4)


def _fleiss_kappa(decision_groups: list[list[str]]) -> float | None:
    """Generalised Fleiss' kappa for a varying number of reviewers per pathway."""
    categories = ("supported", "rejected", "uncertain")
    agreements: list[float] = []
    totals: dict[str, int] = defaultdict(int)
    ratings = 0
    for decisions in decision_groups:
        size = len(decisions)
        if size < 2:
            continue
        counts = Counter(decisions)
        agreements.append(
            (sum(count * count for count in counts.values()) - size) / (size * (size - 1))
        )
        for category in categories:
            totals[category] += counts.get(category, 0)
        ratings += size
    if not agreements or ratings == 0:
        return None
    observed = sum(agreements) / len(agreements)
    expected = sum((totals[category] / ratings) ** 2 for category in categories)
    if expected >= 1.0:
        return None
    return round((observed - expected) / (1.0 - expected), 4)


def _reviewer_stats(
    pathways: dict[str, Pathway], reviews: list[ValidationReview]
) -> list[dict[str, Any]]:
    grouped: dict[str, list[ValidationReview]] = defaultdict(list)
    for review in reviews:
        grouped[review.reviewer].append(review)
    stats: list[dict[str, Any]] = []
    for reviewer, items in sorted(grouped.items()):
        supported = sum(item.decision == "supported" for item in items)
        rejected = sum(item.decision == "rejected" for item in items)
        uncertain = sum(item.decision == "uncertain" for item in items)
        comparable = [
            item
            for item in items
            if item.decision in {"supported", "rejected"}
            and item.pathway_id in pathways
        ]
        agree = sum(
            (item.decision == "supported") == _system_positive(pathways[item.pathway_id])
            for item in comparable
        )
        stats.append(
            {
                "reviewer": reviewer,
                "affiliation": next(
                    (item.affiliation for item in items if item.affiliation), ""
                ),
                "reviews": len(items),
                "supported": supported,
                "rejected": rejected,
                "uncertain": uncertain,
                "system_agreement_pct": round(100.0 * agree / len(comparable), 1)
                if comparable
                else None,
            }
        )
    return stats


def _pathway_names(db: Session, analysis_id: str) -> dict[str, Pathway]:
    return {
        pathway.id: pathway
        for pathway in db.query(Pathway).filter(Pathway.analysis_id == analysis_id).all()
    }


def export_review_csv(db: Session, analysis: Analysis) -> str:
    pathways = (
        db.query(Pathway)
        .filter(Pathway.analysis_id == analysis.id)
        .order_by(Pathway.score.desc())
        .all()
    )
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=EXPORT_COLUMNS)
    writer.writeheader()
    for pathway in pathways:
        outcome = (
            pathway.node_sequence[-1]["label"]
            if pathway.node_sequence
            else "Unspecified outcome"
        )
        writer.writerow(
            {
                "pathway_id": pathway.id,
                "pathway": pathway.name,
                "outcome": outcome,
                "reviewer": "",
                "affiliation": "",
                "decision": "",
                "confidence": "",
                "notes": "",
            }
        )
    return buffer.getvalue()


def _upsert_review(
    db: Session,
    analysis: Analysis,
    *,
    pathway: Pathway,
    reviewer: str,
    affiliation: str,
    decision: str,
    confidence: int,
    notes: str,
) -> bool:
    existing = (
        db.query(ValidationReview)
        .filter(
            ValidationReview.analysis_id == analysis.id,
            ValidationReview.pathway_id == pathway.id,
            ValidationReview.reviewer == reviewer,
        )
        .one_or_none()
    )
    if existing is None:
        db.add(
            ValidationReview(
                id=f"val_{uuid.uuid4().hex[:16]}",
                analysis_id=analysis.id,
                pathway_id=pathway.id,
                reviewer=reviewer[:160],
                affiliation=affiliation[:256],
                decision=decision,
                confidence=confidence,
                notes=notes[:4000],
            )
        )
        return True
    existing.affiliation = affiliation[:256]
    existing.decision = decision
    existing.confidence = confidence
    existing.notes = notes[:4000]
    return False


def import_review_csv(
    db: Session, analysis: Analysis, content: bytes
) -> ValidationImportResult:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ValidationImportResult(
            imported=0,
            updated=0,
            skipped=0,
            errors=["The uploaded file is not UTF-8 CSV."],
        )
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return ValidationImportResult(
            imported=0, updated=0, skipped=0, errors=["The CSV has no header row."]
        )
    fields = {name.strip().lower() for name in reader.fieldnames if name}
    missing = [name for name in ("pathway_id", "reviewer", "decision") if name not in fields]
    if missing:
        return ValidationImportResult(
            imported=0,
            updated=0,
            skipped=0,
            errors=[f"Missing required column(s): {', '.join(missing)}."],
        )

    pathways = _pathway_names(db, analysis.id)
    imported = updated = skipped = 0
    errors: list[str] = []
    for row_number, raw in enumerate(reader, start=2):
        row = {
            str(key).strip().lower(): (value or "").strip()
            for key, value in raw.items()
            if key is not None
        }
        pathway_id = row.get("pathway_id", "")
        reviewer = row.get("reviewer", "")
        decision = row.get("decision", "").lower()
        if not pathway_id and not reviewer and not decision:
            continue
        if pathway_id not in pathways:
            skipped += 1
            errors.append(f"Row {row_number}: pathway_id is not part of this assessment.")
            continue
        if not reviewer:
            skipped += 1
            errors.append(f"Row {row_number}: reviewer is required.")
            continue
        if decision not in REVIEW_DECISIONS:
            skipped += 1
            errors.append(
                f"Row {row_number}: decision must be supported, rejected or uncertain."
            )
            continue
        try:
            confidence = int(row.get("confidence") or 3)
        except ValueError:
            confidence = 3
        confidence = min(5, max(1, confidence))
        created = _upsert_review(
            db,
            analysis,
            pathway=pathways[pathway_id],
            reviewer=reviewer,
            affiliation=row.get("affiliation", ""),
            decision=decision,
            confidence=confidence,
            notes=row.get("notes", ""),
        )
        if created:
            imported += 1
        else:
            updated += 1
        if len(errors) > 25:
            errors.append("Additional row errors were truncated.")
            break
    db.commit()
    return ValidationImportResult(
        imported=imported, updated=updated, skipped=skipped, errors=errors
    )


def add_review(
    db: Session, analysis: Analysis, payload: ValidationReviewCreate
) -> ValidationReview:
    pathway = db.get(Pathway, payload.pathway_id)
    if pathway is None or pathway.analysis_id != analysis.id:
        raise ValueError("The selected pathway is not part of this assessment.")
    created = _upsert_review(
        db,
        analysis,
        pathway=pathway,
        reviewer=payload.reviewer,
        affiliation=payload.affiliation,
        decision=payload.decision,
        confidence=payload.confidence,
        notes=payload.notes,
    )
    if not created:
        existing = (
            db.query(ValidationReview)
            .filter(
                ValidationReview.analysis_id == analysis.id,
                ValidationReview.pathway_id == pathway.id,
                ValidationReview.reviewer == payload.reviewer,
            )
            .one()
        )
        db.commit()
        return existing
    db.commit()
    review = (
        db.query(ValidationReview)
        .filter(
            ValidationReview.analysis_id == analysis.id,
            ValidationReview.pathway_id == pathway.id,
            ValidationReview.reviewer == payload.reviewer,
        )
        .one()
    )
    return review


def delete_review(db: Session, analysis: Analysis, review_id: str) -> bool:
    review = db.get(ValidationReview, review_id)
    if review is None or review.analysis_id != analysis.id:
        return False
    db.delete(review)
    db.commit()
    return True


def build_summary(db: Session, analysis: Analysis) -> ValidationSummary:
    pathways = _pathway_names(db, analysis.id)
    reviews = (
        db.query(ValidationReview)
        .filter(ValidationReview.analysis_id == analysis.id)
        .order_by(ValidationReview.created_at.desc())
        .all()
    )
    review_models = [
        ValidationReviewOut(
            id=review.id,
            analysis_id=review.analysis_id,
            pathway_id=review.pathway_id,
            pathway_name=pathways[review.pathway_id].name
            if review.pathway_id in pathways
            else "Archived pathway",
            reviewer=review.reviewer,
            affiliation=review.affiliation,
            decision=review.decision,
            confidence=review.confidence,
            notes=review.notes,
            created_at=review.created_at,
        )
        for review in reviews
    ]

    if not reviews:
        return ValidationSummary(
            analysis_id=analysis.id,
            generated_at=datetime.now(timezone.utc),
            has_reviews=False,
            metrics=None,
            reviews=[],
            methodology_notes=METHODOLOGY_NOTES,
            empty_state=(
                "No expert reviews have been uploaded for this assessment. Export the blinded "
                "pathway sheet, have independent reviewers complete it, then import the results. "
                "No validation scores are generated until real reviews exist."
            ),
        )

    grouped: dict[str, list[ValidationReview]] = defaultdict(list)
    for review in reviews:
        if review.pathway_id in pathways:
            grouped[review.pathway_id].append(review)

    reviewed_ids = set(grouped)
    system_flags: list[bool] = []
    expert_flags: list[bool] = []
    true_positive = false_positive = true_negative = false_negative = 0
    consensus_counts = Counter()
    decision_groups: list[list[str]] = []

    for pathway_id, items in grouped.items():
        pathway = pathways[pathway_id]
        decisions = [item.decision for item in items if item.decision in REVIEW_DECISIONS]
        decision_groups.append(decisions)
        consensus = _consensus(decisions)
        consensus_counts[consensus] += 1
        system = _system_positive(pathway)
        if consensus == "supported":
            expert_flags.append(True)
            system_flags.append(system)
            if system:
                true_positive += 1
            else:
                false_negative += 1
        elif consensus == "rejected":
            expert_flags.append(False)
            system_flags.append(system)
            if system:
                false_positive += 1
            else:
                true_negative += 1

    binary_total = len(system_flags)
    precision = (
        true_positive / (true_positive + false_positive)
        if (true_positive + false_positive)
        else None
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if (true_positive + false_negative)
        else None
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and (precision + recall)
        else None
    )
    false_positive_rate = (
        false_positive / (false_positive + true_negative)
        if (false_positive + true_negative)
        else None
    )
    agreement = (
        100.0 * (true_positive + true_negative) / binary_total if binary_total else None
    )

    metrics = ValidationMetrics(
        total_pathways=len(pathways),
        reviewed_pathways=len(reviewed_ids),
        coverage_pct=round(100.0 * len(reviewed_ids) / len(pathways), 1) if pathways else 0.0,
        system_positive=sum(_system_positive(pathway) for pathway in pathways.values()),
        expert_positive=consensus_counts["supported"],
        expert_negative=consensus_counts["rejected"],
        expert_uncertain=consensus_counts["uncertain"],
        true_positive=true_positive,
        false_positive=false_positive,
        true_negative=true_negative,
        false_negative=false_negative,
        precision=round(precision, 4) if precision is not None else None,
        recall=round(recall, 4) if recall is not None else None,
        f1=round(f1, 4) if f1 is not None else None,
        false_positive_rate=round(false_positive_rate, 4)
        if false_positive_rate is not None
        else None,
        agreement_pct=round(agreement, 1) if agreement is not None else None,
        cohen_kappa=_cohen_kappa(system_flags, expert_flags),
        fleiss_kappa=_fleiss_kappa(decision_groups),
        reviewers=_reviewer_stats(pathways, reviews),
    )

    return ValidationSummary(
        analysis_id=analysis.id,
        generated_at=datetime.now(timezone.utc),
        has_reviews=True,
        metrics=metrics,
        reviews=review_models,
        methodology_notes=METHODOLOGY_NOTES,
        empty_state="",
    )
