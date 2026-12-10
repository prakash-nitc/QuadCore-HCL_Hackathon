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

import re

from resolveiq.core.schemas import Citation, EvidenceAssessment, RecommendationResult

OWNER = "Suryashis"

RISK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Privileged access change", re.compile(r"\b(domain admin|admin(istrator)? rights|grant .*admin|local admin)\b", re.I)),
    ("Security control change", re.compile(r"\b(disable|turn off|bypass)\b.*\b(firewall|antivirus|endpoint protection|mfa|security)\b", re.I)),
    ("Destructive action", re.compile(r"\b(delete|drop|wipe|format|purge|re-?image|truncate)\b", re.I)),
    ("Production change", re.compile(r"\b(production|prod)\b.*\b(restart|reboot|change|roll ?back|failover|deploy)\b|"
                                     r"\b(restart|reboot|roll ?back|failover)\b.*\b(production|prod)\b", re.I)),
    ("Credential handling", re.compile(r"\b(reset|rotate|revoke)\b.*\b(password|credential|secret|session)s?\b", re.I)),
]
_ID = re.compile(r"[A-Z]{2,5}-\d{4,8}")


def _risk_flags(steps: list[str]) -> list[str]:
    flags = []
    for label, pattern in RISK_PATTERNS:
        if any(pattern.search(s) for s in steps):
            flags.append(f"{label}: requires analyst review/authorisation before execution.")
    return flags


def validate_citations(recommendation: RecommendationResult, evidence: EvidenceAssessment) -> RecommendationResult:
    """Return a NEW validated RecommendationResult. Pure function, never raises for bad citations."""
    allowed = {m.ticket.ticket_id: m for m in evidence.evidence}
    violations: list[str] = list(recommendation.citation_violations)
    kept = []
    dropped = recommendation.dropped_paths
    for path in recommendation.resolution_paths:
        valid: list[str] = []
        for raw in path.supporting_ticket_ids:
            match = _ID.search(raw.upper())
            ticket_id = match.group(0) if match else raw
            if ticket_id in allowed:
                if ticket_id not in valid:
                    valid.append(ticket_id)
            else:
                violations.append(raw)
        if not valid or not path.steps:
            dropped += 1
            continue
        citations = [Citation(ticket_id=tid, similarity=allowed[tid].similarity,
                              resolved_at=allowed[tid].ticket.resolved_at,
                              root_cause=allowed[tid].ticket.root_cause,
                              resolution_steps=list(allowed[tid].ticket.resolution_steps)) for tid in valid]
        kept.append(path.model_copy(update={"supporting_ticket_ids": valid, "citations": citations,
                                            "risk_flags": _risk_flags(path.steps)}))
    return recommendation.model_copy(update={
        "resolution_paths": kept,
        "citations_validated": True,
        "citation_violations": list(dict.fromkeys(violations)),
        "dropped_paths": dropped,
        "insufficient_evidence": recommendation.insufficient_evidence or not kept,
    })
