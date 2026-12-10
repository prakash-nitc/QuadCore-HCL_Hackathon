"""Reproducible synthetic dataset generator.

Owner: Venky.

Outputs (in settings.dataset_dir, committed to git with a checksum):
    history.jsonl   flat LabelledHistoricalTicket rows (LabelledHistoricalTicket.to_flat())
    dev.jsonl       EvaluationExample rows, split="dev"   (threshold calibration)
    test.jsonl      EvaluationExample rows, split="test"  (reported once)
    special.jsonl   EvaluationExample rows, split="special" (unfamiliar, ambiguous, injection, ...)
    dataset_card.md seed, assumptions, the statement that all labels are synthetic

Run: python -m resolveiq.data.generate_dataset
"""

from __future__ import annotations

from pathlib import Path

from resolveiq.core.errors import not_implemented

OWNER = "Venky"
DEFAULT_SEED = 42


def generate_dataset(seed: int = DEFAULT_SEED, n_history: int = 1800, output_dir: Path | None = None) -> Path:
    """Generate all dataset files. Same seed => byte-identical output. Returns the output directory."""
    not_implemented("generate_dataset", OWNER)


if __name__ == "__main__":
    generate_dataset()
