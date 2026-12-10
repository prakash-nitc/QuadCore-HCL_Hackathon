"""Shared Groq LLM client (the ONLY module that talks to the Groq API).

Owner: Suryashis. Used by: ticket_classifier (Pranay), resolution_generator (Suryashis).

Implementation requirements:
* Official `groq` SDK; API key from settings.groq_api_key (environment only).
* Model ID from settings.groq_model (pinned and logged in VersionInfo).
* JSON mode where the model supports it; timeout settings.groq_timeout_seconds;
  bounded retries with backoff on rate-limit/5xx errors.
* Optional on-disk response cache keyed by (model, system, user, temperature)
  for demo/evaluation reproducibility (enable with RESOLVEIQ_LLM_CACHE=1).
* Never log the API key. Never log unmasked ticket text.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from typing import Any

from resolveiq.core.errors import LLMOutputInvalid, LLMUnavailable
from resolveiq.core.settings import PROJECT_ROOT, get_settings

OWNER = "Suryashis"
MAX_ATTEMPTS = 3
log = logging.getLogger(__name__)
_CLIENT: Any = None
CACHE_DIR = PROJECT_ROOT / "storage" / "llm_cache"


def _client() -> Any:
    global _CLIENT
    settings = get_settings()
    if settings.groq_api_key is None:
        raise LLMUnavailable("GROQ_API_KEY is not set")
    if _CLIENT is None:
        from groq import Groq

        _CLIENT = Groq(api_key=settings.groq_api_key.get_secret_value(),
                       timeout=settings.groq_timeout_seconds, max_retries=0)
    return _CLIENT


def get_model_id() -> str:
    """The model ID actually used (for VersionInfo / audit)."""
    return get_settings().groq_model


def _cache_path(model: str, system: str, user: str, temperature: float) -> Any:
    key = hashlib.sha256(json.dumps([model, system, user, temperature]).encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{key}.json"


def _parse(content: str | None) -> dict[str, Any]:
    if not content:
        raise LLMOutputInvalid("empty LLM response")
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise LLMOutputInvalid("LLM response is not JSON") from None
        try:
            data = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise LLMOutputInvalid("LLM response is not valid JSON") from exc
    if not isinstance(data, dict):
        raise LLMOutputInvalid("LLM response JSON is not an object")
    return data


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
    model = model or get_model_id()
    use_cache = os.getenv("RESOLVEIQ_LLM_CACHE", "0") == "1"
    cache_file = _cache_path(model, system_prompt, user_prompt, temperature) if use_cache else None
    if cache_file is not None and cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    client = _client()
    import groq

    kwargs: dict[str, Any] = dict(
        model=model,
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        response_format={"type": "json_object"},
        temperature=temperature,
        max_tokens=max_tokens,
    )
    if model.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = "low"     # reasoning tokens count against max_tokens
        kwargs["max_tokens"] = max(max_tokens, 2048)

    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = client.chat.completions.create(**kwargs)
            data = _parse(response.choices[0].message.content)
            if cache_file is not None:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(json.dumps(data), encoding="utf-8")
            return data
        except LLMOutputInvalid:
            raise
        except groq.BadRequestError as exc:
            # json_validate_failed etc.: the model produced unusable output
            raise LLMOutputInvalid(f"Groq rejected the generation: {getattr(exc, 'status_code', '')}") from exc
        except (groq.AuthenticationError, groq.PermissionDeniedError, groq.NotFoundError) as exc:
            raise LLMUnavailable(f"Groq request not permitted ({type(exc).__name__})") from exc
        except (groq.RateLimitError, groq.APITimeoutError, groq.APIConnectionError,
                groq.InternalServerError) as exc:
            last_error = exc
            log.warning("Groq attempt %d/%d failed: %s", attempt, MAX_ATTEMPTS, type(exc).__name__)
            if attempt < MAX_ATTEMPTS:
                time.sleep(min(8.0, 1.5 * 2 ** (attempt - 1)))
        except groq.APIError as exc:
            last_error = exc
            break
    raise LLMUnavailable(f"Groq unavailable after retries ({type(last_error).__name__})") from last_error
