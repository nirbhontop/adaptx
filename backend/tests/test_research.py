"""Live evidence research: retrieval, provenance, degradation and integration."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.api import research as research_api
from app.config import settings as real_settings
from app.database import SessionLocal
from app.models import Relationship, ResearchCache
from app.services import upd
from app.services.research import adapters, pipeline as pipeline_module
from app.services.research.adapters import is_http_url

ABSTRACT = (
    "Annual rainfall in the Terai increased by 12% between 1990 and 2020. "
    "Monsoon rainfall intensity increases flood damage to embankments. "
    "Groundwater recharge declined in the same period across the eastern plains."
)


class _DelegatingSettings:
    """Delegates everything except explicitly overridden attributes."""

    def __init__(self, **overrides):
        self.__dict__.update(overrides)

    def __getattr__(self, name):
        return getattr(real_settings, name)


def _source(
    *,
    title: str = "Monsoon rainfall and embankment damage in the Terai",
    doi: str = "10.1000/test-terai",
    year: int | None = 2021,
    abstract: str = ABSTRACT,
    url: str = "https://example.org/terai-study",
) -> dict:
    return {
        "external_id": doi,
        "title": title,
        "authors": ["A. Researcher", "B. Scientist"],
        "year": year,
        "venue": "Journal of Test Hydrology",
        "doi": doi,
        "url": url,
        "abstract": abstract,
        "source_type": "journal_article",
        "source_class": "peer_reviewed",
        "publisher": "Test Press",
    }


def _climate() -> dict:
    return {
        "annual_precip_mm": 2400.0,
        "mean_temp_c": 22.5,
        "period": "2015-2024",
        "latitude": 27.0,
        "longitude": 85.0,
        "months_used": 120,
        "source": "NASA POWER (MERRA-2 reanalysis climatology)",
        "source_url": "https://power.larc.nasa.gov/data-access-viewer/",
        "dataset_id": "POWER_PRECTOTCORR",
        "update_frequency": "Monthly with latency; reanalysis, not live gauges.",
    }


@pytest.fixture()
def fake_retrieval(monkeypatch: pytest.MonkeyPatch) -> dict:
    captured: dict = {"queries": []}

    def fake_geocode(db, query, stats):
        captured["geocode_query"] = query
        stats["cache_hits"] = stats.get("cache_hits", 0)
        return {
            "latitude": 27.0,
            "longitude": 85.0,
            "display_name": "Terai, Nepal",
            "source": "OpenStreetMap Nominatim",
            "source_url": "https://nominatim.openstreetmap.org/",
        }

    def fake_power(db, latitude, longitude, stats):
        captured["power_coords"] = (latitude, longitude)
        return _climate()

    def fake_openalex(db, query, limit, stats):
        captured["queries"].append(query)
        return [
            _source(),
            _source(
                title="Duplicate metadata record for the same DOI",
                doi="10.1000/test-terai",
            ),
        ]

    def fake_crossref(db, query, limit, stats):
        captured["crossref"] = query
        return []

    monkeypatch.setattr(pipeline_module, "geocode", fake_geocode)
    monkeypatch.setattr(pipeline_module, "fetch_power_climate", fake_power)
    monkeypatch.setattr(pipeline_module, "fetch_openalex", fake_openalex)
    monkeypatch.setattr(pipeline_module, "fetch_crossref", fake_crossref)
    return captured


def _start(client, **overrides) -> dict:
    payload = {
        "description": (
            "Build and reinforce a 24 km river embankment along the Terai floodplain "
            "to reduce monsoon flood damage to settlements and farmland."
        ),
        "location": "Terai, Nepal",
        "intervention_type": "flood_protection",
        "time_horizon_years": 20,
        "use_llm": False,
    }
    payload.update(overrides)
    response = client.post("/api/research?wait=true", json=payload)
    assert response.status_code == 202, response.text
    return response.json()


def test_research_retrieves_sources_and_affects_inputs(
    client, fake_retrieval: dict, monkeypatch: pytest.MonkeyPatch
):
    run = _start(client)

    assert run["status"] == "complete", run
    assert all(stage["status"] in {"done", "skipped"} for stage in run["stages"])
    assert len(run["sources"]) == 1, "duplicate DOI records must be deduplicated"
    assert run["sources"][0]["doi"] == "10.1000/test-terai"
    assert run["sources"][0]["verification_status"] == "retrieved_not_independently_verified"
    assert run["climate"]["annual_precip_mm"] == 2400.0
    assert run["simulation_inputs"]["rainfall_factor_suggested"] == 1.5
    assert len(run["evidence"]) >= 2
    assert run["relationships"], "retrieved sentences should yield candidate relationships"
    assert "Terai" in fake_retrieval["geocode_query"]
    assert any("Terai" in query for query in fake_retrieval["queries"])
    assert any("flood" in query.lower() for query in fake_retrieval["queries"])

    applied = client.post(
        f"/api/research/{run['id']}/apply", json={"run_pathways": True}
    )
    assert applied.status_code == 201, applied.text
    result = applied.json()
    assert result["sources_linked"] == 1
    assert result["relationships_linked"] >= 1

    analysis = client.get(f"/api/analyses/{result['analysis_id']}").json()
    assert analysis["research_run_id"] == run["id"]
    assert analysis["latitude"] == 27.0
    assert analysis["extraction_mode"] == "research-grounded"

    linked = client.get(f"/api/analyses/{result['analysis_id']}/research").json()
    assert linked["id"] == run["id"]

    report = client.get(f"/api/reports/{result['analysis_id']}").json()
    assert report["research"]["id"] == run["id"]
    assert report["research"]["sources"][0]["url"] == "https://example.org/terai-study"

    db = SessionLocal()
    try:
        scoped = [
            edge
            for edge in db.query(Relationship).all()
            if (edge.relationship_metadata or {}).get("research_run") == run["id"]
        ]
    finally:
        db.close()
    assert scoped, "research relationships should be persisted"
    assert all(
        (edge.relationship_metadata or {}).get("analysis_scope") == result["analysis_id"]
        for edge in scoped
    )

    scenario = client.post(
        f"/api/analyses/{result['analysis_id']}/simulate",
        json={"alternative": "native_restoration", "iterations": 200},
    )
    assert scenario.status_code == 200, scenario.text
    body = scenario.json()
    assert body["provenance"]["effective_rainfall_factor"] == 1.5
    assert body["provenance"]["research_run_id"] == run["id"]
    assert any("linked live research" in item for item in body["assumptions"])


def test_research_survives_total_retrieval_failure(
    client, monkeypatch: pytest.MonkeyPatch
):
    from app.services.research.adapters import RetrievalError

    def fail(*_args, **_kwargs):
        raise RetrievalError("upstream unavailable")

    monkeypatch.setattr(pipeline_module, "geocode", fail)
    monkeypatch.setattr(pipeline_module, "fetch_power_climate", fail)
    monkeypatch.setattr(pipeline_module, "fetch_openalex", fail)
    monkeypatch.setattr(pipeline_module, "fetch_crossref", fail)

    run = _start(client)
    assert run["status"] == "complete_limited"
    assert len(run["failures"]) >= 4
    assert any("Coordinates" in item for item in run["missing"])
    assert any("climatology" in item for item in run["missing"])
    assert run["simulation_inputs"]["rainfall_factor_suggested"] is None
    assert run["sources"] == []

    applied = client.post(
        f"/api/research/{run['id']}/apply", json={"run_pathways": False}
    )
    assert applied.status_code == 201, applied.text
    analysis = client.get(f"/api/analyses/{applied.json()['analysis_id']}").json()
    assert analysis["research_run_id"] == run["id"]


def test_rate_limit_is_recorded_and_run_degrades(
    client, monkeypatch: pytest.MonkeyPatch
):
    from app.services.research.adapters import RetrievalError

    monkeypatch.setattr(
        pipeline_module,
        "geocode",
        lambda db, query, stats: {
            "latitude": 27.0,
            "longitude": 85.0,
            "display_name": query,
        },
    )
    monkeypatch.setattr(
        pipeline_module, "fetch_power_climate", lambda db, lat, lon, stats: _climate()
    )

    def limited(db, query, limit, stats):
        raise RetrievalError("https://api.openalex.org/works rate limited (429).")

    def limited_crossref(db, query, limit, stats):
        raise RetrievalError("Crossref rate limited (429).")

    monkeypatch.setattr(pipeline_module, "fetch_openalex", limited)
    monkeypatch.setattr(pipeline_module, "fetch_crossref", limited_crossref)

    run = _start(client)
    assert run["status"] == "complete_limited"
    assert any("429" in failure["error"] for failure in run["failures"])
    assert any("literature" in item.lower() for item in run["missing"])


def test_validation_flags_stale_geo_mismatch_and_invalid_urls(
    client, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(
        pipeline_module,
        "geocode",
        lambda db, query, stats: {
            "latitude": 27.0,
            "longitude": 85.0,
            "display_name": query,
        },
    )
    monkeypatch.setattr(
        pipeline_module, "fetch_power_climate", lambda db, lat, lon, stats: _climate()
    )
    old_source = _source(
        title="Mountain catchment sediment study",
        doi="10.1000/old-study",
        year=2000,
        url="javascript:alert(1)",
        abstract=(
            "Sediment yield changed markedly in monitored mountain catchments. "
            "Soil erosion processes remained poorly constrained by field data."
        ),
    )
    no_date = _source(
        title="Undated institutional note",
        doi="10.1000/no-date",
        year=None,
        url="https://example.org/no-date",
        abstract=(
            "River bank erosion affects downstream farmland during high flow events."
        ),
    )
    monkeypatch.setattr(
        pipeline_module,
        "fetch_openalex",
        lambda db, query, limit, stats: [old_source, no_date],
    )
    monkeypatch.setattr(
        pipeline_module, "fetch_crossref", lambda db, query, limit, stats: []
    )

    run = _start(client)
    by_doi = {source["doi"]: source for source in run["sources"]}
    assert by_doi["10.1000/old-study"]["url"] is None
    assert any("invalid source URL" in note for note in run["notes"])
    assert any("years old" in note for note in run["notes"])
    assert by_doi["10.1000/old-study"]["geographic_relevance"].startswith("unstated")
    assert by_doi["10.1000/no-date"]["publication_date"] is None
    assert by_doi["10.1000/no-date"]["temporal_coverage"] == "unstated"


def test_conflicting_claims_are_marked_contested(
    client, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(
        pipeline_module,
        "geocode",
        lambda db, query, stats: {
            "latitude": 27.0,
            "longitude": 85.0,
            "display_name": query,
        },
    )
    monkeypatch.setattr(
        pipeline_module, "fetch_power_climate", lambda db, lat, lon, stats: _climate()
    )
    increase = _source(
        title="Increasing rainfall study",
        doi="10.1000/increase",
        abstract="Monsoon rainfall increased significantly across the eastern plains.",
    )
    decrease = _source(
        title="Decreasing rainfall study",
        doi="10.1000/decrease",
        abstract="Monsoon rainfall decreased significantly across the eastern plains.",
    )
    monkeypatch.setattr(
        pipeline_module,
        "fetch_openalex",
        lambda db, query, limit, stats: [increase, decrease],
    )
    monkeypatch.setattr(
        pipeline_module, "fetch_crossref", lambda db, query, limit, stats: []
    )

    run = _start(client)
    assert any("disagree" in note for note in run["notes"])


def test_unverified_llm_claims_are_rejected(
    client, fake_retrieval: dict, monkeypatch: pytest.MonkeyPatch
):
    class FakeClient:
        def complete_json(self, _system, _user, **_kwargs):
            return {
                "relationships": [
                    {
                        "subject": "Monsoon rainfall intensity",
                        "target": "flood damage to embankments",
                        "relation_type": "increases",
                        "evidence_class": "association",
                        "confidence": 0.6,
                        "excerpt": "Monsoon rainfall intensity increases flood damage to embankments.",
                        "conditions": [],
                        "source_index": 1,
                    },
                    {
                        "subject": "Invented driver",
                        "target": "Invented outcome",
                        "relation_type": "influences",
                        "evidence_class": "causal",
                        "confidence": 0.9,
                        "excerpt": "This sentence was never retrieved from any source.",
                        "conditions": [],
                        "source_index": 1,
                    },
                ]
            }

        def complete(self, *_args, **_kwargs):
            return "{}"

    monkeypatch.setattr(
        pipeline_module,
        "settings",
        _DelegatingSettings(llm_configured=True, llm_model="test-model"),
    )
    monkeypatch.setattr(pipeline_module, "get_llm_client", lambda: FakeClient())

    run = _start(client, use_llm=True)
    assert run["llm_mode"] == "provider-excerpt-verified"
    subjects = {item["subject"] for item in run["relationships"]}
    assert "Monsoon rainfall intensity" in subjects
    assert "Invented driver" not in subjects
    assert any(
        "excerpt not found" in failure["error"].lower() for failure in run["failures"]
    )


def test_malformed_llm_response_keeps_deterministic_relationships(
    client, fake_retrieval: dict, monkeypatch: pytest.MonkeyPatch
):
    class MalformedClient:
        def complete_json(self, _system, _user, **_kwargs):
            return {"unexpected": "shape"}

        def complete(self, *_args, **_kwargs):
            return "not json"

    monkeypatch.setattr(
        pipeline_module,
        "settings",
        _DelegatingSettings(llm_configured=True, llm_model="test-model"),
    )
    monkeypatch.setattr(pipeline_module, "get_llm_client", lambda: MalformedClient())

    run = _start(client, use_llm=True)
    assert run["llm_mode"] == "deterministic-local"
    assert run["relationships"], "deterministic extraction must survive provider failure"
    assert any("relationships list" in failure["error"] for failure in run["failures"])


def test_research_disabled_still_returns_limited_run(
    client, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(
        research_api, "settings", _DelegatingSettings(research_enabled=False)
    )
    run = _start(client, location="Mustang, Nepal")
    assert run["status"] == "complete_limited"
    assert all(stage["status"] == "skipped" for stage in run["stages"])
    assert any("disabled" in item.lower() for item in run["missing"])


def test_research_edge_scoping_excludes_other_analyses(db_session):
    from app.models import Analysis, Node

    suffix = "scope_probe"
    analysis_a = Analysis(
        id=f"ana_{suffix}_a",
        title="Scoped research A",
        intervention_text="Test intervention for graph scoping behaviour.",
        intervention_type="flood_protection",
        location="Terai, Nepal",
        status="draft",
        summary="",
    )
    analysis_b = Analysis(
        id=f"ana_{suffix}_b",
        title="Scoped research B",
        intervention_text="Test intervention for graph scoping behaviour.",
        intervention_type="flood_protection",
        location="Terai, Nepal",
        status="draft",
        summary="",
    )
    source = Node(
        id=f"n_{suffix}_source",
        label="Scoped probe driver",
        node_type="variable",
    )
    target = Node(
        id=f"n_{suffix}_target",
        label="Scoped probe outcome",
        node_type="outcome",
        is_adverse=True,
    )
    edge = Relationship(
        id=f"rel_{suffix}",
        source_node_id=source.id,
        target_node_id=target.id,
        relation_type="increases",
        evidence_class="association",
        confidence=0.5,
        excerpt="Scoped probe sentence.",
        relationship_metadata={
            "research_run": "res_scope",
            "analysis_scope": analysis_a.id,
        },
    )
    db_session.add_all([analysis_a, analysis_b, source, target, edge])
    db_session.commit()
    try:
        nodes_a, outgoing_a = upd._build_adjacency(db_session, analysis_a.id)
        nodes_b, outgoing_b = upd._build_adjacency(db_session, analysis_b.id)
        assert nodes_a and nodes_b
        assert any(item.id == edge.id for item in outgoing_a[source.id])
        assert not outgoing_b.get(source.id), "edge must not leak into another analysis"
    finally:
        db_session.query(Relationship).filter(Relationship.id == edge.id).delete()
        db_session.query(Node).filter(
            Node.id.in_([source.id, target.id])
        ).delete(synchronize_session=False)
        db_session.query(Analysis).filter(
            Analysis.id.in_([analysis_a.id, analysis_b.id])
        ).delete(synchronize_session=False)
        db_session.commit()


def test_url_validation_rejects_non_http_schemes():
    assert is_http_url("https://example.org/report")
    assert is_http_url("http://example.org")
    assert not is_http_url("javascript:alert(1)")
    assert not is_http_url("ftp://example.org/file")
    assert not is_http_url(None)


def test_adapter_cache_respects_expiry(db_session):
    key = "research-test:cache-key"
    adapters.cache_set(db_session, key, {"value": 42})
    assert adapters.cache_get(db_session, key) == {"value": 42}
    row = db_session.get(ResearchCache, key)
    assert row is not None
    row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()
    assert adapters.cache_get(db_session, key) is None
    assert db_session.get(ResearchCache, key) is None
