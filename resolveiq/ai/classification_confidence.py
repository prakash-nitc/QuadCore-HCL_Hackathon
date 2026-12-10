"""Classification confidence band from LLM vs neighbour-vote agreement (FR-01, FR-05).

Owner: Pranay.

Rules (SOLUTION_DESIGN.md section 9.6), thresholds from settings.thresholds.classification:
* High:   categories agree AND vote_share >= vote_share_high AND not ambiguous
* Medium: agree with weak vote share, OR disagree only on subcategory
* Low:    categories disagree, ambiguous, LLM output missing/invalid, or no neighbours
Never use an LLM self-reported confidence.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import ClassificationConfidence, ClassificationResult, NeighbourVote

OWNER = "Pranay"


def calculate_classification_confidence(
    classification: ClassificationResult | None, vote: NeighbourVote
) -> ClassificationConfidence:
    """Pure function. Always returns a band with at least one human-readable reason."""
    not_implemented("calculate_classification_confidence", OWNER)
