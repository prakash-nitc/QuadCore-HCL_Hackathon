"""Analyst feedback (FR-06) and analyst-confirmed resolution (FR-09 timestamps).

Owner: Venkatesh. Tables: feedback, incoming_tickets (resolution columns), ticket_events.

resolve_ticket records that an analyst confirmed the ticket was resolved, for
prototype MTTR measurement. It does NOT execute any remediation and does NOT
close or modify tickets in any external ITSM system.
"""

from __future__ import annotations

import json
from datetime import timedelta

from resolveiq.core.errors import AnalysisNotFound, InvalidStateTransition, TicketNotFound
from resolveiq.core.schemas import (
    AccessContext,
    FeedbackRecord,
    FeedbackRequest,
    ResolveRequest,
    ResolveResponse,
    TicketEventType,
)
from resolveiq.database.database import from_db_timestamp, to_db_timestamp, utc_now
from resolveiq.database.ticket_repository import db_connection

OWNER = "Venkatesh"
CLOCK_SKEW = timedelta(minutes=5)


def _incoming(conn, ticket_id: str):
    row = conn.execute("SELECT ticket_id, created_at, status, resolved_at FROM incoming_tickets WHERE ticket_id = ?",
                       (ticket_id,)).fetchone()
    if row is None:
        raise TicketNotFound(f"incoming ticket {ticket_id} not found")
    return row


def _check_analysis(conn, analysis_id: str, ticket_id: str) -> None:
    row = conn.execute("SELECT 1 FROM analyses WHERE analysis_id = ? AND ticket_id = ?",
                       (analysis_id, ticket_id)).fetchone()
    if row is None:
        raise AnalysisNotFound(f"analysis {analysis_id} not found for ticket {ticket_id}")


def save_feedback(ticket_id: str, request: FeedbackRequest, access: AccessContext) -> FeedbackRecord:
    """Store feedback and a 'reviewed' ticket_event.

    Raises:
        TicketNotFound: unknown incoming ticket.
        AnalysisNotFound: analysis_id unknown or not for this ticket.
    """
    now = utc_now().replace(microsecond=0)
    with db_connection() as conn:
        _incoming(conn, ticket_id)
        _check_analysis(conn, request.analysis_id, ticket_id)
        cur = conn.execute(
            "INSERT INTO feedback (analysis_id, ticket_id, target_type, target_ref, verdict, override_value, comment, "
            "reviewer_role, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (request.analysis_id, ticket_id, request.target_type.value, request.target_ref, request.verdict.value,
             request.override_value, request.comment, access.role.value, to_db_timestamp(now)),
        )
        conn.execute(
            "INSERT INTO ticket_events (ticket_id, analysis_id, event_type, occurred_at, details_json) "
            "VALUES (?, ?, ?, ?, ?)",
            (ticket_id, request.analysis_id, TicketEventType.REVIEWED.value, to_db_timestamp(now),
             json.dumps({"target_type": request.target_type.value, "verdict": request.verdict.value})),
        )
        feedback_id = cur.lastrowid
    return FeedbackRecord(**request.model_dump(), feedback_id=feedback_id, ticket_id=ticket_id,
                          reviewer_role=access.role, created_at=now)


def resolve_ticket(ticket_id: str, request: ResolveRequest, access: AccessContext) -> ResolveResponse:
    """Set status=Resolved and resolved_at (default now UTC), write a 'resolved' ticket_event.

    Raises:
        TicketNotFound: unknown incoming ticket.
        AnalysisNotFound: analysis_id given but not for this ticket.
        InvalidStateTransition: already resolved, or resolved_at earlier than created_at / in the future.
    """
    now = utc_now().replace(microsecond=0)
    resolved_at = request.resolved_at or now
    with db_connection() as conn:
        row = _incoming(conn, ticket_id)
        if request.analysis_id:
            _check_analysis(conn, request.analysis_id, ticket_id)
        if row["status"] == "Resolved":
            raise InvalidStateTransition(f"ticket {ticket_id} is already resolved")
        created_at = from_db_timestamp(row["created_at"])
        if resolved_at < created_at:
            raise InvalidStateTransition("resolved_at must not be earlier than the ticket's created_at")
        if resolved_at > now + CLOCK_SKEW:
            raise InvalidStateTransition("resolved_at must not be in the future")
        conn.execute(
            "UPDATE incoming_tickets SET status = 'Resolved', resolved_at = ?, resolved_root_cause_code = ?, "
            "resolution_notes = ?, recommendation_accepted = ? WHERE ticket_id = ?",
            (to_db_timestamp(resolved_at), request.root_cause_code, request.resolution_notes,
             None if request.recommendation_accepted is None else int(request.recommendation_accepted), ticket_id),
        )
        conn.execute(
            "INSERT INTO ticket_events (ticket_id, analysis_id, event_type, occurred_at, details_json) "
            "VALUES (?, ?, ?, ?, ?)",
            (ticket_id, request.analysis_id, TicketEventType.RESOLVED.value, to_db_timestamp(resolved_at),
             json.dumps({"confirmed_by_role": access.role.value})),
        )
        assistant_used = conn.execute("SELECT COUNT(*) FROM analyses WHERE ticket_id = ?",
                                      (ticket_id,)).fetchone()[0] > 0
    return ResolveResponse(ticket_id=ticket_id, created_at=created_at, resolved_at=resolved_at,
                           resolution_hours=round((resolved_at - created_at).total_seconds() / 3600, 3),
                           assistant_used=assistant_used)
