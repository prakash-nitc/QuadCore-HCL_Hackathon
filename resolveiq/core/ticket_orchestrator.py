"""Plain-Python analysis pipeline (no frameworks, no agents).

Owner: Suryashis.

Pipeline (SOLUTION_DESIGN.md section 7.1). Classification (LLM) and retrieval are
logically independent and run concurrently:
 1. preprocess_ticket(ticket)                         -> PreprocessedTicket (PII-masked)
 2. insert_incoming_ticket(masked ticket)             -> stored ticket with ID, created_at
 3. classify_ticket(pre)  [LLM call #1]               -> ClassificationResult  (may fail -> fallback)
 4. retrieve_resolved_tickets(pre, access, filters)   -> evidence pool
    retrieve_open_tickets(pre, access)                -> duplicate candidate pool (separate top-k)
 5. calculate_neighbour_vote(resolved retrieval)      -> NeighbourVote
    (if step 3 failed: vote_to_classification(vote))
 6. calculate_classification_confidence(cls, vote)    -> ClassificationConfidence
 7. calculate_priority(impact, urgency, ...)          -> PriorityResult
 8. detect_duplicates(pre, open retrieval)            -> list[DuplicateCandidate]
 9. assess_evidence(resolved retrieval)               -> EvidenceAssessment
10. if completeness != Insufficient and evidence.sufficient:
        generate_recommendation(...) [LLM call #2] -> validate_citations(...)
    (on LLM failure: build_extractive_fallback(evidence) -> validate_citations(...))
11. decide_action(...)                                -> DecisionResult
12. audit_service.save_analysis(result)               (+ ticket_events with timestamps)

Error behaviour: LLMUnavailable / LLMOutputInvalid never abort the analysis.
The result is returned with decision.degraded_mode=True and a warning.
IndexNotBuilt / EmbeddingError propagate (HTTP 503).
"""

from __future__ import annotations

import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from resolveiq.ai import llm_client, resolution_generator, ticket_classifier
from resolveiq.ai.classification_confidence import calculate_classification_confidence
from resolveiq.ai.evidence_validator import validate_citations
from resolveiq.ai.neighbour_vote import calculate_neighbour_vote, vote_to_classification
from resolveiq.core.errors import LLMOutputInvalid, LLMUnavailable
from resolveiq.core.priority_engine import calculate_priority
from resolveiq.core.schemas import (
    AccessContext,
    AnalysisResult,
    Completeness,
    SearchFilters,
    TicketInput,
    VersionInfo,
)
from resolveiq.core.settings import get_settings
from resolveiq.data.ticket_preprocessor import preprocess_ticket
from resolveiq.database.database import utc_now
from resolveiq.database.ticket_repository import insert_incoming_ticket
from resolveiq.policy.decision_policy import decide_action
from resolveiq.retrieval.duplicate_detector import detect_duplicates
from resolveiq.retrieval.evidence_assessor import assess_evidence
from resolveiq.retrieval.similarity_search import retrieve_open_tickets, retrieve_resolved_tickets
from resolveiq.services import audit_service

OWNER = "Suryashis"
log = logging.getLogger(__name__)
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="resolveiq")


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def _versions(index_version: str | None) -> VersionInfo:
    s = get_settings()
    return VersionInfo(llm_model=llm_client.get_model_id(), embedding_model=s.embedding_model,
                       taxonomy_version=s.taxonomy.version, priority_matrix_version=s.priority_matrix.version,
                       thresholds_version=s.thresholds.version, thresholds_calibrated=s.thresholds.calibrated,
                       prompt_versions={"classify": ticket_classifier.PROMPT_VERSION,
                                        "recommend": resolution_generator.PROMPT_VERSION},
                       index_version=index_version)


def _classify(pre):
    start = time.perf_counter()
    try:
        return ticket_classifier.classify_ticket(pre), None, _ms(start)
    except (LLMUnavailable, LLMOutputInvalid) as exc:
        log.warning("classification failed: %s", type(exc).__name__)
        return None, exc, _ms(start)


def analyze_ticket(
    ticket: TicketInput, access: AccessContext, filters: SearchFilters | None = None, *, persist: bool = True
) -> AnalysisResult:
    """Run the full pipeline for one ticket and persist the audit record.

    persist=False (evaluation only) skips storing the ticket and the audit record; the ticket then
    needs its own ticket_id (e.g. "EVAL-0001") and created_at defaults to now.
    """
    t0 = time.perf_counter()
    requested_at = utc_now().replace(microsecond=0)
    latency: dict[str, float] = {}
    warnings: list[str] = []
    degraded = False

    # 1-2. preprocess (mask PII) and store the masked ticket
    pre = preprocess_ticket(ticket)
    if persist:
        stored = insert_incoming_ticket(pre.ticket)
    else:
        stored = pre.ticket.model_copy(update={"ticket_id": pre.ticket.ticket_id or "EVAL-0000",
                                               "created_at": pre.ticket.created_at or requested_at})
    pre = pre.model_copy(update={"ticket": stored})
    if pre.pii_masked:
        warnings.append("Personal data (e-mail, phone or IP address) was masked before analysis and storage.")

    # 3-4. classification (LLM) and retrieval are independent: run them concurrently
    insufficient = pre.completeness == Completeness.INSUFFICIENT
    cls_future = _POOL.submit(_classify, pre)
    t = time.perf_counter()
    resolved = retrieve_resolved_tickets(pre, access, filters)
    open_matches = retrieve_open_tickets(pre, access)
    latency["retrieval_ms"] = _ms(t)
    classification, cls_error, latency["classification_ms"] = cls_future.result()

    # 5-6. neighbour vote, fallback, confidence
    vote = calculate_neighbour_vote(resolved)
    if classification is None:
        degraded = True
        classification = vote_to_classification(vote)
        warnings.append(f"LLM classification unavailable ({type(cls_error).__name__}); "
                        + ("used the neighbour-vote fallback." if classification else "no fallback available."))
    confidence = calculate_classification_confidence(classification, vote)

    # 7. deterministic priority
    priority = calculate_priority(
        classification.impact if classification else None, classification.urgency if classification else None,
        category=classification.category if classification else None,
        subcategory=classification.subcategory if classification else None,
        environment=pre.ticket.environment, completeness=pre.completeness)

    # 8-9. duplicates (open tickets only) and evidence (resolved only)
    duplicates = detect_duplicates(pre, open_matches)
    evidence = assess_evidence(resolved)

    # 10. grounded recommendation only when the evidence gate passes
    recommendation = None
    recommendation_at = None
    if not insufficient and evidence.sufficient:
        t = time.perf_counter()
        try:
            draft = resolution_generator.generate_recommendation(pre, evidence, classification)
        except (LLMUnavailable, LLMOutputInvalid) as exc:
            degraded = True
            warnings.append(f"LLM recommendation unavailable ({type(exc).__name__}); showing extractive "
                            "historical resolutions instead.")
            draft = resolution_generator.build_extractive_fallback(evidence)
        recommendation = validate_citations(draft, evidence)
        if recommendation.citation_violations:
            warnings.append(f"Removed {len(recommendation.citation_violations)} citation(s) not present in the "
                            f"evidence: {', '.join(recommendation.citation_violations)}.")
        if recommendation.dropped_paths:
            warnings.append(f"Dropped {recommendation.dropped_paths} resolution path(s) without valid citations.")
        if not recommendation.resolution_paths and recommendation.fallback == "none":
            # the LLM declined or every path failed validation: offer verbatim history, clearly labelled
            recommendation = validate_citations(resolution_generator.build_extractive_fallback(evidence), evidence)
            warnings.append("No generated path survived validation; showing extractive historical resolutions.")
        latency["recommendation_ms"] = _ms(t)
        recommendation_at = utc_now().replace(microsecond=0)
    elif insufficient:
        warnings.append("Recommendation skipped: the ticket needs more information.")
    else:
        warnings.append("Recommendation skipped: no sufficiently similar resolved ticket (evidence gate).")

    # 11. decision policy
    decision = decide_action(completeness=pre.completeness, classification=classification, confidence=confidence,
                             priority=priority, evidence=evidence, recommendation=recommendation,
                             duplicates=duplicates, degraded_mode=degraded)
    latency["total_ms"] = _ms(t0)

    result = AnalysisResult(
        analysis_id=f"AN-{uuid.uuid4().hex[:16]}", ticket_id=stored.ticket_id, requested_at=requested_at,
        recommendation_at=recommendation_at or utc_now().replace(microsecond=0),
        completeness=pre.completeness, completeness_reasons=pre.completeness_reasons,
        classification=classification, neighbour_vote=vote, classification_confidence=confidence,
        priority=priority, retrieval=resolved, duplicates=duplicates, evidence=evidence,
        recommendation=recommendation, decision=decision, versions=_versions(resolved.index_version),
        latency_ms=latency, warnings=warnings,
    )
    # 12. append-only audit record + lifecycle events
    if persist:
        audit_service.save_analysis(result)
    return result
