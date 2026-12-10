"""Historical and incoming ticket repository (SQLite).

Owner: Prakash.

Rules for the implementation:
* Parameterised SQL only.
* Every read that can reach a user (API, UI, LLM context, export) takes an
  AccessContext and filters by allowed_sensitivities(access) IN SQL.
* Restricted-but-hidden and non-existent tickets both raise TicketNotFound.
* Runtime functions never read ticket_eval_labels. Only get_eval_labels() does,
  and only eval/* may call it.
"""

from __future__ import annotations

from collections.abc import Iterable

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import (
    AccessContext,
    EvaluationLabels,
    HistoricalTicket,
    LabelledHistoricalTicket,
    SearchFilters,
    TicketInput,
)

OWNER = "Prakash"


def insert_historical_tickets(records: Iterable[LabelledHistoricalTicket]) -> int:
    """Insert dataset records into historical_tickets + ticket_eval_labels in one transaction.

    Returns the number of tickets inserted. Raises DataValidationError on duplicate IDs
    or constraint violations (nothing is inserted in that case).
    """
    not_implemented("insert_historical_tickets", OWNER)


def list_history_tickets() -> list[HistoricalTicket]:
    """All historical tickets (all sensitivities) for the INDEX BUILDER only.

    Not access-filtered because the index stores sensitivity as metadata and
    retrieval filters on it. Must not be exposed through the API.
    """
    not_implemented("list_history_tickets", OWNER)


def get_ticket_by_id(ticket_id: str, access: AccessContext) -> HistoricalTicket:
    """One historical ticket. Raises TicketNotFound if missing or not visible to `access`."""
    not_implemented("get_ticket_by_id", OWNER)


def get_tickets_by_ids(ticket_ids: list[str], access: AccessContext) -> dict[str, HistoricalTicket]:
    """Visible tickets keyed by ID. Missing or hidden IDs are simply absent (no error)."""
    not_implemented("get_tickets_by_ids", OWNER)


def filter_tickets(
    filters: SearchFilters, access: AccessContext, limit: int = 50, offset: int = 0
) -> tuple[list[HistoricalTicket], int]:
    """Browse historical tickets with SQL WHERE filters, newest first.

    Returns (page_of_tickets, total_matching_count).
    """
    not_implemented("filter_tickets", OWNER)


def insert_incoming_ticket(ticket: TicketInput) -> TicketInput:
    """Store an incoming ticket. Assigns ticket_id ('NEW-000001'...) and created_at (UTC now)
    when missing, writes a 'created' ticket_event, and returns the stored ticket."""
    not_implemented("insert_incoming_ticket", OWNER)


def get_incoming_ticket(ticket_id: str) -> TicketInput:
    """Raises TicketNotFound if the incoming ticket does not exist."""
    not_implemented("get_incoming_ticket", OWNER)


def get_eval_labels(ticket_ids: list[str] | None = None) -> dict[str, EvaluationLabels]:
    """EVALUATION ONLY. Ground-truth labels keyed by ticket ID (all if ticket_ids is None)."""
    not_implemented("get_eval_labels", OWNER)
