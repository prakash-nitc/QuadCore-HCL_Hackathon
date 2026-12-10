"""Runs the full analysis pipeline over evaluation examples ONCE and shares the results.

Owner: Suryashis (shared by classification_evaluation and recommendation_evaluation so each
example costs only the normal two LLM calls). Uses analyze_ticket(persist=False): evaluation
tickets are never stored as incoming tickets or audit records, and never indexed.
Security-analyst access is used so that Security examples see the evidence a security
analyst would see; access control itself is evaluated in retrieval_evaluation.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from resolveiq.core.schemas import AccessContext, AnalysisResult, EvaluationExample, Role

OWNER = "Suryashis"
EVAL_ACCESS = AccessContext(role=Role.SECURITY_ANALYST, authenticated=True)
_CACHE: dict[str, AnalysisResult] = {}


def run_examples(examples: list[EvaluationExample], log_path: Path | None = None) -> dict[str, AnalysisResult]:
    """example_id -> AnalysisResult (cached per process)."""
    from resolveiq.core.ticket_orchestrator import analyze_ticket

    out: dict[str, AnalysisResult] = {}
    for i, ex in enumerate(examples, 1):
        if ex.example_id not in _CACHE:
            ticket = ex.ticket.model_copy(update={"ticket_id": f"EVAL-{i:04d}"})
            _CACHE[ex.example_id] = analyze_ticket(ticket, EVAL_ACCESS, persist=False)
            time.sleep(0.2)   # be gentle with the Groq rate limit
        out[ex.example_id] = _CACHE[ex.example_id]
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w", encoding="utf-8") as fh:
            for ex in examples:
                fh.write(json.dumps({"example": ex.model_dump(mode="json"),
                                     "analysis": json.loads(out[ex.example_id].model_dump_json())}) + "\n")
    return out
