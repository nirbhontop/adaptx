"""Geographic transferability: classification, weights and pathway summaries."""
from __future__ import annotations

import pytest

from app.services.upd import (
    GEO_TRANSFERABILITY_WEIGHTS,
    classify_geo_scope,
)


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        ("Nepal", "nepal"),
        ("Kathmandu Valley, Nepal", "nepal"),
        ("Hindu Kush Himalaya", "nepal"),
        ("Terai floodplain", "nepal"),
        ("South Asia", "south_asia_hkh"),
        ("India", "south_asia_hkh"),
        ("Ganges basin", "south_asia_hkh"),
        ("Global review", "global"),
        ("Worldwide", "global"),
        ("United States", "other_region"),
        ("Europe", "other_region"),
        ("Unstated", "unstated"),
        ("", "unstated"),
    ],
)
def test_geo_scope_classification(scope, expected):
    assert classify_geo_scope(scope) == expected


def test_foreign_evidence_is_down_weighted():
    assert GEO_TRANSFERABILITY_WEIGHTS["nepal"] == 1.0
    assert GEO_TRANSFERABILITY_WEIGHTS["south_asia_hkh"] < 1.0
    assert GEO_TRANSFERABILITY_WEIGHTS["other_region"] < GEO_TRANSFERABILITY_WEIGHTS["global"]
    assert GEO_TRANSFERABILITY_WEIGHTS["global"] < GEO_TRANSFERABILITY_WEIGHTS["south_asia_hkh"]


def test_pathways_expose_geo_summary_and_weighted_edges(client, demo_analysis_id):
    pathways = client.get(f"/api/analyses/{demo_analysis_id}/pathways").json()
    assert pathways
    seen_classes: set[str] = set()
    for pathway in pathways:
        summary = pathway["geo_summary"]
        assert summary, "every pathway should carry a transferability summary"
        assert summary["label"]
        assert summary["method"]
        assert 0.0 <= summary["mean_transfer_weight"] <= 1.0
        assert 0.0 <= summary["local_evidence_share"] <= 1.0
        assert set(summary["class_counts"]) == {
            "nepal",
            "south_asia_hkh",
            "global",
            "other_region",
            "unstated",
        }
        for edge in pathway["edges"]:
            assert edge["geo_class"] == classify_geo_scope(edge["geo_scope"])
            assert edge["transferability_weight"] == GEO_TRANSFERABILITY_WEIGHTS[
                edge["geo_class"]
            ]
            seen_classes.add(edge["geo_class"])
    assert seen_classes, "edges must retain a geography label"


def test_foreign_dominated_pathway_is_labelled(client):
    response = client.get("/api/analyses")
    labels = set()
    for analysis in response.json()["items"]:
        pathways = client.get(f"/api/analyses/{analysis['id']}/pathways").json()
        for pathway in pathways:
            labels.add(pathway["geo_summary"]["label"])
    # Demo corpus mixes Nepal, regional and global evidence, so the summary must
    # distinguish at least two source geographies rather than treating all as local.
    assert len(labels) >= 2, labels
