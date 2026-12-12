"""Upload runtime behaviour: the ingest route must not block the event loop,
and provider extraction must respect its chunk cap and time budget."""
from __future__ import annotations

import inspect
import io

import pytest

from app.api.documents import ingest_document
from app.config import settings as real_settings
from app.services import extraction as extraction_module
from app.services import ingestion as ingestion_module


class _ProviderSettings:
    """Delegates everything except the bound switches to real settings."""

    llm_configured = True
    llm_model = "cap-test-model"
    llm_extraction_chunks = 2
    llm_extraction_budget_seconds = 60.0

    def __getattr__(self, name: str):
        return getattr(real_settings, name)


class _FakeClient:
    def __init__(self) -> None:
        self.calls = 0

    def complete_json(self, _system: str, _user: str, **_kwargs) -> dict:
        self.calls += 1
        return {"relationships": []}


class _AdvancingClock:
    """Consumes preset monotonic values, then jumps far ahead."""

    def __init__(self, values: list[float]) -> None:
        self._values = values

    def monotonic(self) -> float:
        if self._values:
            return self._values.pop(0)
        return 10_000.0


def _paragraph(seed: str) -> str:
    return (f"{seed} " + "catchment monitoring evidence " * 60).strip()


def _upload(client, title: str, body: str):
    files = {"file": ("runtime-probe.txt", io.BytesIO(body.encode("utf-8")), "text/plain")}
    data = {"title": title, "year": "2026", "authors": "Test Runner", "use_llm": "true"}
    response = client.post("/api/documents/ingest", files=files, data=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_ingest_route_is_not_a_coroutine():
    # A sync def runs in the threadpool; an async def with sync work freezes
    # every other request for the duration of extraction.
    assert not inspect.iscoroutinefunction(ingest_document)


def test_provider_extraction_honours_chunk_cap(
    client, monkeypatch: pytest.MonkeyPatch
):
    fake = _FakeClient()
    monkeypatch.setattr(ingestion_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "get_llm_client", lambda: fake)

    body = "\n\n".join(
        _paragraph(f"Paragraph {index}") for index in range(3)
    )
    document = _upload(client, "Chunk-cap runtime probe", body)
    try:
        assert document["chunk_count"] >= 3
        assert fake.calls == 2, "provider calls must stop at the configured chunk cap"
        detail = client.get(f"/api/documents/{document['id']}").json()
        assert detail["extraction_mode"] == "llm-provider"
        # Hidden metadata is not exposed by the API; inspect through the service.
        from app.models import Document
        from app.database import SessionLocal

        db = SessionLocal()
        try:
            stored = db.get(Document, document["id"])
            assert stored is not None
            extraction_meta = stored.document_metadata["relationship_extraction"]
            assert extraction_meta["llm_skipped_chunks"] == document["chunk_count"] - 2
        finally:
            db.close()
    finally:
        client.delete(f"/api/documents/{document['id']}")


def test_provider_extraction_stops_when_budget_is_spent(
    client, monkeypatch: pytest.MonkeyPatch
):
    fake = _FakeClient()
    monkeypatch.setattr(ingestion_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "settings", _ProviderSettings())
    monkeypatch.setattr(extraction_module, "get_llm_client", lambda: fake)
    # First value fixes the deadline, second passes the first chunk check,
    # third jumps past the budget.
    monkeypatch.setattr(
        extraction_module, "time", _AdvancingClock([0.0, 0.0, 10_000.0])
    )

    body = "\n\n".join(_paragraph(f"Paragraph {index}") for index in range(3))
    document = _upload(client, "Budget-stop runtime probe", body)
    try:
        assert fake.calls == 1, "the time budget must stop the provider pass"
        assert document["chunk_count"] >= 3
    finally:
        client.delete(f"/api/documents/{document['id']}")
