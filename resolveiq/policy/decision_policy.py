"""Rule-based decision policy (FR-05). No LLM involvement.

Owner: Suryashis.

Decision order (SOLUTION_DESIGN.md section 12.3):
1. completeness == Insufficient                       -> REQUEST_INFO
2. no evidence (evidence None or not sufficient)       -> ESCALATE
3. no validated path with >= 1 citation                -> ESCALATE (or extractive fallback + caution)
4. evidence.agreement == Conflicting                   -> REVIEW_ALTERNATIVES
5. confidence != High or evidence.strength != Strong   -> RECOMMEND_WITH_CAUTION
6. otherwise                                           -> RECOMMEND
Then: priority P1 or category "Security Incident" -> mandatory_escalation=True.
Duplicates (open tickets) are listed in duplicate_of_open regardless of action.
Every result carries human-readable reasons naming the rule(s) that fired.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import (
    ClassificationConfidence,
    ClassificationResult,
    Completeness,
    DecisionResult,
    DuplicateCandidate,
    EvidenceAssessment,
    PriorityResult,
    RecommendationResult,
)

OWNER = "Suryashis"


def decide_action(
    *,
    completeness: Completeness,
    classification: ClassificationResult | None,
    confidence: ClassificationConfidence | None,
    priority: PriorityResult,
    evidence: EvidenceAssessment | None,
    recommendation: RecommendationResult | None,
    duplicates: list[DuplicateCandidate],
    degraded_mode: bool = False,
) -> DecisionResult:
    """Pure function. Never raises for valid inputs."""
    not_implemented("decide_action", OWNER)
