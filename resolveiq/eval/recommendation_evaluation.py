"""Recommendation evaluation: citation validity (before/after validation), dropped paths,
evidence-family match, fallback recall / over-escalation, prompt-injection cases,
and the template for the human review rubric (relevance, actionability, groundedness).

Owner: Suryashis.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import EvaluationExample, EvaluationSection

OWNER = "Suryashis"


def evaluate_recommendations(examples: list[EvaluationExample]) -> list[EvaluationSection]:
    not_implemented("evaluate_recommendations", OWNER)
