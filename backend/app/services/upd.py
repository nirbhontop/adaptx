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
from .extraction import COMPATIBLE_CATEGORY_GROUPS
from .mechanisms import PROVENANCE_CLASSES, build_mechanism_mapping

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
    "flood_adaptation": "int_flood_embankment",
    "agricultural_adaptation": "int_agricultural_adaptation",
    "urban_cooling": "int_urban_cooling",
    "urban_drainage": "int_urban_drainage",
    "road_development": "int_himalayan_roads",
    "wetland_restoration": "int_wetland_restoration",
    "solar_energy": "int_solar_energy",
    "land_restoration": "int_land_restoration",
    "soil_remediation": "int_soil_remediation",
    "industrial_pollution_remediation": "int_industrial_pollution_remediation",
    "ecological_restoration": "int_ecological_restoration",
    "wastewater_treatment": "int_wastewater_treatment",
}

CLASSIFICATION_LABELS = {
    "directly_supported": "Directly supported",
    "indirectly_supported": "Indirectly supported",
    "partially_supported": "Partially supported",
    "hypothesis_requiring_verification": "Hypothesis requiring verification",
    "contradicted_by_evidence": "Contradicted by available evidence",
    "insufficient_evidence": "Insufficient evidence",
}

# ---------------------------------------------------------------------------
# Geographic transferability
# ---------------------------------------------------------------------------
#
# Evidence observed outside Nepal is not treated as automatically applicable.
# Each source relationship is classified into a geography class and weighted
# before it enters pathway scoring. Weights are transparent demo conventions,
# not meta-analytically estimated transfer coefficients.

GEO_CLASS_LABELS = {
    "nepal": "Nepal",
    "south_asia_hkh": "South Asia / Hindu Kush Himalaya",
    "global": "Global or multi-region",
    "other_region": "Other region",
    "unstated": "Unstated geography",
}

GEO_TRANSFERABILITY_WEIGHTS = {
    "nepal": 1.0,
    "south_asia_hkh": 0.85,
    "global": 0.70,
    "other_region": 0.45,
    "unstated": 0.50,
}

NEPAL_TOKENS = (
    "nepal",
    "himalaya",
    "hindu kush",
    "hkh",
    "terai",
    "kathmandu",
    "chitwan",
    "pokhara",
    "mustang",
    "mustang",
    "koshi",
    "gandaki",
    "karnali",
)
SOUTH_ASIA_TOKENS = (
    "south asia",
    "southern asia",
    "asia",
    "india",
    "bangladesh",
    "pakistan",
    "bhutan",
    "sri lanka",
    "ganges",
    "brahmaputra",
    "indus",
    "meghalaya",
)


def classify_geo_scope(scope: str | None) -> str:
    value = (scope or "").strip().lower()
    if not value or value in {"unstated", "unspecified", "n/a", "not stated"}:
        return "unstated"
    if any(token in value for token in NEPAL_TOKENS):
        return "nepal"
    if any(token in value for token in SOUTH_ASIA_TOKENS):
        return "south_asia_hkh"
    if "global" in value or "world" in value or "international" in value:
        return "global"
    return "other_region"


def _scope_compatibility(edge_scope: str, analysis: Analysis) -> float:
    geo_class = classify_geo_scope(edge_scope)
    place = f"{analysis.location} {analysis.country} {analysis.geo_scope}".lower()
    nepal = "nepal" in place
    if geo_class == "nepal":
        return 1.0 if nepal else 0.55
    if geo_class == "south_asia_hkh":
        return 0.85 if nepal else 0.72
    return GEO_TRANSFERABILITY_WEIGHTS[geo_class]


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
    analysis_id: str | None = None,
    diagnostics: dict[str, Any] | None = None,
) -> tuple[dict[str, Node], dict[str, list[Relationship]]]:
    nodes = {node.id: node for node in db.query(Node).all()}
    outgoing: dict[str, list[Relationship]] = defaultdict(list)
    relationships = db.query(Relationship).all()
    filtered = {
        "context_relation_type": 0,
        "non_causal_relation_type": 0,
        "out_of_scope_research_edge": 0,
        "missing_endpoint_node": 0,
    }
    retained = 0
    for edge in relationships:
        if edge.relation_type in EXCLUDED_RELATIONSHIPS:
            filtered["context_relation_type"] += 1
            continue
        if edge.relation_type not in CAUSAL_RELATION_TYPES:
            filtered["non_causal_relation_type"] += 1
            continue
        scope = (edge.relationship_metadata or {}).get("analysis_scope")
        if scope and scope != analysis_id:
            # Research-derived edges are only valid inside the assessment they
            # were retrieved for; the shared demo graph remains unscoped.
            filtered["out_of_scope_research_edge"] += 1
            continue
        if edge.source_node_id in nodes and edge.target_node_id in nodes:
            outgoing[edge.source_node_id].append(edge)
            retained += 1
        else:
            filtered["missing_endpoint_node"] += 1
    for edges in outgoing.values():
        edges.sort(key=lambda item: item.confidence, reverse=True)
    if diagnostics is not None:
        diagnostics["graph"] = {
            "nodes_total": len(nodes),
            "relationships_total": len(relationships),
            "causal_relationships_retained": retained,
            "filtered_relationships": filtered,
        }
    return nodes, outgoing



def _enumerate_paths(
    nodes: dict[str, Node],
    outgoing: dict[str, list[Relationship]],
    start_id: str,
    goals: set[str],
    max_hops: int,
    min_hops: int,
    max_paths: int,
    stats: dict[str, Any] | None = None,
    initial_sign: int = 1,
) -> list[list[Relationship]]:
    """Bounded simple-path enumeration; no arbitrary node hopping.

    When ``stats`` is supplied it records every relationship examined, the
    unique relationships actually traversed, edge-level rejection reasons and
    branch-level stop reasons. This is diagnostic only and never changes which
    paths are returned.
    """
    paths: list[list[Relationship]] = []
    visited = {start_id}
    examined: dict[str, Relationship] = {}
    traversed: set[str] = set()
    rejection_reasons: dict[str, str] = {}
    terminal_rejections: dict[str, int] = {
        "net_polarity_not_adverse": 0,
        "max_hops_exceeded": 0,
        "dead_end_no_traversable_outgoing": 0,
    }
    if stats is not None:
        stats["examined_edges"] = examined
        stats["traversed_edge_ids"] = traversed
        stats["rejection_reasons"] = rejection_reasons
        stats["terminal_rejections"] = terminal_rejections
        stats["min_hops"] = min_hops
        stats["max_hops"] = max_hops
        stats["max_candidate_paths"] = max_paths
        stats["adverse_outcome_nodes_total"] = len(goals)

    def record_rejection(edge_id: str, reason: str) -> None:
        if edge_id not in rejection_reasons:
            rejection_reasons[edge_id] = reason

    def dfs(node_id: str, edge_path: list[Relationship], sign: int) -> None:
        if len(paths) >= max_paths:
            return
        if len(edge_path) >= min_hops and node_id in goals:
            if sign > 0:
                paths.append(list(edge_path))
            else:
                terminal_rejections["net_polarity_not_adverse"] += 1
            return
        if len(edge_path) >= max_hops:
            terminal_rejections["max_hops_exceeded"] += 1
            return
        traversed_out = False
        for edge in outgoing.get(node_id, []):
            examined[edge.id] = edge
            target = edge.target_node_id
            target_node = nodes.get(target)
            if target in visited:
                record_rejection(edge.id, "target already visited (cycle guard)")
                continue
            if target_node is None:
                record_rejection(edge.id, "target node missing from graph")
                continue
            if target_node.node_type in {"location", "population", "sector", "ecosystem"}:
                record_rejection(
                    edge.id, f"target node type excluded from traversal ({target_node.node_type})"
                )
                continue
            if edge.confidence < 0.35:
                record_rejection(edge.id, "relationship confidence below 0.35")
                continue
            traversed_out = True
            traversed.add(edge.id)
            next_sign = sign * (1 if edge.polarity >= 0 else -1)
            visited.add(target)
            edge_path.append(edge)
            dfs(target, edge_path, next_sign)
            edge_path.pop()
            visited.remove(target)
            if len(paths) >= max_paths:
                return
        if edge_path and not traversed_out:
            terminal_rejections["dead_end_no_traversable_outgoing"] += 1

    dfs(start_id, [], initial_sign)
    if stats is not None:
        stats["paths_enumerated"] = len(paths)
    return paths



def _geo_summary(
    edges: list[Relationship], spatial_values: list[float]
) -> dict[str, Any]:
    counts: dict[str, int] = {key: 0 for key in GEO_CLASS_LABELS}
    raw_weights: list[float] = []
    for edge in edges:
        geo_class = classify_geo_scope(edge.geo_scope)
        counts[geo_class] = counts.get(geo_class, 0) + 1
        raw_weights.append(GEO_TRANSFERABILITY_WEIGHTS[geo_class])
    total = len(edges) or 1
    local_share = counts["nepal"] / total
    foreign_share = counts["other_region"] / total
    regional_share = counts["south_asia_hkh"] / total
    if local_share == 1.0:
        label = "Nepal-anchored"
    elif foreign_share >= 0.5:
        label = "Foreign evidence dominated"
    elif local_share + regional_share >= 0.75:
        label = "Nepal and regional evidence"
    elif local_share == 0 and regional_share == 0 and counts["global"] == total:
        label = "Global evidence only"
    else:
        label = "Mixed geography"
    return {
        "label": label,
        "class_counts": counts,
        "class_labels": {key: GEO_CLASS_LABELS[key] for key in counts if counts[key]},
        "local_evidence_share": round(local_share, 3),
        "regional_evidence_share": round(regional_share, 3),
        "foreign_evidence_share": round(foreign_share, 3),
        "mean_transfer_weight": round(sum(raw_weights) / total, 3),
        "analysis_adjusted_spatial_score": round(
            sum(spatial_values) / len(spatial_values), 3
        ),
        "method": (
            "Edges classified as Nepal, South Asia/HKH, global, other region or unstated; "
            "weights applied before pathway scoring. Foreign evidence is down-weighted, "
            "not treated as locally applicable."
        ),
    }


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
    geo_summary = _geo_summary(edges, spatial_values)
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
            {
                "edge_id": edge.id,
                "scope": edge.geo_scope,
                "geo_class": classify_geo_scope(edge.geo_scope),
                "score": round(value, 3),
            }
            for edge, value in zip(edges, spatial_values)
        ],
        "geo_transferability": geo_summary,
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
        geo_class=classify_geo_scope(edge.geo_scope),
        transferability_weight=GEO_TRANSFERABILITY_WEIGHTS[
            classify_geo_scope(edge.geo_scope)
        ],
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
        geo_summary=(pathway.explanation or {}).get("geo_transferability", {}),
        counterevidence=pathway.counterevidence,
        unsupported_edges=pathway.unsupported_edges,
        review_status=pathway.review_status,
        reviewer_note=pathway.reviewer_note,
        created_at=pathway.created_at,
        edges=[_edge_snapshot(edge, document_titles) for edge in ordered],
    )


def _category_compatible_terms(category: str) -> set[str]:
    terms = {category} if category else set()
    for group in COMPATIBLE_CATEGORY_GROUPS:
        if category in group:
            terms.update(group)
    return terms


def _relevant_start_nodes(
    nodes: dict[str, Node], analysis: Analysis
) -> tuple[set[str], list[Node]]:
    categories = _category_compatible_terms(analysis.intervention_type)
    matched: list[Node] = []
    for node in nodes.values():
        if node.node_type != "intervention":
            continue
        supported = set((node.node_metadata or {}).get("supported_categories") or [])
        if supported & categories:
            matched.append(node)
    matched.sort(
        key=lambda node: (
            node.id != analysis.matched_intervention_node_id,
            node.label,
        )
    )
    return categories, matched


DIAGNOSTIC_RELATED_TERMS = (
    "soil",
    "contamin",
    "pollut",
    "phytoremed",
    "groundwater",
    "restoration",
    "remediation",
    "vegetation",
    "ecosystem",
    "biodiversity",
    "water quality",
    "erosion",
)


def _related_graph_nodes(
    nodes: dict[str, Node],
    outgoing: dict[str, list[Relationship]],
    categories: set[str],
) -> tuple[int, list[dict[str, Any]]]:
    related: list[dict[str, Any]] = []
    for node in nodes.values():
        supported = set((node.node_metadata or {}).get("supported_categories") or [])
        text = f"{node.label} {node.description or ''}".lower()
        if not ((supported & categories) or any(term in text for term in DIAGNOSTIC_RELATED_TERMS)):
            continue
        related.append(
            {
                "id": node.id,
                "label": node.label,
                "node_type": node.node_type,
                "outgoing_relationships": len(outgoing.get(node.id, [])),
                "incoming_relationships": 0,
                "category_match": bool(supported & categories),
            }
        )
    related.sort(
        key=lambda item: (
            not item["category_match"],
            item["node_type"] != "intervention",
            item["label"],
        )
    )
    incoming_counts: dict[str, int] = defaultdict(int)
    for edges in outgoing.values():
        for edge in edges:
            incoming_counts[edge.target_node_id] += 1
    for item in related:
        item["incoming_relationships"] = incoming_counts.get(item["id"], 0)
    return len(related), related[:25]


def _traversal_diagnostics(
    stats: dict[str, Any] | None,
    start_id: str,
    outgoing: dict[str, list[Relationship]],
) -> dict[str, Any]:
    if not stats:
        return {}
    examined: dict[str, Relationship] = stats.get("examined_edges") or {}
    traversed: set[str] = stats.get("traversed_edge_ids") or set()
    rejection_reasons: dict[str, str] = stats.get("rejection_reasons") or {}
    rejected_ids = [edge_id for edge_id in examined if edge_id not in traversed]
    reason_counts: dict[str, int] = defaultdict(int)
    for edge_id in rejected_ids:
        reason_counts[rejection_reasons.get(edge_id, "examined but not traversed")] += 1
    edges = list(examined.values())
    evidence_supported = sum(
        1 for edge in edges if edge.document_id and not edge.is_inferred
    )
    inferred = sum(1 for edge in edges if edge.is_inferred)
    return {
        "starting_node_outgoing_relationships": len(outgoing.get(start_id, [])),
        "candidate_relationships_examined": len(examined),
        "evidence_supported_relationships": evidence_supported,
        "inferred_relationships": inferred,
        "rejected_relationships": len(rejected_ids),
        "rejection_reasons": dict(sorted(reason_counts.items())),
        "paths_enumerated": int(stats.get("paths_enumerated", 0)),
        "adverse_outcome_nodes_total": int(stats.get("adverse_outcome_nodes_total", 0)),
        "terminal_stop_reasons": {
            key: int(value)
            for key, value in (stats.get("terminal_rejections") or {}).items()
            if value
        },
        "parameters": {
            "min_hops": stats.get("min_hops"),
            "max_hops": stats.get("max_hops"),
            "max_candidate_paths": stats.get("max_candidate_paths"),
            "minimum_edge_confidence": 0.35,
        },
    }


def _merge_traversal_stats(
    records: list[dict[str, Any]],
    outgoing: dict[str, list[Relationship]],
) -> dict[str, Any]:
    """Aggregate several bounded traversals without changing their results."""
    examined: dict[str, Relationship] = {}
    traversed: set[str] = set()
    rejection_reasons: dict[str, str] = {}
    terminal: dict[str, int] = defaultdict(int)
    paths_enumerated = 0
    adverse_nodes_total = 0
    parameters: dict[str, Any] = {}
    for record in records:
        stats = record["stats"]
        examined.update(stats.get("examined_edges") or {})
        traversed.update(stats.get("traversed_edge_ids") or set())
        for edge_id, reason in (stats.get("rejection_reasons") or {}).items():
            rejection_reasons.setdefault(edge_id, reason)
        for key, value in (stats.get("terminal_rejections") or {}).items():
            terminal[key] += int(value)
        paths_enumerated += int(stats.get("paths_enumerated", 0))
        adverse_nodes_total = max(
            adverse_nodes_total, int(stats.get("adverse_outcome_nodes_total", 0))
        )
        if not parameters:
            parameters = {
                "min_hops": stats.get("min_hops"),
                "max_hops": stats.get("max_hops"),
                "max_candidate_paths": stats.get("max_candidate_paths"),
                "minimum_edge_confidence": 0.35,
            }
    rejected_ids = [edge_id for edge_id in examined if edge_id not in traversed]
    reason_counts: dict[str, int] = defaultdict(int)
    for edge_id in rejected_ids:
        reason_counts[rejection_reasons.get(edge_id, "examined but not traversed")] += 1
    edges = list(examined.values())
    evidence_supported = sum(
        1 for edge in edges if edge.document_id and not edge.is_inferred
    )
    inferred = sum(1 for edge in edges if edge.is_inferred)
    starts_with_outgoing = sum(
        1 for record in records if len(outgoing.get(record["start_id"], [])) > 0
    )
    return {
        "starting_node_outgoing_relationships": sum(
            len(outgoing.get(record["start_id"], [])) for record in records
        ),
        "start_nodes_considered": len(records),
        "start_nodes_with_outgoing_relationships": starts_with_outgoing,
        "candidate_relationships_examined": len(examined),
        "evidence_supported_relationships": evidence_supported,
        "inferred_relationships": inferred,
        "rejected_relationships": len(rejected_ids),
        "rejection_reasons": dict(sorted(reason_counts.items())),
        "paths_enumerated": paths_enumerated,
        "adverse_outcome_nodes_total": adverse_nodes_total,
        "terminal_stop_reasons": {
            key: int(value) for key, value in terminal.items() if value
        },
        "parameters": parameters,
    }


def _mechanism_research_needs(decomposition: dict[str, Any]) -> list[str]:
    needs: list[str] = []
    for mechanism in decomposition.get("mechanisms", []):
        label = mechanism.get("label") or mechanism.get("id")
        for item in mechanism.get("missing_evidence") or []:
            needs.append(f"{label}: {item}")
        if mechanism.get("matched_nodes") and all(
            node.get("total_outgoing_edges", 0) == 0
            for node in mechanism["matched_nodes"]
        ):
            needs.append(
                f"{label}: every mapped graph node is disconnected. Curate a sourced outgoing relationship "
                "from at least one mapped node before a bounded pathway can exist."
            )
    return list(dict.fromkeys(needs))


def _research_needs(analysis: Analysis, start_label: str) -> list[str]:
    category = analysis.intervention_type
    location = analysis.location or "the stated location"
    if category in {
        "land_restoration",
        "soil_remediation",
        "industrial_pollution_remediation",
        "ecological_restoration",
    }:
        focus = [
            f"A documented first-hop relationship from '{start_label}' to a mechanism such as soil-contaminant bioavailability or load, groundwater quality or recharge, soil erosion control, or vegetation recovery.",
            "A documented mechanism-to-adverse-outcome relationship reaching one of the graph's adverse outcome nodes, with conditions, direction and time lag stated.",
            f"Peer-reviewed or institutional evidence for {location} or the wider Terai / South Asia / HKH region reporting measured soil, groundwater or ecosystem recovery values.",
            f"Site baseline data for {location}: contaminant concentrations, groundwater depth and quality, and vegetation condition. These are scenario inputs, not causal evidence.",
        ]
    elif category == "wastewater_treatment":
        focus = [
            f"A documented first-hop relationship from '{start_label}' to pollutant-load reduction, water-quality change or downstream exposure.",
            "A documented mechanism-to-adverse-outcome relationship with conditions and time lag.",
            f"Peer-reviewed or institutional monitoring data for {location} covering effluent quality and receiving-water quality.",
        ]
    else:
        focus = [
            f"A documented first-hop relationship from '{start_label}' to a named mechanism node.",
            "A documented mechanism-to-adverse-outcome relationship with conditions and time lag.",
            f"Local or regional evidence for {location} with retrieval dates and spatially explicit relevance.",
        ]
    focus.append(
        "Store each source as a Document with DOI or URL and a verbatim excerpt before curating a relationship. "
        "Inferred bridges must remain labelled and cannot raise evidence coverage."
    )
    return focus


def _store_mechanism_mapping(analysis: Analysis, mapping: dict[str, Any]) -> None:
    payload = dict(analysis.extraction_payload or {})
    payload["intervention_mechanisms"] = mapping
    analysis.extraction_payload = payload


def _store_pathway_diagnostics(analysis: Analysis, diagnostics: dict[str, Any]) -> None:
    payload = dict(analysis.extraction_payload or {})
    payload["pathway_diagnostics"] = diagnostics
    analysis.extraction_payload = payload


def run_analysis(db: Session, analysis: Analysis) -> tuple[int, str]:
    payload = analysis.extraction_payload or {}
    diagnostics: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "intervention_type": analysis.intervention_type,
        "matched_intervention_node_id": analysis.matched_intervention_node_id,
        "location": analysis.location,
        "intended_benefits": list(analysis.intended_benefits or []),
        "classification_confirmed": bool(payload.get("classification_confirmed")),
        "classification_requires_review": bool(
            payload.get("classification_requires_review")
        ),
        "scenario_runs_note": (
            "Scenario runs are stored only after a user runs one; zero scenario runs "
            "is not a pathway-discovery failure."
        ),
    }
    if payload.get("classification_requires_review") and not payload.get(
        "classification_confirmed"
    ):
        analysis.status = "needs_review"
        analysis.summary = (
            "Classification requires manual confirmation before pathway discovery. "
            "Review the proposed category, correct it if needed, and confirm it in "
            "the assessment review panel. No pathway was generated, so no unrelated "
            "causal chain can be attached to a possibly wrong category."
        )
        diagnostics["outcome"] = {
            "pathways_created": 0,
            "why_no_pathway": {
                "code": "classification_unconfirmed",
                "message": analysis.summary,
            },
            "research_needs": [],
        }
        _store_pathway_diagnostics(analysis, diagnostics)
        analysis.last_run_at = datetime.now(timezone.utc)
        db.commit()
        return 0, analysis.summary

    start_id = analysis.matched_intervention_node_id or INTERVENTION_NODE_FALLBACK.get(
        analysis.intervention_type
    )
    if not start_id:
        analysis.status = "unmatched"
        analysis.summary = (
            "No intervention category matched. Select a supported category before "
            "pathway discovery."
        )
        diagnostics["outcome"] = {
            "pathways_created": 0,
            "why_no_pathway": {
                "code": "no_supported_start_node",
                "message": analysis.summary,
            },
            "research_needs": [],
        }
        _store_pathway_diagnostics(analysis, diagnostics)
        analysis.last_run_at = datetime.now(timezone.utc)
        db.commit()
        return 0, analysis.summary

    nodes, outgoing = _build_adjacency(db, analysis.id, diagnostics)
    categories, relevant_nodes = _relevant_start_nodes(nodes, analysis)
    related_count, related_sample = _related_graph_nodes(nodes, outgoing, categories)
    diagnostics["classification"] = {
        "compatible_category_terms": sorted(categories),
        "relevant_start_nodes_count": len(relevant_nodes),
        "relevant_start_nodes": [
            {
                "id": node.id,
                "label": node.label,
                "outgoing_relationships": len(outgoing.get(node.id, [])),
            }
            for node in relevant_nodes
        ],
        "selected_start_node_id": start_id,
    }
    diagnostics["graph_related_nodes"] = {
        "count": related_count,
        "sample": related_sample,
    }
    if start_id not in nodes:
        analysis.status = "unmatched"
        analysis.summary = "The selected intervention node is not present in the evidence graph."
        diagnostics["outcome"] = {
            "pathways_created": 0,
            "why_no_pathway": {
                "code": "start_node_missing_from_graph",
                "message": analysis.summary,
            },
            "research_needs": [
                "Add the intervention node to the curated graph before expecting any pathway."
            ],
        }
        _store_pathway_diagnostics(analysis, diagnostics)
        analysis.last_run_at = datetime.now(timezone.utc)
        db.commit()
        return 0, analysis.summary

    start_label = nodes[start_id].label
    diagnostics["starting_node"] = {
        "id": start_id,
        "label": start_label,
        "node_type": nodes[start_id].node_type,
        "description": nodes[start_id].description,
    }
    decomposition = build_mechanism_mapping(analysis, nodes, outgoing, start_id)
    diagnostics["intervention_decomposition"] = decomposition

    goals = {
        node.id
        for node in nodes.values()
        if node.node_type == "outcome" and node.is_adverse
    }
    document_titles = {
        doc.id: doc.title for doc in db.query(Document).all()
    }

    start_records: list[dict[str, Any]] = []
    all_paths: list[tuple[list[Relationship], dict[str, Any] | None]] = []

    def run_start(
        start_node_id: str,
        kind: str,
        initial_sign: int = 1,
        mechanism: dict[str, Any] | None = None,
        matched_node: dict[str, Any] | None = None,
    ) -> None:
        stats: dict[str, Any] = {}
        paths = _enumerate_paths(
            nodes,
            outgoing,
            start_node_id,
            goals,
            max_hops=settings.max_pathway_hops,
            min_hops=2,
            max_paths=settings.max_candidate_paths,
            stats=stats,
            initial_sign=initial_sign,
        )
        start_records.append(
            {
                "start_id": start_node_id,
                "kind": kind,
                "mechanism_id": mechanism.get("id") if mechanism else None,
                "mechanism_label": mechanism.get("label") if mechanism else None,
                "mapping_class": matched_node.get("provenance_class") if matched_node else None,
                "mapping_confidence": matched_node.get("mapping_confidence") if matched_node else None,
                "stats": stats,
            }
        )
        entry: dict[str, Any] | None = None
        if mechanism is not None and matched_node is not None:
            entry = {
                "is_interpretation": True,
                "original_intervention_node_id": start_id,
                "original_intervention_label": start_label,
                "mechanism_id": mechanism.get("id"),
                "mechanism_label": mechanism.get("label"),
                "activity_type": mechanism.get("activity_type"),
                "mapping_class": matched_node.get("provenance_class"),
                "mapping_label": matched_node.get("provenance_label"),
                "mapping_confidence": matched_node.get("mapping_confidence"),
                "source_document_ids": list(matched_node.get("source_document_ids") or []),
                "geo_applicability": matched_node.get("geo_applicability"),
                "bridge_polarity": initial_sign,
                "bridge_direction": mechanism.get("action"),
                "matched_node_id": matched_node.get("node_id"),
                "matched_node_label": matched_node.get("label"),
                "conditions": list(mechanism.get("conditions") or []),
                "rationale": mechanism.get("rationale", ""),
            }
        for edges in paths:
            all_paths.append((edges, entry))

    run_start(start_id, "original_intervention")

    for mechanism in decomposition["mechanisms"]:
        for matched_node in mechanism["matched_nodes"]:
            if matched_node["node_id"] == start_id:
                continue
            if mechanism.get("action") == "neutral":
                matched_node["entry_excluded_reason"] = (
                    "Assessment or monitoring activity is non-causal and is not used "
                    "as a traversal entry."
                )
                continue
            run_start(
                matched_node["node_id"],
                "mapped_mechanism",
                initial_sign=int(mechanism.get("action_polarity", 1)),
                mechanism=mechanism,
                matched_node=matched_node,
            )

    def static_rejection(edge: Relationship) -> str | None:
        target_node = nodes.get(edge.target_node_id)
        if target_node is None:
            return "target node missing from graph"
        if target_node.node_type in {"location", "population", "sector", "ecosystem"}:
            return f"target node type excluded from traversal ({target_node.node_type})"
        if edge.confidence < 0.35:
            return "relationship confidence below 0.35"
        return None

    record_by_start = {
        (record["start_id"], record["mechanism_id"]): record
        for record in start_records
    }
    for mechanism in decomposition["mechanisms"]:
        for matched_node in mechanism["matched_nodes"]:
            record = record_by_start.get((matched_node["node_id"], mechanism["id"]))
            start_edges = outgoing.get(matched_node["node_id"], [])
            rejected_edges: list[dict[str, Any]] = []
            supported_edges = 0
            for edge in start_edges:
                reason = static_rejection(edge)
                if reason:
                    rejected_edges.append(
                        {
                            "edge_id": edge.id,
                            "target_node_id": edge.target_node_id,
                            "relation_type": edge.relation_type,
                            "reason": reason,
                        }
                    )
                else:
                    supported_edges += 1
            matched_node["supported_outgoing_edges"] = supported_edges
            matched_node["rejected_outgoing_edges"] = rejected_edges
            if record is not None:
                per_start = _traversal_diagnostics(
                    record["stats"], matched_node["node_id"], outgoing
                )
                matched_node["candidate_relationships_examined"] = per_start.get(
                    "candidate_relationships_examined", 0
                )
                matched_node["rejected_during_traversal"] = per_start.get(
                    "rejected_relationships", 0
                )
                matched_node["rejection_reasons"] = per_start.get(
                    "rejection_reasons", {}
                )
                examined_edges = record["stats"].get("examined_edges") or {}
                rejection_details: list[dict[str, Any]] = []
                for edge_id, reason in (
                    record["stats"].get("rejection_reasons") or {}
                ).items():
                    edge = examined_edges.get(edge_id)
                    if edge is None:
                        continue
                    rejection_details.append(
                        {
                            "edge_id": edge_id,
                            "target_node_id": edge.target_node_id,
                            "relation_type": edge.relation_type,
                            "reason": reason,
                        }
                    )
                rejection_details.sort(key=lambda item: item["edge_id"])
                matched_node["rejected_relationship_details"] = rejection_details
                matched_node["paths_enumerated"] = per_start.get("paths_enumerated", 0)

    diagnostics["traversal"] = _merge_traversal_stats(start_records, outgoing)
    diagnostics["traversal"]["starts"] = [
        {
            "start_node_id": record["start_id"],
            "kind": record["kind"],
            "mechanism_id": record["mechanism_id"],
            "mechanism_label": record["mechanism_label"],
            "mapping_class": record["mapping_class"],
            "mapping_confidence": record["mapping_confidence"],
            "outgoing_relationships": len(outgoing.get(record["start_id"], [])),
            **_traversal_diagnostics(record["stats"], record["start_id"], outgoing),
        }
        for record in start_records
    ]
    logger.info(
        "UPD enumerated %s candidate simple paths across %s start nodes for analysis %s",
        len(all_paths),
        len(start_records),
        analysis.id,
    )

    db.query(Pathway).filter(Pathway.analysis_id == analysis.id).delete()
    db.flush()

    kept: list[dict[str, Any]] = []
    seen_index: dict[tuple[str, ...], dict[str, Any]] = {}
    duplicates_rejected = 0
    for edges, entry in all_paths:
        node_key = tuple(
            [edges[0].source_node_id] + [edge.target_node_id for edge in edges]
        )
        if node_key in seen_index:
            duplicates_rejected += 1
            existing = seen_index[node_key]
            if entry and entry["mechanism_id"] not in {
                item["mechanism_id"] for item in existing["alternate_entry_mappings"]
            }:
                existing["alternate_entry_mappings"].append(
                    {
                        "mechanism_id": entry["mechanism_id"],
                        "mechanism_label": entry["mechanism_label"],
                        "mapping_class": entry["mapping_class"],
                        "mapping_confidence": entry["mapping_confidence"],
                        "matched_node_id": entry["matched_node_id"],
                    }
                )
            continue
        score, factors, explanation, counterevidence, unsupported = _score_path(
            analysis, edges, nodes, document_titles
        )
        classification, reason = _classify(edges, factors, explanation)
        if entry and entry["mapping_class"] in {
            "inferred_requires_verification",
            "hypothesis_requires_research",
        } and classification in {
            "directly_supported",
            "indirectly_supported",
            "partially_supported",
        }:
            classification = "hypothesis_requiring_verification"
            reason = (
                "The pathway enters through an intervention-to-mechanism mapping "
                f"classified as '{PROVENANCE_CLASSES[entry['mapping_class']]}'. "
                "Documented downstream edges cannot upgrade an interpretive entry mapping."
            )
        explanation["classification"] = classification
        explanation["classification_label"] = CLASSIFICATION_LABELS[classification]
        explanation["classification_reason"] = reason
        if entry:
            explanation["entry_mapping"] = entry
            explanation["entry_mapping_class"] = entry["mapping_class"]
        else:
            explanation["entry_mapping_class"] = "original_intervention_start"
        explanation["summary"] = (
            f"{_pathway_name(nodes, edges)}. Composite index {score}/100. "
            f"Classification: {CLASSIFICATION_LABELS[classification]}."
        )
        item = {
            "score": score,
            "edges": edges,
            "factors": factors,
            "explanation": explanation,
            "counterevidence": counterevidence,
            "unsupported": unsupported,
            "classification": classification,
            "reason": reason,
            "entry": entry,
            "alternate_entry_mappings": [],
        }
        kept.append(item)
        seen_index[node_key] = item

    kept.sort(key=lambda item: (-item["score"], item["explanation"]["unsupported_edge_count"]))
    created = 0
    for rank, item in enumerate(kept[: settings.max_candidate_paths]):
        edges = item["edges"]
        entry = item["entry"]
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
        name = _pathway_name(nodes, edges)
        if entry:
            name = f"{start_label} → {name}"[:512]
        pathway = Pathway(
            id=f"pth_{uuid.uuid4().hex[:16]}",
            analysis_id=analysis.id,
            name=name,
            node_sequence=node_sequence,
            edge_ids=[edge.id for edge in edges],
            hops=len(edges),
            score=item["score"],
            classification=item["classification"],
            factor_scores=item["factors"],
            explanation={
                **item["explanation"],
                "rank": rank + 1,
                "classification_reason": item["reason"],
                "alternate_entry_mappings": item["alternate_entry_mappings"],
            },
            counterevidence=item["counterevidence"],
            unsupported_edges=item["unsupported"],
            review_status="unreviewed",
        )
        db.add(pathway)
        created += 1

    traversal = diagnostics["traversal"]
    mapped_mechanisms = [
        mechanism
        for mechanism in decomposition["mechanisms"]
        if mechanism["matched_nodes"]
    ]
    mapped_node_count = decomposition["matching_summary"].get("matched_nodes_total", 0)
    starts_with_outgoing = traversal.get("start_nodes_with_outgoing_relationships", 0)
    why_no_pathway: dict[str, Any] | None = None
    if created == 0:
        if not mapped_mechanisms:
            code = "no_mapped_mechanism_nodes"
            message = (
                f"The intervention '{start_label}' was decomposed into "
                f"{len(decomposition['mechanisms'])} mechanism(s), but none matched an existing "
                "graph node. No pathway can be traced without inventing a mapping or an edge."
            )
        elif starts_with_outgoing == 0:
            code = "no_outgoing_causal_relationships_from_mapped_mechanisms"
            message = (
                f"The intervention '{start_label}' was decomposed into "
                f"{len(decomposition['mechanisms'])} mechanism(s) and {mapped_node_count} "
                f"matched graph node(s), but none of the matched nodes or the original "
                f"intervention node has an outgoing causal relationship. The mapping is an "
                "interpretation, not an edge; no pathway can be traced without curated evidence."
            )
        elif traversal.get("candidate_relationships_examined", 0) == 0:
            code = "no_reachable_causal_relationships"
            message = (
                "Start nodes have outgoing relationships, but none were reachable under the "
                "traversal filters. Check excluded node types, minimum confidence and "
                "research-edge scope."
            )
        elif traversal.get("rejected_relationships", 0) >= traversal.get(
            "candidate_relationships_examined", 0
        ):
            code = "all_candidate_relationships_rejected"
            message = (
                f"{traversal['candidate_relationships_examined']} candidate relationship(s) "
                "were examined and all were rejected by traversal filters. Rejection "
                "reasons are listed in the diagnostics."
            )
        elif len(all_paths) == 0:
            code = "no_adverse_path_reached"
            message = (
                f"{traversal['candidate_relationships_examined']} candidate relationship(s) "
                "were examined from the mapped mechanism entry points, but no bounded path "
                "reached an adverse outcome with net adverse polarity. Terminal stop reasons "
                "and rejection reasons are listed in the diagnostics."
            )
        elif duplicates_rejected >= len(all_paths):
            code = "all_candidate_paths_deduplicated"
            message = (
                f"{len(all_paths)} candidate path(s) were enumerated, but all duplicated an "
                "already-seen node sequence."
            )
        else:
            code = "no_pathway_after_scoring"
            message = (
                "Candidate paths were enumerated but none survived pathway assembly. "
                "Diagnostics list the traversal counts and rejection reasons."
            )
        why_no_pathway = {"code": code, "message": message}

    research_needs = (
        list(
            dict.fromkeys(
                _research_needs(analysis, start_label)
                + _mechanism_research_needs(decomposition)
            )
        )
        if created == 0
        else []
    )

    diagnostics["outcome"] = {
        "pathways_created": created,
        "duplicate_candidate_paths_rejected": duplicates_rejected,
        "evidence_coverage_note": (
            "Evidence coverage is computed from generated pathways. With zero pathways "
            "it is 0% by definition; this does not mean the source library is empty. "
            f"{len(document_titles)} document(s) are currently stored."
        ),
        "mechanism_mapping_note": (
            "Intervention-to-mechanism mappings are labelled interpretations and are never "
            "stored as causal edges. Only curated relationships are traversed and counted "
            "as evidence."
        ),
        "mechanism_mapping_summary": decomposition["matching_summary"],
        "why_no_pathway": why_no_pathway,
        "research_needs": research_needs,
    }
    _store_mechanism_mapping(analysis, decomposition)
    _store_pathway_diagnostics(analysis, diagnostics)

    analysis.status = "analyzed"
    analysis.last_run_at = datetime.now(timezone.utc)
    if created:
        analysis.summary = (
            f"{created} candidate consequence pathway(s) found from the evidence graph. "
            "These are evidence-linked hypotheses, not measured discoveries. "
            "Pathways that enter through an inferred or hypothesis-only "
            "intervention-to-mechanism mapping are labelled as requiring verification."
        )
    elif why_no_pathway:
        analysis.summary = (
            f"No pathway was generated: {why_no_pathway['message']} "
            "Absence of a pathway is not evidence of safety. See pathway diagnostics "
            "for counts, rejection reasons and the specific evidence research needed."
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

