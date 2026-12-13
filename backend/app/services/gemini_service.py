import atexit
import logging
import threading
from typing import Optional, Sequence

import httpcore2
import httpx2
import requests
from flask import current_app, has_app_context
from google import genai
from google.genai import errors, types

from app.config import DEFAULT_SYSTEM_PROMPT
from app.services.conversation_store import (
    DEFAULT_CONTEXT_WINDOW_MESSAGES,
    build_content,
    slice_context_window,
    validate_context_window,
)

logger = logging.getLogger(__name__)

PLACEHOLDER_API_KEY = "your_gemini_api_key_here"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_MAX_OUTPUT_TOKENS = 512
DEFAULT_TIMEOUT_SECONDS = 60

_client_cache: dict[tuple[str, int], genai.Client] = {}
_client_cache_lock = threading.Lock()


class GeminiConfigurationError(Exception):
    """Raised when Gemini API configuration (such as GEMINI_API_KEY) is missing or invalid."""


class GeminiTimeoutError(Exception):
    """Raised when a request to the Gemini API times out."""


class GeminiServiceError(Exception):
    """Raised when the Gemini API fails to generate a valid response."""


def _parse_positive_int(raw_value: object, field_name: str) -> int:
    """Validate and convert a configuration value into a positive integer."""
    try:
        parsed = int(raw_value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise GeminiConfigurationError(f"{field_name} must be a positive integer.") from exc

    if parsed <= 0:
        raise GeminiConfigurationError(f"{field_name} must be greater than zero.")
    return parsed


def _resolve_config(
    api_key: Optional[str],
    model: Optional[str],
    max_output_tokens: Optional[int],
    timeout_seconds: Optional[int],
    system_prompt: Optional[str],
) -> tuple[str, str, int, int, str]:
    """Resolve Gemini settings from explicit arguments or Flask app configuration."""
    config = current_app.config if has_app_context() else {}

    resolved_key = (api_key if api_key is not None else config.get("GEMINI_API_KEY", "")).strip()
    if not resolved_key or resolved_key == PLACEHOLDER_API_KEY:
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured.")

    resolved_model = (model if model is not None else config.get("GEMINI_MODEL", DEFAULT_MODEL)).strip()
    if not resolved_model:
        raise GeminiConfigurationError("GEMINI_MODEL is not configured.")

    raw_max_tokens = (
        max_output_tokens
        if max_output_tokens is not None
        else config.get("GEMINI_MAX_OUTPUT_TOKENS", DEFAULT_MAX_OUTPUT_TOKENS)
    )
    resolved_max_tokens = _parse_positive_int(raw_max_tokens, "GEMINI_MAX_OUTPUT_TOKENS")

    raw_timeout = (
        timeout_seconds
        if timeout_seconds is not None
        else config.get("GEMINI_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)
    )
    resolved_timeout = _parse_positive_int(raw_timeout, "GEMINI_TIMEOUT_SECONDS")

    resolved_system_prompt = (
        system_prompt
        if system_prompt is not None
        else config.get("GEMINI_SYSTEM_PROMPT", DEFAULT_SYSTEM_PROMPT)
    ).strip() or DEFAULT_SYSTEM_PROMPT

    return (
        resolved_key,
        resolved_model,
        resolved_max_tokens,
        resolved_timeout,
        resolved_system_prompt,
    )


def _get_client(api_key: str, timeout_seconds: int) -> genai.Client:
    """Return a cached Gemini SDK client for the given credentials and timeout."""
    cache_key = (api_key, timeout_seconds)
    with _client_cache_lock:
        client = _client_cache.get(cache_key)
        if client is None:
            http_options = types.HttpOptions(
                timeout=timeout_seconds * 1000,
                retry_options=types.HttpRetryOptions(attempts=1),
            )
            client = genai.Client(api_key=api_key, http_options=http_options)
            _client_cache[cache_key] = client
        return client


def clear_client_cache() -> None:
    """Close and clear all cached Gemini SDK clients."""
    with _client_cache_lock:
        clients = list(_client_cache.values())
        _client_cache.clear()
    for client in clients:
        try:
            client.close()
        except Exception as exc:
            logger.debug(
                "Ignoring error while closing cached Gemini client: %s",
                type(exc).__name__,
            )


atexit.register(clear_client_cache)


def resolve_context_window_size(window_size: Optional[int] = None) -> int:
    """Resolve and validate the sliding window size from explicit value or Flask config."""
    config = current_app.config if has_app_context() else {}
    raw_window = (
        window_size
        if window_size is not None
        else config.get("CONTEXT_WINDOW_MESSAGES", DEFAULT_CONTEXT_WINDOW_MESSAGES)
    )
    try:
        return validate_context_window(raw_window)
    except ValueError as exc:
        raise GeminiConfigurationError(str(exc)) from exc


def generate_gemini_response(
    message: str,
    *,
    history: Optional[Sequence[types.Content]] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    max_output_tokens: Optional[int] = None,
    timeout_seconds: Optional[int] = None,
    context_window_messages: Optional[int] = None,
    system_prompt: Optional[str] = None,
) -> str:
    """Send a user message (with windowed conversation history) to Gemini and return the text."""
    (
        resolved_key,
        resolved_model,
        resolved_max_tokens,
        resolved_timeout,
        resolved_system_prompt,
    ) = _resolve_config(
        api_key=api_key,
        model=model,
        max_output_tokens=max_output_tokens,
        timeout_seconds=timeout_seconds,
        system_prompt=system_prompt,
    )
    resolved_window = resolve_context_window_size(context_window_messages)

    client = _get_client(resolved_key, resolved_timeout)
    generation_config = types.GenerateContentConfig(
        max_output_tokens=resolved_max_tokens,
        system_instruction=resolved_system_prompt,
    )
    windowed_history = slice_context_window(history or (), resolved_window)
    contents = [*windowed_history, build_content("user", message)]

    try:
        response = client.models.generate_content(
            model=resolved_model,
            contents=contents,
            config=generation_config,
        )
    except (
        TimeoutError,
        httpx2.TimeoutException,
        httpcore2.TimeoutException,
        requests.exceptions.Timeout,
    ) as exc:
        logger.warning("Gemini API request timed out after %ss.", resolved_timeout)
        raise GeminiTimeoutError(
            f"Gemini API request timed out after {resolved_timeout} seconds."
        ) from exc
    except errors.APIError as exc:
        status_code = getattr(exc, "code", None)
        api_status = getattr(exc, "status", None)
        if status_code in (408, 504) or api_status == "DEADLINE_EXCEEDED":
            logger.warning(
                "Gemini API returned timeout status (code=%s, status=%s).",
                status_code,
                api_status,
            )
            raise GeminiTimeoutError(
                f"Gemini API request timed out after {resolved_timeout} seconds."
            ) from exc
        logger.error("Gemini API request failed with status %s.", status_code)
        raise GeminiServiceError("Failed to generate a response from the Gemini API.") from exc
    except Exception as exc:
        logger.error(
            "Unexpected error while calling Gemini API: %s",
            type(exc).__name__,
        )
        raise GeminiServiceError("An unexpected error occurred while contacting Gemini.") from exc

    text = getattr(response, "text", None)
    if not text or not text.strip():
        raise GeminiServiceError("Gemini returned an empty response.")

    return text.strip()
