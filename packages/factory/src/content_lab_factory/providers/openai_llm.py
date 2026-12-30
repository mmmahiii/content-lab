"""ChatGPT (OpenAI) as the text and vision writer, and the switch between it and Claude.

ChatGPT is an option (Claude is the default). The model is GPT-6 Luna, OpenAI's model at
the same price as Claude Haiku 5.5 ($0.10 in / $0.50 out per million tokens). Every caller
keeps asking for "the writer" exactly as before; :class:`RoutedWriter` sends the call to
ChatGPT when it is chosen and has a key, else to Claude, else nothing (built-in drafts).
Calls go through the same spend guard, so the per-reel limit and monthly cap still hold.
"""

from __future__ import annotations

import base64
import json
import mimetypes
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from content_lab_factory.providers import connection
from content_lab_factory.providers.errors import provider_message
from content_lab_factory.providers.llm import (
    ANSWER_TOOL,
    NoConnection,
    WriterUnavailable,
    answer_schema,
    input_allowance,
    salvage,
)
from content_lab_factory.spend import SpendGuard, llm_cost_usd

T = TypeVar("T", bound=BaseModel)

OPENAI_MODEL = "gpt-6-luna"
PROVIDERS = ("openai", "anthropic")
DEFAULT_PROVIDER = "anthropic"
SETTING = "text_provider"
_EFFORT = {"low": "low", "medium": "medium", "high": "high", "max": "high", "xhigh": "high"}


class OpenAIWriter:
    def __init__(
        self,
        *,
        spend: SpendGuard,
        api_key: str | None = None,
        client: Any | None = None,
        model: str = OPENAI_MODEL,
    ) -> None:
        self.spend = spend
        self.model = model
        self._api_key = api_key
        self._client = client
        self.enabled = bool(api_key or client)

    def use_key(self, api_key: str | None) -> None:
        self._api_key = api_key
        self._client = None
        self.enabled = bool(api_key)

    @property
    def client(self) -> Any:
        if self._client is None:
            import openai

            self._client = openai.OpenAI(api_key=self._api_key, timeout=180.0, max_retries=2)
        return self._client

    def check(self) -> str:
        if not self.enabled:
            raise WriterUnavailable("no OpenAI key configured")
        self.client.models.retrieve(self.model)
        return self.model

    def estimate_gbp(
        self, *, input_tokens: int, output_tokens: int, model: str | None = None
    ) -> float:
        return self.spend.to_gbp(
            llm_cost_usd(self.model, input_tokens=input_tokens, output_tokens=output_tokens)
        )

    def structured(
        self,
        *,
        purpose: str,
        system: str,
        prompt: str,
        output: type[T],
        images: Sequence[Path] = (),
        subject: str | None = None,
        max_tokens: int = 8000,
        effort: str = "medium",
        estimate_input_tokens: int = 6000,
        model: str | None = None,  # a Claude model name from the caller: same tier here
    ) -> T:
        if not self.enabled:
            raise WriterUnavailable("no OpenAI key configured")
        model = self.model
        # Before any money is held: a picture that can't be read costs nothing.
        content: list[dict[str, Any]] = [_image_part(p) for p in images[:20]]
        content.append({"type": "input_text", "text": prompt})
        reservation = self.spend.authorize(
            provider="openai",
            model=model,
            purpose=purpose,
            estimate_gbp=self.estimate_gbp(
                input_tokens=input_allowance(estimate_input_tokens, system, prompt, output)
                + 1600 * len(images),
                output_tokens=max_tokens,
            ),
            subject=subject,
        )
        try:
            import openai
        except ImportError as exc:  # pragma: no cover - the package is a dependency
            self.spend.release(reservation)
            raise WriterUnavailable("the openai package is not installed") from exc
        try:
            request = {
                "model": model,
                "instructions": system,
                "input": [{"role": "user", "content": content}],
                "max_output_tokens": max_tokens,
                "reasoning": {"effort": _EFFORT.get(effort, "low")},
            }
            if purpose == "design_reel":
                # Strict mode requires every property, even unused layer options.
                response = connection.reach(lambda: self.client.responses.create(
                    **request,
                    tools=[
                        {
                            "type": "function",
                            "name": ANSWER_TOOL,
                            "strict": False,
                            "description": "Return the complete design in one call.",
                            "parameters": answer_schema(output, purpose),
                        }
                    ],
                    tool_choice={"type": "function", "name": ANSWER_TOOL},
                    parallel_tool_calls=False,
                ))
            else:
                response = connection.reach(
                    lambda: self.client.responses.parse(**request, text_format=output)
                )
        except BaseException as exc:
            if not isinstance(exc, openai.OpenAIError):
                self.spend.release(reservation)
                raise
            self.spend.record(
                provider="openai",
                model=model,
                purpose=purpose,
                cost_usd=0.0,
                subject=subject,
                status="failed",
                reservation=reservation,
            )
            if connection.never_left(exc):
                raise NoConnection(connection.MESSAGE) from None
            raise WriterUnavailable(provider_message("ChatGPT", exc)) from None
        usage = getattr(response, "usage", None)
        cached = int(getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", 0) or 0)
        input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        tokens = {
            "input_tokens": max(0, input_tokens - cached),
            "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
            "cache_read_tokens": cached,
            "cache_write_tokens": 0,
        }
        self.spend.record(
            provider="openai",
            model=model,
            purpose=purpose,
            cost_usd=llm_cost_usd(model, **tokens),
            units=tokens,
            subject=subject,
            reservation=reservation,
        )
        if purpose == "design_reel":
            # Usage has already been recorded, including for truncated arguments.
            for item in response.output:
                if item.type == "function_call" and item.name == ANSWER_TOOL:
                    try:
                        data = json.loads(item.arguments)
                    except (ValueError, TypeError):
                        break
                    if isinstance(data, dict):
                        result = salvage(output, data)
                        if result is not None:
                            return result
            raise WriterUnavailable("ChatGPT returned an incomplete design")
        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            raise WriterUnavailable("ChatGPT returned no usable answer")
        return parsed  # type: ignore[no-any-return]


class RoutedWriter:
    """Looks like the Claude writer to every caller; picks ChatGPT or Claude per call."""

    def __init__(self, claude: Any, openai_writer: OpenAIWriter, db: Any) -> None:
        self.claude = claude
        self.openai = openai_writer
        self.db = db

    @property
    def preferred(self) -> str:
        value = self.db.get_setting(SETTING, DEFAULT_PROVIDER)
        return value if value in PROVIDERS else DEFAULT_PROVIDER

    def set_preferred(self, provider: str) -> None:
        if provider not in PROVIDERS:
            raise ValueError(f"unknown provider: {provider}")
        self.db.set_setting(SETTING, provider)
        self.db.log_event("network", "text_provider_changed", {"provider": provider})

    @property
    def active(self) -> Any:
        if self.preferred == "openai" and self.openai.enabled:
            return self.openai
        return self.claude

    @property
    def active_name(self) -> str:
        return "openai" if self.active is self.openai else "anthropic"

    @property
    def enabled(self) -> bool:
        return bool(self.active.enabled)

    @property
    def model(self) -> str:
        return str(self.active.model)

    @model.setter
    def model(self, value: str) -> None:
        self.claude.model = value

    @property
    def spend(self) -> SpendGuard:
        return self.claude.spend

    def use_key(self, api_key: str | None, *, enabled: bool) -> None:
        self.claude.use_key(api_key, enabled=enabled)

    def use_openai_key(self, api_key: str | None) -> None:
        self.openai.use_key(api_key)

    def check(self) -> str:
        return str(self.active.check())

    def estimate_gbp(self, **kw: Any) -> float:
        return float(self.active.estimate_gbp(**kw))

    def structured(self, **kw: Any) -> Any:
        return self.active.structured(**kw)

    def describe(self) -> dict[str, Any]:
        return {
            "preferred": self.preferred,
            "using": self.active_name if self.enabled else None,
            "openai_ready": self.openai.enabled,
            "claude_ready": bool(self.claude.enabled),
            "openai_model": self.openai.model,
            "claude_model": self.claude.model,
        }

    def __getattr__(self, name: str) -> Any:  # anything else Claude-specific
        return getattr(self.claude, name)


def _image_part(path: Path) -> dict[str, Any]:
    from PIL import Image

    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    data = path.read_bytes()
    if mime not in ("image/png", "image/jpeg", "image/webp", "image/gif") or len(data) > 4_500_000:
        import io

        with Image.open(path) as img:
            img = img.convert("RGB")
            img.thumbnail((1568, 1568))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=85)
        data, mime = buf.getvalue(), "image/jpeg"
    return {
        "type": "input_image",
        "image_url": f"data:{mime};base64,{base64.b64encode(data).decode()}",
    }
