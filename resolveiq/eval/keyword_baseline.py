"""TF-IDF keyword retrieval baseline (evaluation only, never used at runtime).

Owner: Venkatesh. Used by: retrieval_evaluation (Prakash) to compare semantic vs keyword retrieval.
Must index the same history tickets with the same build_embedding_text() so the comparison is fair.
"""

from __future__ import annotations

from resolveiq.core.schemas import HistoricalTicket
from resolveiq.data.ticket_preprocessor import clean_text, index_text

OWNER = "Venkatesh"


class KeywordBaseline:
    """Fit once on history; query returns [(ticket_id, cosine_score)] best first."""

    def __init__(self, tickets: list[HistoricalTicket]) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer

        if not tickets:
            raise ValueError("KeywordBaseline needs at least one ticket")
        self.ids = [t.ticket_id for t in tickets]
        self.vectorizer = TfidfVectorizer(lowercase=True, stop_words="english", ngram_range=(1, 2),
                                          sublinear_tf=True, min_df=1)
        self.matrix = self.vectorizer.fit_transform([index_text(t) for t in tickets])

    def search(self, text: str, top_k: int = 10) -> list[tuple[str, float]]:
        query = self.vectorizer.transform([clean_text(text)[0]])
        scores = (self.matrix @ query.T).toarray().ravel()     # rows are L2-normalised -> cosine
        order = scores.argsort()[::-1][:top_k]
        return [(self.ids[i], float(scores[i])) for i in order]
