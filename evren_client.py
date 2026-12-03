from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)


load_dotenv()

DEFAULT_BASE_URL = "https://evren-llmapi.ssyz.org.tr/v1"
DEFAULT_MODEL = "auto"
REQUEST_TIMEOUT_SECONDS = 120.0
MAX_RETRIES = 3


class EvrenError(RuntimeError):
    """A safe, user-facing EVREN API error."""


def get_evren_model() -> str:
    return os.getenv("EVREN_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


@lru_cache(maxsize=1)
def get_evren_client() -> OpenAI:
    api_key = os.getenv("EVREN_API_KEY", "").strip()
    if not api_key:
        raise EvrenError("EVREN_API_KEY is missing. Add it to the .env file.")

    base_url = os.getenv("EVREN_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL
    return OpenAI(
        api_key=api_key,
        base_url=base_url.rstrip("/"),
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )


def _raise_safe_error(exc: Exception) -> None:
    if isinstance(exc, EvrenError):
        raise exc
    if isinstance(exc, AuthenticationError):
        raise EvrenError("EVREN authentication failed. Check EVREN_API_KEY.") from exc
    if isinstance(exc, RateLimitError):
        raise EvrenError("EVREN rate limit was exceeded. Please try again shortly.") from exc
    if isinstance(exc, APITimeoutError):
        raise EvrenError("EVREN request timed out after retries.") from exc
    if isinstance(exc, APIConnectionError):
        raise EvrenError("EVREN API could not be reached after retries.") from exc
    if isinstance(exc, APIStatusError):
        body = str(getattr(exc, "body", ""))
        if exc.status_code == 403 and "terms_not_accepted" in body:
            raise EvrenError(
                "EVREN usage terms have not been accepted for this account. "
                "Accept them in the EVREN portal and try again."
            ) from exc
        if exc.status_code == 404:
            raise EvrenError("EVREN endpoint or model was not found. Check EVREN_BASE_URL and EVREN_MODEL.") from exc
        if exc.status_code == 400:
            raise EvrenError("EVREN rejected the request. Check whether EVREN_MODEL supports the requested output format.") from exc
        raise EvrenError(f"EVREN API returned HTTP {exc.status_code}.") from exc
    raise EvrenError("EVREN returned an unexpected error.") from exc


def generate_text(
    prompt: str,
    *,
    system_prompt: Optional[str] = None,
    messages: Optional[List[Dict[str, str]]] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    json_output: bool = False,
) -> str:
    request_messages: List[Dict[str, str]] = []
    if messages:
        request_messages.extend(messages)
    else:
        if system_prompt:
            request_messages.append({"role": "system", "content": system_prompt})
        request_messages.append({"role": "user", "content": prompt})

    request: Dict[str, Any] = {
        "model": get_evren_model(),
        "messages": request_messages,
        "stream": False,
    }
    if temperature is not None:
        request["temperature"] = temperature
    if max_tokens is not None:
        request["max_tokens"] = max_tokens
    if json_output:
        request["response_format"] = {"type": "json_object"}

    try:
        response = get_evren_client().chat.completions.create(**request)
    except Exception as exc:
        _raise_safe_error(exc)
        raise AssertionError("unreachable")

    if not response.choices:
        raise EvrenError("EVREN returned no completion choices.")

    choice = response.choices[0]
    if choice.finish_reason == "length":
        raise EvrenError("EVREN response was cut off by the model token limit.")

    content = choice.message.content
    if not isinstance(content, str) or not content.strip():
        raise EvrenError("EVREN returned an empty response.")
    return content.strip()


def list_evren_models() -> List[str]:
    try:
        models = get_evren_client().models.list()
    except Exception as exc:
        _raise_safe_error(exc)
        raise AssertionError("unreachable")
    return sorted(model.id for model in models.data if model.id)
