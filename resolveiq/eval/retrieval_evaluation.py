"""Retrieval evaluation: Hit@1/3/5, MRR@5, semantic vs TF-IDF baseline, duplicate precision/recall.

Owner: Prakash. Relevance = same gold issue family (from EvaluationExample / get_eval_labels),
which is allowed HERE because this is evaluation code, not the runtime pipeline.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import EvaluationExample, EvaluationSection

OWNER = "Prakash"


def evaluate_retrieval(examples: list[EvaluationExample], k_values: tuple[int, ...] = (1, 3, 5)) -> list[EvaluationSection]:
    """Returns sections for semantic retrieval, keyword baseline and duplicate detection."""
    not_implemented("evaluate_retrieval", OWNER)
