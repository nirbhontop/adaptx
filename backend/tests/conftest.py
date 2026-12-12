"""Test configuration: isolated SQLite database and seeded app client."""
from __future__ import annotations

import os
import sys
from pathlib import Path

TEST_DB = Path(__file__).resolve().parent / "test_paradox.db"
os.environ["PARADOX_DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["PARADOX_SEED_DEMO"] = "true"
os.environ["PARADOX_LLM_BASE_URL"] = ""
os.environ["PARADOX_LLM_API_KEY"] = ""
os.environ["PARADOX_LLM_MODEL"] = ""

if TEST_DB.exists():
    TEST_DB.unlink()

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def demo_analysis_id() -> str:
    return "ana_demo_middle_hills_forest"


@pytest.fixture(scope="session")
def db_session(client):
    from app.database import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
