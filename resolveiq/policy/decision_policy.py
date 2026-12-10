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

from resolveiq.core.schemas import (
    ClassificationConfidence,
    ClassificationResult,
    Completeness,
    ConfidenceBand,
    DecisionAction,
    DecisionResult,
    DuplicateCandidate,
    EvidenceAgreement,
    EvidenceAssessment,
    EvidenceStrength,
    Priority,
    PriorityResult,
    RecommendationResult,
)
from resolveiq.core.settings import get_settings

OWNER = "Suryashis"
SECURITY = "Security Incident"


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
    reasons: list[str] = []
    valid_paths = [p for p in (recommendation.resolution_paths if recommendation else [])
                   if recommendation.citations_validated and p.citations]

    if completeness == Completeness.INSUFFICIENT:
        action = DecisionAction.REQUEST_INFO
        reasons.append("Rule 1: the ticket does not contain enough information; ask the user for details "
                       "(affected service, error message, who is affected).")
    elif evidence is None or not evidence.sufficient:
        action = DecisionAction.ESCALATE
        reasons.append("Rule 2: no resolved historical ticket is similar enough to support a recommendation; "
                       "escalate to a human analyst.")
    elif not valid_paths:
        action = DecisionAction.ESCALATE
        reasons.append("Rule 3: no resolution path survived citation validation; escalate.")
    elif evidence.agreement == EvidenceAgreement.CONFLICTING:
        action = DecisionAction.REVIEW_ALTERNATIVES
        reasons.append("Rule 4: similar historical tickets point to different root causes; review the "
                       "alternative paths before acting.")
    elif (confidence is None or confidence.band != ConfidenceBand.HIGH
          or evidence.strength != EvidenceStrength.STRONG
          or (recommendation is not None and recommendation.fallback == "extractive")):
        action = DecisionAction.RECOMMEND_WITH_CAUTION
        why = []
        if confidence is None or confidence.band != ConfidenceBand.HIGH:
            why.append(f"classification confidence is {confidence.band.value if confidence else 'unknown'}")
        if evidence.strength != EvidenceStrength.STRONG:
            why.append(f"evidence strength is {evidence.strength.value}")
        if recommendation is not None and recommendation.fallback == "extractive":
            why.append("steps are copied from history without LLM adaptation")
        reasons.append(f"Rule 5: recommend with caution ({'; '.join(why)}).")
    else:
        action = DecisionAction.RECOMMEND
        reasons.append("Rule 6: strong, consistent evidence, high classification confidence and validated "
                       "citations; recommend the top path for analyst review.")

    mandatory = False
    group = None
    if priority.priority == Priority.P1:
        mandatory = True
        reasons.append("Mandatory escalation: priority P1.")
    if classification is not None and classification.category == SECURITY:
        mandatory = True
        reasons.append("Mandatory escalation: Security Incident.")
    if mandatory or action == DecisionAction.ESCALATE:
        group = (get_settings().taxonomy.assignment_group(classification.category)
                 if classification is not None else None) or "Service Desk (L2)"
    if priority.priority is None and priority.pending_reason:
        reasons.append(priority.pending_reason)
    if duplicates:
        reasons.append(f"Potential duplicate of open ticket(s): {', '.join(d.ticket_id for d in duplicates)}; "
                       "consider linking instead of working it separately.")
    if degraded_mode:
        reasons.append("Degraded mode: the LLM was unavailable for at least one step; fallbacks were used.")

    return DecisionResult(action=action, reasons=reasons, mandatory_escalation=mandatory, escalation_group=group,
                          duplicate_of_open=[d.ticket_id for d in duplicates], degraded_mode=degraded_mode)
