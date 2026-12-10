"""Semantic retrieval of similar historical tickets (FR-02).

Owner: Prakash.

Implementation requirements (SOLUTION_DESIGN.md section 10.2):
* Query text = PreprocessedTicket.embedding_text (same template as the index).
* Cosine top-k (default settings.thresholds.retrieval.top_k_retrieve).
* ALWAYS apply the access filter: sensitivity IN allowed_sensitivities(access),
  inside the Chroma `where` clause (not after the fact).
* Apply optional analyst SearchFilters. NEVER filter by the predicted category.
* Load full records from SQLite via ticket_repository.get_tickets_by_ids(ids, access)
  (source of truth; re-checks access).
* Return all statuses; evidence/duplicate logic decides what to use.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import AccessContext, PreprocessedTicket, RetrievalResult, SearchFilters

OWNER = "Prakash"


def retrieve_similar_tickets(
    ticket: PreprocessedTicket,
    access: AccessContext,
    filters: SearchFilters | None = None,
    top_k: int | None = None,
) -> RetrievalResult:
    """Ranked matches (similarity descending, ranks 1..n).

    Raises IndexNotBuilt if the collection is missing/empty, EmbeddingError on model failure.
    """
    not_implemented("retrieve_similar_tickets", OWNER)
