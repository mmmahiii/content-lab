"""Safe provider errors for HTTP responses, saved jobs and logs."""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def provider_message(service: str, error: Exception) -> str:
    """SDK errors can contain URLs, credentials and prompts. Never echo their text."""

    status = getattr(error, "status_code", None) or getattr(error, "code", None)
    text = str(error).lower()
    if not isinstance(status, int):
        status = None
    logger.warning(
        "%s request failed (HTTP %s, %s)", service, status or "unknown", type(error).__name__
    )
    if status in (500, 502, 503, 504) or "service_unavailable" in text or "high demand" in text:
        code = f" ({status})" if status else " (503)" if "503" in text else ""
        return f"{service} is temporarily busy{code}. Wait a few minutes and try again."
    if status == 429 or "resource_exhausted" in text or "quota" in text or "429" in text:
        return f"{service} reached a request limit. Try later or check your quota and billing."
    if status in (401, 403) or any(
        word in text for word in ("401", "403", "api_key_invalid", "api key", "authentication")
    ):
        return f"{service} refused the key. Check the key and model access in Settings."
    if status == 404 or "not found" in text:
        return f"{service} could not find the selected model. Check the model in Settings."
    if "schema is too complex" in text:
        return f"{service} rejected the response format. Check for a Content Lab update."
    if status == 400:
        return f"{service} could not use this request. Check the input and model selection."
    return f"Could not complete the {service} request. Check your connection and try again."
