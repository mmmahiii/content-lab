"""Runtime configuration, read from the environment once per process.

Everything has a working default so the factory runs with no setup: without API keys the
paid providers are simply unavailable and the offline fallbacks are used (and labelled).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _float(source: dict[str, str], name: str, default: float) -> float:
    raw = source.get(name, "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        return default


@dataclass(frozen=True)
class FactoryConfig:
    data_dir: Path
    # Text and vision model (planning, Page DNA, templates).
    llm_model: str = "claude-haiku-5-5"
    # Image model for backgrounds, cast and scene stills.
    image_model: str = "gemini-3.1-flash-lite-image"
    usd_to_gbp: float = 0.79
    # Starting monthly cap; changed later from the control panel (stored in the database).
    default_monthly_cap_gbp: float = 100.0
    # Starting most one reel may cost (10p); changed from the control panel.
    default_reel_cap_gbp: float = 0.10
    timezone: str = "Europe/London"
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    env: dict[str, str] = field(default_factory=dict)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "factory.db"

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def has_anthropic(self) -> bool:
        return any(
            self.env.get(k)
            for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE")
        )

    @property
    def gemini_key(self) -> str | None:
        return self.env.get("GEMINI_API_KEY") or self.env.get("GOOGLE_API_KEY") or None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> FactoryConfig:
        source = dict(os.environ if env is None else env)
        data_dir = Path(source.get("CONTENT_LAB_DATA_DIR") or ".content-lab").resolve()
        return cls(
            data_dir=data_dir,
            llm_model=source.get("CONTENT_LAB_LLM_MODEL") or "claude-haiku-5-5",
            image_model=source.get("CONTENT_LAB_IMAGE_MODEL") or "gemini-3.1-flash-lite-image",
            usd_to_gbp=_float(source, "CONTENT_LAB_USD_TO_GBP", 0.79),
            default_monthly_cap_gbp=_float(source, "CONTENT_LAB_MONTHLY_CAP_GBP", 100.0),
            default_reel_cap_gbp=_float(source, "CONTENT_LAB_PER_REEL_CAP_GBP", 0.10),
            timezone=source.get("CONTENT_LAB_TIMEZONE") or "Europe/London",
            ffmpeg_bin=source.get("FFMPEG_BIN") or "ffmpeg",
            ffprobe_bin=source.get("FFPROBE_BIN") or "ffprobe",
            env=source,
        )
