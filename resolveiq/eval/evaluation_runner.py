"""Runs all evaluations on the chosen split and writes the consolidated Markdown report.

Owner: Venkatesh.
Run: python -m resolveiq.eval.evaluation_runner --split dev
Every number in the report must come from computed EvaluationSection metrics.
The report states the thresholds version and whether thresholds are calibrated.
"""

from __future__ import annotations

from pathlib import Path

from resolveiq.core.errors import not_implemented

OWNER = "Venkatesh"


def run_evaluation(split: str = "dev", output_path: Path | None = None) -> Path:
    """Returns the path of the written report."""
    not_implemented("run_evaluation", OWNER)


if __name__ == "__main__":
    run_evaluation()
