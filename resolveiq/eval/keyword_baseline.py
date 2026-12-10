"""TF-IDF keyword retrieval baseline (evaluation only, never used at runtime).

Owner: Venky. Used by: retrieval_evaluation (Prakash) to compare semantic vs keyword retrieval.
Must index the same history tickets with the same build_embedding_text() so the comparison is fair.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import HistoricalTicket

OWNER = "Venky"


class KeywordBaseline:
    """Fit once on history; query returns [(ticket_id, cosine_score)] best first."""

    def __init__(self, tickets: list[HistoricalTicket]) -> None:
        not_implemented("KeywordBaseline.__init__", OWNER)

    def search(self, text: str, top_k: int = 10) -> list[tuple[str, float]]:
        not_implemented("KeywordBaseline.search", OWNER)
