"""Primary-objective intervention classification regression tests.

The Parsa–Bara case is the anchor: a 700-acre industrially polluted land
restoration project that also mentions drainage and wastewater management must
remain land/soil remediation, never urban drainage.
"""
from __future__ import annotations

import pytest

from app.models import Analysis
from app.schemas import AnalysisExtractRequest, SimulationOptions
from app.services.extraction import (
    canonical_intervention_type,
    canonical_node_for_intervention,
    classify_intervention,
    extract_analysis_draft,
)
from app.services.simulation import (
    UnsupportedCategoryError,
    category_for_analysis,
    simulate_scenario,
)

PARSA_TEXT = (
    "Restore 700 acres of industrially polluted land across Parsa and Bara "
    "districts in Nepal. The project will remove contaminated soil, treat "
    "heavy-metal and chemical residues, re-establish native vegetation and "
    "monitor groundwater. Supporting works include drainage improvement and "
    "wastewater management to control site runoff. The primary objective is "
    "land and soil remediation and long-term ecological recovery for "
    "surrounding communities."
)


def test_parsa_bara_700_acres_is_land_restoration():
    classification = classify_intervention(PARSA_TEXT)
    assert classification.rule is not None
    assert classification.rule["intervention_type"] == "land_restoration"
    assert classification.rule["node_id"] == "int_land_restoration"
    assert classification.confidence >= 0.8
    assert classification.requires_manual_review is False
    # Drainage and wastewater are recorded, but never promoted to the category.
    joined = " ".join(classification.supporting_activities).lower()
    assert "drainage" in joined or "wastewater" in joined


def test_parsa_draft_preserves_description_and_metadata():
    request = AnalysisExtractRequest(intervention_text=PARSA_TEXT)
    draft = extract_analysis_draft(request)
    assert draft.intervention_type == "land_restoration"
    assert draft.matched_intervention_node_id == "int_land_restoration"
    assert draft.location == "Parsa–Bara, Nepal"
    assert draft.classification_confidence >= 0.8
    assert draft.classification_requires_review is False
    assert draft.classification_confirmed is True
    assert draft.supporting_activities
    assert "land" in draft.title.lower()


def test_drainage_mention_inside_restoration_stays_restoration():
    text = (
        "Rehabilitate degraded land in Chitwan by removing contaminated soil "
        "and replanting native vegetation. Drainage improvement and wastewater "
        "management are supporting works for site runoff control."
    )
    classification = classify_intervention(text)
    assert classification.rule is not None
    assert classification.rule["intervention_type"] == "land_restoration"
    assert classification.rule["intervention_type"] != "urban_drainage"


def test_plain_drainage_outside_urban_context_is_not_urban_drainage():
    text = (
        "Install drainage channels and wastewater management around the "
        "industrial restoration site."
    )
    classification = classify_intervention(text)
    assert classification.rule is None or (
        classification.rule["intervention_type"] != "urban_drainage"
    )


def test_true_urban_drainage_still_classifies_as_urban_drainage():
    text = (
        "Upgrade urban drainage across Kathmandu Valley with stormwater "
        "channels, sewers and rain gardens to reduce waterlogging."
    )
    classification = classify_intervention(text)
    assert classification.rule is not None
    assert classification.rule["intervention_type"] == "urban_drainage"
    assert classification.requires_manual_review is False


def test_ambiguous_competing_primary_objectives_require_review():
    text = "Improve urban drainage and restore degraded land in Birgunj."
    classification = classify_intervention(text)
    assert classification.rule is not None
    assert classification.requires_manual_review is True
    assert classification.ambiguity_flags
    labels = [item["intervention_type"] for item in classification.alternatives]
    assert "urban_drainage" in labels


def test_explicit_user_category_is_never_silently_replaced():
    text = "Upgrade urban drainage in Kathmandu with stormwater channels."
    classification = classify_intervention(text, explicit_type="land_restoration")
    assert classification.rule is not None
    assert classification.rule["intervention_type"] == "land_restoration"
    assert classification.manual_override is True
    assert classification.confidence == 1.0
    assert classification.requires_manual_review is False


def test_unsupported_explicit_category_is_flagged_not_substituted():
    classification = classify_intervention(PARSA_TEXT, explicit_type="astrology")
    assert classification.rule is not None
    assert classification.rule["intervention_type"] == "land_restoration"
    assert classification.requires_manual_review is True
    assert any("not supported" in flag for flag in classification.ambiguity_flags)


def test_wastewater_treatment_category():
    text = (
        "Construct a wastewater treatment plant and sewage treatment works for "
        "Birgunj to reduce pollutant loads entering the river."
    )
    classification = classify_intervention(text)
    assert classification.rule is not None
    assert classification.rule["intervention_type"] == "wastewater_treatment"


def test_aliases_and_canonical_nodes():
    assert canonical_intervention_type("forest_restoration") == "afforestation_reforestation"
    assert canonical_intervention_type("Land Restoration") == "land_restoration"
    assert canonical_node_for_intervention("soil_remediation") == "int_soil_remediation"
    assert canonical_intervention_type("not-a-category") is None


def test_explicit_unclassified_state_blocks_simulation(client):
    draft = extract_analysis_draft(AnalysisExtractRequest(intervention_text=PARSA_TEXT))
    created = client.post(
        "/api/analyses",
        json=_create_payload(
            draft,
            intervention_type="unclassified",
            classification_requires_review=True,
        ),
    )
    assert created.status_code == 201, created.text
    assert created.json()["intervention_type"] == "unclassified"
    assert created.json()["matched_intervention_node_id"] is None
    assert created.json()["classification_requires_review"] is True
    analysis_id = created.json()["id"]

    blocked = client.get(f"/api/analyses/{analysis_id}/alternatives")
    assert blocked.status_code == 409, blocked.text

    patch = client.patch(
        f"/api/analyses/{analysis_id}", json={"intervention_type": "unclassified"}
    )
    assert patch.status_code == 200, patch.text
    assert patch.json()["intervention_type"] == "unclassified"

    confirm = client.patch(
        f"/api/analyses/{analysis_id}", json={"classification_confirmed": True}
    )
    assert confirm.status_code == 422, confirm.text


def test_parsa_run_decomposes_land_restoration_and_reports_mapping(client):
    draft = extract_analysis_draft(AnalysisExtractRequest(intervention_text=PARSA_TEXT))
    created = client.post("/api/analyses", json=_create_payload(draft))
    assert created.status_code == 201, created.text
    analysis_id = created.json()["id"]

    run = client.post(f"/api/analyses/{analysis_id}/run")
    assert run.status_code == 200, run.text
    body = run.json()
    assert body["pathways_created"] >= 1
    diagnostics = body["analysis"]["pathway_diagnostics"]

    assert diagnostics["classification"]["relevant_start_nodes_count"] >= 1
    assert "land_restoration" in diagnostics["classification"]["compatible_category_terms"]
    assert diagnostics["starting_node"]["id"] == "int_land_restoration"
    assert diagnostics["graph"]["causal_relationships_retained"] > 0
    assert diagnostics["graph_related_nodes"]["count"] > 0

    decomposition = diagnostics["intervention_decomposition"]
    assert decomposition["original_intervention"]["node_id"] == "int_land_restoration"
    mechanisms = {item["id"]: item for item in decomposition["mechanisms"]}
    expected = {
        "contaminated_soil_assessment",
        "excavation_and_safe_disposal",
        "soil_bioremediation",
        "phytoremediation",
        "wastewater_treatment",
        "drainage_improvement",
        "native_vegetation_restoration",
        "habitat_recovery",
    }
    assert expected.issubset(mechanisms)
    assert all(item["interpretation_only"] for item in decomposition["mechanisms"])
    assert set(decomposition["matching_summary"]) >= {
        "mechanisms_total",
        "mechanisms_with_matched_nodes",
        "matched_nodes_total",
    }

    disposal = mechanisms["excavation_and_safe_disposal"]
    assert disposal["provenance_class"] == "inferred_requires_verification"
    assert any(
        node["node_id"] == "mech_spoil_disposal"
        for node in disposal["matched_nodes"]
    )
    bioremediation = mechanisms["soil_bioremediation"]
    assert bioremediation["provenance_class"] == "established_mechanism"
    assert bioremediation["matched_nodes"]
    phytoremediation = mechanisms["phytoremediation"]
    assert phytoremediation["matched_nodes"] == []
    assert phytoremediation["missing_evidence"]
    assessment = mechanisms["contaminated_soil_assessment"]
    assert assessment["action"] == "neutral"
    for node in assessment["matched_nodes"]:
        assert node["entry_excluded_reason"]
        assert node["paths_enumerated"] == 0

    starts = diagnostics["traversal"]["starts"]
    assert starts[0]["start_node_id"] == "int_land_restoration"
    assert starts[0]["kind"] == "original_intervention"
    assert any(start["kind"] == "mapped_mechanism" for start in starts)
    assert not any(
        start["mechanism_id"] == "contaminated_soil_assessment" for start in starts
    )
    assert diagnostics["traversal"]["candidate_relationships_examined"] > 0
    assert diagnostics["outcome"]["pathways_created"] == body["pathways_created"]
    assert diagnostics["outcome"]["why_no_pathway"] is None
    assert diagnostics["outcome"]["mechanism_mapping_note"]
    assert "0% by definition" in diagnostics["outcome"]["evidence_coverage_note"]

    pathways = client.get(f"/api/analyses/{analysis_id}/pathways")
    assert pathways.status_code == 200
    persisted_pathways = pathways.json()
    assert len(persisted_pathways) == body["pathways_created"]
    for pathway in persisted_pathways:
        entry = pathway["explanation"]["entry_mapping"]
        assert entry["original_intervention_node_id"] == "int_land_restoration"
        assert entry["matched_node_id"] == pathway["node_sequence"][0]["id"]
        assert entry["mapping_class"] in {
            "direct_source",
            "established_mechanism",
            "inferred_requires_verification",
            "hypothesis_requires_research",
        }

    persisted = client.get(f"/api/analyses/{analysis_id}")
    assert persisted.status_code == 200
    stored = persisted.json()["extraction_payload"]["intervention_mechanisms"]
    assert {item["id"] for item in stored["mechanisms"]} == set(mechanisms)


def test_research_queries_cover_new_categories_and_benefits():
    from app.services.research.pipeline import TOPIC_TERMS, _build_queries

    assert "land_restoration" in TOPIC_TERMS
    assert "wastewater_treatment" in TOPIC_TERMS
    queries = _build_queries(
        {
            "intervention_type": "land_restoration",
            "title": "Land restoration — Parsa–Bara, Nepal",
            "intended_benefits": ["soil cleanup", "native vegetation"],
        },
        "Parsa–Bara, Nepal",
    )
    assert queries
    lowered = " ".join(queries).lower()
    assert "land restoration" in lowered or "soil remediation" in lowered
    assert any("Parsa–Bara" in query for query in queries)


def _create_payload(draft, **overrides):
    payload = draft.model_dump()
    payload["intervention_text"] = PARSA_TEXT
    payload.update(overrides)
    return payload


def test_api_creates_parsa_analysis_with_land_category(client):
    draft = extract_analysis_draft(AnalysisExtractRequest(intervention_text=PARSA_TEXT))
    response = client.post("/api/analyses", json=_create_payload(draft))
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["intervention_type"] == "land_restoration"
    assert body["matched_intervention_node_id"] == "int_land_restoration"
    assert body["classification_confidence"] >= 0.8
    assert body["classification_requires_review"] is False
    assert body["intervention_text"].startswith("Restore 700 acres")
    assert "restoration" in body["extraction_payload"]["classification"]["intervention_type"]


def test_unconfirmed_ambiguous_analysis_blocks_pathway_discovery(client):
    draft = extract_analysis_draft(
        AnalysisExtractRequest(
            intervention_text="Improve urban drainage and restore degraded land in Birgunj."
        )
    )
    assert draft.classification_requires_review is True
    response = client.post("/api/analyses", json=_create_payload(draft))
    assert response.status_code == 201, response.text
    analysis_id = response.json()["id"]

    run = client.post(f"/api/analyses/{analysis_id}/run")
    assert run.status_code == 200, run.text
    assert run.json()["pathways_created"] == 0
    assert "confirmation" in run.json()["message"].lower()
    assert run.json()["analysis"]["status"] == "needs_review"

    confirmed = client.patch(
        f"/api/analyses/{analysis_id}", json={"classification_confirmed": True}
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["classification_requires_review"] is False

    rerun = client.post(f"/api/analyses/{analysis_id}/run")
    assert rerun.status_code == 200, rerun.text
    assert rerun.json()["analysis"]["status"] in {"analyzed", "unmatched"}


def test_manual_category_correction_clears_stale_pathways(client):
    draft = extract_analysis_draft(AnalysisExtractRequest(intervention_text=PARSA_TEXT))
    created = client.post("/api/analyses", json=_create_payload(draft))
    analysis_id = created.json()["id"]
    before = client.post(f"/api/analyses/{analysis_id}/run")
    assert before.status_code == 200

    patched = client.patch(
        f"/api/analyses/{analysis_id}",
        json={"intervention_type": "wastewater_treatment"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["intervention_type"] == "wastewater_treatment"
    assert body["matched_intervention_node_id"] == "int_wastewater_treatment"
    assert body["pathway_count"] == 0
    assert body["status"] == "draft"
    assert body["extraction_payload"]["classification_manual_override"] is True

    invalid = client.patch(
        f"/api/analyses/{analysis_id}", json={"intervention_type": "astrology"}
    )
    assert invalid.status_code == 422


def test_restoration_simulation_family_runs_and_unclassified_is_blocked(
    client, db_session
):
    draft = extract_analysis_draft(AnalysisExtractRequest(intervention_text=PARSA_TEXT))
    created = client.post("/api/analyses", json=_create_payload(draft))
    analysis_id = created.json()["id"]

    scenario = client.post(
        f"/api/analyses/{analysis_id}/simulate",
        json={"alternative": "phytoremediation_cover", "iterations": 200, "seed": 3},
    )
    assert scenario.status_code == 200, scenario.text
    assert len(scenario.json()["indicators"]) == 6
    assert any(
        indicator["key"] == "contaminant_load_reduction_pct"
        for indicator in scenario.json()["indicators"]
    )

    analysis = db_session.get(Analysis, analysis_id)
    assert analysis is not None
    assert category_for_analysis(analysis) == "restoration"

    analysis.intervention_type = "unclassified"
    db_session.commit()
    with pytest.raises(UnsupportedCategoryError):
        simulate_scenario(
            db_session, analysis, SimulationOptions(alternative="restoration_native")
        )

    blocked = client.post(
        f"/api/analyses/{analysis_id}/simulate",
        json={"alternative": "restoration_native", "iterations": 200, "seed": 1},
    )
    assert blocked.status_code == 409, blocked.text
