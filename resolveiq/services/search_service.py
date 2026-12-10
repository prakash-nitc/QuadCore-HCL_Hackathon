"""Search and filtering over historical tickets (FR-07).

Owner: Prakash.

* query given     -> semantic search (embedding + Chroma where-filters) with similarity scores
* query omitted   -> SQL browse via ticket_repository.filter_tickets (similarity=None)
* Access filter ALWAYS applied server-side (Restricted only for security_analyst).
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import AccessContext, SearchFilters, SearchResponse

OWNER = "Prakash"


def search_tickets(
    query: str | None, filters: SearchFilters, access: AccessContext, limit: int = 50
) -> SearchResponse:
    """limit is 1..200 (validated by the API). Raises IndexNotBuilt for semantic search without an index."""
    not_implemented("search_tickets", OWNER)
