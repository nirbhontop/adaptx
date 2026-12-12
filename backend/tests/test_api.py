"""API smoke and ingestion round-trip tests."""
from __future__ import annotations

import io


def test_health_and_system_status(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    status = client.get("/api/system/status")
    assert status.status_code == 200
    payload = status.json()
    assert payload["document_count"] >= 31
    assert payload["relationship_count"] >= 79
    assert payload["inferred_edge_count"] >= 15
    assert "hypotheses" in payload["disclaimer"].lower()


def test_system_modes_mixed_types(client):
    response = client.get("/api/system/modes")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload["llm_configured"], bool)
    assert isinstance(payload["max_pathway_hops"], int)
    assert isinstance(payload["max_candidate_paths"], int)


def test_dashboard_contract(client):
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["metrics"]) == 5
    assert payload["recent_discoveries"]
    assert payload["nepal_sites"]
    assert payload["mode"]["database"] == "sqlite"


def test_graph_and_gaps(client):
    graph = client.get("/api/graph?include_inferred=true").json()
    assert graph["node_count"] >= 90
    assert graph["edge_count"] >= 75
    assert any(edge["is_inferred"] for edge in graph["edges"])

    filtered = client.get("/api/graph?include_inferred=false").json()
    assert not any(edge["is_inferred"] for edge in filtered["edges"])

    gaps = client.get("/api/graph/gaps").json()
    assert "gaps" in gaps
    assert "co-occurrence" in gaps["notice"].lower()


def test_rag_returns_citations_only(client):
    response = client.post(
        "/api/rag/query",
        json={"query": "afforestation streamflow water yield", "top_k": 3},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "extractive-local"
    assert payload["citations"]
    assert all(citation["document_title"] for citation in payload["citations"])
    assert "editable" not in payload["answer"].lower()


def test_upload_ingestion_round_trip(client):
    content = (
        "This study finds that forest restoration decreases annual water yield in dry catchments. "
        "The measured decline was 18 percent over ten years in the treated watershed. "
        "Community monitoring recorded the change alongside rainfall."
    ).encode("utf-8")
    files = {"file": ("test-note.txt", io.BytesIO(content), "text/plain")}
    data = {"title": "Synthetic ingestion test note", "year": "2026", "authors": "Test Runner"}
    response = client.post("/api/documents/ingest", files=files, data=data)
    assert response.status_code == 201, response.text
    document = response.json()
    assert document["chunk_count"] >= 1
    assert document["title"] == "Synthetic ingestion test note"

    detail = client.get(f"/api/documents/{document['id']}")
    assert detail.status_code == 200

    deleted = client.delete(f"/api/documents/{document['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/documents/{document['id']}").status_code == 404


def test_simulate_and_compare_endpoints(client, demo_analysis_id):
    scenario = client.post(
        f"/api/analyses/{demo_analysis_id}/simulate",
        json={"alternative": "assisted_regeneration", "iterations": 250, "seed": 5},
    )
    assert scenario.status_code == 200, scenario.text
    assert len(scenario.json()["indicators"]) == 6

    comparison = client.post(
        f"/api/analyses/{demo_analysis_id}/compare",
        json={"analysis_id": demo_analysis_id, "iterations": 200, "seed": 5},
    )
    assert comparison.status_code == 200, comparison.text
    assert comparison.json()["pareto_keys"]
