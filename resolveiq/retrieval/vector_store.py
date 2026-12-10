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

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import HistoricalTicket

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


def get_collection(create: bool = False) -> Any:
    """Return the persistent Chroma collection (cosine space).

    Raises IndexNotBuilt if it does not exist and create=False.
    """
    not_implemented("get_collection", OWNER)
