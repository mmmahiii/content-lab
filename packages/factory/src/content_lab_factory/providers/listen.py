"""An AI that hears. Claude and ChatGPT here only look at pictures, so the sound of an uploaded reel
goes to Gemini, which takes audio itself (32 tokens a second, not only speech)."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from typing import Any, TypeVar

from pydantic import BaseModel

from content_lab_factory.providers import connection, gemini

MODEL = "gemini-3.8-flash"
# USD per million tokens, sound in and text (with thinking) out: Google's prices from 1 January 2027.
PRICE_IN, PRICE_OUT = 1.50, 7.50
TOKENS_PER_S = 32
MOST_OUT = 5000
MAX_BYTES = 14_000_000  # Google takes 20 MB in one request, and base64 adds a third

T = TypeVar("T", bound=BaseModel)
#: Its own line: voice and picture calls that hang keep the shared one busy, and it then never got sent.
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="listen")


def cost_usd(tokens_in: float, tokens_out: float) -> float:
    return (tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1e6


def most_usd(seconds: float, prompt: str, output: type[BaseModel]) -> float:
    """The most one listen can cost, for the hold on the money."""

    asked = len(prompt) + len(str(output.model_json_schema()))
    return cost_usd(seconds * TOKENS_PER_S + asked / 3 + 300, MOST_OUT)


class Listener:
    def __init__(self, api_key: str, client: Any = None) -> None:
        self._api_key, self._client = api_key, client

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            self._client = genai.Client(
                api_key=self._api_key,
                # One attempt: a refusal comes back at once instead of being tried again out of sight.
                http_options={"api_version": "v1beta", "timeout": 150_000, "retry_options": {"attempts": 1}},
            )
        return self._client

    def hear(self, wav: bytes, prompt: str, output: type[T]) -> tuple[T | None, float]:
        """What it heard and what that cost in USD. None: it answered, but not readably."""

        from content_lab_factory.feed import _flat, _text

        if len(wav) > MAX_BYTES:
            raise ValueError("too long to listen to")
        result = connection.reach(lambda: gemini.request(
            lambda: self.client.interactions.create(
                model=MODEL,
                input=[
                    {"type": "text", "text": prompt},
                    {"type": "audio", "data": base64.b64encode(wav).decode(), "mime_type": "audio/wav"},
                ],
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": _flat(output.model_json_schema(mode="serialization")),
                },
                generation_config={"max_output_tokens": MOST_OUT, "thinking_level": "low"},
                store=False,
                timeout=140,
            ),
            deadline=150,
            pool=_pool,
        ))
        usage = getattr(result, "usage", None)
        used = {k: int(getattr(usage, f"total_{k}_tokens", 0) or 0) for k in ("input", "output", "thought")}
        cost = cost_usd(used["input"], used["output"] + used["thought"])
        try:
            return output.model_validate_json(_text(result)), cost
        except ValueError:
            return None, cost
