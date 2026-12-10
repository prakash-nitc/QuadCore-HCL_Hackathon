"""Builds the RAG prompt context from assessed evidence.

Owner: Suryashis.

Each evidence ticket becomes a delimited block labelled with its ticket_id,
similarity, resolved date and root_cause_code (SOLUTION_DESIGN.md section 11.2).
Only `EvidenceAssessment.evidence` is used: never below_floor tickets, never open
tickets. Evidence was already access-filtered by retrieval, so restricted tickets
reach the context only for authorised callers.

Each block also states the evidence ticket's service and environment so that the model
(and the analyst) can notice scope mismatches, e.g. "one laptop" vs "all users"
(known retrieval limitation, docs/PROJECT_STATE.md).
"""

from __future__ import annotations

import json

from resolveiq.core.errors import InsufficientEvidence
from resolveiq.core.schemas import EvidenceAssessment, PreprocessedTicket

OWNER = "Suryashis"


def _clip(text: str, limit: int = 400) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "..."


def build_evidence_context(ticket: PreprocessedTicket, evidence: EvidenceAssessment) -> str:
    """Return the user-prompt text (ticket + evidence blocks). Raises InsufficientEvidence if empty."""
    if not evidence.sufficient or not evidence.evidence:
        raise InsufficientEvidence("no resolved evidence above the floor; recommendation must not be generated")
    t = ticket.ticket
    incoming = {"title": t.title, "description": t.description, "symptoms": t.symptoms,
                "affected_service": t.affected_service, "environment": t.environment.value if t.environment else None}
    parts = ["<incoming_ticket>", json.dumps(incoming, ensure_ascii=False, indent=1), "</incoming_ticket>", "",
             f"Evidence summary: strength={evidence.strength.value}, agreement={evidence.agreement.value}."]
    for g in evidence.groups:
        parts.append(f"- Root-cause group {g.root_cause_code}: tickets {', '.join(g.ticket_ids)} "
                     f"(similarity-weighted share {g.share:.0%})")
    parts.append("")
    for m in evidence.evidence:
        h = m.ticket
        resolved = h.resolved_at.date().isoformat() if h.resolved_at else "unknown"
        steps = "\n".join(f"  {i}. {s}" for i, s in enumerate(h.resolution_steps, 1))
        parts += [
            f'<evidence ticket_id="{h.ticket_id}" similarity="{m.similarity:.2f}" resolved="{resolved}" '
            f'root_cause_code="{h.root_cause_code}">',
            f"Title: {_clip(h.title, 200)}",
            f"Service: {h.affected_service} | Environment: {h.environment.value} | Category: {h.category} / {h.subcategory}",
            f"Description: {_clip(h.description)}",
            f"Symptoms: {'; '.join(h.symptoms) if h.symptoms else 'not recorded'}",
            f"Root cause: {h.root_cause}",
            f"Resolution steps:\n{steps}",
            "</evidence>",
        ]
    return "\n".join(parts)
