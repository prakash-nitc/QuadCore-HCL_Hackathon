"""Duplicate detection against OPEN tickets (FR-02).

Owner: Prakash.

Rule (SOLUTION_DESIGN.md section 10.3), thresholds from settings.thresholds.retrieval:
  status in (Open, In Progress)
  AND same affected_service (case-insensitive)
  AND |created_at difference| <= duplicate_window_hours
  AND similarity >= duplicate_threshold
Never uses the evaluation field duplicate_of.
"""

from __future__ import annotations

from datetime import datetime

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import DuplicateCandidate, PreprocessedTicket, RetrievalResult

OWNER = "Prakash"


def detect_duplicates(
    ticket: PreprocessedTicket, retrieval: RetrievalResult, now: datetime | None = None
) -> list[DuplicateCandidate]:
    """Pure function. `now` is used when ticket.created_at is missing. Sorted by similarity desc."""
    not_implemented("detect_duplicates", OWNER)
