"""Sentence-Transformers embedding service (all-MiniLM-L6-v2, local CPU).

Owner: Pranay. Used by: index_builder (Pranay), similarity_search (Prakash).

Implementation requirements:
* Load settings.embedding_model once (lazy, cached). Import sentence_transformers
  inside the loader so importing this module stays cheap.
* Return L2-normalised vectors of length settings.embedding_dimension (384).
* Deterministic for the same input.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented

OWNER = "Pranay"


def embed_text(text: str) -> list[float]:
    """Embed one text. Raises ValueError for empty text, EmbeddingError if the model fails."""
    not_implemented("embed_text", OWNER)


def embed_texts(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    """Embed many texts, preserving order. Same errors as embed_text. Empty list -> []."""
    not_implemented("embed_texts", OWNER)
