"""Analyst feedback (FR-06) and analyst-confirmed resolution (FR-09 timestamps).

Owner: Venky. Tables: feedback, incoming_tickets (resolution columns), ticket_events.

resolve_ticket records that an analyst confirmed the ticket was resolved, for
prototype MTTR measurement. It does NOT execute any remediation and does NOT
close or modify tickets in any external ITSM system.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import AccessContext, FeedbackRecord, FeedbackRequest, ResolveRequest, ResolveResponse

OWNER = "Venky"


def save_feedback(ticket_id: str, request: FeedbackRequest, access: AccessContext) -> FeedbackRecord:
    """Store feedback and a 'reviewed' ticket_event.

    Raises:
        TicketNotFound: unknown incoming ticket.
        AnalysisNotFound: analysis_id unknown or not for this ticket.
    """
    not_implemented("save_feedback", OWNER)


def resolve_ticket(ticket_id: str, request: ResolveRequest, access: AccessContext) -> ResolveResponse:
    """Set status=Resolved and resolved_at (default now UTC), write a 'resolved' ticket_event.

    Raises:
        TicketNotFound: unknown incoming ticket.
        AnalysisNotFound: analysis_id given but not for this ticket.
        InvalidStateTransition: already resolved, or resolved_at earlier than created_at / in the future.
    """
    not_implemented("resolve_ticket", OWNER)
