"""Independent expert validation endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Analysis
from ..schemas import (
    ValidationImportResult,
    ValidationReviewCreate,
    ValidationReviewOut,
    ValidationSummary,
)
from ..services.validation import (
    add_review,
    build_summary,
    delete_review,
    export_review_csv,
    import_review_csv,
)

router = APIRouter(prefix="/api", tags=["validation"])

MAX_CSV_BYTES = 2_000_000


def _analysis_or_404(db: Session, analysis_id: str) -> Analysis:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    return analysis


@router.get(
    "/analyses/{analysis_id}/validation", response_model=ValidationSummary
)
def validation_summary(
    analysis_id: str, db: Session = Depends(get_db)
) -> ValidationSummary:
    analysis = _analysis_or_404(db, analysis_id)
    return build_summary(db, analysis)


@router.get("/analyses/{analysis_id}/validation/export")
def validation_export(analysis_id: str, db: Session = Depends(get_db)) -> Response:
    analysis = _analysis_or_404(db, analysis_id)
    content = export_review_csv(db, analysis)
    filename = f"adaptx_blinded_pathways_{analysis.id}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/analyses/{analysis_id}/validation/import",
    response_model=ValidationImportResult,
)
async def validation_import(
    analysis_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ValidationImportResult:
    analysis = _analysis_or_404(db, analysis_id)
    payload = await file.read()
    if len(payload) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413, detail="The review CSV must be 2 MB or smaller."
        )
    result = import_review_csv(db, analysis, payload)
    if result.imported or result.updated:
        db.add(
            Activity(
                id=f"act_{uuid.uuid4().hex[:16]}",
                kind="validation_review",
                title=f"Expert reviews imported for {analysis.title}",
                detail=f"{result.imported} new, {result.updated} updated, {result.skipped} skipped.",
                entity_id=analysis.id,
            )
        )
        db.commit()
    return result


@router.post(
    "/analyses/{analysis_id}/validation/reviews",
    response_model=ValidationReviewOut,
)
def validation_create_review(
    analysis_id: str,
    payload: ValidationReviewCreate,
    db: Session = Depends(get_db),
) -> ValidationReviewOut:
    analysis = _analysis_or_404(db, analysis_id)
    try:
        review = add_review(db, analysis, payload)
    except ValueError as cause:
        raise HTTPException(status_code=400, detail=str(cause)) from cause
    return ValidationReviewOut(
        id=review.id,
        analysis_id=review.analysis_id,
        pathway_id=review.pathway_id,
        reviewer=review.reviewer,
        affiliation=review.affiliation,
        decision=review.decision,
        confidence=review.confidence,
        notes=review.notes,
        created_at=review.created_at,
    )


@router.delete("/analyses/{analysis_id}/validation/reviews/{review_id}")
def validation_delete_review(
    analysis_id: str, review_id: str, db: Session = Depends(get_db)
) -> dict[str, bool]:
    analysis = _analysis_or_404(db, analysis_id)
    if not delete_review(db, analysis, review_id):
        raise HTTPException(status_code=404, detail="Review not found.")
    return {"deleted": True}
