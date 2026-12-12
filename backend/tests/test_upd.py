"""UPD classification and explainability invariants on the seed workspace."""
from __future__ import annotations

from app.models import Pathway


def test_demo_analyses_have_pathways(client):
    response = client.get("/api/analyses")
    assert response.status_code == 200
    analyses = [
        analysis
        for analysis in response.json()["items"]
        if analysis["id"].startswith("ana_demo_")
    ]
    assert len(analyses) >= 3
    for analysis in analyses:
        pathways = client.get(f"/api/analyses/{analysis['id']}/pathways").json()
        assert pathways, f"expected seeded pathways for {analysis['id']}"


def test_pathway_factors_and_bounds(client, demo_analysis_id):
    pathways = client.get(f"/api/analyses/{demo_analysis_id}/pathways").json()
    required = {
        "evidence_quality",
        "relationship_confidence",
        "mechanistic_plausibility",
        "spatial_compatibility",
        "temporal_compatibility",
        "contradiction_adjustment",
        "unsupported_edge_penalty",
        "composite_index",
    }
    for pathway in pathways:
        assert 0 <= pathway["score"] <= 100
        assert required.issubset(set(pathway["factor_scores"]))
        assert pathway["explanation"]["score_is_not_probability"] is True
        assert pathway["explanation"]["classification_reason"]
        assert pathway["edge_ids"], "every pathway must retain its edges"


def test_unsupported_pathways_are_never_presented_as_directly_supported(client):
    response = client.get("/api/analyses")
    for analysis in response.json()["items"]:
        pathways = client.get(f"/api/analyses/{analysis['id']}/pathways").json()
        for pathway in pathways:
            if pathway["unsupported_edges"]:
                assert pathway["classification"] != "directly_supported"
            if pathway["classification"] == "contradicted_by_evidence":
                assert pathway["counterevidence"], "contradicted pathway must surface counterevidence"


def test_terai_contradiction_is_detected(client):
    pathways = client.get("/api/analyses/ana_demo_terai_flood/pathways").json()
    assert any(item["classification"] == "contradicted_by_evidence" for item in pathways)


def test_pathway_review_persists(client, demo_analysis_id):
    pathways = client.get(f"/api/analyses/{demo_analysis_id}/pathways").json()
    target = pathways[0]
    response = client.patch(
        f"/api/analyses/pathways/{target['id']}/review",
        json={"review_status": "under_review", "reviewer_note": "Hydrologist review requested."},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["review_status"] == "under_review"
    assert payload["reviewer_note"] == "Hydrologist review requested."
