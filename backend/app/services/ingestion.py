"""Scientific document ingestion, chunking and provenance preservation."""
from __future__ import annotations

import csv
import hashlib
import io
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import fitz  # PyMuPDF
from fastapi import UploadFile
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Chunk, Document, Relationship
from .embeddings import get_embedder, serialize_embedding

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown", ".csv"}
MAX_UPLOAD_BYTES = 40 * 1024 * 1024


@dataclass
class ExtractedPage:
    label: str
    text: str


@dataclass
class IngestResult:
    document: Document
    chunk_count: int
    extracted_relationships: int
    extraction_mode: str
    extraction_model: str | None = None
    llm_failures: int = 0


def _clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_pdf_pages(raw: bytes) -> tuple[list[ExtractedPage], dict]:
    pages: list[ExtractedPage] = []
    with fitz.open(stream=raw, filetype="pdf") as pdf:
        metadata = pdf.metadata or {}
        for index, page in enumerate(pdf):
            text = _clean_text(page.get_text("text"))
            if text:
                pages.append(ExtractedPage(label=f"p. {index + 1}", text=text))
    return pages, metadata


def _extract_plain_pages(raw: bytes, extension: str) -> tuple[list[ExtractedPage], dict]:
    text = _clean_text(raw.decode("utf-8", errors="replace"))
    if not text:
        return [], {}
    # Markdown headings become paragraph anchors; text files stay as one logical page.
    if extension in {".md", ".markdown"}:
        sections = re.split(r"(?=^#{1,4}\s+)", text, flags=re.MULTILINE)
        pages = [
            ExtractedPage(label=f"section {i + 1}", text=section.strip())
            for i, section in enumerate(sections)
            if section.strip()
        ]
        return pages, {}
    return [ExtractedPage(label="document", text=text)], {}


def _extract_csv_pages(raw: bytes) -> tuple[list[ExtractedPage], dict]:
    decoded = raw.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(decoded))
    rows = list(reader)
    if not rows:
        return [], {}
    header = rows[0]
    pages: list[ExtractedPage] = []
    for index, row in enumerate(rows[1:], start=2):
        pairs = []
        for name, value in zip(header, row):
            if value.strip():
                pairs.append(f"{name}: {value.strip()}")
        if pairs:
            pages.append(ExtractedPage(label=f"row {index}", text="; ".join(pairs)))
    return pages, {"columns": header, "row_count": max(0, len(rows) - 1)}


def _split_paragraphs(text: str) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) > 1:
        return paragraphs
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return [s.strip() for s in sentences if s.strip()]


def chunk_pages(
    pages: list[ExtractedPage],
    chunk_chars: int | None = None,
    overlap: int | None = None,
) -> list[dict]:
    """Pack paragraphs into overlapping chunks while preserving page references."""
    chunk_chars = chunk_chars or settings.chunk_chars
    overlap = min(overlap if overlap is not None else settings.chunk_overlap, chunk_chars // 3)
    chunks: list[dict] = []
    for page in pages:
        paragraphs = _split_paragraphs(page.text)
        buffer = ""
        paragraph_number = 0
        for paragraph in paragraphs:
            paragraph_number += 1
            candidate = f"{buffer}\n\n{paragraph}".strip() if buffer else paragraph
            if len(candidate) <= chunk_chars:
                buffer = candidate
                continue
            if buffer:
                chunks.append(
                    {
                        "content": buffer,
                        "page": page.label,
                        "paragraph": paragraph_number,
                    }
                )
                tail = buffer[-overlap:] if overlap else ""
                buffer = f"{tail}\n\n{paragraph}".strip() if tail else paragraph
            else:
                # A single long paragraph: split at word boundaries.
                words = paragraph.split()
                current: list[str] = []
                for word in words:
                    if sum(len(w) + 1 for w in current) + len(word) > chunk_chars and current:
                        chunks.append(
                            {
                                "content": " ".join(current),
                                "page": page.label,
                                "paragraph": paragraph_number,
                            }
                        )
                        current = current[-max(1, overlap // 12) :]
                    current.append(word)
                buffer = " ".join(current)
        if buffer.strip():
            chunks.append(
                {
                    "content": buffer.strip(),
                    "page": page.label,
                    "paragraph": paragraph_number or 1,
                }
            )
    return chunks


def _read_upload(file: UploadFile) -> tuple[bytes, str]:
    filename = (file.filename or "document.txt").strip()
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{extension}'. Supported: PDF, TXT, MD, CSV."
        )
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("File is larger than the 40 MB ingestion limit.")
    if not raw:
        raise ValueError("The uploaded file is empty.")
    return raw, extension


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def ingest_upload(
    db: Session,
    file: UploadFile,
    title: str | None = None,
    authors: list[str] | None = None,
    year: int | None = None,
    venue: str | None = None,
    doi: str | None = None,
    abstract: str | None = None,
    is_demo: bool = False,
    use_llm: bool = True,
) -> IngestResult:
    raw, extension = _read_upload(file)
    digest = _sha256(raw)
    existing = db.query(Document).filter(Document.document_metadata["sha256"].as_string() == digest).first()
    if existing:
        raise ValueError(f"This file is already indexed as '{existing.title}'.")

    if extension == ".pdf":
        pages, metadata = _extract_pdf_pages(raw)
        source_type = "pdf"
    elif extension == ".csv":
        pages, metadata = _extract_csv_pages(raw)
        source_type = "dataset"
    else:
        pages, metadata = _extract_plain_pages(raw, extension)
        source_type = "markdown" if extension in {".md", ".markdown"} else "text"

    if not pages:
        raise ValueError("No extractable text was found in this file.")

    document_id = f"doc_{uuid.uuid4().hex[:16]}"
    document = Document(
        id=document_id,
        title=(title or (metadata.get("title") if isinstance(metadata, dict) else None) or Path(file.filename or "document").stem)[:512],
        authors=authors or _parse_authors(metadata.get("author") if isinstance(metadata, dict) else None),
        year=year or _parse_year(metadata),
        venue=venue,
        doi=doi,
        url=None,
        abstract=abstract or "",
        source_type=source_type,
        license=None,
        access_url=None,
        is_demo=is_demo,
        ingestion_status="processing",
        page_count=len(pages),
        document_metadata={
            "sha256": digest,
            "original_filename": file.filename,
            "extension": extension,
            "source": "user_upload",
            **(metadata if isinstance(metadata, dict) else {}),
        },
    )
    db.add(document)
    db.flush()

    upload_path = settings.upload_dir / f"{document_id}{extension}"
    upload_path.write_bytes(raw)
    document.file_path = str(upload_path)

    chunks = chunk_pages(pages)
    embedder = get_embedder()
    vectors = embedder.embed([chunk["content"] for chunk in chunks])
    for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
        db.add(
            Chunk(
                id=f"chnk_{uuid.uuid4().hex[:16]}",
                document_id=document.id,
                chunk_index=index,
                content=chunk["content"],
                page=chunk["page"],
                paragraph=chunk["paragraph"],
                embedding=serialize_embedding(vector),
                embedding_model=embedder.name,
            )
        )
    db.flush()

    # Extraction is provider-backed when configured, with a deterministic
    # sentence-pattern fallback. Every edge keeps its source chunk and method.
    from .extraction import extract_relationships_from_chunks, extract_relationships_with_llm

    extraction_mode = "deterministic-local"
    extraction_model: str | None = None
    llm_failures = 0
    llm_skipped = 0
    extracted: list[Relationship] = []
    if use_llm and settings.llm_configured and chunks:
        stats: dict[str, int] = {}
        extracted = extract_relationships_with_llm(db, document, stats=stats)
        attempts = stats.get("attempts", 0)
        llm_failures = stats.get("failures", 0)
        llm_skipped = stats.get("skipped", 0)
        if attempts > 0 and llm_failures < attempts:
            extraction_mode = "llm-provider"
            extraction_model = settings.llm_model
        else:
            extracted = extract_relationships_from_chunks(db, document)
            extraction_mode = "deterministic-local-fallback"
    else:
        extracted = extract_relationships_from_chunks(db, document)
    document.document_metadata = {
        **(document.document_metadata or {}),
        "relationship_extraction": {
            "mode": extraction_mode,
            "model": extraction_model,
            "llm_failures": llm_failures,
            "llm_skipped_chunks": llm_skipped,
            "relationship_count": len(extracted),
        },
    }
    document.ingestion_status = "ready"
    db.commit()
    db.refresh(document)
    logger.info(
        "Ingested document %s (%s chunks, %s candidate relationships, mode=%s)",
        document.id,
        len(chunks),
        len(extracted),
        extraction_mode,
    )
    return IngestResult(
        document=document,
        chunk_count=len(chunks),
        extracted_relationships=len(extracted),
        extraction_mode=extraction_mode,
        extraction_model=extraction_model,
        llm_failures=llm_failures,
    )


def ingest_demo_document(
    db: Session,
    *,
    key: str,
    title: str,
    authors: list[str],
    year: int | None,
    venue: str | None,
    doi: str | None,
    url: str | None,
    abstract: str,
    source_type: str,
    access_url: str | None,
    metadata_provenance: str,
) -> Document:
    """Create a searchable record from a verified metadata/abstract record."""
    document_id = f"doc_{key}"
    document = Document(
        id=document_id,
        title=title,
        authors=authors,
        year=year,
        venue=venue,
        doi=doi,
        url=url,
        abstract=abstract,
        source_type=source_type,
        license=None,
        access_url=access_url,
        is_demo=True,
        ingestion_status="ready",
        page_count=1,
        document_metadata={
            "demo_key": key,
            "provenance": metadata_provenance,
            "source": "curated_demo_metadata",
            "abstract_only": True,
        },
    )
    db.add(document)
    db.flush()
    content = abstract.strip() or (
        f"Indexed metadata only. Title: {title}. No abstract was available in the "
        "retrieved OpenAlex/Crossref record. Full text has not been ingested."
    )
    embedder = get_embedder()
    vector = embedder.embed([content])[0]
    db.add(
        Chunk(
            id=f"chnk_{key}",
            document_id=document.id,
            chunk_index=0,
            content=content,
            page="Abstract" if abstract.strip() else "Metadata record",
            paragraph=1,
            embedding=serialize_embedding(vector),
            embedding_model=embedder.name,
        )
    )
    return document


def _parse_authors(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in re.split(r"[;,]", value) if part.strip()][:20]


def _parse_year(metadata: dict) -> int | None:
    for key in ("creationDate", "modDate"):
        raw = metadata.get(key)
        if isinstance(raw, str):
            match = re.search(r"(19|20)\d{2}", raw)
            if match:
                return int(match.group(0))
    return None
