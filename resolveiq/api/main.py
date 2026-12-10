"""FastAPI application: health endpoint, routers and the single error-to-HTTP mapping.

Owner: Suryashis.

Run: uvicorn resolveiq.api.main:app --reload
Docs: http://localhost:8000/docs
"""

from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from resolveiq import __version__
from resolveiq.api.ticket_routes import analytics_router, audit_router, tickets_router
from resolveiq.core import errors
from resolveiq.core.schemas import HealthResponse
from resolveiq.core.settings import get_settings

log = logging.getLogger(__name__)


def _warm_up() -> None:
    """Load the embedding model and open the index once, so the first analysis is not slow."""
    try:
        from resolveiq.ai.embedding_service import embed_text
        from resolveiq.retrieval.vector_store import get_collection

        embed_text("warm up")
        get_collection()
    except Exception as exc:  # noqa: BLE001 - warm-up is best effort; requests report real errors
        log.warning("warm-up skipped: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("RESOLVEIQ_WARMUP", "1") == "1":
        threading.Thread(target=_warm_up, name="resolveiq-warmup", daemon=True).start()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="ResolveIQ API",
    version=__version__,
    description=(
        "Intelligent IT Ticket Analysis and Resolution Assistant. "
        "Analyses and recommends; never executes remediation or changes external ITSM systems."
    ),
)

# exception type -> (HTTP status, error code). Order matters: most specific first.
_ERROR_MAP: list[tuple[type[Exception], int, str]] = [
    (errors.NotImplementedYet, 501, "not_implemented"),
    (errors.AuthenticationFailed, 401, "authentication_failed"),
    (errors.TicketNotFound, 404, "ticket_not_found"),
    (errors.AnalysisNotFound, 404, "analysis_not_found"),
    (errors.InvalidStateTransition, 409, "invalid_state_transition"),
    (errors.DataValidationError, 422, "data_validation_error"),
    (errors.InsufficientEvidence, 422, "insufficient_evidence"),
    (errors.LLMOutputInvalid, 502, "llm_output_invalid"),
    (errors.LLMUnavailable, 503, "llm_unavailable"),
    (errors.IndexNotBuilt, 503, "index_not_built"),
    (errors.EmbeddingError, 503, "embedding_error"),
    (errors.ConfigError, 500, "config_error"),
    (errors.ResolveIQError, 500, "internal_error"),
]


async def _handle_resolveiq_error(request: Request, exc: Exception) -> JSONResponse:
    for exc_type, status, code in _ERROR_MAP:
        if isinstance(exc, exc_type):
            body: dict[str, object] = {"error": code, "message": str(exc)}
            if isinstance(exc, errors.NotImplementedYet):
                body.update(function=exc.function, owner=exc.owner)
            return JSONResponse(status_code=status, content=body)
    return JSONResponse(status_code=500, content={"error": "internal_error", "message": "unexpected error"})


# Note: no blanket ValueError handler on purpose. pydantic.ValidationError is a ValueError,
# so mapping ValueError to 422 would disguise internal bugs as client errors.
# Client input is validated in the routes (FastAPI/Pydantic -> 422).
app.add_exception_handler(errors.ResolveIQError, _handle_resolveiq_error)

app.include_router(tickets_router)
app.include_router(analytics_router)
app.include_router(audit_router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    """Liveness + configuration summary. Never reveals secrets (only whether a key is set)."""
    settings = get_settings()
    return HealthResponse(
        version=__version__,
        taxonomy_version=settings.taxonomy.version,
        priority_matrix_version=settings.priority_matrix.version,
        thresholds_version=settings.thresholds.version,
        thresholds_calibrated=settings.thresholds.calibrated,
        groq_api_key_configured=settings.groq_api_key is not None,
    )
