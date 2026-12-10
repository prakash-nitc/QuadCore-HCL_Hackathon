"""Duplicate detection against OPEN tickets (FR-02).

Owner: Prakash.

Rule (SOLUTION_DESIGN.md section 10.3), thresholds from settings.thresholds.retrieval:
  status in (Open, In Progress)
  AND same affected_service (case-insensitive)
  AND |created_at difference| <= duplicate_window_hours
  AND similarity >= duplicate_threshold
  AND environments compatible (equal, or unknown on the incoming ticket)
  AND a different ticket ID
Never uses the evaluation field duplicate_of.

Feed it the result of similarity_search.retrieve_open_tickets(), not a mixed-status
search, so resolved history cannot push open candidates out of the top-k.
"""

from __future__ import annotations

from datetime import datetime, timezone

from resolveiq.core.schemas import ACTIVE_STATUSES, DuplicateCandidate, PreprocessedTicket, RetrievalResult
from resolveiq.core.settings import get_settings

OWNER = "Prakash"


def _norm(value: str | None) -> str:
    return " ".join((value or "").split()).casefold()


def detect_duplicates(
    ticket: PreprocessedTicket, retrieval: RetrievalResult, now: datetime | None = None
) -> list[DuplicateCandidate]:
    """Pure function. `now` is used when ticket.created_at is missing. Sorted by similarity desc."""
    return find_duplicate_candidates(ticket, retrieval, now,
                                     threshold=get_settings().thresholds.retrieval.duplicate_threshold)


def find_duplicate_candidates(
    ticket: PreprocessedTicket, retrieval: RetrievalResult, now: datetime | None = None, *, threshold: float
) -> list[DuplicateCandidate]:
    """detect_duplicates() with an explicit similarity threshold (used by dev-set calibration)."""
    rules = get_settings().thresholds.retrieval
    incoming = ticket.ticket
    service = _norm(incoming.affected_service)
    if not service:
        return []   # cannot confirm "same service": never guess a duplicate
    reference = incoming.created_at or now or datetime.now(timezone.utc)

    candidates: list[DuplicateCandidate] = []
    for match in retrieval.matches:
        other = match.ticket
        if other.status not in ACTIVE_STATUSES or other.ticket_id == incoming.ticket_id:
            continue
        if _norm(other.affected_service) != service:
            continue
        if incoming.environment is not None and other.environment != incoming.environment:
            continue
        if match.similarity < threshold:
            continue
        hours_apart = abs((reference - other.created_at).total_seconds()) / 3600
        if hours_apart > rules.duplicate_window_hours:
            continue
        reasons = [
            f"Ticket is {other.status.value} (not yet resolved).",
            f"Same affected service: {other.affected_service}.",
            f"Similarity {match.similarity:.2f} >= duplicate threshold {threshold:.2f}.",
            f"Created {hours_apart:.1f} h apart (window {rules.duplicate_window_hours:g} h).",
        ]
        if incoming.environment is not None:
            reasons.append(f"Same environment: {other.environment.value}.")
        candidates.append(DuplicateCandidate(
            ticket_id=other.ticket_id, title=other.title, affected_service=other.affected_service,
            status=other.status, created_at=other.created_at, similarity=match.similarity,
            hours_apart=round(hours_apart, 2), reasons=reasons,
        ))
    candidates.sort(key=lambda c: (-c.similarity, c.ticket_id))
    return candidates
