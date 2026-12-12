"""Blinded review export, import/upsert and agreement statistics."""
from __future__ import annotations

import csv
import io
from types import SimpleNamespace

import pytest

from app.models import Analysis
from app.services.validation import (
    EXPORT_COLUMNS,
    _cohen_kappa,
    _consensus,
    _fleiss_kappa,
    _system_positive,
    build_summary,
    export_review_csv,
    import_review_csv,
)


def _pathways(client, analysis_id):
    return client.get(f"/api/analyses/{analysis_id}/pathways").json()


def _csv_bytes(rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=["pathway_id", "reviewer", "affiliation", "decision", "confidence", "notes"],
    )
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def test_export_is_blinded_and_covers_every_pathway(client, demo_analysis_id):
    response = client.get(f"/api/analyses/{demo_analysis_id}/validation/export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")

    reader = csv.DictReader(io.StringIO(response.text))
    assert reader.fieldnames == EXPORT_COLUMNS
    rows = list(reader)
    pathways = _pathways(client, demo_analysis_id)
    assert len(rows) == len(pathways)
    assert {row["pathway_id"] for row in rows} == {item["id"] for item in pathways}

    # The sheet must not reveal the system's own judgement.
    lowered = response.text.lower()
    assert "classification" not in lowered
    assert "score" not in lowered
    assert all(row["decision"] == "" for row in rows)
    assert all(row["reviewer"] == "" for row in rows)


def test_summary_reports_honest_empty_state(client, demo_analysis_id):
    summary = client.get(f"/api/analyses/{demo_analysis_id}/validation").json()
    if summary["has_reviews"]:
        pytest.skip("reviews already imported by an earlier test run")
    assert summary["metrics"] is None
    assert summary["reviews"] == []
    assert summary["empty_state"]
    assert summary["methodology_notes"]


def test_import_creates_then_upserts_reviews(client, demo_analysis_id, db_session):
    pathways = _pathways(client, demo_analysis_id)[:4]
    rows = []
    for index, pathway in enumerate(pathways):
        rows.append(
            {
                "pathway_id": pathway["id"],
                "reviewer": "Dr. Sita Karki",
                "affiliation": "Nepal Academy of Science and Technology",
                "decision": "supported" if index < 3 else "rejected",
                "confidence": "4",
                "notes": "Checked against cited hydrology and forest literature.",
            }
        )
        rows.append(
            {
                "pathway_id": pathway["id"],
                "reviewer": "Dr. Arun Thapa",
                "affiliation": "Independent reviewer",
                "decision": "supported" if index < 3 else "uncertain",
                "confidence": "3",
                "notes": "",
            }
        )

    first = client.post(
        f"/api/analyses/{demo_analysis_id}/validation/import",
        files={"file": ("reviews.csv", _csv_bytes(rows), "text/csv")},
    )
    assert first.status_code == 200
    result = first.json()
    assert result["imported"] == len(rows)
    assert result["updated"] == 0
    assert result["skipped"] == 0
    assert result["errors"] == []

    summary = client.get(f"/api/analyses/{demo_analysis_id}/validation").json()
    assert summary["has_reviews"] is True
    metrics = summary["metrics"]
    assert metrics["reviewed_pathways"] == len(pathways)
    assert metrics["total_pathways"] >= len(pathways)
    assert metrics["expert_positive"] == 3
    assert metrics["expert_uncertain"] == 1
    assert metrics["precision"] is not None
    assert metrics["cohen_kappa"] is not None
    assert {item["reviewer"] for item in metrics["reviewers"]} == {
        "Dr. Sita Karki",
        "Dr. Arun Thapa",
    }
    assert all(
        0.0 <= item["system_agreement_pct"] <= 100.0
        for item in metrics["reviewers"]
        if item["system_agreement_pct"] is not None
    )

    # Re-import the same reviewer/pathway pairs: update, do not duplicate.
    updated_rows = [dict(row, decision="uncertain") for row in rows]
    second = client.post(
        f"/api/analyses/{demo_analysis_id}/validation/import",
        files={"file": ("reviews.csv", _csv_bytes(updated_rows), "text/csv")},
    )
    assert second.status_code == 200
    assert second.json()["imported"] == 0
    assert second.json()["updated"] == len(rows)

    after = client.get(f"/api/analyses/{demo_analysis_id}/validation").json()
    ledger = [
        item
        for item in after["reviews"]
        if item["reviewer"] in {"Dr. Sita Karki", "Dr. Arun Thapa"}
    ]
    assert len(ledger) == len(rows)
    assert all(item["decision"] == "uncertain" for item in ledger)


def test_import_rejects_malformed_sheets(client, demo_analysis_id):
    missing = client.post(
        f"/api/analyses/{demo_analysis_id}/validation/import",
        files={"file": ("bad.csv", b"pathway_id,decision\np1,supported\n", "text/csv")},
    )
    assert missing.status_code == 200
    assert missing.json()["imported"] == 0
    assert any("reviewer" in error.lower() for error in missing.json()["errors"])

    unknown = client.post(
        f"/api/analyses/{demo_analysis_id}/validation/import",
        files={
            "file": (
                "unknown.csv",
                _csv_bytes(
                    [
                        {
                            "pathway_id": "pw_not_real",
                            "reviewer": "Reviewer X",
                            "affiliation": "",
                            "decision": "supported",
                            "confidence": "3",
                            "notes": "",
                        },
                        {
                            "pathway_id": _pathways(client, demo_analysis_id)[0]["id"],
                            "reviewer": "Reviewer X",
                            "affiliation": "",
                            "decision": "maybe",
                            "confidence": "3",
                            "notes": "",
                        },
                    ]
                ),
                "text/csv",
            )
        },
    )
    assert unknown.status_code == 200
    payload = unknown.json()
    assert payload["skipped"] == 2
    assert len(payload["errors"]) == 2


def test_service_export_and_summary_agree(db_session, demo_analysis_id):
    analysis = db_session.get(Analysis, demo_analysis_id)
    content = export_review_csv(db_session, analysis)
    rows = list(csv.DictReader(io.StringIO(content)))
    summary = build_summary(db_session, analysis)
    assert summary.metrics is not None
    assert summary.metrics.total_pathways == len(rows)


def test_binary_system_mapping():
    assert _system_positive(SimpleNamespace(classification="directly_supported"))
    assert _system_positive(SimpleNamespace(classification="indirectly_supported"))
    assert _system_positive(SimpleNamespace(classification="partially_supported"))
    for negative in (
        "hypothesis_requiring_verification",
        "contradicted_by_evidence",
        "insufficient_evidence",
    ):
        assert not _system_positive(SimpleNamespace(classification=negative))


def test_consensus_requires_majority():
    assert _consensus(["supported", "supported", "rejected"]) == "supported"
    assert _consensus(["rejected", "rejected", "unsupported"]) == "rejected"
    assert _consensus(["supported", "rejected", "uncertain"]) == "uncertain"
    assert _consensus(["supported", "rejected"]) == "uncertain"
    assert _consensus([]) == "unreviewed"


def test_cohen_kappa_matches_known_values():
    assert _cohen_kappa([True, True, True, True], [True, True, True, True]) == 1.0
    # 2x2 table: perfect chance-level agreement.
    assert _cohen_kappa([True, True, False, False], [True, False, True, False]) == 0.0
    assert _cohen_kappa([], []) is None


def test_fleiss_kappa_is_bounded_and_non_degenerate():
    value = _fleiss_kappa(
        [
            ["supported", "supported", "supported"],
            ["rejected", "rejected", "uncertain"],
        ]
    )
    assert value is not None
    assert 0.0 < value < 1.0
    assert _fleiss_kappa([["supported"], ["rejected"]]) is None
