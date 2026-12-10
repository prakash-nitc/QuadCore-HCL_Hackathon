"""Classification evaluation: accuracy, macro-F1, confusion pairs, priority accuracy,
P1/P2 under-prioritisation, Security recall, accuracy per confidence band, LLM vs neighbour vote.

Owner: Pranay.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import EvaluationExample, EvaluationSection

OWNER = "Pranay"


def evaluate_classification(examples: list[EvaluationExample]) -> list[EvaluationSection]:
    not_implemented("evaluate_classification", OWNER)
