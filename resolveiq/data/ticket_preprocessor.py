"""Ticket preprocessing: normalisation, PII masking, completeness check, embedding text.

Owner: Venky.

`build_embedding_text` is implemented in the foundation because it is a shared
contract: the index builder (Pranay) and the retriever (Prakash) MUST produce
identical text for the same fields, so problem-to-problem matching is symmetric.
Change it only through a team PR, and rebuild the index afterwards.
"""

from __future__ import annotations

from resolveiq.core.errors import not_implemented
from resolveiq.core.schemas import PreprocessedTicket, TicketInput, TicketText

OWNER = "Venky"
EMBEDDING_TEXT_VERSION = "embed-text-v1"


def build_embedding_text(ticket: TicketText) -> str:
    """Searchable text: title, description, symptoms, affected service ONLY.

    Never include labels (category, priority), root cause, resolution, timestamps
    or evaluation fields. Works for TicketInput and HistoricalTicket alike.
    """
    parts = [f"{ticket.title.strip().rstrip('.')}.", ticket.description.strip()]
    symptoms = [s.strip() for s in ticket.symptoms if s.strip()]
    if symptoms:
        parts.append(f"Symptoms: {'; '.join(symptoms)}.")
    if ticket.affected_service:
        parts.append(f"Service: {ticket.affected_service.strip()}.")
    return " ".join(p for p in parts if p)


def preprocess_ticket(ticket: TicketInput) -> PreprocessedTicket:
    """Normalise whitespace, mask PII (emails, phone numbers, IP addresses), assess
    completeness against thresholds.input, and build the embedding text.

    Must be deterministic and must not call any external service.
    Raises: nothing for weak input. Thin tickets return completeness=Insufficient
    with reasons. Schema errors are already rejected by TicketInput.
    """
    not_implemented("preprocess_ticket", OWNER)
