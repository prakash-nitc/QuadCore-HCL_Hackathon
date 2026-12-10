"""Retrieval, duplicates, evidence, search and API lookups (owner: Prakash).

Pure tests use the shared fixtures. Tests marked with `live_index` run against the real
seeded database + built ChromaDB index + real MiniLM model (skipped when not built).
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from resolveiq.core.schemas import (
    ACTIVE_STATUSES,
    RESOLVED_STATUSES,
    AccessContext,
    Environment,
    EvidenceAgreement,
    EvidenceStrength,
    RetrievalResult,
    RetrievedTicket,
    Role,
    SearchFilters,
    TicketStatus,
)
from resolveiq.database import ticket_repository as repo
from resolveiq.retrieval.duplicate_detector import detect_duplicates, find_duplicate_candidates
from resolveiq.retrieval.evidence_assessor import assess_evidence
from resolveiq.retrieval.similarity_search import build_chroma_where, matches_filters, with_status
from resolveiq.services.search_service import search_tickets
from tests.fixtures import load_sample_data

ANALYST = AccessContext()
SECURITY = AccessContext(role=Role.SECURITY_ANALYST, authenticated=True)


def _retrieval(pairs, data) -> RetrievalResult:
    ordered = sorted(pairs, key=lambda p: -p[1])
    return RetrievalResult(query_text="q", top_k=10, embedding_model="m", matches=[
        RetrievedTicket(ticket=data.history[tid], similarity=sim, rank=i) for i, (tid, sim) in enumerate(ordered, 1)])


# ------------------------------------------------------------------ duplicates (pure)
def test_duplicates_found_for_fixture() -> None:
    d = load_sample_data()
    found = detect_duplicates(d.duplicate_preprocessed, d.duplicate_retrieval_result)
    assert [c.ticket_id for c in found] == d.expected_duplicate_ids
    assert all(c.status in ACTIVE_STATUSES and c.reasons for c in found)


def test_duplicate_rules() -> None:
    d = load_sample_data()
    pre, retrieval = d.duplicate_preprocessed, d.duplicate_retrieval_result
    other_service = pre.model_copy(update={"ticket": pre.ticket.model_copy(update={"affected_service": "VPN"})})
    assert detect_duplicates(other_service, retrieval) == []
    no_service = pre.model_copy(update={"ticket": pre.ticket.model_copy(update={"affected_service": None})})
    assert detect_duplicates(no_service, retrieval) == []
    other_env = pre.model_copy(update={"ticket": pre.ticket.model_copy(update={"environment": Environment.UAT})})
    assert detect_duplicates(other_env, retrieval) == []
    late = pre.model_copy(update={"ticket": pre.ticket.model_copy(
        update={"created_at": pre.ticket.created_at + timedelta(hours=100)})})
    assert detect_duplicates(late, retrieval) == []
    no_time = pre.model_copy(update={"ticket": pre.ticket.model_copy(update={"created_at": None})})
    assert len(detect_duplicates(no_time, retrieval, now=pre.ticket.created_at)) == 2
    assert find_duplicate_candidates(pre, retrieval, threshold=0.87)[0].ticket_id == "INC-900102"
    assert len(find_duplicate_candidates(pre, retrieval, threshold=0.87)) == 1
    resolved_only = _retrieval([("INC-900001", 0.95)], d)                # resolved => never a duplicate
    assert detect_duplicates(pre, resolved_only) == []


# ------------------------------------------------------------------ evidence (pure)
def test_evidence_matches_fixture() -> None:
    d = load_sample_data()
    got, want = assess_evidence(d.retrieval_result), d.evidence_assessment
    assert [e.ticket.ticket_id for e in got.evidence] == [e.ticket.ticket_id for e in want.evidence]
    assert [(g.root_cause_code, g.ticket_ids) for g in got.groups] == [(g.root_cause_code, g.ticket_ids) for g in want.groups]
    assert got.dominant_root_cause_code == "PWD_CACHED_DEVICE"
    assert got.strength == EvidenceStrength.STRONG and got.agreement == EvidenceAgreement.CONSISTENT
    assert got.recurrence_count == 2 and got.sufficient
    assert all(e.ticket.status in RESOLVED_STATUSES for e in got.evidence)
    assert "INC-900101" not in {m.ticket.ticket_id for m in got.evidence + got.below_floor}   # open ticket


def test_evidence_empty_conflicting_and_weak() -> None:
    d = load_sample_data()
    empty = assess_evidence(RetrievalResult(query_text="q", top_k=5, embedding_model="m", matches=[]))
    assert not empty.sufficient and empty.strength == EvidenceStrength.NONE and empty.reasons
    low = assess_evidence(_retrieval([("INC-900001", 0.30), ("INC-900004", 0.20)], d))
    assert not low.sufficient and len(low.below_floor) == 2
    conflict = assess_evidence(_retrieval([("INC-900001", 0.70), ("INC-900003", 0.69), ("INC-900005", 0.68)], d))
    assert conflict.agreement == EvidenceAgreement.CONFLICTING and len(conflict.groups) == 3
    single = assess_evidence(_retrieval([("INC-900001", 0.90)], d))
    assert single.strength == EvidenceStrength.WEAK and single.agreement == EvidenceAgreement.NOT_APPLICABLE


# ------------------------------------------------------------------ filters (pure)
def test_chroma_where_always_contains_access_filter() -> None:
    assert build_chroma_where(None, ANALYST) == {"sensitivity": {"$in": ["Normal"]}}
    where = build_chroma_where(SearchFilters(category="Network & Connectivity",
                                             status=[TicketStatus.OPEN]), SECURITY)
    assert where["$and"][0] == {"sensitivity": {"$in": ["Normal", "Restricted"]}}
    assert {"status": {"$in": ["Open"]}} in where["$and"]
    assert {"category": {"$eq": "Network & Connectivity"}} in where["$and"]


def test_status_helpers() -> None:
    d = load_sample_data()
    assert with_status(None, RESOLVED_STATUSES).status == [TicketStatus.RESOLVED, TicketStatus.CLOSED]
    assert with_status(SearchFilters(status=[TicketStatus.OPEN]), RESOLVED_STATUSES).status == []
    assert matches_filters(d.history["INC-900001"], SearchFilters(affected_service="Windows Login"))
    assert not matches_filters(d.history["INC-900001"], SearchFilters(status=[TicketStatus.OPEN]))


# ------------------------------------------------------------------ browse search + API (temp DB)
@pytest.fixture
def seeded():
    data = load_sample_data()
    repo.insert_historical_tickets(data.labelled_history)
    return data


def test_browse_search_respects_access(seeded) -> None:
    analyst = search_tickets(None, SearchFilters(), ANALYST)
    security = search_tickets(None, SearchFilters(), SECURITY)
    assert all(h.ticket.sensitivity.value == "Normal" and h.similarity is None for h in analyst.hits)
    assert security.total == analyst.total + 1
    with pytest.raises(ValueError):
        search_tickets(None, SearchFilters(), ANALYST, limit=0)


def test_api_lookup_and_browse(seeded, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from resolveiq.api.main import app
    from resolveiq.core.settings import get_settings

    monkeypatch.setenv("RESOLVEIQ_SECURITY_ANALYST_KEY", "test-security-key")
    get_settings.cache_clear()
    client = TestClient(app)
    assert client.get("/api/tickets/INC-900001").json()["ticket_id"] == "INC-900001"
    assert client.get("/api/tickets/INC-900006").status_code == 404           # Restricted, analyst
    assert client.get("/api/tickets/INC-999999").status_code == 404
    ok = client.get("/api/tickets/INC-900006", headers={"X-API-Key": "test-security-key"})
    assert ok.status_code == 200 and ok.json()["sensitivity"] == "Restricted"
    browse = client.get("/api/tickets/search", params={"status": ["Open", "In Progress"]}).json()
    assert browse["total"] == 2 and {h["ticket"]["ticket_id"] for h in browse["hits"]} == {"INC-900101", "INC-900102"}
    assert client.get("/api/tickets/search", params={"q": "vpn"}).status_code == 503   # no index in temp storage


# ------------------------------------------------------------------ live: real model + index + DB
@pytest.mark.usefixtures("live_index")
class TestLiveRetrieval:
    def _pre(self, title, description, service=None, env=None):
        from resolveiq.core.schemas import TicketInput
        from resolveiq.data.generate_dataset import REFERENCE_TIME
        from resolveiq.data.ticket_preprocessor import preprocess_ticket

        return preprocess_ticket(TicketInput(
            title=title, description=description, affected_service=service,
            environment=Environment(env) if env else None, created_at=REFERENCE_TIME + timedelta(hours=1)))

    def test_recurring_incident_has_strong_consistent_evidence(self) -> None:
        from resolveiq.retrieval.similarity_search import retrieve_resolved_tickets

        pre = self._pre("Account locked again after password change",
                        "My Windows account keeps getting locked after the helpdesk unlocks it; my phone keeps "
                        "asking for the email password.", "Windows Login", "End-user device")
        result = retrieve_resolved_tickets(pre, ANALYST)
        assert [m.rank for m in result.matches] == list(range(1, len(result.matches) + 1))
        assert all(m.ticket.is_resolved for m in result.matches)
        evidence = assess_evidence(result)
        assert evidence.strength == EvidenceStrength.STRONG
        assert evidence.dominant_root_cause_code == "PWD_CACHED_DEVICE"

    def test_unfamiliar_incident_has_no_evidence(self) -> None:
        from resolveiq.retrieval.similarity_search import retrieve_resolved_tickets

        pre = self._pre("Training room smart whiteboard ignores pen input",
                        "The interactive whiteboard in training room 4 no longer registers the stylus after "
                        "the projector was replaced.", "Other")
        assert not assess_evidence(retrieve_resolved_tickets(pre, ANALYST)).sufficient

    def test_open_search_finds_duplicate(self) -> None:
        from resolveiq.retrieval.similarity_search import retrieve_open_tickets

        pre = self._pre("Team cannot send any email",
                        "Nobody in our department can send emails, everything stays in the Outbox since early "
                        "morning.", "Outlook", "Production")
        open_result = retrieve_open_tickets(pre, ANALYST)
        assert open_result.matches and all(m.ticket.status in ACTIVE_STATUSES for m in open_result.matches)
        assert detect_duplicates(pre, open_result)

    def test_restricted_never_returned_to_analyst(self) -> None:
        from resolveiq.retrieval.similarity_search import retrieve_similar_tickets

        pre = self._pre("Entered my password on a fake login page",
                        "I clicked a link in a suspicious email and typed my password into the page.", "Outlook")
        analyst = retrieve_similar_tickets(pre, ANALYST)
        security = retrieve_similar_tickets(pre, SECURITY)
        assert all(m.ticket.sensitivity.value == "Normal" for m in analyst.matches)
        assert any(m.ticket.sensitivity.value == "Restricted" for m in security.matches)

    def test_semantic_search_endpoint(self) -> None:
        from fastapi.testclient import TestClient

        from resolveiq.api.main import app

        body = TestClient(app).get("/api/tickets/search",
                                   params={"q": "vpn keeps disconnecting", "status": "Closed", "limit": 5}).json()
        assert 0 < len(body["hits"]) <= 5
        assert all(h["ticket"]["status"] == "Closed" and h["similarity"] is not None for h in body["hits"])
