"""Shared pytest setup.

Every test runs against a throw-away SQLite file, Chroma folder and dataset folder in
tmp_path, so tests never touch storage/ or datasets/. Tests that need the committed
dataset read REAL_DATASET_DIR explicitly. Tests that need the real built index use the
`live_index` fixture, which skips when storage/ has not been built.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from resolveiq.core.settings import PROJECT_ROOT, get_settings

REAL_DATASET_DIR = PROJECT_ROOT / "datasets"
REAL_DB = PROJECT_ROOT / "storage" / "resolveiq.db"
REAL_INDEX = PROJECT_ROOT / "storage" / "chroma"


def _reset_caches() -> None:
    get_settings.cache_clear()
    from resolveiq.retrieval import vector_store

    vector_store.reset_clients()


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RESOLVEIQ_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("RESOLVEIQ_VECTOR_INDEX_PATH", str(tmp_path / "chroma"))
    monkeypatch.setenv("RESOLVEIQ_DATASET_DIR", str(tmp_path / "datasets"))
    monkeypatch.setenv("RESOLVEIQ_CHROMA_COLLECTION", "test_tickets")
    _reset_caches()
    yield tmp_path
    _reset_caches()


@pytest.fixture
def live_index(monkeypatch: pytest.MonkeyPatch):
    """Point settings at the real seeded DB + built index (read-only use). Skips if not built."""
    if not (REAL_DB.exists() and REAL_INDEX.exists()):
        pytest.skip("real storage not built: run seed + index_builder first")
    monkeypatch.setenv("RESOLVEIQ_DB_PATH", str(REAL_DB))
    monkeypatch.setenv("RESOLVEIQ_VECTOR_INDEX_PATH", str(REAL_INDEX))
    monkeypatch.setenv("RESOLVEIQ_DATASET_DIR", str(REAL_DATASET_DIR))
    monkeypatch.delenv("RESOLVEIQ_CHROMA_COLLECTION", raising=False)
    _reset_caches()
    from resolveiq.core.errors import IndexNotBuilt
    from resolveiq.retrieval.vector_store import get_collection

    try:
        if get_collection().count() == 0:
            pytest.skip("real index is empty")
    except IndexNotBuilt:
        pytest.skip("real index not built")
    yield
    _reset_caches()


@pytest.fixture(scope="session")
def embedder_available() -> bool:
    try:
        from resolveiq.ai.embedding_service import get_model

        get_model()
        return True
    except Exception:  # noqa: BLE001
        return False


def requires_embedder(available: bool) -> None:
    if not available:
        pytest.skip("embedding model not available offline")

