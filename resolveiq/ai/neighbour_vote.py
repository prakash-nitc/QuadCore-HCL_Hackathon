"""k-NN neighbour vote over retrieved RESOLVED tickets (independent classification signal).

Owner: Pranay.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import ClassificationResult, NeighbourVote, RetrievalResult

OWNER = "Pranay"


def calculate_neighbour_vote(retrieval: RetrievalResult) -> NeighbourVote:
    """Similarity-weighted category/subcategory vote over resolved matches >= evidence_floor.

    No qualifying neighbours -> NeighbourVote(neighbours_considered=0) with None fields.
    Must never read evaluation labels.
    """
    not_implemented("calculate_neighbour_vote", OWNER)


def vote_to_classification(vote: NeighbourVote) -> ClassificationResult | None:
    """Fallback classification when the LLM is unavailable/invalid.

    Returns None if the vote has no category. impact/urgency are None (unknown),
    source=ClassificationSource.NEIGHBOUR_VOTE.
    """
    not_implemented("vote_to_classification", OWNER)
