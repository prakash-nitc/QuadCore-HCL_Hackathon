"""Dataset validation and loading.

Owner: Venky.

Checks (SOLUTION_DESIGN.md section 8.7): schema validity, taxonomy membership,
priority == matrix(impact, urgency) + overrides, timestamp order, resolved
tickets have root cause/resolution, no PII patterns, unique IDs, no leakage of
evaluation text into history (exact or near-exact).
"""

from __future__ import annotations

from pathlib import Path

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import EvaluationExample, LabelledHistoricalTicket

OWNER = "Venky"


def load_history(path: Path) -> list[LabelledHistoricalTicket]:
    """Load history.jsonl. Raises DataValidationError naming the first bad line."""
    not_implemented("load_history", OWNER)


def load_examples(path: Path) -> list[EvaluationExample]:
    """Load dev/test/special JSONL. Raises DataValidationError naming the first bad line."""
    not_implemented("load_examples", OWNER)


def validate_dataset(
    history: list[LabelledHistoricalTicket], examples: list[EvaluationExample]
) -> list[str]:
    """Return a list of human-readable problems (empty list = valid). Never mutates input."""
    not_implemented("validate_dataset", OWNER)
