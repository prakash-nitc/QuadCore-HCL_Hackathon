"""Shared exception types.

Every module raises these (not bare Exceptions) so the API can map them to
consistent HTTP status codes in one place (see resolveiq/api/main.py).
"""

from __future__ import annotations

from typing import NoReturn


class ResolveIQError(Exception):
    """Base class for all ResolveIQ errors."""


class NotImplementedYet(ResolveIQError, NotImplementedError):
    """Raised by interface stubs. Never return fabricated results from a stub."""

    def __init__(self, function: str, owner: str) -> None:
        self.function = function
        self.owner = owner
        super().__init__(f"{function} is not implemented yet (owner: {owner}).")


def not_implemented(function: str, owner: str) -> NoReturn:
    """Helper used by every stub so unimplemented code fails loudly."""
    raise NotImplementedYet(function, owner)


class ConfigError(ResolveIQError):
    """A configuration file or environment variable is missing or invalid."""


class AuthenticationFailed(ResolveIQError):
    """An API key was supplied but does not match any configured demo credential."""


class TicketNotFound(ResolveIQError):
    """Ticket does not exist OR the caller is not allowed to see it.

    Both cases deliberately use the same error so restricted tickets cannot be
    discovered by probing IDs.
    """


class AnalysisNotFound(ResolveIQError):
    """Analysis does not exist, does not belong to the ticket, or is not visible."""


class InvalidStateTransition(ResolveIQError):
    """E.g. resolving an already resolved ticket or resolved_at before created_at."""


class IndexNotBuilt(ResolveIQError):
    """The vector index (ChromaDB collection) does not exist or is empty."""


class EmbeddingError(ResolveIQError):
    """The embedding model could not be loaded or failed to encode."""


class LLMUnavailable(ResolveIQError):
    """Groq API missing key, unreachable, rate-limited or timed out (after retries)."""


class LLMOutputInvalid(ResolveIQError):
    """The LLM response could not be parsed/validated (after the allowed retry)."""


class InsufficientEvidence(ResolveIQError):
    """Generation was requested without sufficient resolved evidence (gate violated)."""


class DataValidationError(ResolveIQError):
    """Dataset or stored data violates the schema or business rules."""
