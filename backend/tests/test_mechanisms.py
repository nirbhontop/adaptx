"""Intervention decomposition and mechanism-mapping invariants.

The mapping layer is an interpretation of project activities. These tests pin
the two hard boundaries: mappings never become graph edges, and every pathway
carries its entry mapping provenance.
"""
from __future__ import annotations

from app.models import Analysis, Node, Relationship
from app.schemas import AnalysisExtractRequest
from app.services import mechanisms
from app.services.extraction import extract_analysis_draft
from app.services.upd import run_analysis

PARSA_TEXT = (
    "Restore 700 acres of industrially polluted land across Parsa and Bara "
    "districts in Nepal. The project will remove contaminated soil, treat "
    "heavy-metal and chemical residues, re-establish native vegetation and "
    "monitor groundwater. Supporting works include drainage improvement and "
    "wastewater management to control site runoff. The primary objective is "
    "land and soil remediation and long-term ecological recovery for "
    "surrounding communities."
)

WASTEWATER_TEXT = (
    "Construct a wastewater treatment plant and sewage treatment works for "
    "Birgunj to reduce pollutant loads entering the river."
)

PROVENANCE_CLASSES = {
    "direct_source",
    "established_mechanism",
    "inferred_requires_verification",
    "hypothesis_requires_research",
}

SUPPORTED_CLASSIFICATIONS = {
    "directly_supported",
    "indirectly_supported",
    "partially_supported",
}


def _create_and_run(client, text: str) -> tuple[dict, dict]:
    draft = extract_analysis_draft(AnalysisExtractRequest(intervention_text=text))
    payload = draft.model_dump()
    payload["intervention_text"] = text
    created = client.post("/api/analyses", json=payload)
    assert created.status_code == 201, created.text
    analysis_id = created.json()["id"]
    run = client.post(f"/api/analyses/{analysis_id}/run")
    assert run.status_code == 200, run.text
    return created.json(), run.json()


def _decomposition(run_body: dict) -> dict:
    return run_body["analysis"]["pathway_diagnostics"]["intervention_decomposition"]


def _mechanism_ids(decomposition: dict) -> set[str]:
    return {item["id"] for item in decomposition["mechanisms"]}


def _matched_node_ids(decomposition: dict) -> set[str]:
    return {
        node["node_id"]
        for item in decomposition["mechanisms"]
        for node in item["matched_nodes"]
    }


def test_land_restoration_maps_activities_to_existing_graph_nodes(client):
    _, run_body = _create_and_run(client, PARSA_TEXT)
    decomposition = _decomposition(run_body)
    matched = _matched_node_ids(decomposition)

    assert "mech_spoil_disposal" in matched
    assert "int_native_restoration" in matched
    assert "var_habitat_quality" in matched
    assert decomposition["matching_summary"]["matched_nodes_total"] == len(matched)
    assert decomposition["matching_summary"]["mechanisms_with_matched_nodes"] >= 1

    for item in decomposition["mechanisms"]:
        assert item["interpretation_only"] is True
        assert item["provenance_class"] in PROVENANCE_CLASSES
        assert item["provenance_label"]
        assert 0.0 < item["mapping_confidence"] <= 1.0
        for node in item["matched_nodes"]:
            assert node["match_method"] in {
                "curated_graph_node",
                "explicit_alias",
                "semantic_alias",
            }
            assert node["mapping_confidence"] <= node["match_score"] + 1e-9
            assert node["provenance_class"] in PROVENANCE_CLASSES
            assert isinstance(node.get("rejected_relationship_details"), list)
            assert "entry_excluded_reason" in node


def test_different_interventions_produce_different_mappings(client):
    land_body, land_run = _create_and_run(client, PARSA_TEXT)
    wastewater_body, wastewater_run = _create_and_run(client, WASTEWATER_TEXT)

    land_decomposition = _decomposition(land_run)
    wastewater_decomposition = _decomposition(wastewater_run)

    assert land_decomposition["original_intervention"]["node_id"] == "int_land_restoration"
    assert (
        wastewater_decomposition["original_intervention"]["node_id"]
        == "int_wastewater_treatment"
    )
    assert land_body["intervention_type"] == "land_restoration"
    assert wastewater_body["intervention_type"] == "wastewater_treatment"

    land_mechs = _mechanism_ids(land_decomposition)
    wastewater_mechs = _mechanism_ids(wastewater_decomposition)
    assert land_mechs != wastewater_mechs
    assert "excavation_and_safe_disposal" in land_mechs
    assert "treatment_process" not in land_mechs
    assert "treatment_process" in wastewater_mechs
    assert "excavation_and_safe_disposal" not in wastewater_mechs

    land_nodes = _matched_node_ids(land_decomposition)
    wastewater_nodes = _matched_node_ids(wastewater_decomposition)
    assert land_nodes != wastewater_nodes
    assert "int_native_restoration" in land_nodes
    assert "int_wastewater_treatment" in wastewater_nodes


def test_mapping_never_creates_or_upgrades_relationships(client, db_session):
    before_ids = {row[0] for row in db_session.query(Relationship.id).all()}
    count_before = len(before_ids)
    assert count_before > 0

    created_body, run_body = _create_and_run(client, PARSA_TEXT)
    analysis_id = created_body["id"]
    assert run_body["pathways_created"] >= 1

    after_ids = {row[0] for row in db_session.query(Relationship.id).all()}
    assert after_ids == before_ids

    pathways = client.get(f"/api/analyses/{analysis_id}/pathways").json()
    assert pathways
    for pathway in pathways:
        assert set(pathway["edge_ids"]).issubset(before_ids)
        assert {edge["id"] for edge in pathway["edges"]} == set(pathway["edge_ids"])
        for edge in pathway["edges"]:
            assert edge["evidence_class"]
            assert edge["source"] in {
                node["id"] for node in pathway["node_sequence"]
            }

    rerun = client.post(f"/api/analyses/{analysis_id}/run")
    assert rerun.status_code == 200, rerun.text
    rerun_ids = {row[0] for row in db_session.query(Relationship.id).all()}
    assert rerun_ids == before_ids


def test_every_pathway_has_traceable_entry_mapping_and_edge_chain(client):
    created_body, run_body = _create_and_run(client, PARSA_TEXT)
    decomposition = _decomposition(run_body)
    mapped_nodes = _matched_node_ids(decomposition)
    analysis_id = created_body["id"]

    pathways = client.get(f"/api/analyses/{analysis_id}/pathways").json()
    assert pathways
    for pathway in pathways:
        entry = pathway["explanation"]["entry_mapping"]
        assert entry["is_interpretation"] is True
        assert entry["original_intervention_node_id"] == "int_land_restoration"
        assert entry["original_intervention_label"] == "Land restoration"
        assert entry["mechanism_id"]
        assert entry["mechanism_label"]
        assert entry["mapping_class"] in PROVENANCE_CLASSES
        assert entry["mapping_label"]
        assert entry["matched_node_id"] in mapped_nodes
        assert entry["geo_applicability"]["relevance"] in {
            "direct",
            "regional",
            "global",
            "other_region",
        }
        assert entry["bridge_polarity"] in {-1, 1}
        assert entry["bridge_direction"] in {"increase", "decrease", "transform", "neutral"}

        assert pathway["name"].startswith("Land restoration →")
        assert pathway["node_sequence"][0]["id"] == entry["matched_node_id"]
        assert pathway["explanation"]["entry_mapping_class"] == entry["mapping_class"]

        sequence_ids = [node["id"] for node in pathway["node_sequence"]]
        assert len(sequence_ids) == len(pathway["edges"]) + 1
        for index, edge in enumerate(pathway["edges"]):
            assert edge["source"] == sequence_ids[index]
            assert edge["target"] == sequence_ids[index + 1]
            assert edge["id"] in pathway["edge_ids"]
        assert len(pathway["edge_ids"]) == len(pathway["edges"])
        assert pathway["explanation"]["classification_reason"]

        if entry["mapping_class"] in {
            "inferred_requires_verification",
            "hypothesis_requires_research",
        }:
            assert pathway["classification"] not in SUPPORTED_CLASSIFICATIONS


def test_disconnected_intervention_reports_mapping_evidence_gap(
    client, db_session, monkeypatch
):
    catalog = {
        "version": 1,
        "categories": {
            "test_disconnected_category": {
                "label": "Disconnected test category",
                "mechanisms": [
                    {
                        "id": "disconnected_test_mechanism",
                        "label": "Disconnected test mechanism",
                        "activity_type": "test",
                        "action": "increase",
                        "baseline": True,
                        "keywords": ["disconnected test mechanism"],
                        "aliases": [],
                        "graph_node_ids": ["var_soil_infiltration"],
                        "graph_aliases": [],
                        "mapping_class": "inferred_requires_verification",
                        "mapping_confidence": 0.5,
                        "rationale": "Test-only mapping onto a disconnected node.",
                        "conditions": ["test condition"],
                        "missing_evidence": [
                            "A curated outgoing relationship from the mapped node."
                        ],
                    }
                ],
            }
        },
    }
    monkeypatch.setattr(mechanisms, "load_catalog", lambda: catalog)

    analysis = Analysis(
        id="ana_test_disconnected_gap",
        title="Disconnected mapping regression",
        intervention_text="Test-only disconnected intervention.",
        intervention_type="test_disconnected_category",
        matched_intervention_node_id="int_land_restoration",
        location="Nepal",
        country="Nepal",
        geo_scope="Nepal",
        intended_benefits=[],
        extraction_payload={
            "classification_confirmed": True,
            "classification_requires_review": False,
        },
    )
    db_session.add(analysis)
    db_session.commit()
    try:
        created, _ = run_analysis(db_session, analysis)
        assert created == 0

        diagnostics = analysis.extraction_payload["pathway_diagnostics"]
        decomposition = diagnostics["intervention_decomposition"]
        assert [item["id"] for item in decomposition["mechanisms"]] == [
            "disconnected_test_mechanism"
        ]
        matched = decomposition["mechanisms"][0]["matched_nodes"]
        assert [node["node_id"] for node in matched] == ["var_soil_infiltration"]
        assert matched[0]["total_outgoing_edges"] == 0
        assert matched[0]["supported_outgoing_edges"] == 0
        assert matched[0]["unresolved_links"]

        why = diagnostics["outcome"]["why_no_pathway"]
        assert why["code"] == "no_outgoing_causal_relationships_from_mapped_mechanisms"
        assert "interpretation, not an edge" in why["message"]
        assert diagnostics["outcome"]["mechanism_mapping_summary"]["matched_nodes_total"] == 1
        needs = " ".join(diagnostics["outcome"]["research_needs"])
        assert "Disconnected test mechanism" in needs
        assert "disconnected" in needs

        pathways = db_session.query(Relationship).count()
        assert pathways > 0  # graph evidence untouched
        assert analysis.status == "analyzed"
    finally:
        db_session.delete(analysis)
        db_session.commit()


def test_catalog_covers_every_supported_intervention_category():
    from app.services.extraction import supported_intervention_types

    catalog = mechanisms.load_catalog()
    categories = catalog["categories"]
    assert set(categories) == set(supported_intervention_types())
    for category, entry in categories.items():
        items = entry.get("mechanisms") or []
        assert items, f"{category} has no mechanisms"
        ids = [item.get("id") for item in items]
        assert len(ids) == len(set(ids)), f"{category} has duplicate mechanism ids"
        for item in items:
            assert item.get("label")
            assert item.get("mapping_class") in PROVENANCE_CLASSES
            assert 0.0 < float(item.get("mapping_confidence", 0)) <= 1.0


def test_catalog_nodes_referenced_by_land_restoration_exist(db_session):
    node_ids = {
        "mech_spoil_disposal",
        "int_soil_remediation",
        "var_soil_organic_carbon",
        "int_wastewater_treatment",
        "var_water_quality",
        "var_drainage_capacity",
        "var_soil_infiltration",
        "int_native_restoration",
        "var_erosion_control",
        "var_biodiversity",
        "var_habitat_quality",
    }
    found = {
        row[0] for row in db_session.query(Node.id).filter(Node.id.in_(node_ids)).all()
    }
    assert found == node_ids
