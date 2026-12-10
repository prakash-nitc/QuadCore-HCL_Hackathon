"""Server-side access control (implemented in the foundation because every module relies on it).

Prototype model (documented in docs/MODULE_CONTRACTS.md):

* No API key            -> role "analyst", Normal tickets only (least privilege).
* RESOLVEIQ_ANALYST_KEY -> role "analyst", authenticated.
* RESOLVEIQ_SECURITY_ANALYST_KEY -> role "security_analyst", may see Restricted tickets.
* Any other key         -> AuthenticationFailed (HTTP 401).

The role is NEVER taken from a client-supplied role field. A UI role selector
must send the matching key; the server decides.

Maintainer: Prakash (retrieval access restrictions). Shared: change via team PR.
"""

from __future__ import annotations

from hmac import compare_digest

from resolveiq.core.errors import AuthenticationFailed
from resolveiq.core.schemas import AccessContext, Role, Sensitivity
from resolveiq.core.settings import Settings, get_settings


def _matches(supplied: str, configured) -> bool:
    return configured is not None and compare_digest(
        supplied.encode("utf-8"), configured.get_secret_value().encode("utf-8")
    )


def resolve_access(api_key: str | None, settings: Settings | None = None) -> AccessContext:
    """Map an API key (or none) to an AccessContext. Raises AuthenticationFailed for unknown keys."""
    if api_key is None or not api_key.strip():
        return AccessContext(role=Role.ANALYST, authenticated=False)
    settings = settings or get_settings()
    key = api_key.strip()
    if _matches(key, settings.security_analyst_api_key):
        return AccessContext(role=Role.SECURITY_ANALYST, authenticated=True)
    if _matches(key, settings.analyst_api_key):
        return AccessContext(role=Role.ANALYST, authenticated=True)
    raise AuthenticationFailed("invalid API key")


def allowed_sensitivities(access: AccessContext) -> list[Sensitivity]:
    """Sensitivity values the caller may retrieve, display or export."""
    if access.can_view_restricted:
        return [Sensitivity.NORMAL, Sensitivity.RESTRICTED]
    return [Sensitivity.NORMAL]


def can_view(access: AccessContext, sensitivity: Sensitivity) -> bool:
    return sensitivity in allowed_sensitivities(access)
