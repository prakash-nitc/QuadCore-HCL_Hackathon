"""Sentence-Transformers embedding service (all-MiniLM-L6-v2, local CPU).

Owner: Pranay. Used by: index_builder (Pranay), similarity_search (Prakash).

Implementation requirements:
* Load settings.embedding_model once (lazy, cached). Import sentence_transformers
  inside the loader so importing this module stays cheap.
* Return L2-normalised vectors of length settings.embedding_dimension (384).
* Deterministic for the same input.

The model is loaded from the local Hugging Face cache first (no network call);
only if it is not cached is it downloaded once.
"""

from __future__ import annotations

import os
import threading
from typing import Any

from resolveiq.core.errors import EmbeddingError
from resolveiq.core.settings import get_settings

OWNER = "Pranay"
_MODEL: Any = None
_MODEL_NAME: str | None = None
_LOCK = threading.Lock()


def _quiet_libraries() -> None:
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    try:
        from transformers.utils import logging as hf_logging

        hf_logging.set_verbosity_error()
        hf_logging.disable_progress_bar()
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


def get_model() -> Any:
    """Load the embedding model once per process (thread-safe)."""
    global _MODEL, _MODEL_NAME
    name = get_settings().embedding_model
    if _MODEL is not None and _MODEL_NAME == name:
        return _MODEL
    with _LOCK:
        if _MODEL is not None and _MODEL_NAME == name:
            return _MODEL
        _quiet_libraries()
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingError("sentence-transformers is not installed (pip install -r requirements.txt)") from exc
        try:
            try:
                model = SentenceTransformer(name, device="cpu", local_files_only=True)
            except Exception:  # noqa: BLE001 - not cached yet: download once
                model = SentenceTransformer(name, device="cpu")
        except Exception as exc:  # noqa: BLE001
            raise EmbeddingError(f"could not load embedding model {name!r}: {exc}") from exc
        dim = model.get_sentence_embedding_dimension()
        if dim != get_settings().embedding_dimension:
            raise EmbeddingError(f"model {name!r} returns {dim}-dim vectors, expected "
                                 f"{get_settings().embedding_dimension}")
        _MODEL, _MODEL_NAME = model, name
        return model


def _check(texts: list[str]) -> None:
    for i, text in enumerate(texts):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"text #{i} is empty; nothing to embed")


def embed_texts(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    """Embed many texts, preserving order. Same errors as embed_text. Empty list -> []."""
    if not texts:
        return []
    texts = list(texts)
    _check(texts)
    model = get_model()
    try:
        vectors = model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                               convert_to_numpy=True, show_progress_bar=False)
    except Exception as exc:  # noqa: BLE001
        raise EmbeddingError(f"embedding failed: {exc}") from exc
    return [[float(x) for x in row] for row in vectors]


def embed_text(text: str) -> list[float]:
    """Embed one text. Raises ValueError for empty text, EmbeddingError if the model fails."""
    return embed_texts([text])[0]
