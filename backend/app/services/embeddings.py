"""Deterministic local embeddings with optional Sentence Transformers support.

The default hashing encoder is intentionally simple and offline. It gives the
retrieval layer useful lexical/character similarity without requiring a model
download, API key, or network access. Production deployments can set
PARADOX_EMBEDDING_BACKEND=sentence-transformers and install the optional extra.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import Protocol

import numpy as np

from ..config import settings

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_\-]{1,}", re.IGNORECASE)
_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "into",
    "are",
    "was",
    "were",
    "has",
    "have",
    "had",
    "not",
    "but",
    "can",
    "may",
    "our",
    "their",
    "its",
    "which",
    "where",
    "when",
    "than",
    "then",
    "also",
    "such",
    "been",
    "being",
}


class Embedder(Protocol):
    name: str
    dimensions: int

    def embed(self, texts: list[str]) -> np.ndarray: ...


class HashEmbedder:
    """Hashing-trick TF encoder over words, word bigrams and character trigrams."""

    def __init__(self, dimensions: int | None = None) -> None:
        self.dimensions = dimensions or settings.embedding_dimensions
        self.name = f"hash-{self.dimensions}"

    @staticmethod
    def _bucket(term: str, dimensions: int) -> tuple[int, float]:
        digest = hashlib.blake2b(term.encode("utf-8"), digest_size=8).digest()
        value = int.from_bytes(digest, "little")
        index = value % dimensions
        sign = 1.0 if (value >> 63) & 1 else -1.0
        return index, sign

    def embed(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), self.dimensions), dtype=np.float32)
        for row, text in enumerate(texts):
            tokens = [
                token.lower()
                for token in _TOKEN_RE.findall(text)
                if token.lower() not in _STOPWORDS
            ]
            terms: list[str] = []
            terms.extend(tokens)
            terms.extend(f"{a}_{b}" for a, b in zip(tokens, tokens[1:]))
            for token in tokens:
                if len(token) > 3:
                    padded = f"#{token}#"
                    terms.extend(padded[i : i + 3] for i in range(len(padded) - 2))
            counts: dict[str, int] = {}
            for term in terms:
                counts[term] = counts.get(term, 0) + 1
            for term, count in counts.items():
                index, sign = self._bucket(term, self.dimensions)
                weight = 1.0 + math.log1p(count)
                matrix[row, index] += sign * weight
            norm = float(np.linalg.norm(matrix[row]))
            if norm > 0:
                matrix[row] /= norm
        return matrix


class SentenceTransformerEmbedder:
    """Optional encoder loaded only when explicitly configured and installed."""

    def __init__(self) -> None:
        from sentence_transformers import SentenceTransformer  # type: ignore

        self._model = SentenceTransformer(settings.embedding_model)
        self.dimensions = int(self._model.get_sentence_embedding_dimension())
        self.name = settings.embedding_model

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return np.asarray(vectors, dtype=np.float32)


_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is not None:
        return _embedder
    if settings.embedding_backend.lower() in {"sentence-transformers", "sentence_transformers"}:
        try:
            _embedder = SentenceTransformerEmbedder()
            logger.info("Using Sentence Transformers embedding model: %s", _embedder.name)
            return _embedder
        except Exception as exc:  # optional dependency or model download failure
            logger.warning(
                "Sentence-transformers unavailable (%s); falling back to deterministic hash embeddings.",
                exc,
            )
    _embedder = HashEmbedder()
    logger.info("Using deterministic hash embeddings: %s", _embedder.name)
    return _embedder


def serialize_embedding(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def deserialize_embedding(payload: bytes | None) -> np.ndarray | None:
    if not payload:
        return None
    return np.frombuffer(payload, dtype=np.float32)


def cosine_scores(query: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    if matrix.size == 0:
        return np.array([], dtype=np.float32)
    q = query.astype(np.float32)
    q_norm = float(np.linalg.norm(q))
    if q_norm == 0:
        return np.zeros(matrix.shape[0], dtype=np.float32)
    q = q / q_norm
    norms = np.linalg.norm(matrix, axis=1)
    norms[norms == 0] = 1.0
    return (matrix @ q) / norms
