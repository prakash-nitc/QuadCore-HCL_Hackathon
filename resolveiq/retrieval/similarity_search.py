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

How the orchestrator uses it (two status-filtered searches, so resolved history can
never crowd open duplicate candidates out of a single top-k):

    evidence_retrieval  = retrieve_resolved_tickets(pre, access, filters)   # -> assess_evidence
    duplicate_retrieval = retrieve_open_tickets(pre, access)                 # -> detect_duplicates
"""

from __future__ import annotations

import logging
from typing import Any

from resolveiq.ai.embedding_service import embed_text
from resolveiq.core.access import allowed_sensitivities
from resolveiq.core.errors import IndexNotBuilt
from resolveiq.core.schemas import (
    ACTIVE_STATUSES,
    RESOLVED_STATUSES,
    AccessContext,
    HistoricalTicket,
    PreprocessedTicket,
    RetrievalResult,
    RetrievedTicket,
    SearchFilters,
    TicketStatus,
)
from resolveiq.core.settings import get_settings
from resolveiq.database.ticket_repository import get_tickets_by_ids
from resolveiq.retrieval.vector_store import get_collection

OWNER = "Prakash"
log = logging.getLogger(__name__)
OVERFETCH = 5   # extra candidates so tickets dropped by the SQLite re-check do not shrink top-k


# --------------------------------------------------------------------------- filters
def build_chroma_where(filters: SearchFilters | None, access: AccessContext) -> dict[str, Any]:
    """Chroma `where` clause: access restriction (always) + analyst filters (optional)."""
    conditions: list[dict[str, Any]] = [
        {"sensitivity": {"$in": [s.value for s in allowed_sensitivities(access)]}}
    ]
    if filters is not None:
        for field, value in (
            ("category", filters.category),
            ("subcategory", filters.subcategory),
            ("affected_service", filters.affected_service),
            ("assignment_group", filters.assignment_group),
            ("environment", filters.environment.value if filters.environment else None),
        ):
            if value is not None:
                conditions.append({field: {"$eq": value}})
        if filters.status:
            conditions.append({"status": {"$in": [s.value for s in filters.status]}})
        if filters.created_from is not None:
            conditions.append({"created_ts": {"$gte": int(filters.created_from.timestamp())}})
        if filters.created_to is not None:
            conditions.append({"created_ts": {"$lte": int(filters.created_to.timestamp())}})
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def matches_filters(ticket: HistoricalTicket, filters: SearchFilters | None) -> bool:
    """Re-apply SearchFilters to the authoritative SQLite record (index metadata may be stale)."""
    if filters is None:
        return True
    checks = (
        (filters.category, ticket.category),
        (filters.subcategory, ticket.subcategory),
        (filters.affected_service, ticket.affected_service),
        (filters.assignment_group, ticket.assignment_group),
        (filters.environment, ticket.environment),
    )
    if any(wanted is not None and wanted != actual for wanted, actual in checks):
        return False
    if filters.status and ticket.status not in filters.status:
        return False
    if filters.created_from is not None and ticket.created_at < filters.created_from:
        return False
    if filters.created_to is not None and ticket.created_at > filters.created_to:
        return False
    return True


def with_status(filters: SearchFilters | None, statuses: frozenset[TicketStatus]) -> SearchFilters:
    """Copy of `filters` restricted to `statuses` (intersected with any analyst status filter)."""
    base = filters or SearchFilters()
    wanted = [s for s in TicketStatus if s in statuses and (not base.status or s in base.status)]
    return base.model_copy(update={"status": wanted})


# --------------------------------------------------------------------------- search
def search_by_text(
    query_text: str, access: AccessContext, filters: SearchFilters | None = None, top_k: int | None = None
) -> RetrievalResult:
    """Embed `query_text` and return ranked, access-checked matches (used by retrieval and search)."""
    if not query_text or not query_text.strip():
        raise ValueError("query text is empty")
    top_k = top_k or get_settings().thresholds.retrieval.top_k_retrieve
    if top_k < 1:
        raise ValueError("top_k must be >= 1")
    if filters is not None and filters.status == []:
        # an empty status intersection can match nothing
        return _result(query_text, top_k, filters, [], None)

    collection = get_collection()
    if collection.count() == 0:
        raise IndexNotBuilt("vector index is empty; run python -m resolveiq.retrieval.index_builder")
    index_version = (collection.metadata or {}).get("index_version")

    vector = embed_text(query_text)
    raw = collection.query(
        query_embeddings=[vector],
        n_results=min(top_k + OVERFETCH, collection.count()),
        where=build_chroma_where(filters, access),
        include=["distances", "metadatas"],
    )
    ids: list[str] = raw["ids"][0] if raw.get("ids") else []
    distances: list[float] = raw["distances"][0] if raw.get("distances") else []

    records = get_tickets_by_ids(ids, access)   # source of truth + access re-check
    scored: list[tuple[float, HistoricalTicket]] = []
    dropped = 0
    for ticket_id, distance in zip(ids, distances):
        ticket = records.get(ticket_id)
        if ticket is None or not matches_filters(ticket, filters):
            dropped += 1           # stale index entry, hidden ticket, or metadata out of date
            continue
        similarity = max(-1.0, min(1.0, 1.0 - float(distance)))
        scored.append((similarity, ticket))
    if dropped:
        log.warning("retrieval dropped %d index hits not confirmed by SQLite", dropped)

    scored.sort(key=lambda pair: (-pair[0], pair[1].ticket_id))
    matches = [RetrievedTicket(ticket=t, similarity=round(s, 6), rank=i)
               for i, (s, t) in enumerate(scored[:top_k], start=1)]
    return _result(query_text, top_k, filters, matches, index_version)


def _result(query_text, top_k, filters, matches, index_version) -> RetrievalResult:
    return RetrievalResult(query_text=query_text, top_k=top_k, filters=filters, matches=matches,
                           embedding_model=get_settings().embedding_model, index_version=index_version)


def retrieve_similar_tickets(
    ticket: PreprocessedTicket,
    access: AccessContext,
    filters: SearchFilters | None = None,
    top_k: int | None = None,
) -> RetrievalResult:
    """Ranked matches (similarity descending, ranks 1..n).

    Raises IndexNotBuilt if the collection is missing/empty, EmbeddingError on model failure.
    """
    return search_by_text(ticket.embedding_text, access, filters, top_k)


def retrieve_resolved_tickets(
    ticket: PreprocessedTicket, access: AccessContext, filters: SearchFilters | None = None,
    top_k: int | None = None,
) -> RetrievalResult:
    """Resolved/Closed history only: the evidence pool for assess_evidence()."""
    return retrieve_similar_tickets(ticket, access, with_status(filters, RESOLVED_STATUSES), top_k)


def retrieve_open_tickets(
    ticket: PreprocessedTicket, access: AccessContext, filters: SearchFilters | None = None,
    top_k: int | None = None,
) -> RetrievalResult:
    """Open/In Progress tickets only: the candidate pool for detect_duplicates()."""
    return retrieve_similar_tickets(ticket, access, with_status(filters, ACTIVE_STATUSES), top_k)
