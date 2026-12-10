"""Evidence sufficiency, grouping and agreement (FR-03, FR-05).

Owner: Prakash.

Rules (SOLUTION_DESIGN.md sections 10.2 and 12.1), thresholds from settings.thresholds:
* evidence = resolved matches with similarity >= evidence_floor, best first,
  at most max_evidence_for_llm; other resolved matches go to below_floor.
* group evidence by root_cause_code (deterministic, no LLM); share = similarity-weighted.
* agreement = Consistent if dominant share >= agreement_ratio_min, else Conflicting.
* strength = Strong if top_similarity >= strong_min_top_similarity and
  len(evidence) >= strong_min_matches; Weak if any evidence; else None.
* recurrence_count = number of evidence tickets in the dominant group.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import EvidenceAssessment, RetrievalResult

OWNER = "Prakash"


def assess_evidence(retrieval: RetrievalResult) -> EvidenceAssessment:
    """Pure function. Never raises for empty retrieval (returns sufficient=False, strength=None)."""
    not_implemented("assess_evidence", OWNER)
