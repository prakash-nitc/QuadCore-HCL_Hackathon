"""Deterministic citation and safety validation (FR-04).

Owner: Suryashis.

Rules (SOLUTION_DESIGN.md section 11.5):
* Every supporting_ticket_id must be in evidence.evidence; unknown IDs are removed
  and recorded in citation_violations.
* Paths with zero valid citations are dropped (dropped_paths += 1).
* Citation excerpts (root_cause, resolution_steps) are copied verbatim from the
  evidence ticket records loaded from SQLite, never from LLM text.
* Steps mentioning risky/privileged actions get risk_flags.
* Result has citations_validated=True.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import EvidenceAssessment, RecommendationResult

OWNER = "Suryashis"


def validate_citations(recommendation: RecommendationResult, evidence: EvidenceAssessment) -> RecommendationResult:
    """Return a NEW validated RecommendationResult. Pure function, never raises for bad citations."""
    not_implemented("validate_citations", OWNER)
