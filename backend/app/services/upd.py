"""Unknown Pathway Discovery (UPD).

Bounded, simple, sign-aware path enumeration over documented and explicitly
labelled inferred relationships. Scores are explainable ranking indices, not
probabilities. No pathway is presented as a proven scientific discovery.
"""
from __future__ import annotations

import logging
import math
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Activity, Analysis, Document, Node, Pathway, Relationship
from ..schemas import PathwayEdgeSnapshot, PathwayOut

logger = logging.getLogger(__name__)

CAUSAL_RELATION_TYPES = {
    "increases",
    "decreases",
    "influences",
    "transfers_risk_to",
    "delays",
    "transforms",
}
# Context relations are structural, not causal traversal links.
EXCLUDED_RELATIONSHIPS = {"affects", "located_in", "correlates_with", "supports", "depends_on"}

EVIDENCE_STRENGTH = {
    "strong": 0.95,
    "moderate": 0.76,
    "limited": 0.52,
    "very_limited": 0.3,
}

EVIDENCE_CLASS = {
    "causal_synthesis": 1.0,
    "causal_observational": 0.92,
    "causal_modeling": 0.9,
    "model_projection": 0.75,
    "mechanism_supported": 0.82,
    "conceptual_model": 0.7,
    "review": 0.8,
    "association": 0.65,
    "observational_causal": 0.7,
    "contextual": 0.58,
    "mechanism_inference": 0.38,
    "definitional_bridge": 0.3,
    "definitional": 0.25,
}

MECHANISM_PLAUSIBILITY = {
    "causal_synthesis": 0.94,
    "causal_observational": 0.92,
    "causal_modeling": 0.9,
    "model_projection": 0.8,
    "mechanism_supported": 0.88,
    "conceptual_model": 0.72,
    "review": 0.82,
    "association": 0.68,
    "observational_causal": 0.78,
    "contextual": 0.6,
    "mechanism_inference": 0.55,
    "definitional_bridge": 0.45,
    "definitional": 0.3,
}

INTERVENTION_NODE_FALLBACK = {
    "afforestation_reforestation": "int_afforestation",
    "hydropower": "int_hydropower",
    "flood_protection": "int_flood_embankment",
    "agricultural_adaptation": "int_agricultural_adaptation",
    "urban_cooling": "int_urban_cooling",
    "wetland_restoration": "int_wetland_restoration",
    "solar_energy": "int_solar_energy",
}

CLASSIFICATION_LABELS = {
    "directly_supported": "Directly supported",
    "indirectly_supported": "Indirectly supported",
    "partially_supported": "Partially supported",
    "hypothesis_requiring_verification": "Hypothesis requiring verification",
    "contradicted_by_evidence": "Contradicted by available evidence",
    "insufficient_evidence": "Insufficient evidence",
}


def _scope_compatibility(edge_scope: str, analysis: Analysis) -> float:
    scope = (edge_scope or "unstated").lower()
    place = f"{analysis.location} {analysis.country} {analysis.geo_scope}".lower()
    nepal = "nepal" in place
    if not scope or scope in {"unstated", "global"}:
        return 0.72 if scope == "global" else 0.55
    if "united states" in scope or scope in {"us", "usa"}:
        return 1.0 if "united states" in place or "usa" in place else 0.32
    if "europe" in scope:
        return 0.62 if nepal else 0.5
    if "nepal" in scope or "hindu kush" in scope or "himalaya" in scope:
        return 1.0 if nepal or "himalaya" in place else 0.45
    if "asia" in scope:
        return 0.82 if nepal else 0.5
    if "india" in scope:
        return 0.72 if nepal else 0.5
    if "eu /" in scope or "japan" in scope or "korea" in scope:
        return 0.58 if nepal else 0.6
    if "global review" in scope:
        return 0.66
    tokens = {token for token in scope.replace(",", " ").split() if len(token) > 3}
    if tokens and any(token in place for token in tokens):
        return 0.85
    return 0.5


def _temporal_compatibility(edge: Relationship, horizon_years: int) -> float:
    scope = (edge.temporal_scope or "").lower()
    implied_lag = edge.time_lag_years
    if implied_lag is None:
        if "centennial" in scope or "century" in scope:
            implied_lag = 100
        elif "multi-decadal" in scope:
            implied_lag = 40
        elif "decadal" in scope:
            implied_lag = 10
        elif "annual" in scope or "seasonal" in scope:
            implied_lag = 1
        elif "event" in scope:
            implied_lag = 0.25
    if implied_lag is None:
        return 0.62
    if implied_lag <= horizon_years:
        return max(0.62, 1.0 - 0.25 * (implied_lag / max(1, horizon_years)))
    return max(0.3, 0.9 * horizon_years / max(1.0, implied_lag))


def _edge_evidence_quality(edge: Relationship) -> float:
    strength = EVIDENCE_STRENGTH.get(edge.evidence_strength, 0.5)
    evidence_class = EVIDENCE_CLASS.get(edge.evidence_class, 0.5)
    return strength * (0.5 + 0.5 * evidence_class)


def _edge_mechanism(edge: Relationship) -> float:
    base = MECHANISM_PLAUSIBILITY.get(edge.evidence_class, 0.6)
    if edge.is_inferred:
        base = min(base, 0.58)
    if edge.document_id is None and not edge.is_inferred:
        base = min(base, 0.55)
    return base


def _edge_hard_constraints(edge: Relationship) -> list[str]:
    """Contexts that weaken a universal interpretation."""
    constraints: list[str] = []
    if edge.conditions:
        constraints.extend(edge.conditions[:4])
    if edge.contradicting_evidence:
        constraints.append("contradictory or qualifying evidence exists")
    if edge.is_inferred:
        constraints.append("mechanistic bridge with no direct source citation")
    return constraints


def _counterevidence(
    edge: Relationship, document_titles: dict[str, str]
) -> list[dict[str, Any]]:
    evidence = []
    for item in edge.contradicting_evidence or []:
        doc_key = item.get("document_key") or item.get("document_id")
        evidence.append(
            {
                "edge_id": edge.id,
                "document_id": f"doc_{doc_key}" if doc_key and not str(doc_key).startswith("doc_") else doc_key,
                "document_title": document_titles.get(f"doc_{doc_key}", doc_titles_fallback(doc_key)),
                "note": item.get("note", ""),
                "excerpt": item.get("excerpt", ""),
            }
        )
    return evidence


def doc_titles_fallback(key: str | None) -> str:
    return f"Source record: {key}" if key else "Source record"


def _build_adjacency(
    db: Session,
) -> tuple[dict[str, Node], dict[str, list[Relationship]]]:
    nodes = {node.id: node for node in db.query(Node).all()}
    outgoing: dict[str, list[Relationship]] = defaultdict(list)
    relationships = db.query(Relationship).all()
    for edge in relationships:
        if edge.relation_type in EXCLUDED_RELATIONSHIPS:
            continue
        if edge.relation_type not in CAUSAL_RELATION_TYPES:
            continue
        if edge.source_node_id in nodes and edge.target_node_id in nodes:
            outgoing[edge.source_node_id].append(edge)
    for edges in outgoing.values():
        edges.sort(key=lambda item: item.confidence, reverse=True)
    return nodes, outgoing


def _enumerate_paths(
    nodes: dict[str, Node],
    outgoing: dict[str, list[Relationship]],
    start_id: str,
    goals: set[str],
    max_hops: int,
    min_hops: int,
    max_paths: int,
) -> list[list[Relationship]]:
    """Bounded simple-path enumeration; no arbitrary node hopping."""
    paths: list[list[Relationship]] = []
    visited = {start_id}

    def dfs(node_id: str, edge_path: list[Relationship], sign: int) -> None:
        if len(paths) >= max_paths:
            return
        if len(edge_path) >= min_hops and node_id in goals:
            if sign > 0:
                paths.append(list(edge_path))
            return
        if len(edge_path) >= max_hops:
            return
        for edge in outgoing.get(node_id, []):
            target = edge.target_node_id
            if target in visited:
                continue
            target_node = nodes.get(target)
            if target_node is None:
                continue
            if target_node.node_type in {"location", "population", "sector", "ecosystem"}:
                continue
            if edge.confidence < 0.35:
                continue
            next_sign = sign * (1 if edge.polarity >= 0 else -1)
            visited.add(target)
            edge_path.append(edge)
            dfs(target, edge_path, next_sign)
            edge_path.pop()
            visited.remove(target)
            if len(paths) >= max_paths:
                return

    dfs(start_id, [], 1)
    return paths


def _score_path(
    analysis: Analysis,
    edges: list[Relationship],
    nodes: dict[str, Node],
    document_titles: dict[str, str],
) -> tuple[float, dict[str, float], dict[str, Any], list[dict[str, Any]], list[str]]:
    evidence_quality = sum(_edge_evidence_quality(edge) for edge in edges) / len(edges)
    confidence = sum(edge.confidence for edge in edges) / len(edges)
    mechanism = sum(_edge_mechanism(edge) for edge in edges) / len(edges)
    spatial_values = [_scope_compatibility(edge.geo_scope, analysis) for edge in edges]
    spatial = 0.65 * (sum(spatial_values) / len(spatial_values)) + 0.35 * min(spatial_values)
    temporal_values = [
        _temporal_compatibility(edge, analysis.time_horizon_years) for edge in edges
    ]
    temporal = 0.65 * (sum(temporal_values) / len(temporal_values)) + 0.35 * min(temporal_values)
    contradiction_count = sum(len(edge.contradicting_evidence or []) for edge in edges)
    severe_contradictions = [
        contradiction
        for edge in edges
        for contradiction in (edge.contradicting_evidence or [])
        if any(
            token in (contradiction.get("note", "") + " " + contradiction.get("excerpt", "")).lower()
            for token in ("reversed", "not generalizable", "contradict", "refute")
        )
    ]
    contradiction_adjustment = max(
        0.32,
        1.0
        - 0.11 * contradiction_count
        - 0.1 * len(severe_contradictions),
    )
    unsupported_edges = [
        edge
        for edge in edges
        if edge.is_inferred
        or edge.evidence_class in {"mechanism_inference", "definitional_bridge"}
        or edge.document_id is None
    ]
    unsupported_ids = [edge.id for edge in unsupported_edges]
    support_factor = max(0.4, 1.0 - 0.18 * len(unsupported_edges))
    raw_product = (
        evidence_quality
        * confidence
        * mechanism
        * spatial
        * temporal
        * contradiction_adjustment
        * support_factor
    )
    score = round(raw_product * 100.0, 1)
    factors = {
        "evidence_quality": round(evidence_quality, 3),
        "relationship_confidence": round(confidence, 3),
        "mechanistic_plausibility": round(mechanism, 3),
        "spatial_compatibility": round(spatial, 3),
        "temporal_compatibility": round(temporal, 3),
        "contradiction_adjustment": round(contradiction_adjustment, 3),
        "unsupported_edge_penalty": round(support_factor, 3),
        "composite_index": score,
    }
    counterevidence = [
        item for edge in edges for item in _counterevidence(edge, document_titles)
    ]
    explanation: dict[str, Any] = {
        "score_is_not_probability": True,
        "scoring_formula": (
            "100 × evidence_quality × relationship_confidence × mechanistic_plausibility × "
            "spatial_compatibility × temporal_compatibility × contradiction_adjustment × unsupported_edge_penalty"
        ),
        "unsupported_edge_count": len(unsupported_edges),
        "contradiction_count": contradiction_count,
        "severe_contradiction_count": len(severe_contradictions),
        "spatial_values": [
            {"edge_id": edge.id, "scope": edge.geo_scope, "score": round(value, 3)}
            for edge, value in zip(edges, spatial_values)
        ],
        "temporal_values": [
            {
                "edge_id": edge.id,
                "scope": edge.temporal_scope,
                "time_lag_years": edge.time_lag_years,
                "score": round(value, 3),
            }
            for edge, value in zip(edges, temporal_values)
        ],
        "edge_evidence": [
            {
                "edge_id": edge.id,
                "source": nodes.get(edge.source_node_id).label if nodes.get(edge.source_node_id) else edge.source_node_id,
                "target": nodes.get(edge.target_node_id).label if nodes.get(edge.target_node_id) else edge.target_node_id,
                "evidence_class": edge.evidence_class,
                "evidence_strength": edge.evidence_strength,
                "confidence": edge.confidence,
                "document_id": edge.document_id,
                "document_title": document_titles.get(edge.document_id or "", None),
                "page_ref": edge.page_ref,
                "excerpt": edge.excerpt,
                "conditions": edge.conditions,
                "is_inferred": edge.is_inferred,
            }
            for edge in edges
        ],
        "hard_constraints": sorted(
            {constraint for edge in edges for constraint in _edge_hard_constraints(edge)}
        ),
        "next_checks": [
            "Verify the spatial transferability of each source to the proposed location.",
            "Replace generic evidence with local hydrological, ecological or agronomic measurements where possible.",
            "Ask a domain expert to review any inferred intermediate link.",
            "Check contradictory evidence and conditions before treating the pathway as actionable.",
            "Do not treat the composite index as a probability or a measured impact.",
        ],
    }
    return score, factors, explanation, counterevidence, unsupported_ids


def _classify(
    edges: list[Relationship],
    factors: dict[str, float],
    explanation: dict[str, Any],
) -> tuple[str, str]:
    unsupported = explanation["unsupported_edge_count"]
    severe = explanation["severe_contradiction_count"]
    if severe:
        return (
            "contradicted_by_evidence",
            "At least one edge is contradicted or explicitly reversed by the available evidence; the pathway cannot be treated as a stable relationship without resolving that conflict.",
        )
    if len(edges) < 2:
        if (
            factors["evidence_quality"] >= 0.75
            and factors["relationship_confidence"] >= 0.75
            and not unsupported
        ):
            return (
                "directly_supported",
                "A single documented edge directly connects the intervention to the outcome.",
            )
        return (
            "insufficient_evidence",
            "The pathway is too short or weakly supported to support an indirect inference.",
        )
    if factors["evidence_quality"] < 0.45 or factors["relationship_confidence"] < 0.45:
        return (
            "insufficient_evidence",
            "The available evidence quality or relationship confidence is too low for a substantive inference.",
        )
    if unsupported >= max(1, math.ceil(len(edges) * 0.6)):
        return (
            "insufficient_evidence",
            "Most of the pathway consists of unsupported or definitional bridges rather than documented relationships.",
        )
    if unsupported:
        return (
            "hypothesis_requiring_verification",
            f"{unsupported} link(s) are inferred or lack a direct source citation. The chain is plausible but needs verification.",
        )
    if (
        factors["spatial_compatibility"] < 0.55
        or factors["temporal_compatibility"] < 0.55
        or factors["contradiction_adjustment"] < 0.72
    ):
        return (
            "partially_supported",
            "All links have some documented support, but spatial transferability, temporal scale or contradictory evidence limits the inference.",
        )
    return (
        "indirectly_supported",
        "All links are documented in at least one source, and the chain is not explicitly contradicted. This is still an indirect inference, not a directly observed whole-pathway finding.",
    )


def _pathway_name(nodes: dict[str, Node], edges: list[Relationship]) -> str:
    if not edges:
        return "No pathway"
    labels = []
    first = nodes.get(edges[0].source_node_id)
    labels.append(first.label if first else edges[0].source_node_id)
    for edge in edges:
        target = nodes.get(edge.target_node_id)
        labels.append(target.label if target else edge.target_node_id)
    return " → ".join(labels)[:512]


def _edge_snapshot(edge: Relationship, document_titles: dict[str, str]) -> PathwayEdgeSnapshot:
    return PathwayEdgeSnapshot(
        id=edge.id,
        source=edge.source_node_id,
        target=edge.target_node_id,
        relation_type=edge.relation_type,
        polarity=edge.polarity,
        confidence=edge.confidence,
        evidence_class=edge.evidence_class,
        evidence_strength=edge.evidence_strength,
        document_id=edge.document_id,
        document_title=document_titles.get(edge.document_id or ""),
        doi=edge.document.doi if edge.document else None,
        page_ref=edge.page_ref,
        excerpt=edge.excerpt,
        geo_scope=edge.geo_scope,
        conditions=edge.conditions or [],
        is_inferred=edge.is_inferred,
        contradicting_evidence=edge.contradicting_evidence or [],
    )


def pathway_to_schema(db: Session, pathway: Pathway) -> PathwayOut:
    document_titles = {
        doc.id: doc.title for doc in db.query(Document).all()
    }
    edges = (
        db.query(Relationship)
        .filter(Relationship.id.in_(pathway.edge_ids))
        .all()
        if pathway.edge_ids
        else []
    )
    edge_map = {edge.id: edge for edge in edges}
    ordered = [edge_map[edge_id] for edge_id in pathway.edge_ids if edge_id in edge_map]
    return PathwayOut(
        id=pathway.id,
        analysis_id=pathway.analysis_id,
        name=pathway.name,
        node_sequence=pathway.node_sequence,
        edge_ids=pathway.edge_ids,
        hops=pathway.hops,
        score=pathway.score,
        classification=pathway.classification,
        factor_scores=pathway.factor_scores,
        explanation=pathway.explanation,
        counterevidence=pathway.counterevidence,
        unsupported_edges=pathway.unsupported_edges,
        review_status=pathway.review_status,
        reviewer_note=pathway.reviewer_note,
        created_at=pathway.created_at,
        edges=[_edge_snapshot(edge, document_titles) for edge in ordered],
    )


def run_analysis(db: Session, analysis: Analysis) -> tuple[int, str]:
    start_id = analysis.matched_intervention_node_id or INTERVENTION_NODE_FALLBACK.get(
        analysis.intervention_type
    )
    if not start_id:
        analysis.status = "unmatched"
        analysis.summary = "No intervention category matched. Select a supported category before pathway discovery."
        analysis.last_run_at = datetime.now(timezone.utc)
        db.commit()
        return 0, analysis.summary

    nodes, outgoing = _build_adjacency(db)
    if start_id not in nodes:
        analysis.status = "unmatched"
        analysis.summary = "The selected intervention node is not present in the evidence graph."
        db.commit()
        return 0, analysis.summary

    goals = {
        node.id
        for node in nodes.values()
        if node.node_type == "outcome" and node.is_adverse
    }
    document_titles = {
        doc.id: doc.title for doc in db.query(Document).all()
    }

    paths = _enumerate_paths(
        nodes,
        outgoing,
        start_id,
        goals,
        max_hops=settings.max_pathway_hops,
        min_hops=2,
        max_paths=settings.max_candidate_paths,
    )
    logger.info("UPD enumerated %s candidate simple paths for analysis %s", len(paths), analysis.id)

    db.query(Pathway).filter(Pathway.analysis_id == analysis.id).delete()
    db.flush()

    kept: list[tuple[float, list[Relationship], dict[str, Any], list[dict[str, Any]], list[str], str, str]] = []
    seen: set[tuple[str, ...]] = set()
    for edges in paths:
        edge_key = tuple(edge.id for edge in edges)
        node_key = tuple([edges[0].source_node_id] + [edge.target_node_id for edge in edges])
        dedupe_key = node_key if len(node_key) > len(edge_key) else edge_key
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        score, factors, explanation, counterevidence, unsupported = _score_path(
            analysis, edges, nodes, document_titles
        )
        classification, reason = _classify(edges, factors, explanation)
        explanation["classification"] = classification
        explanation["classification_label"] = CLASSIFICATION_LABELS[classification]
        explanation["classification_reason"] = reason
        explanation["summary"] = (
            f"{_pathway_name(nodes, edges)}. Composite index {score}/100. "
            f"Classification: {CLASSIFICATION_LABELS[classification]}."
        )
        kept.append(
            (
                score,
                edges,
                factors,
                explanation,
                counterevidence,
                unsupported,
                classification,
                reason,
            )
        )

    kept.sort(key=lambda item: (-item[0], item[3]["unsupported_edge_count"]))
    created = 0
    for rank, (score, edges, factors, explanation, counterevidence, unsupported, classification, reason) in enumerate(kept[: settings.max_candidate_paths]):
        node_sequence = [
            {
                "id": edges[0].source_node_id,
                "label": nodes[edges[0].source_node_id].label,
                "node_type": nodes[edges[0].source_node_id].node_type,
                "is_adverse": nodes[edges[0].source_node_id].is_adverse,
            }
        ] + [
            {
                "id": edge.target_node_id,
                "label": nodes[edge.target_node_id].label,
                "node_type": nodes[edge.target_node_id].node_type,
                "is_adverse": nodes[edge.target_node_id].is_adverse,
            }
            for edge in edges
        ]
        pathway = Pathway(
            id=f"pth_{uuid.uuid4().hex[:16]}",
            analysis_id=analysis.id,
            name=_pathway_name(nodes, edges),
            node_sequence=node_sequence,
            edge_ids=[edge.id for edge in edges],
            hops=len(edges),
            score=score,
            classification=classification,
            factor_scores=factors,
            explanation={
                **explanation,
                "rank": rank + 1,
                "classification_reason": reason,
            },
            counterevidence=counterevidence,
            unsupported_edges=unsupported,
            review_status="unreviewed",
        )
        db.add(pathway)
        created += 1

    analysis.status = "analyzed"
    analysis.last_run_at = datetime.now(timezone.utc)
    if created:
        analysis.summary = (
            f"{created} candidate consequence pathway(s) found from the evidence graph. "
            "These are evidence-linked hypotheses, not measured discoveries. "
            "The top-ranked pathway is not a prediction or probability."
        )
    else:
        analysis.summary = (
            "No bounded multi-hop adverse pathway was found in the current graph. "
            "Absence of a pathway is not evidence of safety."
        )
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="pathway_run",
            title=f"Pathway scan completed for {analysis.title}",
            detail=f"{created} candidate pathway(s) generated.",
            entity_id=analysis.id,
        )
    )
    db.commit()
    return created, analysis.summary
