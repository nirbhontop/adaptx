"""Evidence graph endpoints: full graph, node detail, coverage gaps."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Chunk, Node, Relationship
from ..schemas import (
    GraphEdge,
    GraphGap,
    GraphGapResponse,
    GraphNodeDetail,
    GraphResponse,
    NodeOut,
    RelationshipOut,
)

router = APIRouter(prefix="/api/graph", tags=["graph"])


def _node_out(node: Node, relationship_count: int) -> NodeOut:
    return NodeOut(
        id=node.id,
        label=node.label,
        node_type=node.node_type,
        description=node.description,
        aliases=node.aliases or [],
        geo_scope=node.geo_scope,
        is_adverse=node.is_adverse,
        relationship_count=relationship_count,
    )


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
        relationship_metadata=relationship.relationship_metadata or {},
    )


@router.get("", response_model=GraphResponse)
def get_graph(
    db: Session = Depends(get_db),
    node_type: str | None = Query(default=None, max_length=48),
    evidence_class: str | None = Query(default=None, max_length=48),
    include_inferred: bool = Query(default=True),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0),
    search: str | None = Query(default=None, max_length=128),
    analysis_id: str | None = Query(default=None, max_length=48),
) -> GraphResponse:
    node_query = db.query(Node)
    if node_type:
        node_query = node_query.filter(Node.node_type == node_type)
    if search:
        node_query = node_query.filter(Node.label.ilike(f"%{search}%"))
    nodes = node_query.order_by(Node.node_type, Node.label).all()
    node_ids = {node.id for node in nodes}
    if search and not node_type:
        # Include direct neighbours so a searched node is not isolated.
        related = (
            db.query(Relationship)
            .filter(
                (Relationship.source_node_id.in_(node_ids))
                | (Relationship.target_node_id.in_(node_ids))
            )
            .all()
        )
        extra_ids = {
            edge.source_node_id for edge in related
        } | {edge.target_node_id for edge in related}
        extra = db.query(Node).filter(Node.id.in_(extra_ids - node_ids)).all()
        nodes.extend(extra)
        node_ids = {node.id for node in nodes}

    edge_query = db.query(Relationship).options(
        joinedload(Relationship.document),
        joinedload(Relationship.source_node),
        joinedload(Relationship.target_node),
    )
    if evidence_class:
        edge_query = edge_query.filter(Relationship.evidence_class == evidence_class)
    if not include_inferred:
        edge_query = edge_query.filter(Relationship.is_inferred.is_(False))
    if min_confidence:
        edge_query = edge_query.filter(Relationship.confidence >= min_confidence)
    relationships = edge_query.order_by(Relationship.confidence.desc()).all()
    relationships = [
        edge
        for edge in relationships
        if edge.source_node_id in node_ids and edge.target_node_id in node_ids
        and (
            not (edge.relationship_metadata or {}).get("analysis_scope")
            or (edge.relationship_metadata or {}).get("analysis_scope") == analysis_id
        )
    ]

    counts = dict(
        db.query(Relationship.source_node_id, func.count(Relationship.id))
        .group_by(Relationship.source_node_id)
        .all()
    )
    incoming = dict(
        db.query(Relationship.target_node_id, func.count(Relationship.id))
        .group_by(Relationship.target_node_id)
        .all()
    )
    edge_counts = {node_id: counts.get(node_id, 0) + incoming.get(node_id, 0) for node_id in node_ids}

    return GraphResponse(
        nodes=[_node_out(node, edge_counts.get(node.id, 0)) for node in nodes],
        edges=[
            GraphEdge(
                id=edge.id,
                source=edge.source_node_id,
                target=edge.target_node_id,
                relation_type=edge.relation_type,
                polarity=edge.polarity,
                confidence=edge.confidence,
                evidence_class=edge.evidence_class,
                evidence_strength=edge.evidence_strength,
                label=(
                    edge.source_node.label if edge.source_node else edge.source_node_id
                )
                + " → "
                + (edge.target_node.label if edge.target_node else edge.target_node_id),
                geo_scope=edge.geo_scope,
                time_lag_years=edge.time_lag_years,
                document_id=edge.document_id,
                document_title=edge.document.title if edge.document else None,
                doi=edge.document.doi if edge.document else None,
                page_ref=edge.page_ref,
                excerpt=edge.excerpt,
                conditions=edge.conditions or [],
                is_inferred=edge.is_inferred,
                counterevidence_count=len(edge.contradicting_evidence or []),
                relationship_metadata=edge.relationship_metadata or {},
                validation_status=str(
                    (edge.relationship_metadata or {}).get("validation_status")
                    or ("evidence_supported" if edge.evidence_class else "curated")
                ),
            )
            for edge in relationships
        ],
        node_count=len(nodes),
        edge_count=len(relationships),
        filters={
            "node_type": node_type,
            "evidence_class": evidence_class,
            "include_inferred": include_inferred,
            "min_confidence": min_confidence,
            "search": search,
        },
    )


@router.get("/gaps", response_model=GraphGapResponse)
def graph_gaps(db: Session = Depends(get_db), limit: int = Query(default=15, ge=1, le=40)) -> GraphGapResponse:
    """Pairs co-mentioned in indexed passages without a direct relationship."""
    nodes = db.query(Node).filter(func.length(Node.label) >= 6).all()
    candidates = {
        node.label.lower(): node for node in nodes if node.node_type not in {"location"}
    }
    direct = {
        tuple(sorted((edge.source_node_id, edge.target_node_id)))
        for edge in db.query(Relationship).all()
    }
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for chunk in db.query(Chunk).all():
        content = chunk.content.lower()
        mentioned = [
            node
            for label, node in candidates.items()
            if label in content
        ][:24]
        for a, b in combinations(mentioned, 2):
            key = tuple(sorted((a.id, b.id)))
            counts[key] += 1

    ranked = sorted(
        (
            (count, key)
            for key, count in counts.items()
            if key not in direct and count >= 1
        ),
        key=lambda item: item[0],
        reverse=True,
    )
    node_by_id = {node.id: node for node in nodes}
    gaps = []
    for count, (a_id, b_id) in ranked[:limit]:
        a = node_by_id[a_id]
        b = node_by_id[b_id]
        gaps.append(
            GraphGap(
                source_node_id=a_id,
                target_node_id=b_id,
                source_label=a.label,
                target_label=b.label,
                cooccurrence_count=count,
                reason="Co-mentioned in indexed passages but no explicit relationship exists in the graph.",
                suggested_check=(
                    "Search the passage set for a stated direction of effect; do not treat co-occurrence as causation."
                ),
            )
        )
    return GraphGapResponse(
        gaps=gaps,
        notice=(
            "Co-occurrence gaps are retrieval leads only. Documented co-mention is not evidence of a causal link."
        ),
    )


@router.get("/nodes/{node_id}", response_model=GraphNodeDetail)
def get_node(node_id: str, db: Session = Depends(get_db)) -> GraphNodeDetail:
    node = db.get(Node, node_id)
    if node is None:
        raise HTTPException(status_code=404, detail="Node not found.")
    relationships = (
        db.query(Relationship)
        .options(
            joinedload(Relationship.document),
            joinedload(Relationship.source_node),
            joinedload(Relationship.target_node),
        )
        .filter(
            (Relationship.source_node_id == node_id) | (Relationship.target_node_id == node_id)
        )
        .order_by(Relationship.confidence.desc())
        .all()
    )
    outgoing = [_relationship_out(edge) for edge in relationships if edge.source_node_id == node_id]
    incoming = [_relationship_out(edge) for edge in relationships if edge.target_node_id == node_id]
    return GraphNodeDetail(
        node=_node_out(node, len(relationships)),
        incoming=incoming,
        outgoing=outgoing,
    )
