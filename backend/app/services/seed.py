"""Deterministic demo seeding for the local research workspace.

Loads the curated, real-bibliography demo pack: 31 source records, 93 graph
nodes and 79 relationships (15 explicitly inferred). Then creates three
Nepal-focused analyses and runs pathway discovery so the app opens with
inspectable, reproducible content.
"""
from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Activity, Analysis, Document, Node, Pathway, Relationship
from .ingestion import ingest_demo_document
from .upd import run_analysis

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

DEMO_ANALYSES: list[dict[str, Any]] = [
    {
        "id": "ana_demo_middle_hills_forest",
        "title": "Native forest restoration — Kavre Middle Hills, Nepal",
        "intervention_text": (
            "Restore degraded Middle Hills community forest in Kavre District with native broadleaf "
            "species to sequester carbon, improve dry-season water availability and reduce landslide "
            "risk for downstream farming households. The proposal assumes community forest user "
            "groups manage the plantation and that rainfall remains within the historical range."
        ),
        "intervention_type": "afforestation_reforestation",
        "matched_intervention_node_id": "int_afforestation",
        "location": "Kavre District, Middle Hills, Nepal",
        "country": "Nepal",
        "geo_scope": "Nepal Middle Hills",
        "intended_benefits": [
            "Carbon storage / sequestration",
            "Water security",
            "Flood-risk reduction",
        ],
        "ecosystems": ["Himalayan watershed", "Forest"],
        "environmental_variables": [
            "Evapotranspiration",
            "Annual water yield",
            "Carbon storage",
            "Groundwater recharge",
            "Soil salinity",
        ],
        "affected_populations": ["Downstream farming households", "Downstream communities"],
        "time_horizon_years": 25,
        "assumptions": [
            "The description is a proposal, not a measured intervention; implementation design, scale and management remain unresolved.",
            "Evidence from other regions is treated as a candidate mechanism, not as automatic proof of transferability to this location.",
            "No local hydrological, ecological or socio-economic measurements are supplied by this step.",
            "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
        ],
        "summary": "Flagship demo: contested forest-water trade-off in the Nepal Middle Hills.",
    },
    {
        "id": "ana_demo_karnali_hydropower",
        "title": "Run-of-river hydropower — Karnali Basin, Nepal",
        "intervention_text": (
            "Develop a run-of-river hydropower cascade in the Karnali Basin to supply low-carbon "
            "electricity and revenue. Consider sediment transport, river connectivity, reservoir "
            "methane emissions and downstream water availability over a twenty-year horizon."
        ),
        "intervention_type": "hydropower",
        "matched_intervention_node_id": "int_hydropower",
        "location": "Karnali Basin, Nepal",
        "country": "Nepal",
        "geo_scope": "Karnali Basin, Nepal",
        "intended_benefits": ["Low-carbon energy", "Livelihood benefits"],
        "ecosystems": ["Himalayan watershed", "River"],
        "environmental_variables": [
            "Sediment transport",
            "River connectivity",
            "Reservoir methane emissions",
            "Water availability",
        ],
        "affected_populations": ["Downstream communities", "Fishing communities"],
        "time_horizon_years": 20,
        "assumptions": [
            "The description is a proposal, not a measured intervention; implementation design, scale and management remain unresolved.",
            "Sediment and flow regimes are not measured locally in this demo dataset.",
            "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
        ],
        "summary": "Demo: hydropower cascade and downstream river-system consequences.",
    },
    {
        "id": "ana_demo_terai_flood",
        "title": "Flood embankment reinforcement — Terai floodplain, Nepal",
        "intervention_text": (
            "Reinforce and extend embankments along a flood-prone Terai river reach to protect "
            "floodplain residents and farmland. Assess downstream flood risk, floodplain connectivity "
            "and floodplain habitat consequences over a fifteen-year horizon."
        ),
        "intervention_type": "flood_protection",
        "matched_intervention_node_id": "int_flood_embankment",
        "location": "Terai floodplain, Nepal",
        "country": "Nepal",
        "geo_scope": "Terai, Nepal",
        "intended_benefits": ["Flood-risk reduction", "Food and livelihood security"],
        "ecosystems": ["River basin / floodplain", "River"],
        "environmental_variables": [
            "Downstream flood risk",
            "Floodplain connectivity",
            "Floodplain habitat",
        ],
        "affected_populations": ["Downstream communities", "Floodplain residents"],
        "time_horizon_years": 15,
        "assumptions": [
            "The description is a proposal, not a measured intervention; implementation design, scale and management remain unresolved.",
            "Embankment performance depends on maintenance and sediment management, which are not modelled here.",
            "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
        ],
        "summary": "Demo: flood-control infrastructure and transferred downstream risk.",
    },
]


def _load(name: str) -> list[dict[str, Any]]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _node_from_record(record: dict[str, Any]) -> Node:
    return Node(
        id=record["id"],
        label=record["label"],
        node_type=record["node_type"],
        description=record.get("description", ""),
        aliases=record.get("aliases", []),
        geo_scope=record.get("geo_scope", "global"),
        is_adverse=bool(record.get("is_adverse", False)),
        node_metadata=record.get("node_metadata", {}),
    )


def _relationship_from_record(
    record: dict[str, Any], document_id_by_key: dict[str, str]
) -> tuple[Relationship, str | None]:
    document_key = record.get("document_key")
    document_id = document_id_by_key.get(document_key) if document_key else None
    relationship = Relationship(
        id=record["id"],
        source_node_id=record["source_node_id"],
        target_node_id=record["target_node_id"],
        relation_type=record["relation_type"],
        polarity=record.get("polarity", 1),
        description=record.get("description", ""),
        evidence_class=record.get("evidence_class", "association"),
        evidence_strength=record.get("evidence_strength", "limited"),
        confidence=float(record.get("confidence", 0.5)),
        document_id=document_id,
        chunk_id=f"chnk_{document_key}" if document_key else None,
        page_ref=record.get("page_ref"),
        excerpt=record.get("excerpt", ""),
        conditions=record.get("conditions", []),
        geo_scope=record.get("geo_scope", "global"),
        temporal_scope=record.get("temporal_scope", "unspecified"),
        time_lag_years=record.get("time_lag_years"),
        contradicting_evidence=record.get("contradicting_evidence", []),
        is_inferred=bool(record.get("is_inferred", False)),
        is_demo=True,
        relationship_metadata=record.get("relationship_metadata", {}),
    )
    return relationship, document_key


def _create_demo_analysis(record: dict[str, Any]) -> Analysis:
    return Analysis(
        id=record["id"],
        title=record["title"],
        intervention_text=record["intervention_text"],
        intervention_type=record["intervention_type"],
        matched_intervention_node_id=record["matched_intervention_node_id"],
        location=record["location"],
        country=record["country"],
        geo_scope=record["geo_scope"],
        intended_benefits=record["intended_benefits"],
        ecosystems=record["ecosystems"],
        environmental_variables=record["environmental_variables"],
        affected_populations=record["affected_populations"],
        time_horizon_years=record["time_horizon_years"],
        assumptions=record["assumptions"],
        extraction_mode="deterministic-local",
        extraction_payload={"demo": True, "seeded": True},
        status="draft",
        summary=record["summary"],
    )


def seed_demo_data(db: Session, *, force: bool = False) -> dict[str, int]:
    """Seed the workspace once. Safe to call on every startup."""
    existing_documents = db.query(func.count(Document.id)).scalar() or 0
    existing_nodes = db.query(func.count(Node.id)).scalar() or 0
    existing_pathways = db.query(func.count(Pathway.id)).scalar() or 0

    if existing_documents and existing_nodes and not force:
        logger.info(
            "Demo workspace already present (%s documents, %s nodes, %s pathways); skipping seed.",
            existing_documents,
            existing_nodes,
            existing_pathways,
        )
        return {
            "seeded": 0,
            "documents": existing_documents,
            "nodes": existing_nodes,
            "relationships": db.query(func.count(Relationship.id)).scalar() or 0,
            "pathways": existing_pathways,
        }

    if force:
        for model in (Pathway, Analysis, Relationship, Node, Document):
            db.query(model).delete()
        db.commit()

    sources = _load("demo_sources.json")
    nodes = _load("demo_nodes.json")
    relationships = _load("demo_relationships.json")

    document_id_by_key: dict[str, str] = {}
    for source in sources:
        key = source["key"]
        try:
            document = ingest_demo_document(
                db,
                key=key,
                title=source["title"],
                authors=source.get("authors", []),
                year=source.get("year"),
                venue=source.get("venue"),
                doi=source.get("doi"),
                url=source.get("url"),
                abstract=source.get("abstract", ""),
                source_type=source.get("source_type", "journal_article"),
                access_url=source.get("access_url"),
                metadata_provenance=source.get(
                    "metadata_provenance", "OpenAlex/Crossref metadata record"
                ),
            )
            document.license = source.get("license")
            document_id_by_key[key] = document.id
        except Exception as exc:  # keep seeding even if one record is malformed
            logger.exception("Failed to seed source %s: %s", key, exc)
            db.rollback()

    for node_record in nodes:
        db.merge(_node_from_record(node_record))

    for relationship_record in relationships:
        relationship, _ = _relationship_from_record(relationship_record, document_id_by_key)
        db.merge(relationship)

    db.commit()

    pathway_total = 0
    for analysis_record in DEMO_ANALYSES:
        analysis = db.merge(_create_demo_analysis(analysis_record))
        db.commit()
        created, _summary = run_analysis(db, analysis)
        pathway_total += created

    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="seed",
            title="Demo research pack loaded",
            detail=(
                f"{len(sources)} verified metadata sources, {len(nodes)} graph nodes, "
                f"{len(relationships)} relationships, {len(DEMO_ANALYSES)} analyses."
            ),
            entity_id=None,
        )
    )
    db.commit()

    counts = {
        "seeded": 1,
        "documents": db.query(func.count(Document.id)).scalar() or 0,
        "nodes": db.query(func.count(Node.id)).scalar() or 0,
        "relationships": db.query(func.count(Relationship.id)).scalar() or 0,
        "pathways": db.query(func.count(Pathway.id)).scalar() or 0,
    }
    logger.info("Seeded PARADOX demo workspace: %s", counts)
    return counts
