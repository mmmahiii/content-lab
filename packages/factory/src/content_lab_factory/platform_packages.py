"""Offline publishing kits made from the completed MP4 and its saved plan."""

import csv
import io
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageOps

from content_lab_factory.reels import talk

# Caption budget, cover time fraction, approximate right and bottom UI margins.
PROFILES = {
    "instagram": (2200, 0.10, 0.15, 0.27),
    "shorts": (5000, 0.35, 0.18, 0.22),
    "tiktok": (2000, 0.60, 0.20, 0.30),
}


def fit(text: str, limit: int) -> str:
    # A byte ceiling also bounds code points and UTF-16 units.
    return text.encode()[:limit].decode(errors="ignore").strip()


def copy_for(plan: dict, platform: str) -> dict[str, str]:
    limit = PROFILES[platform][0]
    variants = plan.get("captions") or [""]
    beats = plan.get("beats") or []
    names = [v["who"] for v in plan.get("voices") or []]
    lines = [" ".join(t.text for t in talk.turns(b.get("say") or "", names)) or b.get("text") for b in beats]
    script = next(filter(None, lines), "")
    hook = plan.get("hook") or script or plan.get("subject") or variants[0]
    index = list(PROFILES).index(platform)
    caption = variants[index % len(variants)]
    parts = {"instagram": [caption, hook], "shorts": [script, caption], "tiktok": [hook, caption]}[
        platform
    ]

    def clean(s):
        return re.sub(r"#\w+", "", s.replace("<", "").replace(">", "")).strip()

    body = "\n\n".join(dict.fromkeys(clean(s) for s in parts if s))
    tags = [{"instagram": "Reels", "shorts": "Shorts", "tiktok": "TikTok"}[platform]]
    for raw in [
        *(plan.get("hashtags") or []),
        *re.findall(r"#\w+", caption),
        plan.get("subject") or hook,
    ]:
        tag = fit("".join(re.findall(r"\w+", raw)), 48)
        if tag and tag.casefold() not in {t.casefold() for t in tags}:
            tags.append(tag)
    count = {"instagram": 5, "shorts": 3, "tiktok": 4}[platform]
    hashtags = " ".join("#" + tag for tag in tags[:count])
    result = {
        "hashtags.txt": hashtags,
        "caption.txt": (fit(body, limit - len(hashtags.encode()) - 2) + "\n\n" + hashtags).strip(),
    }
    if platform == "shorts":
        result["title.txt"] = fit(
            " ".join((clean(hook) or clean(caption) or hashtags).split()), 100
        )
    return result


def read_boxes(frame: bytes):
    output = subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", "11", "tsv"],
        input=frame,
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout.decode()
    for word in csv.DictReader(io.StringIO(output), delimiter="\t", quoting=csv.QUOTE_NONE):
        if word["level"] == "5" and float(word["conf"]) >= 40 and word["text"].strip():
            yield tuple(int(word[k]) for k in ("left", "top", "width", "height"))


def inspect_frame(frame: bytes, platform: str) -> str:
    _, _, right, bottom = PROFILES[platform]
    with Image.open(io.BytesIO(frame)) as image:
        width, height = image.size
    try:
        boxes = list(read_boxes(frame))
    except (OSError, subprocess.SubprocessError):
        return "Text recognition unavailable. Check manually."
    if any(
        x + w > width * (1 - right) or y + h > height * (1 - bottom) or y < height * 0.12
        for x, y, w, h in boxes
    ):
        return "WARNING: text may be covered by buttons or captions."
    return "No overlap detected." if boxes else "No text recognized. Check manually."


def write_package(output, video: Path, plan: dict, platform: str, duration: float, ffmpeg: str):
    _, fraction, right, bottom = PROFILES[platform]
    notes = [
        f"Check the top 12%, right {right:.0%} and bottom {bottom:.0%} in the app.",
        "Estimated margins only. Sampled frames can miss moving text.",
        f"Cover at {duration * fraction:.2f}s. Select this frame if image uploads are unavailable.",
    ]
    with ZipFile(output, "w") as archive:
        archive.write(video, "reel.mp4")
        for filename, value in copy_for(plan, platform).items():
            archive.writestr(filename, value)
        for position in (0.10, 0.35, 0.60, 0.85):
            seconds = duration * position
            frame = subprocess.run(
                [
                    ffmpeg,
                    "-v",
                    "error",
                    "-ss",
                    str(seconds),
                    "-i",
                    str(video),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=540:-2",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "-",
                ],
                capture_output=True,
                check=True,
                timeout=20,
            ).stdout
            if not frame:
                notes.append(f"{seconds:.2f}s: frame unavailable. Check manually.")
                continue
            notes.append(f"{seconds:.2f}s: " + inspect_frame(frame, platform))
            if position == fraction:
                with Image.open(io.BytesIO(frame)) as image:
                    size = (420, 654) if platform == "instagram" else (540, 960)
                    cover = ImageOps.fit(image.convert("RGB"), size)
                    with archive.open("cover.jpg", "w") as dest:
                        cover.save(dest, format="JPEG", quality=92)
        if "cover.jpg" not in archive.namelist():
            raise ValueError("Could not extract a cover from this video.")
        archive.writestr("check-before-posting.txt", "\n".join(notes))
    return " ".join(note for note in notes if "WARNING" in note) or (
        "Text check incomplete. Review the video in the app."
        if any("manually" in n for n in notes)
        else "No overlap found in four samples. Check moving text in the app."
    )
