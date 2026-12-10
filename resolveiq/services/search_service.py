"""Search and filtering over historical tickets (FR-07).

Owner: Prakash.

* query given     -> semantic search (embedding + Chroma where-filters) with similarity scores
* query omitted   -> SQL browse via ticket_repository.filter_tickets (similarity=None)
* Access filter ALWAYS applied server-side (Restricted only for security_analyst).
"""

from __future__ import annotations

from resolveiq.core.schemas import AccessContext, SearchFilters, SearchHit, SearchResponse
from resolveiq.data.ticket_preprocessor import clean_text
from resolveiq.database.ticket_repository import filter_tickets
from resolveiq.retrieval.similarity_search import search_by_text

OWNER = "Prakash"
MAX_LIMIT = 200


def search_tickets(
    query: str | None, filters: SearchFilters, access: AccessContext, limit: int = 50
) -> SearchResponse:
    """limit is 1..200 (validated by the API). Raises IndexNotBuilt for semantic search without an index."""
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    text = clean_text(query)[0] if query else ""

    if text:
        retrieval = search_by_text(text, access, filters, top_k=limit)
        hits = [SearchHit(ticket=m.ticket, similarity=m.similarity) for m in retrieval.matches]
        return SearchResponse(query=text, filters=filters, total=len(hits), hits=hits)

    tickets, total = filter_tickets(filters, access, limit=limit)
    return SearchResponse(query=None, filters=filters, total=total,
                          hits=[SearchHit(ticket=t, similarity=None) for t in tickets])
