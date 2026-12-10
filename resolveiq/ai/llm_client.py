"""Shared Groq LLM client (the ONLY module that talks to the Groq API).

Owner: Suryashis. Used by: ticket_classifier (Pranay), resolution_generator (Suryashis).

Implementation requirements:
* Official `groq` SDK; API key from settings.groq_api_key (environment only).
* Model ID from settings.groq_model (pinned and logged in VersionInfo).
* JSON mode where the model supports it; timeout settings.groq_timeout_seconds;
  bounded retries with backoff on rate-limit/5xx errors.
* Optional on-disk response cache keyed by (model, system, user, temperature)
  for demo/evaluation reproducibility.
* Never log the API key. Never log unmasked ticket text.
"""

from __future__ import annotations

from typing import Any

from resolveiq.core.errors import not_implemented

OWNER = "Suryashis"


def chat_json(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.0,
    max_tokens: int = 1024,
    model: str | None = None,
) -> dict[str, Any]:
    """Send one chat request and return the parsed JSON object.

    Raises:
        LLMUnavailable: no API key, network error, rate limit or timeout after retries.
        LLMOutputInvalid: response is not a JSON object.
    Schema validation of the returned dict is the CALLER's job (Pydantic).
    """
    not_implemented("chat_json", OWNER)


def get_model_id() -> str:
    """The model ID actually used (for VersionInfo / audit)."""
    not_implemented("get_model_id", OWNER)
