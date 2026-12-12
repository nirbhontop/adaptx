"""Upload extraction selection: provider path, rule fallback and provenance."""
from __future__ import annotations

import io

import pytest

from app.models import Relationship
from app.services import extraction as extraction_module
from app.services import ingestion as ingestion_module
from app.services.llm import LLMUnavailable

PROVIDER_TEXT = (
    "Native broadleaf restoration reduced stand transpiration by 14 percent at "
    "the catchment outlet over the monitoring period. "
    "Canopy thinning decreased interception losses during the same period."
)

# Exact substrings of the indexed chunk; the provider excerpt check is strict.
GOOD_EXCERPT = (
    "Native broadleaf restoration reduced stand transpiration by 14 percent at "
    "the catchment outlet over the monitoring period."
)


class _ProviderSettings:
    """Delegates everything except the provider switches to real settings."""

    llm_configured = True
    llm_model = "test-provider-model"

    def __getattr__(self, name: str):
        from app.config import settings as real_settings

        return getattr(real_settings, name)


class _FakeClient:
    def __init__(self, payload: dict | None = None, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error
        self.calls = 0

    def complete_json(self, _system: str, _user: str, **_kwargs) -> dict:
        self.calls += 1
        if self.error is not None:
            raise self.error
        assert self.payload is not None
        return self.payload


def _upload(client, title: str, use_llm: str, text: str = PROVIDER_TEXT):
    files = {"file": ("provider-note.txt", io.BytesIO(text.encode("utf-8")), "text/plain")}
    data = {"title": title, "year": "2026", "authors": "Test Runner", "use_llm": use_llm}
    response = client.post("/api/documents/ingest", files=files, data=data)
    assert response.status_code == 201, response.text
    return response.json()


def _relationships(db_session, document_id: str) -> list[Relationship]:
    db_session.expire_all()
    return (
        db_session.query(Relationship)
        .filter(Relationship.document_id == document_id)
        .all()
    )


def test_upload_rules_mode_reports_deterministic_provenance(client):
    document = _upload(client, "Rules-mode provenance probe", "false")
    try:
        assert document["extraction_mode"] == "deterministic-local"
        assert document["extraction_model"] is None
        assert document["relationship_count"] >= 1

        detail = client.get(f"/api/documents/{document['id']}").json()
        assert detail["extraction_mode"] == "deterministic-local"
        assert detail["extraction_model"] is None
    finally:
        client.delete(f"/api/documents/{document['id']}")


def test_upload_provider_mode_records_model_and_excerpt_verification(
    client, db_session, monkeypatch: pytest.MonkeyPatch
):
    payload = {
        "relationships": [
            {
                "subject": "Native broadleaf restoration",
                "target": "Stand transpiration",
                "relation_type": "decreases",
                "evidence_class": "observational_causal",
                "confidence": 0.72,
                "excerpt": GOOD_EXCERPT,
            },
            {
                "subject": "Hallucinated driver",
                "target": "Hallucinated outcome",
                "relation_type": "increases",
                "evidence_class": "association",
                "confidence": 0.9,
                "excerpt": "This sentence is not present in the uploaded passage.",
            },
        ]
    }
    fake = _FakeClient(payload=payload)
    monkeypatch.setattr(ingestion_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "get_llm_client", lambda: fake)

    document = _upload(client, "Provider-mode provenance probe", "true")
    try:
        assert fake.calls >= 1
        assert document["extraction_mode"] == "llm-provider"
        assert document["extraction_model"] == "test-provider-model"
        # The unverifiable relationship is rejected; only the sourced one lands.
        assert document["relationship_count"] == 1

        relationships = _relationships(db_session, document["id"])
        assert len(relationships) == 1
        relationship = relationships[0]
        assert relationship.relationship_metadata["extraction_method"] == "llm_provider"
        assert relationship.relationship_metadata["excerpt_verified"] is True
        assert relationship.excerpt == GOOD_EXCERPT

        detail = client.get(f"/api/documents/{document['id']}").json()
        assert detail["extraction_mode"] == "llm-provider"
        assert detail["extraction_model"] == "test-provider-model"
    finally:
        client.delete(f"/api/documents/{document['id']}")


def test_upload_provider_failure_falls_back_to_rules(
    client, db_session, monkeypatch: pytest.MonkeyPatch
):
    fake = _FakeClient(error=LLMUnavailable("provider timed out"))
    monkeypatch.setattr(ingestion_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "get_llm_client", lambda: fake)

    document = _upload(client, "Provider-failure fallback probe", "true")
    try:
        assert document["extraction_mode"] == "deterministic-local-fallback"
        assert document["extraction_model"] is None
        assert document["relationship_count"] >= 1
        relationships = _relationships(db_session, document["id"])
        assert all(
            relationship.relationship_metadata["extraction_method"]
            == "local_causal_sentence_pattern"
            for relationship in relationships
        )
    finally:
        client.delete(f"/api/documents/{document['id']}")


def test_upload_rules_mode_ignores_configured_provider(
    client, monkeypatch: pytest.MonkeyPatch
):
    fake = _FakeClient(payload={"relationships": []})
    monkeypatch.setattr(ingestion_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "get_llm_client", lambda: fake)

    document = _upload(client, "Explicit rules-mode probe", "false")
    try:
        assert fake.calls == 0
        assert document["extraction_mode"] == "deterministic-local"
    finally:
        client.delete(f"/api/documents/{document['id']}")
