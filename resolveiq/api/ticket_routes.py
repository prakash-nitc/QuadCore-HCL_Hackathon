"""HTTP routes. Thin layer: validate input, resolve access server-side, call services.

Owner: Suryashis.

Route-order note: static routes (/search) are declared BEFORE dynamic ones
(/{ticket_id}), and ticket_id has a strict pattern, so /search can never be
captured by the ticket lookup.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Security
from fastapi.security import APIKeyHeader
from pydantic import ValidationError

from resolveiq.core import ticket_orchestrator
from resolveiq.core.access import resolve_access
from resolveiq.core.schemas import (
    ANALYSIS_ID_PATTERN,
    TICKET_ID_PATTERN,
    AccessContext,
    AnalysisRequest,
    AnalysisResult,
    AuditRecord,
    Environment,
    FeedbackRecord,
    FeedbackRequest,
    HistoricalTicket,
    MTTRReport,
    ResolveRequest,
    ResolveResponse,
    SearchFilters,
    SearchResponse,
    TicketStatus,
)
from resolveiq.database import ticket_repository
from resolveiq.services import audit_service, feedback_service, mttr_service, search_service

API_KEY_HEADER = "X-API-Key"
_api_key = APIKeyHeader(
    name=API_KEY_HEADER,
    auto_error=False,
    description="Optional demo credential. No key = analyst (Normal tickets only).",
)


def get_access(api_key: str | None = Security(_api_key)) -> AccessContext:
    """Role is decided by the server from the key, never from a client-supplied role."""
    return resolve_access(api_key)


def _validation_422(exc: ValidationError) -> HTTPException:
    return HTTPException(
        status_code=422, detail=exc.errors(include_url=False, include_context=False, include_input=False)
    )


def _require_aware(name: str, value: datetime | None) -> None:
    if value is not None and value.tzinfo is None:
        raise HTTPException(status_code=422, detail=f"{name} must include a timezone, e.g. 2026-12-10T00:00:00Z")


def get_search_filters(
    category: str | None = Query(None),
    subcategory: str | None = Query(None),
    affected_service: str | None = Query(None),
    assignment_group: str | None = Query(None),
    environment: Environment | None = Query(None),
    status: list[TicketStatus] | None = Query(None),
    created_from: datetime | None = Query(None, description="ISO-8601 with timezone"),
    created_to: datetime | None = Query(None, description="ISO-8601 with timezone"),
) -> SearchFilters:
    _require_aware("created_from", created_from)
    _require_aware("created_to", created_to)
    try:
        return SearchFilters(
            category=category,
            subcategory=subcategory,
            affected_service=affected_service,
            assignment_group=assignment_group,
            environment=environment,
            status=status,
            created_from=created_from,
            created_to=created_to,
        )
    except ValidationError as exc:
        raise _validation_422(exc) from exc


TicketIdPath = Path(pattern=TICKET_ID_PATTERN, description="e.g. INC-000123 or NEW-000001")

tickets_router = APIRouter(prefix="/api/tickets", tags=["tickets"])
analytics_router = APIRouter(prefix="/api/analytics", tags=["analytics"])
audit_router = APIRouter(prefix="/api/audit", tags=["audit"])


# ---- static routes first -----------------------------------------------------------
@tickets_router.post("/analyze", response_model=AnalysisResult)
def analyze(request: AnalysisRequest, access: AccessContext = Depends(get_access)) -> AnalysisResult:
    """Analyse an incoming ticket: classification, similar tickets, duplicates, evidence-backed
    recommendation and decision. Recommends only; executes nothing."""
    return ticket_orchestrator.analyze_ticket(request.ticket, access, request.filters)


@tickets_router.get("/search", response_model=SearchResponse)
def search(
    q: str | None = Query(None, max_length=500, description="Free text (semantic). Omit to browse."),
    limit: int = Query(20, ge=1, le=200),
    filters: SearchFilters = Depends(get_search_filters),
    access: AccessContext = Depends(get_access),
) -> SearchResponse:
    """Search/filter historical tickets (FR-07). Restricted tickets only for authorised roles."""
    return search_service.search_tickets(q, filters, access, limit)


# ---- dynamic routes ----------------------------------------------------------------
@tickets_router.get("/{ticket_id}", response_model=HistoricalTicket)
def get_ticket(ticket_id: str = TicketIdPath, access: AccessContext = Depends(get_access)) -> HistoricalTicket:
    """One historical ticket. 404 if it does not exist OR the caller may not see it."""
    return ticket_repository.get_ticket_by_id(ticket_id, access)


@tickets_router.post("/{ticket_id}/feedback", response_model=FeedbackRecord, status_code=201)
def post_feedback(
    request: FeedbackRequest, ticket_id: str = TicketIdPath, access: AccessContext = Depends(get_access)
) -> FeedbackRecord:
    """Mark a match, path, recommendation or classification as useful / incorrect / unresolved / override."""
    return feedback_service.save_feedback(ticket_id, request, access)


@tickets_router.post("/{ticket_id}/resolve", response_model=ResolveResponse)
def post_resolve(
    request: ResolveRequest, ticket_id: str = TicketIdPath, access: AccessContext = Depends(get_access)
) -> ResolveResponse:
    """Record an analyst-confirmed resolution timestamp for MTTR measurement.
    Executes no remediation and changes no external ITSM ticket."""
    return feedback_service.resolve_ticket(ticket_id, request, access)


@analytics_router.get("/mttr", response_model=MTTRReport)
def get_mttr(
    period_start: datetime | None = Query(None, description="ISO-8601 with timezone"),
    period_end: datetime | None = Query(None, description="ISO-8601 with timezone"),
    access: AccessContext = Depends(get_access),
) -> MTTRReport:
    """MTTR: synthetic historical baseline vs assistant-supported tickets, plus recommendation latency."""
    _require_aware("period_start", period_start)
    _require_aware("period_end", period_end)
    if period_start and period_end and period_start > period_end:
        raise HTTPException(status_code=422, detail="period_start must not be after period_end")
    return mttr_service.calculate_mttr(period_start, period_end)


@audit_router.get("/{analysis_id}", response_model=AuditRecord)
def get_audit(
    analysis_id: str = Path(pattern=ANALYSIS_ID_PATTERN), access: AccessContext = Depends(get_access)
) -> AuditRecord:
    """Full audit record: input, classification, evidence, recommendation, decision, feedback."""
    return audit_service.get_audit_record(analysis_id, access)
