"""Chunking and ingestion primitives."""
from __future__ import annotations

from app.services.ingestion import ExtractedPage, _extract_csv_pages, chunk_pages


def test_chunks_preserve_page_reference_and_overlap():
    page = ExtractedPage(
        label="p. 3",
        text=(
            "Forest cover influences evapotranspiration and downstream water yield. "
            "The second paragraph explains that dry-season flow is contested. "
            "The third paragraph adds that soil depth and species matter. "
            "A fourth paragraph discusses measurement uncertainty."
        ),
    )
    chunks = chunk_pages([page], chunk_chars=90, overlap=20)
    assert len(chunks) >= 2
    assert all(chunk["page"] == "p. 3" for chunk in chunks)
    assert all(chunk["content"].strip() for chunk in chunks)
    # Overlap means the tail of one chunk recurs near the start of the next.
    if len(chunks) > 1:
        tail = chunks[0]["content"][-20:]
        assert tail.strip()[:10] in chunks[1]["content"]


def test_long_paragraph_splits_without_exceeding_cap():
    long_text = " ".join(["hydrology"] * 200)
    chunks = chunk_pages(
        [ExtractedPage(label="document", text=long_text)],
        chunk_chars=120,
        overlap=10,
    )
    assert len(chunks) > 1
    assert all(len(chunk["content"]) <= 160 for chunk in chunks)


def test_csv_rows_become_auditable_pages():
    raw = b"site,year,flow\nKavre,2020,120\nKavre,2021,98\n"
    pages, metadata = _extract_csv_pages(raw)
    assert metadata["row_count"] == 2
    assert pages[0].label == "row 2"
    assert "site: Kavre" in pages[0].text
    assert "flow: 120" in pages[0].text
