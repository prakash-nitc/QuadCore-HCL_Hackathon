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

import json
import sqlite3
from collections.abc import Iterable
from typing import Any

from resolveiq.core.access import allowed_sensitivities
from resolveiq.core.errors import DataValidationError, TicketNotFound
from resolveiq.core.schemas import (
    AccessContext,
    EvaluationLabels,
    HistoricalTicket,
    LabelledHistoricalTicket,
    SearchFilters,
    TicketEventType,
    TicketInput,
)
from resolveiq.core.settings import get_settings
from resolveiq.database.database import connect, from_db_timestamp, init_db, to_db_timestamp, utc_now

OWNER = "Prakash"
MAX_PAGE = 500
_HIST_COLUMNS = (
    "ticket_id, title, description, symptoms_json, affected_service, environment, category, subcategory, "
    "impact, urgency, priority, assignment_group, status, root_cause, root_cause_code, resolution_steps_json, "
    "created_at, resolved_at, sensitivity, data_source"
)
_INITIALISED: set[str] = set()


# --------------------------------------------------------------------------- helpers
def _db():
    """Connection to the configured database; creates the schema on first use per path."""
    path = get_settings().db_path
    if str(path) not in _INITIALISED:
        init_db(path)
        _INITIALISED.add(str(path))
    return connect(path)


def db_connection():
    """Shared transaction scope on the configured database (schema created on first use).
    For services that own other tables (audit, feedback, MTTR)."""
    return _db()


def _row_to_ticket(row: sqlite3.Row) -> HistoricalTicket:
    return HistoricalTicket(
        ticket_id=row["ticket_id"], title=row["title"], description=row["description"],
        symptoms=json.loads(row["symptoms_json"]), affected_service=row["affected_service"],
        environment=row["environment"], category=row["category"], subcategory=row["subcategory"],
        impact=row["impact"], urgency=row["urgency"], priority=row["priority"],
        assignment_group=row["assignment_group"], status=row["status"], root_cause=row["root_cause"],
        root_cause_code=row["root_cause_code"], resolution_steps=json.loads(row["resolution_steps_json"]),
        created_at=from_db_timestamp(row["created_at"]), resolved_at=from_db_timestamp(row["resolved_at"]),
        sensitivity=row["sensitivity"], data_source=row["data_source"],
    )


def _ticket_params(t: HistoricalTicket) -> tuple[Any, ...]:
    return (
        t.ticket_id, t.title, t.description, json.dumps(t.symptoms, ensure_ascii=False), t.affected_service,
        t.environment.value, t.category, t.subcategory, t.impact.value, t.urgency.value, t.priority.value,
        t.assignment_group, t.status.value, t.root_cause, t.root_cause_code,
        json.dumps(t.resolution_steps, ensure_ascii=False), to_db_timestamp(t.created_at),
        to_db_timestamp(t.resolved_at) if t.resolved_at else None, t.sensitivity.value, t.data_source,
    )


def _access_clause(access: AccessContext) -> tuple[str, list[str]]:
    values = [s.value for s in allowed_sensitivities(access)]
    return f"sensitivity IN ({', '.join('?' for _ in values)})", values


def _where(filters: SearchFilters, access: AccessContext) -> tuple[str, list[Any]]:
    """WHERE clause for SearchFilters + access. Column names are fixed literals; values are parameters."""
    clause, params = _access_clause(access)
    clauses = [clause]
    for column, value in (
        ("category", filters.category),
        ("subcategory", filters.subcategory),
        ("affected_service", filters.affected_service),
        ("assignment_group", filters.assignment_group),
        ("environment", filters.environment.value if filters.environment else None),
    ):
        if value is not None:
            clauses.append(f"{column} = ?")
            params.append(value)
    if filters.status:
        clauses.append(f"status IN ({', '.join('?' for _ in filters.status)})")
        params += [s.value for s in filters.status]
    if filters.created_from is not None:
        clauses.append("created_at >= ?")
        params.append(to_db_timestamp(filters.created_from))
    if filters.created_to is not None:
        clauses.append("created_at <= ?")
        params.append(to_db_timestamp(filters.created_to))
    return " AND ".join(clauses), params


# --------------------------------------------------------------------------- historical tickets
def insert_historical_tickets(records: Iterable[LabelledHistoricalTicket]) -> int:
    """Insert dataset records into historical_tickets + ticket_eval_labels in one transaction.

    Returns the number of tickets inserted. Raises DataValidationError on duplicate IDs
    or constraint violations (nothing is inserted in that case).
    """
    records = list(records)
    try:
        with _db() as conn:
            conn.executemany(
                f"INSERT INTO historical_tickets ({_HIST_COLUMNS}) VALUES ({', '.join('?' * 20)})",
                [_ticket_params(r.ticket) for r in records],
            )
            # labels after all tickets, because duplicate_of references another ticket
            conn.executemany(
                "INSERT INTO ticket_eval_labels (ticket_id, issue_family_id, duplicate_of) VALUES (?, ?, ?)",
                [(r.labels.ticket_id, r.labels.issue_family_id, r.labels.duplicate_of) for r in records],
            )
    except sqlite3.IntegrityError as exc:
        raise DataValidationError(f"historical ticket insert rejected, nothing stored: {exc}") from exc
    return len(records)


def count_history_tickets() -> int:
    """Number of stored historical tickets (all sensitivities). For seeding/health checks only."""
    with _db() as conn:
        return conn.execute("SELECT COUNT(*) FROM historical_tickets").fetchone()[0]


def delete_history_tickets() -> int:
    """Remove all historical tickets and their labels (used by `seed --reset` only)."""
    with _db() as conn:
        conn.execute("DELETE FROM ticket_eval_labels")
        return conn.execute("DELETE FROM historical_tickets").rowcount


def list_history_tickets() -> list[HistoricalTicket]:
    """All historical tickets (all sensitivities) for the INDEX BUILDER only.

    Not access-filtered because the index stores sensitivity as metadata and
    retrieval filters on it. Must not be exposed through the API.
    """
    with _db() as conn:
        rows = conn.execute(f"SELECT {_HIST_COLUMNS} FROM historical_tickets ORDER BY ticket_id").fetchall()
    return [_row_to_ticket(r) for r in rows]


def get_ticket_by_id(ticket_id: str, access: AccessContext) -> HistoricalTicket:
    """One historical ticket. Raises TicketNotFound if missing or not visible to `access`."""
    clause, params = _access_clause(access)
    with _db() as conn:
        row = conn.execute(
            f"SELECT {_HIST_COLUMNS} FROM historical_tickets WHERE ticket_id = ? AND {clause}",
            [ticket_id, *params],
        ).fetchone()
    if row is None:
        raise TicketNotFound(f"ticket {ticket_id} not found")
    return _row_to_ticket(row)


def get_tickets_by_ids(ticket_ids: list[str], access: AccessContext) -> dict[str, HistoricalTicket]:
    """Visible tickets keyed by ID. Missing or hidden IDs are simply absent (no error)."""
    ids = list(dict.fromkeys(ticket_ids))
    if not ids:
        return {}
    clause, params = _access_clause(access)
    found: dict[str, HistoricalTicket] = {}
    with _db() as conn:
        for start in range(0, len(ids), 500):   # stay below SQLite's parameter limit
            chunk = ids[start:start + 500]
            rows = conn.execute(
                f"SELECT {_HIST_COLUMNS} FROM historical_tickets "
                f"WHERE ticket_id IN ({', '.join('?' for _ in chunk)}) AND {clause}",
                [*chunk, *params],
            ).fetchall()
            found.update({r["ticket_id"]: _row_to_ticket(r) for r in rows})
    return found


def filter_tickets(
    filters: SearchFilters, access: AccessContext, limit: int = 50, offset: int = 0
) -> tuple[list[HistoricalTicket], int]:
    """Browse historical tickets with SQL WHERE filters, newest first.

    Returns (page_of_tickets, total_matching_count).
    """
    if limit < 1 or offset < 0:
        raise ValueError("limit must be >= 1 and offset >= 0")
    where, params = _where(filters, access)
    with _db() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM historical_tickets WHERE {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT {_HIST_COLUMNS} FROM historical_tickets WHERE {where} "
            "ORDER BY created_at DESC, ticket_id DESC LIMIT ? OFFSET ?",
            [*params, min(limit, MAX_PAGE), offset],
        ).fetchall()
    return [_row_to_ticket(r) for r in rows], total


# --------------------------------------------------------------------------- incoming tickets
def insert_incoming_ticket(ticket: TicketInput) -> TicketInput:
    """Store an incoming ticket. Assigns ticket_id ('NEW-000001'...) and created_at (UTC now)
    when missing, writes a 'created' ticket_event, and returns the stored ticket.

    The caller (orchestrator) passes the PII-masked ticket from preprocess_ticket().
    Raises DataValidationError if a supplied ticket_id already exists.
    """
    created_at = ticket.created_at or utc_now().replace(microsecond=0)
    try:
        with _db() as conn:
            conn.execute("BEGIN IMMEDIATE")   # serialise ID allocation
            ticket_id = ticket.ticket_id
            if ticket_id is None:
                row = conn.execute(
                    "SELECT MAX(CAST(SUBSTR(ticket_id, 5) AS INTEGER)) FROM incoming_tickets "
                    "WHERE ticket_id LIKE 'NEW-%'"
                ).fetchone()
                ticket_id = f"NEW-{(row[0] or 0) + 1:06d}"
            conn.execute(
                "INSERT INTO incoming_tickets (ticket_id, title, description, symptoms_json, affected_service, "
                "environment, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ticket_id, ticket.title, ticket.description, json.dumps(ticket.symptoms, ensure_ascii=False),
                 ticket.affected_service, ticket.environment.value if ticket.environment else None,
                 to_db_timestamp(created_at)),
            )
            conn.execute(
                "INSERT INTO ticket_events (ticket_id, event_type, occurred_at) VALUES (?, ?, ?)",
                (ticket_id, TicketEventType.CREATED.value, to_db_timestamp(created_at)),
            )
    except sqlite3.IntegrityError as exc:
        raise DataValidationError(f"incoming ticket rejected: {exc}") from exc
    return ticket.model_copy(update={"ticket_id": ticket_id, "created_at": created_at})


def get_incoming_ticket(ticket_id: str) -> TicketInput:
    """Raises TicketNotFound if the incoming ticket does not exist."""
    with _db() as conn:
        row = conn.execute(
            "SELECT ticket_id, title, description, symptoms_json, affected_service, environment, created_at "
            "FROM incoming_tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()
    if row is None:
        raise TicketNotFound(f"incoming ticket {ticket_id} not found")
    return TicketInput(
        ticket_id=row["ticket_id"], title=row["title"], description=row["description"],
        symptoms=json.loads(row["symptoms_json"]), affected_service=row["affected_service"],
        environment=row["environment"], created_at=from_db_timestamp(row["created_at"]),
    )


# --------------------------------------------------------------------------- evaluation only
def get_eval_labels(ticket_ids: list[str] | None = None) -> dict[str, EvaluationLabels]:
    """EVALUATION ONLY. Ground-truth labels keyed by ticket ID (all if ticket_ids is None)."""
    sql = "SELECT ticket_id, issue_family_id, duplicate_of FROM ticket_eval_labels"
    with _db() as conn:
        if ticket_ids is None:
            rows = conn.execute(sql).fetchall()
        else:
            ids = list(dict.fromkeys(ticket_ids))
            rows = []
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                rows += conn.execute(f"{sql} WHERE ticket_id IN ({', '.join('?' for _ in chunk)})", chunk).fetchall()
    return {r["ticket_id"]: EvaluationLabels(ticket_id=r["ticket_id"], issue_family_id=r["issue_family_id"],
                                             duplicate_of=r["duplicate_of"]) for r in rows}


# --------------------------------------------------------------------------- schema_meta
def get_meta(key: str) -> str | None:
    with _db() as conn:
        row = conn.execute("SELECT value FROM schema_meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_meta(key: str, value: str) -> None:
    with _db() as conn:
        conn.execute("INSERT INTO schema_meta(key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
