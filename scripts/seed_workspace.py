"""Seed a clean ADAPT-X workspace and verify the curation benchmark.

Usage:
    python scripts/seed_workspace.py                 # create tables, seed if empty
    python scripts/seed_workspace.py --reset         # drop and rebuild the database
    python scripts/seed_workspace.py --benchmark     # also run the curation benchmark

Environment is read from .env exactly like the application. The script is safe
to run repeatedly: seeding is idempotent and reports what was reused.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.database import SessionLocal, engine, init_db  # noqa: E402
from app.models import (  # noqa: E402
    Analysis,
    Base,
    ComparisonRun,
    Document,
    Node,
    Pathway,
    Relationship,
    ScenarioRun,
)
from app.services.seed import seed_demo_data  # noqa: E402


def counts(db) -> dict[str, int]:
    return {
        "documents": db.query(Document).count(),
        "nodes": db.query(Node).count(),
        "relationships": db.query(Relationship).count(),
        "analyses": db.query(Analysis).count(),
        "pathways": db.query(Pathway).count(),
        "scenarios": db.query(ScenarioRun).count(),
        "comparisons": db.query(ComparisonRun).count(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the ADAPT-X workspace.")
    parser.add_argument("--reset", action="store_true", help="Drop all tables first.")
    parser.add_argument(
        "--benchmark", action="store_true", help="Run the curation benchmark afterwards."
    )
    parser.add_argument(
        "--json", type=Path, default=None, help="Write a seed report to this path."
    )
    args = parser.parse_args()

    if args.reset:
        Base.metadata.drop_all(bind=engine)
        print("Dropped all tables.")

    init_db()
    db = SessionLocal()
    try:
        report = seed_demo_data(db, force=args.reset)
        summary = counts(db)
    finally:
        db.close()

    print(json.dumps({"seed": report, "counts": summary}, indent=2))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(
            json.dumps({"seed": report, "counts": summary}, indent=2), encoding="utf-8"
        )

    if args.benchmark:
        from evaluate_benchmark import evaluate  # noqa: E402

        benchmark = evaluate()
        print(json.dumps(benchmark, indent=2))
        return 0 if benchmark.get("status") == "pass" else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
