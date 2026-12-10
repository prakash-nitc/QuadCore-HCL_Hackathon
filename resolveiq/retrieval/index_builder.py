"""Builds the ChromaDB index from the HISTORY split only.

Owner: Pranay.

Run: python -m resolveiq.retrieval.index_builder
Never index dev/test/special evaluation tickets (leakage).

Safe rebuild: vectors are written into a temporary collection, its count is verified,
and only then is the live collection replaced (delete old + rename temp). A failure
part-way leaves the previous index untouched.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from resolveiq.ai.embedding_service import embed_texts
from resolveiq.core.errors import DataValidationError, IndexNotBuilt
from resolveiq.core.schemas import HistoricalTicket, IndexBuildReport
from resolveiq.core.settings import get_settings
from resolveiq.data.ticket_preprocessor import index_text
from resolveiq.database.database import to_db_timestamp, utc_now
from resolveiq.retrieval.vector_store import create_collection, get_client, get_collection, ticket_to_metadata

OWNER = "Pranay"


def compute_index_version(ids: list[str], texts: list[str]) -> str:
    digest = hashlib.sha256()
    for ticket_id, text in sorted(zip(ids, texts)):
        digest.update(f"{ticket_id}\t{text}\n".encode("utf-8"))
    return f"idx-{digest.hexdigest()[:16]}"


def _write(collection, ids, texts, vectors, metadatas) -> None:
    batch = max(1, min(get_client().get_max_batch_size(), 2000))
    for start in range(0, len(ids), batch):
        end = start + batch
        collection.upsert(ids=ids[start:end], documents=texts[start:end],
                          embeddings=vectors[start:end], metadatas=metadatas[start:end])


def build_vector_index(tickets: Iterable[HistoricalTicket], *, rebuild: bool = False) -> IndexBuildReport:
    """Embed build_embedding_text(ticket) for every ticket and upsert with ticket_to_metadata().

    rebuild=True drops and recreates the collection first. index_version = checksum of the
    indexed ticket IDs + texts; also stored in schema_meta('index_version').
    Raises EmbeddingError on model failure; nothing is half-written on failure when rebuild=True.
    """
    tickets = list(tickets)
    if not tickets:
        raise DataValidationError("no historical tickets to index; seed the database first")
    ids = [t.ticket_id for t in tickets]
    if len(set(ids)) != len(ids):
        raise DataValidationError("duplicate ticket IDs in index input")

    settings = get_settings()
    texts = [index_text(t) for t in tickets]            # same cleaning + text as query side
    metadatas = [ticket_to_metadata(t) for t in tickets]
    vectors = embed_texts(texts)                         # fails before anything is written
    version = compute_index_version(ids, texts)
    built_at = utc_now().replace(microsecond=0)
    info = {"embedding_model": settings.embedding_model, "index_version": version,
            "built_at": to_db_timestamp(built_at), "data_source": "history split only"}

    client = get_client()
    name = settings.chroma_collection
    if rebuild:
        temp = f"{name}__build"
        if temp in [c if isinstance(c, str) else c.name for c in client.list_collections()]:
            client.delete_collection(temp)
        collection = create_collection(temp, metadata=info)
        try:
            _write(collection, ids, texts, vectors, metadatas)
            if collection.count() != len(ids):
                raise IndexNotBuilt(f"temporary index holds {collection.count()} vectors, expected {len(ids)}")
        except Exception:
            client.delete_collection(temp)
            raise
        try:
            client.delete_collection(name)
        except Exception:  # noqa: BLE001 - nothing to replace yet
            pass
        collection.modify(name=name)
        collection = get_collection()
    else:
        collection = get_collection(create=True)
        _write(collection, ids, texts, vectors, metadatas)
        collection.modify(metadata={**(collection.metadata or {}), **info})

    count = collection.count()
    if rebuild and count != len(ids):
        raise IndexNotBuilt(f"index holds {count} vectors, expected {len(ids)}")

    from resolveiq.database import ticket_repository as repo   # local import: avoid a hard DB dependency

    repo.set_meta("index_version", version)
    return IndexBuildReport(collection=name, tickets_indexed=count, embedding_model=settings.embedding_model,
                            index_version=version, built_at=built_at)


def index_status() -> dict:
    """Collection name, vector count and stored build metadata (raises IndexNotBuilt)."""
    collection = get_collection()
    return {"collection": collection.name, "count": collection.count(), **(collection.metadata or {})}


if __name__ == "__main__":
    from resolveiq.database.ticket_repository import list_history_tickets

    print(build_vector_index(list_history_tickets(), rebuild=True).model_dump_json(indent=2))
