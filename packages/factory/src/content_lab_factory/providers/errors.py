"""Safe provider errors for HTTP responses, saved jobs and logs."""

from __future__ import annotations

import logging
import re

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
    # Only show recognised diagnostic text. SDK exceptions and even API message
    # fields can echo credentials or a user's prompt.
    if service in ("Claude", "ChatGPT"):
        body = getattr(error, "body", None)
        if isinstance(body, dict):
            detail = body.get("error", body)
            message = detail.get("message") if isinstance(detail, dict) else None
            if isinstance(message, str) and re.fullmatch(
                r"Schema is too complex(?: for compilation)?[.]?|"
                r"Your credit balance is too low to access the Anthropic API[.]?|"
                r"Overloaded[.]?|Internal server error[.]?|Invalid x-api-key[.]?|"
                r"Request too large[.]?|Prompt is too long(?:: [0-9]+ tokens > [0-9]+ maximum)?[.]?|"
                r"(?:This model does not support|Unsupported parameter:) "
                r"['`]?([a-z_]+[.])*[a-z_]+['`]?[.]?",
                message,
                re.IGNORECASE,
            ):
                code = f" (HTTP {status})" if status else ""
                return f"{service}{code} — {message}"
        if status and status not in (500, 502, 503, 504):
            service = f"{service} (HTTP {status})"
        if "credit balance is too low" in text or "insufficient_quota" in text:
            return f"{service} has insufficient credit. Check your billing balance."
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
        return f"{service} rejected the response format. Schema is too complex."
    if status == 400:
        return f"{service} could not use this request. Check the input and model selection."
    return f"Could not complete the {service} request. Check your connection and try again."
