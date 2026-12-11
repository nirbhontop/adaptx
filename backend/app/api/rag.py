"""Retrieval-augmented evidence query endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import RagRequest, RagResponse
from ..services.retrieval import query_evidence

router = APIRouter(prefix="/api/rag", tags=["rag"])


@router.post("/query", response_model=RagResponse)
def query(request: RagRequest, db: Session = Depends(get_db)) -> RagResponse:
    return query_evidence(db, request)
