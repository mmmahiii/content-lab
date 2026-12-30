"""Rule-based quality checks on every finished reel. No paid AI call.

Blockers stop a reel from being offered for posting; warnings are shown to you.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from content_lab_factory.media import probe_av
from content_lab_factory.reels.canvas import MAX_SECONDS
from content_lab_factory.reels.planner import Finding, ReelPlan
from content_lab_factory.reels.spec import TemplateSpec

PACKAGE_FILES = ("reel.mp4", "cover.jpg", "captions.txt", "recipe.json")


def _volume_mean_db(path: Path, ffmpeg: str) -> float | None:
    try:
        out = subprocess.run(
            [
                ffmpeg,
                "-v",
                "info",
                "-i",
                str(path),
                "-vn",
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        ).stderr
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"mean_volume:\s*(-?[\d.]+) dB", out)
    return float(match.group(1)) if match else None


def _black_seconds(path: Path, ffmpeg: str, dark: bool = False) -> float:
    try:
        out = subprocess.run(
            [
                ffmpeg,
                "-v",
                "info",
                "-i",
                str(path),
                "-an",
                "-vf",
                # `dark`: white lines on black, where only a frame with nothing on it is a fault.
                "blackdetect=d=0.5:pix_th=0.12:pic_th=0.9995" if dark else "blackdetect=d=0.3:pix_th=0.08",
                "-f",
                "null",
                "-",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=180,
        ).stderr
    except (OSError, subprocess.SubprocessError):
        return 0.0
    return sum(float(d) for d in re.findall(r"black_duration:([\d.]+)", out))


def check_media(
    video: Path,
    template: TemplateSpec,
    *,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    quiet_ok: bool = False,
    dark: bool = False,
) -> tuple[list[Finding], dict[str, Any]]:
    findings: list[Finding] = []
    info = probe_av(video, ffprobe)
    if not info:
        return [Finding("format", "blocker", "the video file can't be read")], {}
    if (info.get("width"), info.get("height")) != (1080, 1920):
        findings.append(
            Finding(
                "format",
                "blocker",
                f"size is {info.get('width')}x{info.get('height')}, not 1080x1920",
            )
        )
    if info.get("video_codec") != "h264":
        findings.append(
            Finding("format", "blocker", f"video codec {info.get('video_codec')} is not H.264")
        )
    duration = float(info.get("duration") or 0)
    if template.freeform and duration > MAX_SECONDS:
        findings.append(Finding("length", "blocker", "Animation exceeds 90 seconds"))
    elif duration <= 0 or (
        not template.freeform
        and not template.min_seconds - 0.5 <= duration <= template.max_seconds + 0.5
    ):
        findings.append(
            Finding(
                "length",
                "blocker",
                f"{duration:.1f}s is outside {template.min_seconds:g}-{template.max_seconds:g}s",
            )
        )
    if template.sound.mode != "none":
        if not info.get("has_audio"):
            findings.append(Finding("sound", "blocker", "no sound track"))
        else:
            mean = _volume_mean_db(video, ffmpeg)
            info["mean_volume_db"] = mean
            if mean is not None and mean < -45 and not quiet_ok:
                findings.append(
                    Finding("sound", "blocker", f"sound is near silent ({mean:.0f} dB)")
                )
    black = _black_seconds(video, ffmpeg, dark)
    info["black_seconds"] = round(black, 2)
    if black > 0.5:
        findings.append(Finding("picture", "blocker", f"{black:.1f}s of black frames"))
    return findings, info


def check_package(
    folder: Path, plan: ReelPlan, *, placeholders: list[str], weak_matches: list[str]
) -> list[Finding]:
    findings: list[Finding] = []
    for name in PACKAGE_FILES:
        if not (folder / name).exists() or (folder / name).stat().st_size == 0:
            findings.append(Finding("package", "blocker", f"{name} is missing"))
    if len(plan.captions) < 1:
        findings.append(Finding("package", "blocker", "no caption"))
    if not plan.alt_text.strip():
        findings.append(Finding("package", "warning", "no alt text"))
    if not plan.pinned_comment.strip():
        findings.append(Finding("package", "warning", "no pinned comment"))
    if placeholders:
        findings.append(
            Finding(
                "stand_in",
                "warning",
                f"made with stand-in pictures ({', '.join(placeholders)}): fine for testing, not for posting",
            )
        )
    if weak_matches:
        findings.append(
            Finding("assets", "warning", f"closest-match parts used for {', '.join(weak_matches)}")
        )
    return findings
