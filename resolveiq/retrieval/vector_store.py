"""ChromaDB collection access.

Owner: Pranay.

`ticket_to_metadata` is implemented in the foundation because it is the shared
contract between the indexer (Pranay) and the retrieval filters (Prakash):
metadata keys and value TYPES must match exactly on both sides.

Collection requirements:
* name = settings.chroma_collection, persisted at settings.vector_index_path
* cosine space (Chroma's default is L2, so set it explicitly at creation)
* id = ticket_id; documents = build_embedding_text(ticket); embeddings = embed_texts(...)
* similarity = 1 - cosine distance
"""

from __future__ import annotations

from typing import Any

from resolveiq.core.errors import IndexNotBuilt
from resolveiq.core.schemas import HistoricalTicket
from resolveiq.core.settings import get_settings

OWNER = "Pranay"

# key -> Python type stored in Chroma (Chroma accepts str/int/float/bool only; no None)
METADATA_FIELDS: dict[str, type] = {
    "ticket_id": str,
    "status": str,
    "is_resolved": bool,
    "category": str,
    "subcategory": str,
    "affected_service": str,
    "environment": str,
    "assignment_group": str,
    "priority": str,
    "sensitivity": str,
    "root_cause_code": str,     # "" for open tickets
    "created_ts": int,          # Unix epoch seconds (UTC), for $gte/$lte date filters
}


def ticket_to_metadata(ticket: HistoricalTicket) -> dict[str, Any]:
    """Chroma metadata for one ticket. NEVER includes evaluation labels."""
    return {
        "ticket_id": ticket.ticket_id,
        "status": ticket.status.value,
        "is_resolved": ticket.is_resolved,
        "category": ticket.category,
        "subcategory": ticket.subcategory,
        "affected_service": ticket.affected_service,
        "environment": ticket.environment.value,
        "assignment_group": ticket.assignment_group,
        "priority": ticket.priority.value,
        "sensitivity": ticket.sensitivity.value,
        "root_cause_code": ticket.root_cause_code or "",
        "created_ts": int(ticket.created_at.timestamp()),
    }


COSINE_CONFIGURATION = {"hnsw": {"space": "cosine"}}
_CLIENTS: dict[str, Any] = {}


def get_client() -> Any:
    """One persistent Chroma client per index path (telemetry off)."""
    path = get_settings().vector_index_path
    key = str(path)
    if key not in _CLIENTS:
        import chromadb

        path.mkdir(parents=True, exist_ok=True)
        _CLIENTS[key] = chromadb.PersistentClient(
            path=key, settings=chromadb.Settings(anonymized_telemetry=False))
    return _CLIENTS[key]


def reset_clients() -> None:
    """Forget cached clients (tests that switch index paths)."""
    _CLIENTS.clear()


def collection_space(collection: Any) -> str | None:
    """Distance space the collection was created with ('cosine', 'l2', 'ip')."""
    config = getattr(collection, "configuration_json", None) or {}
    hnsw = config.get("hnsw") or {}
    return hnsw.get("space")


def create_collection(name: str, metadata: dict[str, Any] | None = None) -> Any:
    """Create a new cosine-space collection. We always pass our own embeddings."""
    return get_client().create_collection(
        name=name, configuration=COSINE_CONFIGURATION, metadata=metadata or {"purpose": "resolveiq history"},
        embedding_function=None)


def get_collection(create: bool = False) -> Any:
    """Return the persistent Chroma collection (cosine space).

    Raises IndexNotBuilt if it does not exist and create=False.
    """
    from chromadb.errors import NotFoundError

    name = get_settings().chroma_collection
    client = get_client()
    try:
        collection = client.get_collection(name=name, embedding_function=None)
    except (NotFoundError, ValueError) as exc:
        if not create:
            raise IndexNotBuilt(
                f"vector index collection {name!r} not found; run python -m resolveiq.retrieval.index_builder"
            ) from exc
        collection = create_collection(name)
    space = collection_space(collection)
    if space not in (None, "cosine"):
        raise IndexNotBuilt(f"collection {name!r} uses {space!r} distance; rebuild it with cosine")
    return collection
