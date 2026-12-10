"""k-NN neighbour vote over retrieved RESOLVED tickets (independent classification signal).

Owner: Pranay.

Vote share is a similarity-weighted agreement among neighbours, NOT a calibrated probability.
"""

from __future__ import annotations

from resolveiq.core.schemas import ClassificationResult, ClassificationSource, NeighbourVote, RetrievalResult
from resolveiq.core.settings import get_settings

OWNER = "Pranay"


def calculate_neighbour_vote(retrieval: RetrievalResult) -> NeighbourVote:
    """Similarity-weighted category/subcategory vote over resolved matches >= evidence_floor.

    No qualifying neighbours -> NeighbourVote(neighbours_considered=0) with None fields.
    Must never read evaluation labels.
    """
    floor = get_settings().thresholds.retrieval.evidence_floor
    neighbours = [m for m in retrieval.resolved_matches if m.similarity >= floor]
    if not neighbours:
        return NeighbourVote(neighbours_considered=0)
    cat_w: dict[str, float] = {}
    sub_w: dict[tuple[str, str], float] = {}
    for m in neighbours:
        w = max(m.similarity, 0.0)
        cat_w[m.ticket.category] = cat_w.get(m.ticket.category, 0.0) + w
        key = (m.ticket.category, m.ticket.subcategory)
        sub_w[key] = sub_w.get(key, 0.0) + w
    total = sum(cat_w.values()) or 1.0
    category = max(cat_w, key=lambda c: (cat_w[c], c))
    in_cat = {k: v for k, v in sub_w.items() if k[0] == category}
    sub_key = max(in_cat, key=lambda k: (in_cat[k], k[1]))
    return NeighbourVote(
        category=category, subcategory=sub_key[1],
        vote_share=round(min(1.0, cat_w[category] / total), 4),
        subcategory_vote_share=round(min(1.0, in_cat[sub_key] / (cat_w[category] or 1.0)), 4),
        neighbours_considered=len(neighbours),
    )


def vote_to_classification(vote: NeighbourVote) -> ClassificationResult | None:
    """Fallback classification when the LLM is unavailable/invalid.

    Returns None if the vote has no category. impact/urgency are None (unknown),
    source=ClassificationSource.NEIGHBOUR_VOTE.
    """
    if not vote.category or not vote.subcategory:
        return None
    return ClassificationResult(
        category=vote.category, subcategory=vote.subcategory, impact=None, urgency=None,
        impact_rationale="Not assessed: LLM classification unavailable (neighbour-vote fallback).",
        urgency_rationale="Not assessed: LLM classification unavailable (neighbour-vote fallback).",
        is_ambiguous=(vote.vote_share or 0) < get_settings().thresholds.classification.vote_share_high,
        missing_information=["impact", "urgency"], source=ClassificationSource.NEIGHBOUR_VOTE,
    )
