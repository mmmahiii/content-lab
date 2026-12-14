"""Which Claude and Gemini models the app uses, chosen on the Settings page.

Cheapest first; the first of each list is the default."""

from __future__ import annotations

from typing import Any

from content_lab_factory.spend import image_cost_usd, llm_cost_usd

MODEL_OPTIONS: dict[str, list[tuple[str, str]]] = {
    "anthropic": [
        ("claude-haiku-5-5", "Claude Haiku 5.5 (cheapest)"),
        ("claude-sonnet-5-5", "Claude Sonnet 5.5"),
        ("claude-opus-5-5", "Claude Opus 5.5 (best writing)"),
    ],
    "gemini": [
        ("gemini-3.1-flash-lite-image", "Nano Banana 2 Lite (cheapest)"),
        ("gemini-nano-banana-2.1", "Nano Banana 2.1 (better with the couple's look)"),
        ("gemini-3.1-flash-image", "Nano Banana 2"),
        ("gemini-3-pro-image", "Nano Banana Pro (best, dearest)"),
    ],
}
SETTING = {"anthropic": "llm_model", "gemini": "image_model"}
DEFAULTS = {name: options[0][0] for name, options in MODEL_OPTIONS.items()}

# A typical reel: one plan written (about 3,500 tokens in, 1,500 out) and, at most,
# one new picture with a couple of reference pictures.
PLAN_IN, PLAN_OUT = 3500, 1500


def describe(current: dict[str, str], usd_to_gbp: float) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, options in MODEL_OPTIONS.items():
        rows = []
        for model, label in options:
            if name == "anthropic":
                usd = llm_cost_usd(model, input_tokens=PLAN_IN, output_tokens=PLAN_OUT)
                what = "to write a reel's plan"
            else:
                usd = image_cost_usd(model, references=2)
                what = "per new picture (most reels reuse pictures for free)"
            rows.append(
                {
                    "id": model,
                    "label": label,
                    "pence": round(usd * usd_to_gbp * 100, 2),
                    "per": what,
                }
            )
        out[name] = {"current": current[name], "options": rows}
    return out
