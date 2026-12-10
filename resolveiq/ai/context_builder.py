"""Builds the RAG prompt context from assessed evidence.

Owner: Suryashis.

Each evidence ticket becomes a delimited block labelled with its ticket_id,
similarity, resolved date and root_cause_code (SOLUTION_DESIGN.md section 11.2).
Only `EvidenceAssessment.evidence` is used: never below_floor tickets, never open
tickets. Evidence was already access-filtered by retrieval, so restricted tickets
reach the context only for authorised callers.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import EvidenceAssessment, PreprocessedTicket

OWNER = "Suryashis"


def build_evidence_context(ticket: PreprocessedTicket, evidence: EvidenceAssessment) -> str:
    """Return the user-prompt text (ticket + evidence blocks). Raises InsufficientEvidence if empty."""
    not_implemented("build_evidence_context", OWNER)
