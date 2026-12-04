"""Shared LLM model factory for all agents.

Agents should use ``default_model()`` instead of passing a bare model name, so
that every agent gets the same client-side retry behaviour and Gemini location
(``config.LLM_LOCATION``). Retries mitigate
``429 RESOURCE_EXHAUSTED`` (quota temporarily exceeded) and transient 5xx errors,
see https://adk.dev/agents/models/google-gemini/#error-code-429-resource_exhausted
"""

from google.adk.models.google_llm import Gemini
from google.genai import types

from app import config


def default_model(model: str | None = None) -> Gemini:
    """Return a Gemini model adapter with retry options from config.

    Args:
        model: Model name; defaults to ``config.DEFAULT_LLM_MODEL``.
    """
    return Gemini(
        model=model or config.DEFAULT_LLM_MODEL,
        # Route Gemini calls to LLM_LOCATION (Agent Platform only; the API-key backend
        # has no locations).
        client_kwargs={"location": config.LLM_LOCATION} if config.USE_ENTERPRISE else None,
        retry_options=types.HttpRetryOptions(
            attempts=config.LLM_RETRY_ATTEMPTS,
            initial_delay=config.LLM_RETRY_INITIAL_DELAY,
            max_delay=config.LLM_RETRY_MAX_DELAY,
            exp_base=2,
            jitter=1,
            # Retry on rate limits and transient server errors.
            http_status_codes=[408, 429, 500, 502, 503, 504],
        ),
    )
