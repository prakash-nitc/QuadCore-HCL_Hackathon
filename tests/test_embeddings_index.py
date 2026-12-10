"""Embedding service + ChromaDB index (owner: Pranay). Builds a tiny index in tmp storage."""

from __future__ import annotations

import math

import pytest

from resolveiq.core.errors import DataValidationError, IndexNotBuilt
from resolveiq.core.schemas import AccessContext, Role
from resolveiq.database import ticket_repository as repo
from resolveiq.retrieval import vector_store
from tests.conftest import requires_embedder
from tests.fixtures import load_sample_data


@pytest.fixture
def embed(embedder_available):
    requires_embedder(embedder_available)
    from resolveiq.ai import embedding_service

    return embedding_service


def test_embeddings_are_normalised_384d_and_deterministic(embed) -> None:
    a, b = embed.embed_texts(["VPN stuck on connecting", "Printer jobs stuck in queue"])
    assert len(a) == len(b) == 384
    assert math.isclose(sum(x * x for x in a), 1.0, rel_tol=1e-4)
    assert embed.embed_text("VPN stuck on connecting") == pytest.approx(a, abs=1e-6)
    assert embed.embed_texts([]) == []
    with pytest.raises(ValueError):
        embed.embed_text("   ")


def test_missing_index_raises() -> None:
    with pytest.raises(IndexNotBuilt):
        vector_store.get_collection()


def test_build_persist_rebuild_and_query(embed) -> None:
    from resolveiq.data.ticket_preprocessor import preprocess_ticket
    from resolveiq.retrieval.index_builder import build_vector_index, index_status
    from resolveiq.retrieval.similarity_search import retrieve_similar_tickets

    data = load_sample_data()
    repo.insert_historical_tickets(data.labelled_history)
    tickets = repo.list_history_tickets()
    report = build_vector_index(tickets, rebuild=True)
    assert report.tickets_indexed == len(tickets) and report.index_version.startswith("idx-")
    assert repo.get_meta("index_version") == report.index_version

    vector_store.reset_clients()                                    # simulate a restart
    collection = vector_store.get_collection()
    assert collection.count() == len(tickets)
    assert vector_store.collection_space(collection) == "cosine"
    assert set(collection.get()["ids"]) == {t.ticket_id for t in tickets}
    assert index_status()["index_version"] == report.index_version

    again = build_vector_index(tickets, rebuild=True)                # safe rebuild, same content
    assert again.index_version == report.index_version and vector_store.get_collection().count() == len(tickets)

    result = retrieve_similar_tickets(preprocess_ticket(data.incoming_ticket), AccessContext())
    assert result.matches and result.matches[0].ticket.affected_service == "Windows Login"
    assert all(m.ticket.sensitivity.value == "Normal" for m in result.matches)
    assert result.index_version == report.index_version
    security = retrieve_similar_tickets(preprocess_ticket(data.incoming_ticket),
                                        AccessContext(role=Role.SECURITY_ANALYST, authenticated=True))
    assert len(security.matches) == len(result.matches) + 1


def test_build_rejects_empty_and_duplicate_input(embed) -> None:
    from resolveiq.retrieval.index_builder import build_vector_index

    with pytest.raises(DataValidationError):
        build_vector_index([], rebuild=True)
    ticket = next(iter(load_sample_data().history.values()))
    with pytest.raises(DataValidationError):
        build_vector_index([ticket, ticket], rebuild=True)
