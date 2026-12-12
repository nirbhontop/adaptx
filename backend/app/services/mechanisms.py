"""Intervention decomposition and graph mapping.

A broad intervention is decomposed into the activities and mechanisms that
actually connect it to the evidence graph. Each mapping is an explicit,
labelled interpretation: it never creates a relationship, never raises evidence
coverage and never counts as a sourced causal claim.

The decomposition catalog is data (``intervention_mechanisms.json``), so support
for a new intervention category is a catalog entry rather than a code branch.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from ..models import Analysis, Node, Relationship
from .extraction import COMPATIBLE_CATEGORY_GROUPS

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

PROVENANCE_CLASSES = {
    "direct_source": "Directly supported by a source",
    "established_mechanism": "Supported by an established mechanism",
    "inferred_requires_verification": "Inferred and requiring verification",
    "hypothesis_requires_research": "Hypothesis requiring research",
}

MAPPABLE_NODE_TYPES = {"mechanism", "variable", "intervention"}

# Words that carry no discriminating signal when matching a mechanism to a node.
GENERIC_TOKENS = {
    "activity",
    "adaptation",
    "assessment",
    "change",
    "control",
    "development",
    "ecological",
    "environmental",
    "forest",
    "improvement",
    "infrastructure",
    "intervention",
    "land",
    "local",
    "management",
    "monitoring",
    "natural",
    "project",
    "quality",
    "remediation",
    "resource",
    "restoration",
    "river",
    "soil",
    "system",
    "treatment",
    "urban",
    "water",
}

ACTION_POLARITY = {"increase": 1, "decrease": -1, "transform": 1, "neutral": 1}


@lru_cache(maxsize=1)
def load_catalog() -> dict[str, Any]:
    return json.loads((DATA_DIR / "intervention_mechanisms.json").read_text(encoding="utf-8"))


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (value or "").lower())).strip()


def _norm_phrase(value: str) -> str:
    return f" {_norm(value)} "


def _tokens(value: str) -> set[str]:
    return {
        token
        for token in _norm(value).split()
        if len(token) >= 4 and token not in GENERIC_TOKENS
    }


def _node_text(node: Node) -> str:
    return " ".join(
        [node.label or "", " ".join(node.aliases or []), node.description or ""]
    )


def _active_text(analysis: Analysis) -> str:
    return " ".join(
        [
            analysis.intervention_text or "",
            " ".join(analysis.intended_benefits or []),
            " ".join(analysis.assumptions or []),
        ]
    )


def _phrase_present(phrase: str, text: str) -> bool:
    needle = _norm_phrase(phrase)
    return bool(needle.strip()) and needle in f" {text} "


def _mechanism_phrases(mechanism: dict[str, Any]) -> Iterable[str]:
    yield mechanism.get("label", "")
    yield mechanism.get("id", "").replace("_", " ")
    for value in mechanism.get("aliases") or []:
        yield value
    for value in mechanism.get("keywords") or []:
        yield value


def _text_match(mechanism: dict[str, Any], normalized_text: str) -> bool:
    return any(
        _phrase_present(phrase, normalized_text)
        for phrase in _mechanism_phrases(mechanism)
        if phrase
    )


def _category_mechanisms(category: str) -> list[tuple[str, dict[str, Any]]]:
    catalog = load_catalog()
    entry = catalog.get("categories", {}).get(category)
    if not entry:
        return []
    return [(category, mechanism) for mechanism in entry.get("mechanisms", [])]


def _compatible_categories(category: str) -> set[str]:
    compatible: set[str] = set()
    for group in COMPATIBLE_CATEGORY_GROUPS:
        if category in group:
            compatible.update(group - {category})
    return compatible


def select_mechanisms(analysis: Analysis) -> list[dict[str, Any]]:
    """Return active mechanisms for the primary category plus text support.

    Baseline mechanisms define the decomposition of a broad category. Text
    matches add supporting activities (for example an explicit drainage or
    wastewater component inside a land-restoration project) without changing
    the primary category.
    """
    category = analysis.intervention_type
    text = _norm(_active_text(analysis))
    selected: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    def add(source_category: str, mechanism: dict[str, Any], activation: str) -> None:
        key = mechanism.get("id") or mechanism.get("label", "")
        if key in seen_keys:
            return
        seen_keys.add(key)
        selected.append(
            {
                **mechanism,
                "source_category": source_category,
                "activation": activation,
            }
        )

    for source_category, mechanism in _category_mechanisms(category):
        if mechanism.get("baseline") or _text_match(mechanism, text):
            add(
                source_category,
                mechanism,
                "category_baseline" if mechanism.get("baseline") else "text_match",
            )

    for compatible in sorted(_compatible_categories(category)):
        for source_category, mechanism in _category_mechanisms(compatible):
            if _text_match(mechanism, text):
                add(source_category, mechanism, "supporting_activity_text_match")

    return selected


def _match_explicit_alias(
    mechanism: dict[str, Any], nodes: dict[str, Node]
) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    seen: set[str] = set()

    for node_id in mechanism.get("graph_node_ids") or []:
        node = nodes.get(node_id)
        if node is None or node.node_type not in MAPPABLE_NODE_TYPES:
            continue
        matches.append(
            {
                "node": node,
                "method": "curated_graph_node",
                "score": 1.0,
            }
        )
        seen.add(node.id)

    aliases = [_norm(alias) for alias in mechanism.get("graph_aliases") or [] if _norm(alias)]
    if aliases:
        for node in nodes.values():
            if node.id in seen or node.node_type not in MAPPABLE_NODE_TYPES:
                continue
            node_phrases = {_norm(node.label), *(_norm(alias) for alias in node.aliases or [])}
            if any(alias in node_phrases for alias in aliases):
                matches.append(
                    {"node": node, "method": "explicit_alias", "score": 1.0}
                )
                seen.add(node.id)
            elif any(alias in phrase or phrase in alias for alias in aliases for phrase in node_phrases if len(phrase) >= 5):
                matches.append(
                    {"node": node, "method": "explicit_alias", "score": 0.85}
                )
                seen.add(node.id)
    return matches


def _match_semantic(
    mechanism: dict[str, Any], nodes: dict[str, Node]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    mechanism_text = " ".join(
        [
            mechanism.get("label", ""),
            *mechanism.get("aliases", []),
            *mechanism.get("keywords", []),
        ]
    )
    mechanism_tokens = _tokens(mechanism_text)
    if not mechanism_tokens:
        return [], []

    scored: list[dict[str, Any]] = []
    for node in nodes.values():
        if node.node_type not in MAPPABLE_NODE_TYPES:
            continue
        node_tokens = _tokens(_node_text(node))
        if not node_tokens:
            continue
        overlap = mechanism_tokens & node_tokens
        if not overlap:
            continue
        score = len(overlap) / len(mechanism_tokens)
        scored.append({"node": node, "method": "semantic_alias", "score": round(score, 3)})
    scored.sort(key=lambda item: item["score"], reverse=True)
    accepted = [item for item in scored if item["score"] >= 0.6][:3]
    rejected = [item for item in scored if item["score"] < 0.6][:5]
    return accepted, rejected


def _geo_applicability(node: Node, analysis: Analysis) -> dict[str, Any]:
    scope = (node.geo_scope or "global").strip()
    lowered = scope.lower()
    if "nepal" in lowered:
        relevance = "direct"
    elif any(token in lowered for token in ("south asia", "hindu kush", "hkh", "himalaya")):
        relevance = "regional"
    elif "global" in lowered:
        relevance = "global"
    else:
        relevance = "other_region"
    return {
        "node_geo_scope": scope,
        "assessment_location": analysis.location,
        "relevance": relevance,
    }


def _provenance_class(mechanism: dict[str, Any], match_method: str, score: float) -> str:
    declared = mechanism.get("mapping_class")
    if declared in PROVENANCE_CLASSES:
        return declared
    if match_method == "semantic_alias":
        return "established_mechanism" if score >= 0.8 else "inferred_requires_verification"
    return "inferred_requires_verification"


def _best_provenance(classes: Iterable[str]) -> str:
    order = [
        "direct_source",
        "established_mechanism",
        "inferred_requires_verification",
        "hypothesis_requires_research",
    ]
    class_set = {value for value in classes if value in order}
    for value in order:
        if value in class_set:
            return value
    return "hypothesis_requires_research"


def build_mechanism_mapping(
    analysis: Analysis,
    nodes: dict[str, Node],
    outgoing: dict[str, list[Relationship]],
    start_id: str | None,
) -> dict[str, Any]:
    """Decompose the intervention and map each mechanism to existing nodes.

    Returns a JSON-safe structure persisted in ``extraction_payload`` and shown
    in pathway diagnostics. ``matched_nodes`` are candidate entry points for
    bounded traversal; they are not edges and are not evidence.
    """
    catalog = load_catalog()
    mechanisms_in = select_mechanisms(analysis)
    serialized: list[dict[str, Any]] = []

    for mechanism in mechanisms_in:
        explicit = _match_explicit_alias(mechanism, nodes)
        rejected: list[dict[str, Any]] = []
        if not explicit:
            explicit, rejected = _match_semantic(mechanism, nodes)

        matched_nodes: list[dict[str, Any]] = []
        for match in explicit:
            node: Node = match["node"]
            provenance = _provenance_class(mechanism, match["method"], match["score"])
            confidence = round(
                min(float(mechanism.get("mapping_confidence", 0.5)), float(match["score"])),
                3,
            )
            total_outgoing = len(outgoing.get(node.id, []))
            unresolved = []
            if total_outgoing == 0:
                unresolved.append(
                    f"Mapped node '{node.label}' has no curated outgoing causal relationship."
                )
            matched_nodes.append(
                {
                    "node_id": node.id,
                    "label": node.label,
                    "node_type": node.node_type,
                    "match_method": match["method"],
                    "match_score": match["score"],
                    "provenance_class": provenance,
                    "provenance_label": PROVENANCE_CLASSES[provenance],
                    "mapping_confidence": confidence,
                    "source_document_ids": list(mechanism.get("source_document_ids") or []),
                    "geo_applicability": _geo_applicability(node, analysis),
                    "total_outgoing_edges": total_outgoing,
                    "supported_outgoing_edges": 0,
                    "rejected_outgoing_edges": [],
                    "candidate_relationships_examined": 0,
                    "rejected_during_traversal": 0,
                    "rejection_reasons": {},
                    "rejected_relationship_details": [],
                    "paths_enumerated": 0,
                    "entry_excluded_reason": None,
                    "unresolved_links": unresolved,
                }
            )

        missing_evidence = list(mechanism.get("missing_evidence") or [])
        unresolved_links: list[str] = []
        if not matched_nodes:
            unresolved_links.append(
                "No curated graph node matches this mechanism; it cannot start a bounded traversal."
            )
            for alias in mechanism.get("graph_aliases") or []:
                missing_evidence.append(
                    f"No graph node exists for alias '{alias}'; create or retrieve it before mapping."
                )
        for match in matched_nodes:
            unresolved_links.extend(match["unresolved_links"])

        provenance_classes = [match["provenance_class"] for match in matched_nodes]
        mechanism_class = _best_provenance(provenance_classes)
        confidence = (
            max((match["mapping_confidence"] for match in matched_nodes), default=0.0)
            if matched_nodes
            else float(mechanism.get("mapping_confidence", 0.0))
        )
        serialized.append(
            {
                "id": mechanism.get("id"),
                "label": mechanism.get("label"),
                "source_category": mechanism.get("source_category"),
                "activity_type": mechanism.get("activity_type"),
                "activation": mechanism.get("activation"),
                "action": mechanism.get("action"),
                "action_polarity": ACTION_POLARITY.get(mechanism.get("action", "increase"), 1),
                "provenance_class": mechanism_class,
                "provenance_label": PROVENANCE_CLASSES[mechanism_class],
                "mapping_confidence": round(confidence, 3),
                "interpretation_only": True,
                "source_document_ids": list(mechanism.get("source_document_ids") or []),
                "rationale": mechanism.get("rationale", ""),
                "conditions": list(mechanism.get("conditions") or []),
                "matched_nodes": matched_nodes,
                "rejected_matches": [
                    {
                        "node_id": item["node"].id,
                        "label": item["node"].label,
                        "match_score": item["score"],
                        "reason": "semantic score below 0.60 mapping threshold",
                    }
                    for item in rejected
                ],
                "missing_evidence": list(dict.fromkeys(missing_evidence)),
                "unresolved_links": list(dict.fromkeys(unresolved_links)),
            }
        )

    matched_node_ids = {
        node["node_id"]
        for mechanism in serialized
        for node in mechanism["matched_nodes"]
    }
    summary: dict[str, int] = defaultdict(int)
    for mechanism in serialized:
        summary[mechanism["provenance_class"]] += 1
    summary["mechanisms_total"] = len(serialized)
    summary["mechanisms_with_matched_nodes"] = sum(
        1 for mechanism in serialized if mechanism["matched_nodes"]
    )
    summary["matched_nodes_total"] = len(matched_node_ids)

    original = nodes.get(start_id) if start_id else None
    notes = [
        "Mechanism mappings are interpretations of project activities, not causal relationships. They are labelled with a provenance class and never stored as graph edges.",
        "Pathway discovery may start from a matched mechanism node; the mapping itself is not evidence and cannot raise evidence coverage.",
    ]
    if not serialized:
        notes.append(
            f"No mechanism catalog entry exists for category '{analysis.intervention_type}'. Add a catalog entry rather than guessing a mapping."
        )

    return {
        "catalog_version": catalog.get("version"),
        "original_intervention": {
            "node_id": original.id if original else start_id,
            "label": original.label if original else None,
            "node_type": original.node_type if original else None,
        },
        "mechanisms": serialized,
        "matching_summary": dict(sorted(summary.items())),
        "notes": notes,
    }
