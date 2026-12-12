"""Retrieval-augmented evidence search with extractive local mode."""
from __future__ import annotations

import logging
import re

import numpy as np
from sqlalchemy.orm import Session, joinedload

from ..models import Chunk, Document
from ..schemas import RagCitation, RagRequest, RagResponse
from .embeddings import cosine_scores, deserialize_embedding, get_embedder
from .llm import LLMValidationError, get_llm_client
from ..config import settings

logger = logging.getLogger(__name__)


def _tokens(text: str) -> set[str]:
    return {
        token.lower()
        for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_\-]{2,}", text)
        if token.lower() not in {"the", "and", "that", "with", "from", "this", "which"}
    }


def search_chunks(
    db: Session,
    query: str,
    top_k: int = 5,
    document_ids: list[str] | None = None,
) -> list[tuple[Chunk, float]]:
    q = db.query(Chunk).options(joinedload(Chunk.document))
    if document_ids:
        q = q.filter(Chunk.document_id.in_(document_ids))
    chunks = q.all()
    if not chunks:
        return []
    embedder = get_embedder()
    query_vector = embedder.embed([query])[0]
    vectors = []
    usable: list[Chunk] = []
    for chunk in chunks:
        vector = deserialize_embedding(chunk.embedding)
        if vector is not None and vector.shape[0] == query_vector.shape[0]:
            vectors.append(vector)
            usable.append(chunk)
    if not vectors:
        return []
    matrix = np.vstack(vectors)
    semantic = cosine_scores(query_vector, matrix)
    query_terms = _tokens(query)
    hybrid = []
    for index, chunk in enumerate(usable):
        overlap = 0.0
        if query_terms:
            chunk_terms = _tokens(chunk.content)
            overlap = len(query_terms & chunk_terms) / len(query_terms)
        score = float(0.72 * max(0.0, semantic[index]) + 0.28 * overlap)
        hybrid.append((chunk, score))
    hybrid.sort(key=lambda pair: pair[1], reverse=True)
    return hybrid[: top_k * 2]


def query_evidence(db: Session, request: RagRequest) -> RagResponse:
    results = search_chunks(db, request.query, request.top_k, request.document_ids)
    if not results:
        return RagResponse(
            answer="No indexed evidence matched this query. Upload a document or broaden the query.",
            mode="extractive-local",
            citations=[],
            caveat="No synthesis was generated because no source passages were retrieved.",
        )
    citations = []
    for chunk, score in results[: request.top_k]:
        doc: Document = chunk.document
        excerpt = chunk.content.strip()
        if len(excerpt) > 900:
            excerpt = excerpt[:897].rsplit(" ", 1)[0] + "..."
        citations.append(
            RagCitation(
                chunk_id=chunk.id,
                document_id=doc.id,
                document_title=doc.title,
                authors=doc.authors or [],
                year=doc.year,
                doi=doc.doi,
                page=chunk.page,
                excerpt=excerpt,
                score=round(score, 4),
            )
        )

    if settings.llm_configured:
        try:
            client = get_llm_client()
            evidence_block = "\n\n".join(
                f"[{citation.chunk_id}] {citation.document_title} ({citation.year or 'n.d.'}), "
                f"{citation.page or 'page unknown'}: {citation.excerpt}"
                for citation in citations
            )
            system_prompt = (
                "You are an evidence-bound scientific assistant. Answer only from the supplied passages. "
                "Every factual sentence must end with one or more source ids in square brackets. "
                "If the passages do not answer the question, say that the evidence is insufficient. "
                "Do not create titles, DOIs, quotations or numeric values."
            )
            user_prompt = f"QUESTION: {request.query}\n\nPASSAGES:\n{evidence_block}"
            answer = client.complete(system_prompt, user_prompt, temperature=0.0)
            if not re.search(r"\[[a-zA-Z0-9_\-]+\]", answer):
                # One corrective re-ask; some models drop bracket markers on the first pass.
                answer = client.complete(
                    system_prompt,
                    user_prompt
                    + "\n\nRewrite the answer. Every factual sentence MUST end with the exact "
                    "bracketed chunk id from the passages, for example [chk_abc123]. "
                    "Do not omit the brackets.",
                    temperature=0.0,
                )
            if not re.search(r"\[[a-zA-Z0-9_\-]+\]", answer):
                raise LLMValidationError("Answer did not include source identifiers.")
            return RagResponse(
                answer=answer.strip(),
                mode="provider-grounded",
                citations=citations,
                caveat="Provider output was citation-checked structurally, but every claim still needs source review.",
                provider_model=settings.llm_model,
            )
        except Exception as exc:
            logger.warning("Grounded LLM answer unavailable; returning extractive mode: %s", exc)

    quotes = []
    for citation in citations[: min(3, len(citations))]:
        quotes.append(
            f"“{citation.excerpt}” — {citation.document_title} ({citation.year or 'n.d.'}), {citation.page or 'page unknown'}."
        )
    answer = (
        "Extractive evidence mode. These are retrieved passages, not an AI-written conclusion:\n\n"
        + "\n\n".join(quotes)
    )
    return RagResponse(
        answer=answer,
        mode="extractive-local",
        citations=citations,
        caveat=(
            "Local mode performs retrieval and quotation only; it does not synthesize a novel causal claim. "
            "Review full sources and contradictory evidence before acting."
        ),
    )
