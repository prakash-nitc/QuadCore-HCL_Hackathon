"""Evidence sufficiency, grouping and agreement (FR-03, FR-05).

Owner: Prakash.

Rules (SOLUTION_DESIGN.md sections 10.2 and 12.1), thresholds from settings.thresholds:
* evidence = resolved matches with similarity >= evidence_floor, best first,
  at most max_evidence_for_llm; other resolved matches go to below_floor.
* group evidence by root_cause_code (deterministic, no LLM); share = similarity-weighted.
* agreement = Consistent if dominant share >= agreement_ratio_min, else Conflicting
  (Not applicable with fewer than two evidence tickets).
* strength = Strong if top_similarity >= strong_min_top_similarity and
  len(evidence) >= strong_min_matches; Weak if any evidence; else None.
* recurrence_count = number of evidence tickets in the dominant group.

Similarity is a closeness score, not a probability that a fix is correct.
This module only selects and describes evidence; it never writes recommendations.
"""

from __future__ import annotations

from resolveiq.core.schemas import (
    EvidenceAgreement,
    EvidenceAssessment,
    EvidenceGroup,
    EvidenceStrength,
    RetrievalResult,
)
from resolveiq.core.settings import get_settings

OWNER = "Prakash"
UNKNOWN_CAUSE = "UNKNOWN_CAUSE"   # bucket for (unexpected) resolved records without a code


def assess_evidence(retrieval: RetrievalResult) -> EvidenceAssessment:
    """Pure function. Never raises for empty retrieval (returns sufficient=False, strength=None)."""
    thresholds = get_settings().thresholds
    floor = thresholds.retrieval.evidence_floor
    limit = thresholds.retrieval.max_evidence_for_llm
    rules = thresholds.evidence

    resolved = sorted(retrieval.resolved_matches, key=lambda m: (-m.similarity, m.ticket.ticket_id))
    qualifying = [m for m in resolved if m.similarity >= floor]
    evidence = qualifying[:limit]
    chosen = {m.ticket.ticket_id for m in evidence}
    below_floor = [m for m in resolved if m.ticket.ticket_id not in chosen]

    if not evidence:
        best = f" (best resolved match {resolved[0].similarity:.2f})" if resolved else ""
        return EvidenceAssessment(
            evidence=[], below_floor=below_floor, strength=EvidenceStrength.NONE,
            agreement=EvidenceAgreement.NOT_APPLICABLE, sufficient=False,
            top_similarity=resolved[0].similarity if resolved else None,
            reasons=[f"No resolved historical ticket reaches the evidence floor {floor:.2f}{best}."],
        )

    # group by root cause, similarity-weighted (negative similarities never add weight)
    totals: dict[str, float] = {}
    members: dict[str, list[str]] = {}
    for m in evidence:
        code = m.ticket.root_cause_code or UNKNOWN_CAUSE
        totals[code] = totals.get(code, 0.0) + max(m.similarity, 0.0)
        members.setdefault(code, []).append(m.ticket.ticket_id)
    grand_total = sum(totals.values()) or 1.0
    groups = sorted(
        (EvidenceGroup(root_cause_code=code, ticket_ids=members[code], total_similarity=round(totals[code], 6),
                       share=round(min(1.0, totals[code] / grand_total), 6)) for code in totals),
        key=lambda g: (-g.total_similarity, g.root_cause_code),
    )
    dominant = groups[0]
    top = evidence[0].similarity
    reasons: list[str] = []

    if len(evidence) >= rules.strong_min_matches and top >= rules.strong_min_top_similarity:
        strength = EvidenceStrength.STRONG
        reasons.append(f"{len(evidence)} resolved tickets above the floor; best similarity {top:.2f}.")
    else:
        strength = EvidenceStrength.WEAK
        reasons.append(
            f"Weak evidence: {len(evidence)} resolved ticket(s) above floor {floor:.2f}, best similarity {top:.2f} "
            f"(strong needs >= {rules.strong_min_matches} tickets and best >= {rules.strong_min_top_similarity:.2f}).")

    if len(evidence) < 2:
        agreement = EvidenceAgreement.NOT_APPLICABLE
        reasons.append("Only one evidence ticket, so agreement cannot be measured.")
    elif dominant.share >= rules.agreement_ratio_min:
        agreement = EvidenceAgreement.CONSISTENT
        reasons.append(f"Evidence agrees: {dominant.root_cause_code} carries {dominant.share:.0%} of the weight.")
    else:
        agreement = EvidenceAgreement.CONFLICTING
        listed = ", ".join(f"{g.root_cause_code} {g.share:.0%}" for g in groups[:3])
        reasons.append(f"Conflicting evidence: different root causes ({listed}); review alternatives.")

    recurrence = len(dominant.ticket_ids)
    if recurrence >= rules.recurrence_min_matches:
        reasons.append(f"Recurring issue: {recurrence} similar resolved tickets share root cause "
                       f"{dominant.root_cause_code}.")
    if UNKNOWN_CAUSE in totals:
        reasons.append("Some evidence tickets have no root-cause code.")

    return EvidenceAssessment(
        evidence=evidence, below_floor=below_floor, groups=groups,
        dominant_root_cause_code=dominant.root_cause_code, agreement_ratio=dominant.share,
        top_similarity=top, strength=strength, agreement=agreement, recurrence_count=recurrence,
        sufficient=True, reasons=reasons,
    )
