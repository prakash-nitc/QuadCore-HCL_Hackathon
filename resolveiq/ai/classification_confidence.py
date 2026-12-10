"""Classification confidence band from LLM vs neighbour-vote agreement (FR-01, FR-05).

Owner: Pranay.

Rules (SOLUTION_DESIGN.md section 9.6), thresholds from settings.thresholds.classification:
* High:   categories agree AND vote_share >= vote_share_high AND not ambiguous
* Medium: agree with weak vote share, OR disagree only on subcategory
* Low:    categories disagree, ambiguous, LLM output missing/invalid, or no neighbours
Never use an LLM self-reported confidence.
"""

from __future__ import annotations

from resolveiq.core.schemas import (
    ClassificationConfidence,
    ClassificationResult,
    ClassificationSource,
    ConfidenceBand,
    NeighbourVote,
)
from resolveiq.core.settings import get_settings

OWNER = "Pranay"


def calculate_classification_confidence(
    classification: ClassificationResult | None, vote: NeighbourVote
) -> ClassificationConfidence:
    """Pure function. Always returns a band with at least one human-readable reason."""
    high = get_settings().thresholds.classification.vote_share_high
    share = vote.vote_share

    def result(band, reasons, cat=None, sub=None):
        return ClassificationConfidence(band=band, llm_vote_category_agree=cat, llm_vote_subcategory_agree=sub,
                                        vote_share=share, reasons=reasons)

    if classification is None:
        return result(ConfidenceBand.LOW, ["No classification available (LLM failed and no neighbours to vote)."])
    if classification.source == ClassificationSource.NEIGHBOUR_VOTE:
        return result(ConfidenceBand.LOW, ["LLM classification unavailable; category comes from the neighbour "
                                           "vote only, so there is no independent second opinion."])
    if not vote.category:
        return result(ConfidenceBand.LOW, ["No similar resolved tickets above the evidence floor to cross-check "
                                           "the LLM classification."])
    cat_agree = vote.category == classification.category
    sub_agree = cat_agree and vote.subcategory == classification.subcategory
    share_txt = f"{share:.0%}" if share is not None else "n/a"
    if not cat_agree:
        return result(ConfidenceBand.LOW, [
            f"LLM says '{classification.category}', similar resolved tickets mostly say '{vote.category}' "
            f"(vote share {share_txt})."], False, False)
    if classification.is_ambiguous:
        alt = f" (alternative: {classification.alternative_category})" if classification.alternative_category else ""
        return result(ConfidenceBand.LOW, [f"The LLM marked the ticket as ambiguous{alt}."], True, sub_agree)
    if not sub_agree:
        return result(ConfidenceBand.MEDIUM, [
            f"Category agrees with similar tickets, but subcategory differs: LLM '{classification.subcategory}' "
            f"vs neighbours '{vote.subcategory}'."], True, False)
    if share is not None and share >= high:
        return result(ConfidenceBand.HIGH, [
            f"LLM and {vote.neighbours_considered} similar resolved tickets agree on "
            f"{classification.category} / {classification.subcategory} (vote share {share_txt})."], True, True)
    return result(ConfidenceBand.MEDIUM, [
        f"LLM and neighbours agree, but neighbour agreement is weak (vote share {share_txt} < {high:.0%})."],
        True, True)
