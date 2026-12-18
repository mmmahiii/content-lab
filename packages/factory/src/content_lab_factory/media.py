"""Small media helpers: probing files, thumbnails, hashing."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def media_type_for(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    return "other"


def mime_for(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def probe_image(path: Path) -> dict[str, Any]:
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img) or img
        has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        alpha_coverage = None
        if has_alpha:
            alpha = img.convert("RGBA").getchannel("A")
            hist = alpha.histogram()
            total = sum(hist) or 1
            # Share of pixels that are at least half opaque.
            alpha_coverage = round(sum(hist[128:]) / total, 4)
        return {
            "width": img.width,
            "height": img.height,
            "has_alpha": bool(has_alpha),
            "alpha_coverage": alpha_coverage,
        }


def probe_av(path: Path, ffprobe_bin: str = "ffprobe") -> dict[str, Any]:
    try:
        out = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,duration",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    data = json.loads(out or "{}")
    info: dict[str, Any] = {}
    duration = data.get("format", {}).get("duration")
    if duration:
        info["duration"] = round(float(duration), 3)
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and "width" not in info:
            info.update(width=stream.get("width"), height=stream.get("height"))
            info["video_codec"] = stream.get("codec_name")
            if str(stream.get("nb_frames", "")).isdigit():
                info["video_frames"] = int(stream["nb_frames"])
            if stream.get("duration") not in (None, "N/A"):
                info["video_duration"] = float(stream["duration"])
        if stream.get("codec_type") == "audio":
            info["has_audio"] = True
            info["audio_codec"] = stream.get("codec_name")
    return info


def probe(path: Path, ffprobe_bin: str = "ffprobe") -> dict[str, Any]:
    kind = media_type_for(path)
    if kind == "image":
        return probe_image(path)
    if kind in ("video", "audio"):
        return probe_av(path, ffprobe_bin)
    return {}


def make_thumbnail(
    source: Path, dest: Path, *, size: int = 480, ffmpeg_bin: str = "ffmpeg"
) -> Path | None:
    """A small preview (WebP) for images and the first frame of videos."""

    dest.parent.mkdir(parents=True, exist_ok=True)
    kind = media_type_for(source)
    try:
        if kind == "video":
            frame = dest.with_suffix(".frame.png")
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    "0.5",
                    "-i",
                    str(source),
                    "-frames:v",
                    "1",
                    str(frame),
                ],
                check=True,
                capture_output=True,
                timeout=60,
            )
            source = frame
        elif kind != "image":
            return None
        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img) or img
            img.thumbnail((size, size))
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
            img.save(dest, "WEBP", quality=82)
        return dest
    except (OSError, subprocess.SubprocessError):
        return None
