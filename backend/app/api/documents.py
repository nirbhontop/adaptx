"""Evidence library endpoints: listing, detail, ingestion."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Activity, Chunk, Document, Pathway, Relationship
from ..schemas import (
    ChunkOut,
    DocumentDetail,
    DocumentListResponse,
    DocumentSummary,
    RelationshipOut,
)
from ..services.ingestion import ingest_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])

DATA_TYPE_LABELS = {
    "journal_article": "Peer-reviewed article",
    "review": "Review article",
    "book_chapter": "Book chapter",
    "conference_paper": "Conference paper",
    "report": "Technical report",
    "dataset": "Dataset",
    "pdf": "Uploaded PDF",
    "text": "Uploaded text",
    "markdown": "Uploaded markdown",
}

COVERAGE_TERMS = [
    ("nepal", "Nepal"),
    ("himalaya", "Hindu Kush Himalaya"),
    ("hindu kush", "Hindu Kush Himalaya"),
    ("south asia", "South Asia"),
    ("asia", "Asia"),
    ("united states", "United States"),
    ("europe", "Europe"),
    ("global", "Global"),
    ("worldwide", "Global"),
]


def _coverage(document: Document) -> str:
    stored = (document.document_metadata or {}).get("geographic_coverage")
    if isinstance(stored, str) and stored:
        return stored
    haystack = f"{document.title} {document.abstract}".lower()
    for term, label in COVERAGE_TERMS:
        if term in haystack:
            return label
    return "Not stated"


def _usage_by_document(db: Session) -> dict[str, int]:
    relationship_ids: dict[str, set[str]] = {}
    for relationship in db.query(Relationship).all():
        if relationship.document_id:
            relationship_ids.setdefault(relationship.document_id, set()).add(
                relationship.id
            )
    usage: dict[str, int] = {}
    for pathway in db.query(Pathway).all():
        cited = set(pathway.edge_ids or [])
        for document_id, ids in relationship_ids.items():
            if cited & ids:
                usage[document_id] = usage.get(document_id, 0) + 1
    return usage


def _relationship_out(relationship: Relationship) -> RelationshipOut:
    return RelationshipOut(
        id=relationship.id,
        source_node_id=relationship.source_node_id,
        target_node_id=relationship.target_node_id,
        source_label=relationship.source_node.label if relationship.source_node else relationship.source_node_id,
        target_label=relationship.target_node.label if relationship.target_node else relationship.target_node_id,
        relation_type=relationship.relation_type,
        polarity=relationship.polarity,
        description=relationship.description,
        evidence_class=relationship.evidence_class,
        evidence_strength=relationship.evidence_strength,
        confidence=relationship.confidence,
        document_id=relationship.document_id,
        document_title=relationship.document.title if relationship.document else None,
        doi=relationship.document.doi if relationship.document else None,
        page_ref=relationship.page_ref,
        excerpt=relationship.excerpt,
        conditions=relationship.conditions or [],
        geo_scope=relationship.geo_scope,
        temporal_scope=relationship.temporal_scope,
        time_lag_years=relationship.time_lag_years,
        contradicting_evidence=relationship.contradicting_evidence or [],
        is_inferred=relationship.is_inferred,
        is_demo=relationship.is_demo,
    )


def _summary(
    document: Document,
    chunk_count: int,
    relationship_count: int,
    used_by_pathway_count: int = 0,
) -> DocumentSummary:
    excerpt = (document.abstract or "").strip()
    if len(excerpt) > 320:
        excerpt = excerpt[:317].rsplit(" ", 1)[0] + "..."
    extraction = (document.document_metadata or {}).get("relationship_extraction", {})
    if not isinstance(extraction, dict):
        extraction = {}
    default_mode = "curated-demo" if document.is_demo else "deterministic-local"
    organization = (document.document_metadata or {}).get("source_organization")
    return DocumentSummary(
        id=document.id,
        title=document.title,
        authors=document.authors or [],
        year=document.year,
        venue=document.venue,
        doi=document.doi,
        url=document.url,
        source_type=document.source_type,
        license=document.license,
        is_demo=document.is_demo,
        ingestion_status=document.ingestion_status,
        page_count=document.page_count,
        created_at=document.created_at,
        relationship_count=relationship_count,
        chunk_count=chunk_count,
        abstract_excerpt=excerpt,
        extraction_mode=str(extraction.get("mode") or default_mode),
        extraction_model=extraction.get("model"),
        source_organization=(
            organization
            if isinstance(organization, str) and organization
            else (document.venue or ("User upload" if not document.is_demo else "Curated metadata record"))
        ),
        geographic_coverage=_coverage(document),
        data_type=DATA_TYPE_LABELS.get(document.source_type, document.source_type.replace("_", " ").title()),
        used_by_pathway_count=used_by_pathway_count,
    )


@router.get("", response_model=DocumentListResponse)
def list_documents(
    db: Session = Depends(get_db),
    search: str | None = Query(default=None, max_length=256),
    source_type: str | None = Query(default=None, max_length=48),
    demo_only: bool = Query(default=False),
) -> DocumentListResponse:
    query = db.query(Document)
    if search:
        query = query.filter(Document.title.ilike(f"%{search}%"))
    if source_type:
        query = query.filter(Document.source_type == source_type)
    if demo_only:
        query = query.filter(Document.is_demo.is_(True))
    documents = query.order_by(Document.year.desc().nullslast(), Document.title.asc()).all()

    chunk_counts = dict(
        db.query(Chunk.document_id, func.count(Chunk.id)).group_by(Chunk.document_id).all()
    )
    relationship_counts = dict(
        db.query(Relationship.document_id, func.count(Relationship.id))
        .group_by(Relationship.document_id)
        .all()
    )
    usage = _usage_by_document(db)
    items = [
        _summary(
            document,
            chunk_counts.get(document.id, 0),
            relationship_counts.get(document.id, 0),
            usage.get(document.id, 0),
        )
        for document in documents
    ]
    return DocumentListResponse(total=len(items), items=items)


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, db: Session = Depends(get_db)) -> DocumentDetail:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    chunks = (
        db.query(Chunk)
        .filter(Chunk.document_id == document_id)
        .order_by(Chunk.chunk_index)
        .all()
    )
    relationships = (
        db.query(Relationship).filter(Relationship.document_id == document_id).all()
    )
    summary = _summary(
        document,
        len(chunks),
        len(relationships),
        _usage_by_document(db).get(document.id, 0),
    )
    return DocumentDetail(
        **summary.model_dump(),
        abstract=document.abstract,
        access_url=document.access_url,
        chunks=[
            ChunkOut(
                id=chunk.id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                page=chunk.page,
                paragraph=chunk.paragraph,
                embedding_model=chunk.embedding_model,
            )
            for chunk in chunks
        ],
        relationships=[_relationship_out(relationship) for relationship in relationships],
    )


@router.post("/ingest", response_model=DocumentDetail, status_code=201)
def ingest_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    authors: str | None = Form(default=None),
    year: int | None = Form(default=None),
    venue: str | None = Form(default=None),
    doi: str | None = Form(default=None),
    abstract: str | None = Form(default=None),
    use_llm: bool = Form(default=True),
    db: Session = Depends(get_db),
) -> DocumentDetail:
    author_list = [part.strip() for part in authors.split(",")] if authors else []
    try:
        result = ingest_upload(
            db,
            file,
            title=title,
            authors=author_list,
            year=year,
            venue=venue,
            doi=doi,
            abstract=abstract,
            use_llm=use_llm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(
        Activity(
            id=f"act_{result.document.id}",
            kind="document_ingest",
            title=f"Ingested {result.document.title}",
            detail=(
                f"{result.chunk_count} chunks, {result.extracted_relationships} candidate relationships "
                f"via {result.extraction_mode}."
            ),
            entity_id=result.document.id,
        )
    )
    db.commit()
    return get_document(result.document.id, db)


@router.delete(
    "/{document_id}", status_code=204, response_class=Response, response_model=None
)
def delete_document(document_id: str, db: Session = Depends(get_db)) -> None:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    for relationship in db.query(Relationship).filter(Relationship.document_id == document_id):
        relationship.document_id = None
        relationship.relationship_metadata = {
            **(relationship.relationship_metadata or {}),
            "source_document_removed": True,
        }
    db.delete(document)
    db.commit()
