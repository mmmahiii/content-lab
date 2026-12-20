"""Claude for planning and reading pages, metered against the spend cap.

"AI plans, code polices": every call returns a Pydantic model validated by the SDK, and the
callers then check it with deterministic rules before anything is trusted.
"""

from __future__ import annotations

import base64
import mimetypes
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from content_lab_factory.providers.errors import provider_message
from content_lab_factory.spend import SpendGuard, llm_cost_usd

T = TypeVar("T", bound=BaseModel)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept server-side refusal fallbacks (Haiku 5.5 does not).
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}


class WriterUnavailable(RuntimeError):
    """No Claude credentials, or the provider failed; callers fall back to drafts."""


class ClaudeWriter:
    def __init__(
        self,
        *,
        spend: SpendGuard,
        model: str,
        enabled: bool,
        client: Any | None = None,
        api_key: str | None = None,
    ) -> None:
        self.spend = spend
        self.model = model
        self.enabled = enabled or client is not None
        self._client = client
        self._api_key = api_key

    def use_key(self, api_key: str | None, *, enabled: bool) -> None:
        """Switch to a newly saved key (or back to the environment's) without a restart."""

        self._api_key = api_key
        self._client = None
        self.enabled = enabled

    def check(self) -> str:
        """A free call that proves the key works and can use the model. Returns the model."""

        info = self.client.models.retrieve(self.model)
        return str(getattr(info, "display_name", None) or getattr(info, "id", self.model))

    @property
    def client(self) -> Any:
        if self._client is None:
            import anthropic

            kwargs: dict[str, Any] = {"timeout": 180.0, "max_retries": 2}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            self._client = anthropic.Anthropic(**kwargs)
        return self._client

    def estimate_gbp(
        self, *, input_tokens: int, output_tokens: int, model: str | None = None
    ) -> float:
        return self.spend.to_gbp(
            llm_cost_usd(
                model or self.model, input_tokens=input_tokens, output_tokens=output_tokens
            )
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
        model: str | None = None,
    ) -> T:
        if not self.enabled:
            raise WriterUnavailable("no Claude key configured")
        # One model for the whole call: a switch in Settings mid-call can't send a
        # dearer request against a cheaper reservation. The script and its editor can use different models.
        model = model or self.model
        estimated_usd = llm_cost_usd(
            model,
            input_tokens=estimate_input_tokens + 1600 * len(images),
            output_tokens=max_tokens if self.spend.is_reel(subject) else max_tokens // 2,
        )
        reservation = self.spend.authorize(
            provider="anthropic",
            model=model,
            purpose=purpose,
            estimate_gbp=self.spend.to_gbp(estimated_usd),
            subject=subject,
        )
        content: list[dict[str, Any]] = [_image_block(p) for p in images[:20]]
        content.append({"type": "text", "text": prompt})
        import anthropic

        try:
            response = self.client.beta.messages.parse(
                model=model,
                max_tokens=max_tokens,
                # The instructions are the same for every reel, so they are cached for five
                # minutes: later calls in a batch read them at a tenth of the input price
                # (a model's answer is the same with or without the cache).
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": content}],
                output_format=output,
                output_config={"effort": effort},
                **(
                    {"betas": [FALLBACK_BETA], "fallbacks": "default"}
                    if model in FALLBACK_MODELS
                    else {}
                ),
            )
        except ValidationError:
            # The SDK can fail parsing a truncated response before returning usage.
            # It still ran the model. Keep the reserved amount against the reel.
            self.spend.record(
                provider="anthropic",
                model=model,
                purpose=purpose,
                cost_usd=estimated_usd,
                subject=subject,
                status="failed",
                reservation=reservation,
            )
            raise WriterUnavailable("Claude returned an incomplete answer") from None
        except BaseException as exc:
            if not isinstance(exc, anthropic.AnthropicError):
                self.spend.release(reservation)
                raise
            self.spend.record(
                provider="anthropic",
                model=model,
                purpose=purpose,
                cost_usd=0.0,
                subject=subject,
                status="failed",
                reservation=reservation,
            )
            raise WriterUnavailable(provider_message("Claude", exc)) from None
        usage = getattr(response, "usage", None)
        tokens = {
            "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
            "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
            "cache_read_tokens": int(getattr(usage, "cache_read_input_tokens", 0) or 0),
            "cache_write_tokens": int(getattr(usage, "cache_creation_input_tokens", 0) or 0),
        }
        model_used = str(getattr(response, "model", None) or model)
        self.spend.record(
            provider="anthropic",
            model=model_used,
            purpose=purpose,
            cost_usd=llm_cost_usd(model_used, **tokens),
            units=tokens,
            subject=subject,
            reservation=reservation,
        )
        if getattr(response, "stop_reason", None) == "refusal":
            raise WriterUnavailable("Claude declined this request")
        parsed = getattr(response, "parsed_output", None)
        if parsed is None:
            raise WriterUnavailable("Claude returned no usable answer")
        return parsed  # type: ignore[no-any-return]


def _image_block(path: Path) -> dict[str, Any]:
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
        "type": "image",
        "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(data).decode()},
    }
