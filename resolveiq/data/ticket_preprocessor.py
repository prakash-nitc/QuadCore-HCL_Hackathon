"""Ticket preprocessing: normalisation, PII masking, completeness check, embedding text.

Owner: Venkatesh.

`build_embedding_text` is a shared contract (foundation): the index builder (Pranay)
and the retriever (Prakash) MUST produce identical text for the same fields, so
problem-to-problem matching is symmetric. Both sides first apply
`clean_ticket_text`, then `build_embedding_text`.
"""

from __future__ import annotations

import re
from typing import TypeVar

from resolveiq.core.schemas import Completeness, PreprocessedTicket, TicketInput, TicketText
from resolveiq.core.settings import get_settings

OWNER = "Venkatesh"
EMBEDDING_TEXT_VERSION = "embed-text-v1"

T = TypeVar("T", bound=TicketText)

# --- PII masking ------------------------------------------------------------------------
# Technical identifiers are deliberately NOT matched: error codes like ORA-12541,
# AADSTS50126, 0x80070005, HTTP 503 and ticket IDs like INC-000123 are kept, because
# the lookbehind rejects digits that follow a letter, digit, '-' or 'x'.
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_IPV4 = re.compile(r"(?<![\w.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\w|\.\d)")
_PHONE = re.compile(r"(?<![\w-])(?:\+\d{1,3}[\s-]?)?(?:\(?\d{2,5}\)?[\s-]?){2,4}\d{3,5}(?![\w-])")
_WHITESPACE = re.compile(r"\s+")

MASKS = (("[EMAIL]", _EMAIL), ("[IP]", _IPV4), ("[PHONE]", _PHONE))

# Words that carry no diagnostic information (used only for the completeness check).
_VAGUE_WORDS = frozenset(
    """a an the is are was be been it its this that my me i we our you your please pls plz help
    fix fixed asap urgent urgently now again still not no working work works broken issue issues
    problem problems error something anything system systems thing stuff can cant can't cannot
    doesnt doesn't dont don't isnt isn't wont won't do does did have has had get got to of on in
    for with and or but so just very really any some all thanks thank hi hello team sir madam
    immediately quickly soon today""".split()
)
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.'/-]*")


def normalize_whitespace(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def mask_pii(text: str) -> tuple[str, bool]:
    """Replace emails, IPv4 addresses and phone numbers. Returns (text, anything_masked)."""
    masked = False
    for token, pattern in MASKS:
        text, n = pattern.subn(token, text)
        masked = masked or n > 0
    return text, masked


def clean_text(text: str) -> tuple[str, bool]:
    """Whitespace normalisation + PII masking for one free-text value."""
    return mask_pii(normalize_whitespace(text))


def clean_ticket_text(ticket: T) -> tuple[T, bool]:
    """Return a cleaned copy of any TicketText (incoming or historical) and whether PII was masked.

    Only the problem-text fields are touched; labels and timestamps are unchanged.
    """
    title, m1 = clean_text(ticket.title)
    description, m2 = clean_text(ticket.description)
    symptoms: list[str] = []
    m3 = False
    for symptom in ticket.symptoms:
        cleaned, m = clean_text(symptom)
        m3 = m3 or m
        if cleaned:
            symptoms.append(cleaned)
    service = normalize_whitespace(ticket.affected_service) if ticket.affected_service else ticket.affected_service
    copy = ticket.model_copy(update={
        "title": title or ticket.title.strip(),
        "description": description or ticket.description.strip(),
        "symptoms": symptoms,
        "affected_service": (service or None) if isinstance(ticket, TicketInput) else service,
    })
    return copy, (m1 or m2 or m3)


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


def index_text(ticket: TicketText) -> str:
    """The exact text indexed for a historical ticket (clean -> build). Used by the index builder."""
    cleaned, _ = clean_ticket_text(ticket)
    return build_embedding_text(cleaned)


def _informative_words(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _VAGUE_WORDS and not w.startswith("[")]


def assess_completeness(ticket: TicketInput) -> tuple[Completeness, list[str]]:
    """Deterministic completeness rules (thresholds.input.min_description_words)."""
    min_words = get_settings().thresholds.input.min_description_words
    words = _WORD.findall(ticket.description)
    informative = _informative_words(f"{ticket.title} {ticket.description} {' '.join(ticket.symptoms)}")
    reasons: list[str] = []

    if len(words) < min_words:
        reasons.append(f"Description has {len(words)} words; at least {min_words} are needed.")
    if len(informative) < 3:
        reasons.append("Ticket does not name an application, device, error or observable symptom.")
    if reasons:
        return Completeness.INSUFFICIENT, reasons

    if not ticket.affected_service:
        reasons.append("Affected service is not specified.")
    if not ticket.symptoms and len(words) < 12:
        reasons.append("No symptoms listed and the description is short.")
    if reasons:
        return Completeness.PARTIAL, reasons
    return Completeness.COMPLETE, ["Title, description, affected service and symptoms are present."]


def preprocess_ticket(ticket: TicketInput) -> PreprocessedTicket:
    """Normalise whitespace, mask PII (emails, phone numbers, IP addresses), assess
    completeness against thresholds.input, and build the embedding text.

    Deterministic; calls no external service. Thin tickets return
    completeness=Insufficient with reasons (no exception).
    """
    cleaned, masked = clean_ticket_text(ticket)
    completeness, reasons = assess_completeness(cleaned)
    return PreprocessedTicket(
        ticket=cleaned,
        embedding_text=build_embedding_text(cleaned),
        completeness=completeness,
        completeness_reasons=reasons,
        pii_masked=masked,
    )
