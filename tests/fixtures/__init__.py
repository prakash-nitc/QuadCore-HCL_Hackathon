"""Shared mock fixtures, validated against the shared schemas.

Usage (tests or local experiments, from the project root):
    from tests.fixtures import load_sample_data, build_sample_analysis
    data = load_sample_data()
    data.retrieval_result.matches[0].ticket.ticket_id   # 'INC-900001'
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from resolveiq.core.schemas import (
    AnalysisResult,
    ClassificationConfidence,
    ClassificationResult,
    Completeness,
    ConfidenceBand,
    DecisionAction,
    DecisionResult,
    EvaluationExample,
    EvidenceAssessment,
    EvidenceGroup,
    HistoricalTicket,
    LabelledHistoricalTicket,
    NeighbourVote,
    PreprocessedTicket,
    Priority,
    PriorityResult,
    RecommendationResult,
    RetrievalResult,
    RetrievedTicket,
    TicketInput,
    VersionInfo,
)
from resolveiq.core.settings import get_settings
from resolveiq.data.ticket_preprocessor import build_embedding_text

FIXTURE_PATH = Path(__file__).with_name("sample_data.json")


@dataclass(frozen=True)
class SampleData:
    labelled_history: list[LabelledHistoricalTicket]
    history: dict[str, HistoricalTicket]          # runtime view (no evaluation labels)
    incoming_ticket: TicketInput
    incoming_preprocessed: PreprocessedTicket
    classification_result: ClassificationResult
    retrieval_result: RetrievalResult
    evidence_assessment: EvidenceAssessment
    recommendation_result: RecommendationResult
    incoming_duplicate_ticket: TicketInput
    duplicate_preprocessed: PreprocessedTicket
    duplicate_retrieval_result: RetrievalResult
    expected_duplicate_ids: list[str]
    evaluation_examples: list[EvaluationExample]

    @property
    def resolved_tickets(self) -> list[HistoricalTicket]:
        return [t for t in self.history.values() if t.is_resolved]

    @property
    def open_tickets(self) -> list[HistoricalTicket]:
        return [t for t in self.history.values() if not t.is_resolved]


def _strip_notes(obj: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in obj.items() if not k.startswith("_")}


def _preprocessed(ticket: TicketInput) -> PreprocessedTicket:
    return PreprocessedTicket(ticket=ticket, embedding_text=build_embedding_text(ticket), completeness=Completeness.COMPLETE)


def _retrieval(spec: dict[str, Any], history: dict[str, HistoricalTicket], query_text: str) -> RetrievalResult:
    spec = _strip_notes(spec)
    matches = [
        RetrievedTicket(ticket=history[m["ticket_id"]], similarity=m["similarity"], rank=rank)
        for rank, m in enumerate(spec.pop("matches"), start=1)
    ]
    return RetrievalResult(query_text=query_text, matches=matches, **spec)


def _evidence(spec: dict[str, Any], retrieval: RetrievalResult) -> EvidenceAssessment:
    spec = _strip_notes(spec)
    by_id = {m.ticket.ticket_id: m for m in retrieval.matches}
    return EvidenceAssessment(
        evidence=[by_id[i] for i in spec.pop("evidence_ids")],
        below_floor=[by_id[i] for i in spec.pop("below_floor_ids")],
        groups=[EvidenceGroup(**g) for g in spec.pop("groups")],
        **spec,
    )


@lru_cache(maxsize=1)
def load_sample_data() -> SampleData:
    raw = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    labelled = [LabelledHistoricalTicket.from_flat(r) for r in raw["history"]]
    history = {r.ticket.ticket_id: r.ticket for r in labelled}

    incoming = TicketInput.model_validate(raw["incoming_ticket"])
    incoming_pre = _preprocessed(incoming)
    retrieval = _retrieval(raw["retrieval_result"], history, incoming_pre.embedding_text)

    duplicate = TicketInput.model_validate(raw["incoming_duplicate_ticket"])
    duplicate_pre = _preprocessed(duplicate)

    return SampleData(
        labelled_history=labelled,
        history=history,
        incoming_ticket=incoming,
        incoming_preprocessed=incoming_pre,
        classification_result=ClassificationResult.model_validate(raw["classification_result"]),
        retrieval_result=retrieval,
        evidence_assessment=_evidence(raw["evidence_assessment"], retrieval),
        recommendation_result=RecommendationResult.model_validate(raw["recommendation_result"]),
        incoming_duplicate_ticket=duplicate,
        duplicate_preprocessed=duplicate_pre,
        duplicate_retrieval_result=_retrieval(raw["duplicate_retrieval_result"], history, duplicate_pre.embedding_text),
        expected_duplicate_ids=list(raw["expected_duplicate_ids"]),
        evaluation_examples=[EvaluationExample.model_validate(e) for e in raw["evaluation_examples"]],
    )


def build_sample_analysis() -> AnalysisResult:
    """A complete, schema-valid AnalysisResult for UI/API development (mock, not a real run)."""
    data = load_sample_data()
    settings = get_settings()
    requested = data.incoming_ticket.created_at + timedelta(minutes=1)
    return AnalysisResult(
        analysis_id="AN-000000000001",
        ticket_id=data.incoming_ticket.ticket_id,
        requested_at=requested,
        recommendation_at=requested + timedelta(seconds=3),
        completeness=Completeness.COMPLETE,
        classification=data.classification_result,
        neighbour_vote=NeighbourVote(
            category="Access & Authentication", subcategory="Account Lockout",
            vote_share=0.724, subcategory_vote_share=0.724, neighbours_considered=3,
        ),
        classification_confidence=ClassificationConfidence(
            band=ConfidenceBand.HIGH, llm_vote_category_agree=True, llm_vote_subcategory_agree=True,
            vote_share=0.724, reasons=["LLM and neighbour vote agree on category and subcategory"],
        ),
        priority=PriorityResult(
            priority=Priority.P3, label="Moderate", impact=data.classification_result.impact,
            urgency=data.classification_result.urgency, matrix_priority=Priority.P3,
        ),
        retrieval=data.retrieval_result,
        duplicates=[],
        evidence=data.evidence_assessment,
        recommendation=data.recommendation_result,
        decision=DecisionResult(
            action=DecisionAction.RECOMMEND,
            reasons=["Strong, consistent evidence", "High classification confidence"],
        ),
        versions=VersionInfo(
            llm_model=settings.groq_model,
            embedding_model=settings.embedding_model,
            taxonomy_version=settings.taxonomy.version,
            priority_matrix_version=settings.priority_matrix.version,
            thresholds_version=settings.thresholds.version,
            thresholds_calibrated=settings.thresholds.calibrated,
            prompt_versions={"classify": "classify-v0", "recommend": "recommend-v0"},
            index_version="fixture",
        ),
        latency_ms={"total": 3000.0},
        warnings=["Mock analysis built from fixtures; not produced by the pipeline."],
    )
