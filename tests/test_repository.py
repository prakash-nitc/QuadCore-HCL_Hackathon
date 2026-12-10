"""SQLite repository and seeding (owner: Prakash). Runs against a temporary database."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from resolveiq.core.errors import DataValidationError, TicketNotFound
from resolveiq.core.schemas import AccessContext, Role, SearchFilters, TicketInput, TicketStatus
from resolveiq.core.settings import get_settings
from resolveiq.database import ticket_repository as repo
from resolveiq.database.seed import seed_database
from resolveiq.data.generate_dataset import generate_dataset
from tests.fixtures import load_sample_data

ANALYST = AccessContext()
SECURITY = AccessContext(role=Role.SECURITY_ANALYST, authenticated=True)


@pytest.fixture
def seeded():
    data = load_sample_data()
    assert repo.insert_historical_tickets(data.labelled_history) == len(data.labelled_history)
    return data


def test_insert_is_atomic_and_rejects_duplicates(seeded) -> None:
    before = repo.count_history_tickets()
    with pytest.raises(DataValidationError):
        repo.insert_historical_tickets(seeded.labelled_history)
    assert repo.count_history_tickets() == before


def test_roundtrip_preserves_fields_and_utc(seeded) -> None:
    for expected in seeded.history.values():
        stored = repo.get_ticket_by_id(expected.ticket_id, SECURITY)
        assert stored == expected
        assert stored.created_at.tzinfo is not None and stored.created_at.utcoffset().total_seconds() == 0


def test_restricted_tickets_look_missing_to_analysts(seeded) -> None:
    restricted = next(t for t in seeded.history.values() if t.sensitivity.value == "Restricted")
    with pytest.raises(TicketNotFound) as hidden:
        repo.get_ticket_by_id(restricted.ticket_id, ANALYST)
    with pytest.raises(TicketNotFound) as missing:
        repo.get_ticket_by_id("INC-999999", ANALYST)
    assert str(hidden.value).replace(restricted.ticket_id, "X") == str(missing.value).replace("INC-999999", "X")
    assert repo.get_ticket_by_id(restricted.ticket_id, SECURITY).ticket_id == restricted.ticket_id
    found = repo.get_tickets_by_ids([restricted.ticket_id, "INC-900001", "INC-999999"], ANALYST)
    assert set(found) == {"INC-900001"}


def test_filter_tickets(seeded) -> None:
    visible_all = len([t for t in seeded.history.values() if t.sensitivity.value == "Normal"])
    page, total = repo.filter_tickets(SearchFilters(), ANALYST, limit=2)
    assert total == visible_all and len(page) == 2
    assert page[0].created_at >= page[1].created_at                      # newest first
    _, total_sec = repo.filter_tickets(SearchFilters(), SECURITY)
    assert total_sec == len(seeded.history)
    open_page, open_total = repo.filter_tickets(
        SearchFilters(status=[TicketStatus.OPEN, TicketStatus.IN_PROGRESS]), ANALYST)
    assert open_total == 2 and all(not t.is_resolved for t in open_page)
    svc, _ = repo.filter_tickets(SearchFilters(affected_service="Windows Login"), ANALYST)
    assert svc and all(t.affected_service == "Windows Login" for t in svc)
    dated, _ = repo.filter_tickets(SearchFilters(created_from=datetime(2026, 10, 1, tzinfo=timezone.utc),
                                                 created_to=datetime(2026, 11, 30, tzinfo=timezone.utc)), SECURITY)
    assert {t.ticket_id for t in dated} == {"INC-900002", "INC-900005", "INC-900006"}
    injected, total_injected = repo.filter_tickets(SearchFilters(affected_service="x' OR '1'='1"), SECURITY)
    assert injected == [] and total_injected == 0


def test_incoming_tickets(seeded) -> None:
    first = repo.insert_incoming_ticket(TicketInput(title="VPN", description="VPN fails to connect from home"))
    second = repo.insert_incoming_ticket(TicketInput(title="Mail", description="Mail stuck in the outbox today"))
    assert (first.ticket_id, second.ticket_id) == ("NEW-000001", "NEW-000002")
    assert first.created_at is not None and first.created_at.tzinfo is not None
    assert repo.get_incoming_ticket("NEW-000001") == first
    with pytest.raises(TicketNotFound):
        repo.get_incoming_ticket("NEW-999999")
    with pytest.raises(DataValidationError):
        repo.insert_incoming_ticket(first)                               # same ID again
    with sqlite3.connect(get_settings().db_path) as conn:
        events = conn.execute("SELECT ticket_id, event_type FROM ticket_events ORDER BY event_id").fetchall()
    assert events == [("NEW-000001", "created"), ("NEW-000002", "created")]


def test_eval_labels_are_separate(seeded) -> None:
    labels = repo.get_eval_labels()
    assert labels["INC-900102"].duplicate_of == "INC-900101"
    assert set(repo.get_eval_labels(["INC-900101"])) == {"INC-900101"}
    assert not hasattr(repo.get_ticket_by_id("INC-900102", ANALYST), "duplicate_of")


def test_seed_is_idempotent(tmp_path) -> None:
    out = generate_dataset(seed=3, n_history=1001, output_dir=tmp_path / "ds")
    first = seed_database(out)
    assert first["action"] == "seeded" and first["tickets"] == 1001
    assert seed_database(out)["action"] == "unchanged"
    assert repo.count_history_tickets() == 1001
    generate_dataset(seed=4, n_history=1001, output_dir=out)          # different data, same place
    with pytest.raises(DataValidationError, match="--reset"):
        seed_database(out)
    assert seed_database(out, reset=True)["action"] == "reset"
    assert repo.count_history_tickets() == 1001
