"""Deterministic demo seeding for the ADAPT-X research workspace.

Loads the curated, open-bibliography demo pack and creates five Nepal-focused
assessments covering the required case studies: Middle Hills forest
restoration, Karnali hydropower, Terai flood protection, Kathmandu Valley
drainage and a Himalayan road corridor. Seeding is idempotent: new demo graph
nodes, relationships and assessments are merged on every startup, while user
records and user edits are preserved.
"""
from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import (
    Activity,
    Analysis,
    ComparisonRun,
    Document,
    Node,
    Pathway,
    Relationship,
    ScenarioRun,
)
from .ingestion import ingest_demo_document
from .upd import run_analysis

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEMO_GRAPH_VERSION = 4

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
        "estimated_budget_npr": 180_000_000,
        "implementation_duration_years": 5,
        "target_population": 45_000,
        "latitude": 27.525,
        "longitude": 85.598,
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
        "estimated_budget_npr": 22_000_000_000,
        "implementation_duration_years": 7,
        "target_population": 210_000,
        "latitude": 29.05,
        "longitude": 82.35,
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
        "estimated_budget_npr": 6_500_000_000,
        "implementation_duration_years": 3,
        "target_population": 480_000,
        "latitude": 26.65,
        "longitude": 87.0,
        "assumptions": [
            "The description is a proposal, not a measured intervention; implementation design, scale and management remain unresolved.",
            "Embankment performance depends on maintenance and sediment management, which are not modelled here.",
            "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
        ],
        "summary": "Demo: flood-control infrastructure and transferred downstream risk.",
    },
    {
        "id": "ana_demo_kathmandu_drainage",
        "title": "Urban drainage upgrade — Kathmandu Valley, Nepal",
        "intervention_text": (
            "Upgrade stormwater drainage in the Kathmandu Valley with a mix of engineered channels, "
            "permeable surfaces, rain gardens and a connected blue-green corridor. The objective is to "
            "reduce localized urban flooding and summer heat exposure while limiting downstream peak "
            "loading and protecting water quality in the Bagmati river system."
        ),
        "intervention_type": "urban_drainage",
        "matched_intervention_node_id": "int_urban_drainage",
        "location": "Kathmandu Valley, Bagmati Province, Nepal",
        "country": "Nepal",
        "geo_scope": "Kathmandu Valley",
        "intended_benefits": [
            "Urban flood-risk reduction",
            "Heat exposure reduction",
            "Water-quality improvement",
        ],
        "ecosystems": ["Urban", "River basin / floodplain"],
        "environmental_variables": [
            "Stormwater runoff",
            "Peak discharge",
            "Urban heat",
            "Green space",
            "Urban water quality",
        ],
        "affected_populations": ["Urban residents", "Downstream communities"],
        "time_horizon_years": 20,
        "estimated_budget_npr": 4_800_000_000,
        "implementation_duration_years": 4,
        "target_population": 1_500_000,
        "latitude": 27.7172,
        "longitude": 85.324,
        "assumptions": [
            "The description is a proposal, not a measured intervention; alignment, design standards and land availability remain unresolved.",
            "Hydraulic performance is not modelled; runoff and peak-discharge ranges are demo estimates.",
            "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
        ],
        "summary": "Demo: urban drainage, heat co-benefits and downstream peak loading in Kathmandu.",
    },
    {
        "id": "ana_demo_himalayan_roads",
        "title": "Himalayan road corridor — Karnali Province, Nepal",
        "intervention_text": (
            "Construct an all-weather road corridor across steep Himalayan terrain in Karnali Province "
            "to improve market access for remote settlements. Assess landslide risk, sediment delivery, "
            "habitat fragmentation and the trade-off between accessibility and slope stability over a "
            "twenty-year horizon."
        ),
        "intervention_type": "road_development",
        "matched_intervention_node_id": "int_himalayan_roads",
        "location": "Karnali Province, Himalayan road corridor, Nepal",
        "country": "Nepal",
        "geo_scope": "Himalaya, Nepal",
        "intended_benefits": [
            "Market access",
            "Health and education access",
            "Livelihood benefits",
        ],
        "ecosystems": ["Himalayan watershed", "Forest"],
        "environmental_variables": [
            "Landslide risk",
            "Sediment yield",
            "Habitat fragmentation",
            "Market access",
            "Road connectivity",
        ],
        "affected_populations": ["Remote hill communities", "Downstream communities"],
        "time_horizon_years": 20,
        "estimated_budget_npr": 12_500_000_000,
        "implementation_duration_years": 6,
        "target_population": 320_000,
        "latitude": 29.28,
        "longitude": 82.18,
        "assumptions": [
            "The description is a proposal, not a measured intervention; alignment, construction method and spoil management remain unresolved.",
            "Geotechnical and sediment conditions are not measured locally; road pathway edges are explicitly labelled inferred demo bridges.",
            "Generated pathways are candidate hypotheses and must be reviewed against local data and expert judgement.",
        ],
        "summary": "Demo: Himalayan road access versus landslide and sediment trade-offs.",
    },
]

DEMO_SCENARIOS: dict[str, dict[str, Any]] = {
    "ana_demo_middle_hills_forest": {
        "alternative": "native_restoration",
        "area_ha": 1200,
        "years": 25,
        "iterations": 900,
    },
    "ana_demo_karnali_hydropower": {
        "alternative": "run_of_river",
        "area_ha": 500,
        "years": 20,
        "iterations": 900,
    },
    "ana_demo_terai_flood": {
        "alternative": "embankment_reinforcement",
        "area_ha": 2500,
        "years": 15,
        "iterations": 900,
    },
    "ana_demo_kathmandu_drainage": {
        "alternative": "green_infrastructure",
        "area_ha": 800,
        "years": 20,
        "iterations": 900,
    },
    "ana_demo_himalayan_roads": {
        "alternative": "bioengineering_stabilized",
        "area_ha": 600,
        "years": 20,
        "iterations": 900,
    },
}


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
) -> Relationship:
    document_key = record.get("document_key")
    document_id = document_id_by_key.get(document_key) if document_key else None
    return Relationship(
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
        chunk_id=f"chnk_{document_key}" if document_key and document_id else None,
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
        estimated_budget_npr=record["estimated_budget_npr"],
        implementation_duration_years=record["implementation_duration_years"],
        target_population=record["target_population"],
        latitude=record["latitude"],
        longitude=record["longitude"],
        assumptions=record["assumptions"],
        extraction_mode="deterministic-local",
        extraction_payload={
            "demo": True,
            "seeded": True,
            "graph_version": DEMO_GRAPH_VERSION,
        },
        status="draft",
        summary=record["summary"],
    )


def _backfill_demo_analysis(analysis: Analysis, record: dict[str, Any]) -> bool:
    """Fill demo metadata only where the field is still empty.

    User edits to an existing demo assessment are never overwritten.
    """
    changed = False
    for field in (
        "estimated_budget_npr",
        "implementation_duration_years",
        "target_population",
        "latitude",
        "longitude",
    ):
        if getattr(analysis, field) is None:
            setattr(analysis, field, record[field])
            changed = True
    if not analysis.assumptions:
        analysis.assumptions = record["assumptions"]
        changed = True
    return changed


def _seed_scenario(db: Session, analysis: Analysis) -> bool:
    existing = (
        db.query(func.count(ScenarioRun.id))
        .filter(ScenarioRun.analysis_id == analysis.id)
        .scalar()
        or 0
    )
    if existing:
        return False
    config = DEMO_SCENARIOS.get(analysis.id)
    if config is None:
        return False

    from ..schemas import SimulationOptions
    from .simulation import simulate_scenario

    result = simulate_scenario(
        db,
        analysis,
        SimulationOptions(
            alternative=config["alternative"],
            area_ha=config["area_ha"],
            years=config["years"],
            iterations=config["iterations"],
            seed=42,
        ),
    )
    db.add(
        Activity(
            id=f"act_{uuid.uuid4().hex[:16]}",
            kind="scenario_run",
            title=f"Demo scenario prepared: {result.scenario_label}",
            detail=f"{config['iterations']} draws, {config['years']}-year horizon, seeded for reproducibility.",
            entity_id=analysis.id,
        )
    )
    return True


def seed_demo_data(db: Session, *, force: bool = False) -> dict[str, int]:
    """Seed the workspace. Safe to call on every startup."""
    existing_documents = db.query(func.count(Document.id)).scalar() or 0
    existing_nodes = db.query(func.count(Node.id)).scalar() or 0
    existing_pathways = db.query(func.count(Pathway.id)).scalar() or 0
    fresh = not (existing_documents and existing_nodes) or force

    if force:
        for model in (ComparisonRun, ScenarioRun, Pathway, Analysis, Relationship, Node, Document):
            db.query(model).delete()
        db.commit()

    sources = _load("demo_sources.json")
    nodes = _load("demo_nodes.json")
    relationships = _load("demo_relationships.json")
    document_id_by_key: dict[str, str] = {
        record["key"]: f"doc_{record['key']}" for record in sources
    }

    for source in sources:
        key = source["key"]
        if db.get(Document, f"doc_{key}") is not None:
            continue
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

    # Existing workspaces may predate some documents; never point an edge at
    # a document id that does not exist.
    present_documents = {
        row[0] for row in db.query(Document.id).filter(Document.id.in_(document_id_by_key.values()))
    }
    document_id_by_key = {
        key: document_id
        for key, document_id in document_id_by_key.items()
        if document_id in present_documents
    }

    for node_record in nodes:
        db.merge(_node_from_record(node_record))

    for relationship_record in relationships:
        db.merge(_relationship_from_record(relationship_record, document_id_by_key))

    db.commit()

    created_analyses = 0
    pathway_total = 0
    for analysis_record in DEMO_ANALYSES:
        analysis = db.get(Analysis, analysis_record["id"])
        if analysis is None:
            analysis = db.merge(_create_demo_analysis(analysis_record))
            db.commit()
            created_analyses += 1
            created, _summary = run_analysis(db, analysis)
            pathway_total += created
        else:
            changed = _backfill_demo_analysis(analysis, analysis_record)
            payload = analysis.extraction_payload or {}
            if payload.get("demo") and payload.get("graph_version") != DEMO_GRAPH_VERSION:
                created, _summary = run_analysis(db, analysis)
                pathway_total += created
                analysis.extraction_payload = {
                    **payload,
                    "graph_version": DEMO_GRAPH_VERSION,
                }
                changed = True
            if changed:
                db.add(analysis)

    scenario_total = 0
    for analysis_record in DEMO_ANALYSES:
        analysis = db.get(Analysis, analysis_record["id"])
        if analysis is not None and _seed_scenario(db, analysis):
            scenario_total += 1
    db.commit()

    if fresh or created_analyses:
        db.add(
            Activity(
                id=f"act_{uuid.uuid4().hex[:16]}",
                kind="seed",
                title="ADAPT-X demo research pack loaded",
                detail=(
                    f"{len(sources)} open metadata sources, {len(nodes)} graph nodes, "
                    f"{len(relationships)} relationships, {len(DEMO_ANALYSES)} Nepal assessments."
                ),
                entity_id=None,
            )
        )
        db.commit()

    counts = {
        "seeded": 1 if fresh else 0,
        "documents": db.query(func.count(Document.id)).scalar() or 0,
        "nodes": db.query(func.count(Node.id)).scalar() or 0,
        "relationships": db.query(func.count(Relationship.id)).scalar() or 0,
        "pathways": db.query(func.count(Pathway.id)).scalar() or 0,
        "analyses": db.query(func.count(Analysis.id)).scalar() or 0,
        "scenarios": db.query(func.count(ScenarioRun.id)).scalar() or 0,
        "new_analyses": created_analyses,
        "new_pathways": pathway_total,
        "new_scenarios": scenario_total,
    }
    logger.info(
        "ADAPT-X demo workspace ready (%s documents, %s nodes, %s pathways, %s analyses).",
        counts["documents"],
        counts["nodes"],
        counts["pathways"],
        counts["analyses"],
    )
    return counts
