"""Builds the ChromaDB index from the HISTORY split only.

Owner: Pranay.

Run: python -m resolveiq.retrieval.index_builder
Never index dev/test/special evaluation tickets (leakage).
"""

from __future__ import annotations

from collections.abc import Iterable

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import HistoricalTicket, IndexBuildReport

OWNER = "Pranay"


def build_vector_index(tickets: Iterable[HistoricalTicket], *, rebuild: bool = False) -> IndexBuildReport:
    """Embed build_embedding_text(ticket) for every ticket and upsert with ticket_to_metadata().

    rebuild=True drops and recreates the collection first. index_version = checksum of the
    indexed ticket IDs + texts; also stored in schema_meta('index_version').
    Raises EmbeddingError on model failure; nothing is half-written on failure when rebuild=True.
    """
    not_implemented("build_vector_index", OWNER)


if __name__ == "__main__":
    from resolveiq.database.ticket_repository import list_history_tickets

    print(build_vector_index(list_history_tickets(), rebuild=True))
