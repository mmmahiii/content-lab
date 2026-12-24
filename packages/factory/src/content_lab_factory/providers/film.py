"""AI film: a short clip of one scene, made from storyboard pictures.

Google's Gemini Omni 1.2 Flash through the Interactions API. In the UK, Switzerland and the EEA
it refuses uploaded videos (to edit, extend or refer to), so a scene is described with pictures
and words instead (github.com/google-gemini/gemini-skills, gemini-omni-flash-api, checked
2026-12-24): up to 6 pictures, whole seconds from 3 to 15, 24 frames a second.
"""

from __future__ import annotations

import base64
import math
import subprocess
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from content_lab_factory.providers import gemini
from content_lab_factory.providers.errors import provider_message

MODEL = "gemini-omni-1.2-flash"
# ai.google.dev pricing, 2026-12-24: $12 per million video tokens, about $0.07 a second at 720p,
# and $1.50 per million tokens read.
USD_PER_SECOND = 0.07
USD_PER_TOKEN_READ = 1.50 / 1e6
USD_PER_TOKEN_MADE = 12.00 / 1e6
READ_ALLOWANCE_TOKENS = 12_000  # six pictures and the words
SHORTEST, LONGEST = 3, 15
MAX_PICTURES = 6


class FilmError(RuntimeError):
    """No clip came back. ``cost_usd`` is what it may have cost all the same, and ``busy`` says
    that nothing was wrong with the request: trying again in a while can work."""

    def __init__(self, message: str, *, cost_usd: float = 0.0, busy: bool = False) -> None:
        super().__init__(message)
        self.cost_usd = cost_usd
        self.busy = busy


@dataclass(frozen=True)
class Clip:
    mp4: bytes
    cost_usd: float
    placeholder: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


class Filmer(Protocol):
    name: str
    model: str

    def film(self, prompt: str, pictures: Sequence[Path], seconds: int) -> Clip: ...


def whole_seconds(seconds: float) -> int:
    """The length to ask for: never shorter than the scene, and what the model accepts."""

    return max(SHORTEST, math.ceil(round(seconds, 2)))


def clip_usd(seconds: int) -> float:
    """The most a clip of this length should cost."""

    return seconds * USD_PER_SECOND + READ_ALLOWANCE_TOKENS * USD_PER_TOKEN_READ


class GeminiFilmer:
    name = "gemini"
    model = MODEL
    TIMEOUT_S = 600
    # Its own slots: a clip takes minutes and must not hold up other reels' pictures.
    _slots = ThreadPoolExecutor(max_workers=3, thread_name_prefix="film")

    def __init__(self, api_key: str, client: Any | None = None) -> None:
        self._api_key = api_key
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            from google import genai

            self._client = genai.Client(
                api_key=self._api_key,
                # Never sent twice by the SDK: each send can be billed.
                http_options={"timeout": self.TIMEOUT_S * 1000, "retry_options": {"attempts": 1}},
            )
        return self._client

    def film(self, prompt: str, pictures: Sequence[Path], seconds: int) -> Clip:
        content: list[dict[str, Any]] = [
            {
                "type": "image",
                "mime_type": "image/jpeg",
                "data": base64.b64encode(path.read_bytes()).decode(),
            }
            for path in list(pictures)[:MAX_PICTURES]
        ]
        content.append({"type": "text", "text": prompt})
        future = self._slots.submit(
            lambda: self.client.interactions.create(
                model=self.model,
                input=content,
                response_format={
                    "type": "video",
                    "aspect_ratio": "9:16",
                    "resolution": "720p",
                    "duration": f"{seconds}s",
                    "delivery": "uri",
                },
                timeout=self.TIMEOUT_S,
            )
        )
        try:
            made = future.result(timeout=self.TIMEOUT_S + 30)
        except FutureTimeout:
            sent = not future.cancel()
            raise FilmError(
                "the AI film took too long", cost_usd=clip_usd(seconds) if sent else 0.0
            ) from None
        except Exception as exc:  # noqa: BLE001 - the SDK raises several unrelated error types
            # Refused or busy means nothing was made. Anything else may still be billed.
            status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            busy = gemini.is_busy(exc)
            refused = busy or (str(status).isdigit() and 400 <= int(status) < 500)
            raise FilmError(
                provider_message("Gemini", exc),
                cost_usd=0.0 if refused else clip_usd(seconds),
                busy=busy,
            ) from None
        cost, usage = _cost(made, seconds)
        video = getattr(made, "output_video", None)
        try:
            data = self._bytes(video)
        except Exception as exc:  # noqa: BLE001 - any failed download
            raise FilmError(provider_message("Gemini", exc), cost_usd=cost) from None
        if not data:
            raise FilmError("the AI film was declined and came back empty", cost_usd=cost)
        return Clip(mp4=data, cost_usd=cost, meta={"seconds": seconds, **usage})

    def _bytes(self, video: Any) -> bytes | None:
        data = getattr(video, "data", None)
        if data:
            return data if isinstance(data, bytes) else base64.b64decode(data)
        uri = getattr(video, "uri", None)
        return self.client.files.download(file=uri) if uri else None


def _cost(made: Any, seconds: int) -> tuple[float, dict[str, int]]:
    """What the finished call cost, from its token counts where it gives them."""

    usage = getattr(made, "usage", None)
    out = getattr(usage, "total_output_tokens", None)
    read = getattr(usage, "total_input_tokens", None)
    if not isinstance(out, int) or not isinstance(read, int):
        return clip_usd(seconds), {}
    return (
        out * USD_PER_TOKEN_MADE + read * USD_PER_TOKEN_READ,
        {"input_tokens": read, "output_tokens": out},
    )


class PlaceholderFilmer:
    """Free, offline stand-in: the storyboard pictures one after another, marked as a stand-in."""

    name = "placeholder"
    model = "placeholder-film-v1"

    def __init__(self, ffmpeg: str = "ffmpeg") -> None:
        self.ffmpeg = ffmpeg

    def film(self, prompt: str, pictures: Sequence[Path], seconds: int) -> Clip:
        shown = list(pictures)[:-1] or list(pictures)  # the last one is the cast sheet
        each = seconds / len(shown)
        cmd = [self.ffmpeg, "-y", "-v", "error"]
        for path in shown:
            cmd += ["-loop", "1", "-framerate", "24", "-t", f"{each:.3f}", "-i", str(path)]
        scaled = "".join(
            f"[{i}:v]scale=720:1280,setsar=1,format=yuv420p[p{i}];" for i in range(len(shown))
        )
        joined = "".join(f"[p{i}]" for i in range(len(shown)))
        graph = (
            f"{scaled}{joined}concat=n={len(shown)}:v=1:a=0,"
            "drawbox=x=0:y=0:w=iw:h=ih:color=magenta@0.9:t=14[v]"
        )
        out = Path(shown[0]).with_name(f"{Path(shown[0]).stem}-stand-in.mp4")
        cmd += ["-filter_complex", graph, "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast"]
        done = subprocess.run([*cmd, str(out)], check=False, capture_output=True, text=True)
        if done.returncode != 0:
            raise FilmError(f"the stand-in film failed: {done.stderr[-300:]}")
        data = out.read_bytes()
        out.unlink()
        return Clip(mp4=data, cost_usd=0.0, placeholder=True, meta={"seconds": seconds})


def build_filmer(config: Any) -> Filmer:
    key = config.gemini_key
    return GeminiFilmer(key) if key else PlaceholderFilmer(config.ffmpeg_bin)
