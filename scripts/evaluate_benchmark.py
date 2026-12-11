"""Evaluate PARADOX against the curated relationship benchmark and pathway invariants.

Usage:
    python scripts/evaluate_benchmark.py [--json reports/benchmark.json]

The benchmark is a curation regression suite: it checks that documented graph
edges still exist with the expected direction, citation and verbatim abstract
quote. It is NOT a measure of scientific truth or model accuracy.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal, init_db  # noqa: E402
from app.models import Analysis, Document, Pathway, Relationship  # noqa: E402


def _norm(text: str | None) -> str:
    return " ".join((text or "").lower().split())


def evaluate() -> dict:
    data_dir = ROOT / "backend" / "app" / "data"
    benchmark = json.loads((data_dir / "benchmark_relationships.json").read_text(encoding="utf-8"))

    init_db()
    db = SessionLocal()
    try:
        documents = {doc.id: doc for doc in db.query(Document).all()}
        relationships = {edge.id: edge for edge in db.query(Relationship).all()}
        edges_by_pair = {
            (edge.source_node_id, edge.target_node_id, edge.relation_type, edge.polarity): edge
            for edge in relationships.values()
        }

        failures: list[dict] = []
        found = 0
        citation_ok = 0
        excerpt_ok = 0
        classification = Counter()

        for item in benchmark["relationships"]:
            edge = relationships.get(item["id"])
            if edge is None:
                edge = edges_by_pair.get(
                    (
                        item["source_node_id"],
                        item["target_node_id"],
                        item["relation_type"],
                        item["polarity"],
                    )
                )
            if edge is None:
                failures.append({"id": item["id"], "reason": "edge_missing"})
                classification["missing"] += 1
                continue
            found += 1
            if edge.relation_type != item["relation_type"] or edge.polarity != item["polarity"]:
                failures.append({"id": item["id"], "reason": "direction_mismatch"})
                classification["direction_mismatch"] += 1
                continue
            document = documents.get(edge.document_id or "")
            expected_doi = item.get("doi")
            if document is None or (expected_doi and document.doi != expected_doi):
                failures.append({"id": item["id"], "reason": "citation_mismatch"})
                classification["citation_mismatch"] += 1
                continue
            citation_ok += 1
            if _norm(item["excerpt"]) not in _norm(document.abstract):
                failures.append({"id": item["id"], "reason": "excerpt_not_in_abstract"})
                classification["excerpt_mismatch"] += 1
                continue
            excerpt_ok += 1
            classification["verified"] += 1

        pathway_cases = []
        analyses = {analysis.id: analysis for analysis in db.query(Analysis).all()}
        for case in benchmark.get("pathway_cases", []):
            analysis = analyses.get(case["analysis_id"])
            pathways = (
                db.query(Pathway)
                .filter(Pathway.analysis_id == case["analysis_id"])
                .order_by(Pathway.score.desc())
                .all()
                if analysis
                else []
            )
            if not pathways:
                pathway_cases.append(
                    {"case": case["name"], "passed": False, "detail": "no pathways produced"}
                )
                continue
            if case["invariant"] == "top_classification_in":
                passed = pathways[0].classification in case["expected"]
                detail = f"top={pathways[0].classification}"
            elif case["invariant"] == "contains_classification":
                passed = any(pathway.classification == case["expected"] for pathway in pathways)
                detail = f"classes={sorted({pathway.classification for pathway in pathways})}"
            elif case["invariant"] == "contains_name_token":
                passed = any(case["token"].lower() in pathway.name.lower() for pathway in pathways)
                detail = f"{sum(case['token'].lower() in pathway.name.lower() for pathway in pathways)} matching pathways"
            else:
                passed = False
                detail = "unknown invariant"
            pathway_cases.append({"case": case["name"], "passed": passed, "detail": detail})

        inferred = sum(1 for edge in relationships.values() if edge.is_inferred)
        inference_class_edges = [
            edge
            for edge in relationships.values()
            if edge.evidence_class in {"mechanism_inference", "definitional_bridge"}
        ]
        total = len(benchmark["relationships"])
        report = {
            "benchmark": {
                "total_relationships": total,
                "found": found,
                "citation_ok": citation_ok,
                "verbatim_excerpt_ok": excerpt_ok,
                "integrity_rate": round(excerpt_ok / total, 4) if total else 0.0,
                "failures": failures,
                "status_counts": dict(classification),
            },
            "graph": {
                "documents": len(documents),
                "relationships": len(relationships),
                "inferred_edges": inferred,
                "inferred_labelled_rate": round(
                    sum(edge.is_inferred for edge in inference_class_edges)
                    / len(inference_class_edges),
                    4,
                )
                if inference_class_edges
                else 1.0,
            },
            "pathway_cases": pathway_cases,
            "pass": not failures and all(case["passed"] for case in pathway_cases),
            "notice": (
                "Curation regression benchmark only. A passing run does not validate the scientific "
                "relationships, the demo parameter ranges, or any policy recommendation."
            ),
        }
        return report
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=str, default="")
    args = parser.parse_args()

    report = evaluate()
    print(json.dumps(report, indent=2))
    if args.json:
        path = ROOT / args.json
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nReport written to {path}")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
