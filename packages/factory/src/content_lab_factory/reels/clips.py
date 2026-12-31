"""Real video for reels: clips from the bank, free stock footage, or AI video from a still.

A reel is video, not a slideshow. For every beat the line asks this module for a moving
shot before it pays for a picture, cheapest first:

Real-life batches with a stock key search each beat first, skipping recent footage.
Without a key the usual order is:

1. **The bank**: a clip already saved (from stock, AI or added by hand) that matches the
   beat's tags strongly enough. Free, and how footage gets reused across many reels.
2. **Stock footage** from Pixabay, then Pexels (credit-free licences): a few portrait results for the beat's action are
   looked at by Claude (a fraction of a penny) and the one that really shows it is
   downloaded, trimmed and filed in the bank for reuse.
3. **AI video** (Veo 3.1 Lite, image-to-video from the beat's picture) only when switched on
   in settings, and only within the reel's money limit. At about $0.05 a second it costs
   more than a whole reel's 10p limit, so it is off by default and will usually be blocked.

When none of these gives a clip, the line uses a still with life added (steam, shimmer: see
:mod:`content_lab_factory.render.motion`), labelled honestly as a moving still.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.assets.resolve import STRONG_MATCH, AssetResolver, Slot
from content_lab_factory.providers import gemini
from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.spend import SpendBlocked, SpendGuard

PEXELS_SEARCH = "https://api.pexels.com/videos/search"
PIXABAY_SEARCH = "https://pixabay.com/api/videos/"
# Pixabay asks that search results are cached for 24 hours.
STOCK_CACHE_SECONDS = 24 * 3600
CLIP_MAX_SECONDS = 8.0
RECENT_REELS = 5
MANY = 12
LICENCES = {
    "pexels": "Pexels licence: free to use, no attribution required",
    "pixabay": "Pixabay Content License: free to use and modify, no attribution required",
}
AI_VIDEO_MODEL = "veo-3.1-lite-generate-preview"
AI_VIDEO_USD_PER_SECOND = 0.05
AI_VIDEO_SETTING = "ai_video_on"
_STOP = {"a", "an", "the", "of", "in", "on", "with", "and", "into", "onto", "to", "at", "for"}


@dataclass
class ClipChoice:
    path: Path
    asset_id: str
    source: str  # clip | ai_video
    decision: dict[str, Any] = field(default_factory=dict)


class Pick(BaseModel):
    best: int = Field(description="Number of the clip that best shows the shot, or 0 if none do")


PICK_SYSTEM = (
    "You pick stock video for a vertical real-life reel. You see numbered "
    "thumbnails, one per clip, and a description of the shot needed. Return the number of "
    "the clip that clearly shows the caption and action (close enough that a viewer would "
    "believe it), or 0 if none do. Prefer hands-only shots with no faces."
)


def search_words(*texts: str, limit: int = 5) -> str:
    words: list[str] = []
    for text in texts:
        for w in re.findall(r"[a-zA-Z]+", text.lower()):
            if w not in _STOP and len(w) > 2 and w not in words:
                words.append(w)
    return " ".join(words[:limit])


def stock_query(caption: str, action: str, dish: str = "") -> str:
    """Short search phrases work better than a whole sentence of on-screen copy."""
    filler = {
        "this",
        "that",
        "your",
        "you",
        "what",
        "when",
        "why",
        "how",
        "then",
        "just",
        "are",
        "was",
        "for",
        "from",
        "have",
        "minutes",
        "seconds",
        "until",
        "now",
        "hands",
        "shot",
        "camera",
        "close",
        "shows",
        "here",
        "there",
        "these",
    }

    def terms(text: str) -> str:
        return " ".join(w for w in search_words(text, limit=20).split() if w not in filler)

    return search_words(dish, search_words(terms(action), limit=2), terms(caption), terms(action))


def _other_sizes(videos: dict[str, Any]) -> dict[str, str]:
    """A small copy to look at, and one that stays sharp when a wide picture is cropped upright."""

    files = sorted(
        (f for f in videos.values() if isinstance(f, dict) and f.get("url") and f.get("width")),
        key=lambda f: f["width"] * (f.get("height") or 0),
    )
    full = next((f for f in files if min(f["width"], f.get("height") or 0) >= 1080), files[-1] if files else None)
    look = next((f for f in files if f["width"] >= 600), files[0] if files else None)
    return {
        **({"large": full["url"]} if full else {}),
        **({"small": look["url"], "thumb": look.get("thumbnail") or ""} if look else {}),
    }


class ClipSource:
    def __init__(
        self,
        *,
        bank: AssetBank,
        resolver: AssetResolver,
        writer: ClaudeWriter,
        spend: SpendGuard,
        db: Any,
        env: dict[str, str],
        ffmpeg: str = "ffmpeg",
    ) -> None:
        self.bank = bank
        self.resolver = resolver
        self.writer = writer
        self.spend = spend
        self.db = db
        self.env = env
        self.ffmpeg = ffmpeg

    # ---- 1. the bank -------------------------------------------------------------------
    def from_bank(self, slot: Slot, *, chosen: list[str], seed: str) -> ClipChoice | None:
        res = self.resolver.resolve(slot, chosen=chosen, seed=seed)
        if not res.asset_id or res.decision == "none" or "weak_match" in res.flags:
            return None
        if not any(c.asset_id == res.asset_id and c.match >= STRONG_MATCH for c in res.candidates):
            return None
        path = self.bank.file_path(res.asset_id)
        if path is None:
            return None
        return ClipChoice(path, res.asset_id, "clip", res.as_dict())

    # ---- 2. stock footage --------------------------------------------------------------
    @property
    def pexels_key(self) -> str:
        return self.env.get("PEXELS_API_KEY", "")

    @property
    def pixabay_key(self) -> str:
        return self.env.get("PIXABAY_API_KEY", "")

    def stock_sources(self) -> list[str]:
        """Free stock libraries with a key, Pixabay first."""
        return [n for n, k in (("pixabay", self.pixabay_key), ("pexels", self.pexels_key)) if k]

    def from_stock(
        self,
        *,
        query: str,
        description: str,
        tags: dict[str, list[str]],
        page_id: str | None,
        reel_id: str,
        seconds: float = 0,
        chosen: list[str] | None = None,
    ) -> ClipChoice | None:
        if not query or not self.stock_sources():
            return None
        recent = self.bank.recent_reels_on_page(page_id, RECENT_REELS)
        avoid = set(self.bank.uses_in_reels(recent)).union(chosen or [])
        # Use library metadata when thumbnails or a vision key aren't available.
        words = set(search_words(query, description, limit=50).split())

        def match(v: dict[str, Any]) -> int:
            metadata = search_words(v.get("tags", ""), v.get("url", ""), limit=50)
            return len(words.intersection(metadata.split()))

        for source in self.stock_sources():
            try:
                found = self._search(source, query)
                if not found and len(query.split()) > 2:
                    found = self._search(source, " ".join(query.split()[:2]))
            except Exception:  # noqa: BLE001, S112 - no network or a bad key: try the next
                continue
            # Identify downloads by library and clip id, even across different searches.
            eligible = []
            cached = {}
            for video in found:
                if video.get("source") != source or video["duration"] < seconds:
                    continue
                if (
                    video.get("tags")
                    and not match(video)
                    and not (video.get("image") and self.writer and self.writer.enabled)
                ):
                    continue
                assets = self.db.all(
                    "SELECT * FROM assets WHERE kind='clip' AND json_extract(provenance,'$.provider')=? "
                    "AND json_extract(provenance,'$.id')=?",
                    (source, video["id"]),
                )
                if any(
                    a["id"] in avoid
                    or self.bank.block_reason(a)
                    or a["status"] != "approved"
                    or a["rights"].get("licence") != LICENCES[source]
                    for a in assets
                ):
                    continue
                for a in assets:
                    path = self.bank.file_path(a["id"])
                    if path and path.is_file() and a["attrs"].get("duration", 0) >= seconds:
                        cached[video["id"]] = a
                        break
                eligible.append(video)
            if not eligible:
                continue
            eligible.sort(key=match, reverse=True)
            pick = self._pick(eligible, description, reel_id)
            if pick is None:
                continue
            video = eligible[pick]
            asset = cached.get(video["id"])
            decision = "reuse" if asset else "create"
            if not asset:
                try:
                    asset = self._save_stock(
                        video, query=query, tags=tags, page_id=page_id, seconds=seconds
                    )
                except Exception:  # noqa: BLE001, S112 - broken download: try the backup
                    continue
            path = self.bank.file_path(asset["id"])
            if path is None:
                continue
            return ClipChoice(
                path,
                asset["id"],
                "clip",
                {
                    "decision": decision,
                    "reason": f"stock footage from {video['source_name']} for '{query}'",
                    "seconds": round(seconds, 3),
                },
            )
        return None

    def find(self, query: str) -> list[dict[str, Any]]:
        """What the free libraries have for this, up to a dozen clips; a library that can't be reached has none."""

        found: list[dict[str, Any]] = []
        for source in self.stock_sources():
            try:
                found += self._search(source, query, many=True)
            except Exception:  # noqa: BLE001, S112 - no network or a bad key: try the next
                continue
        return found

    def found_before(self, urls: set[str], queries: Sequence[str]) -> dict[str, dict[str, Any]]:
        """Clips by their page, out of the searches of the last day, or by searching again for what they were found with."""

        out: dict[str, dict[str, Any]] = {}
        for row in self.db.all("SELECT key FROM settings WHERE key LIKE 'stock_search:%'"):
            kept = (self.db.get_setting(row["key"]) or {}).get("found") or []
            out |= {v["url"]: v for v in kept if v.get("url") in urls}
        for query in queries:
            if len(out) == len(urls):
                break
            out |= {v["url"]: v for v in self.find(query) if v.get("url") in urls}
        return out

    def _search(self, source: str, query: str, many: bool = False) -> list[dict[str, Any]]:
        """One stock search, remembered for 24 hours (Pixabay's rule; it saves calls too)."""
        key = f"stock_search:{source}:{'many:' if many else ''}{query.lower()}"
        cached = self.db.get_setting(key) if self.db is not None else None
        if (
            isinstance(cached, dict)
            and time.time() - float(cached.get("at", 0)) < STOCK_CACHE_SECONDS
        ):
            return list(cached.get("found") or [])
        found = (
            self._pexels(query)
            if source == "pexels"
            else self._pixabay(query, MANY)
            if many
            else self._pixabay(query)
        )
        if self.db is not None:
            self.db.set_setting(key, {"at": time.time(), "found": found})
        return found

    def _pixabay(self, query: str, most: int = 6) -> list[dict[str, Any]]:
        url = (
            PIXABAY_SEARCH
            + "?"
            + urllib.parse.urlencode(
                {
                    "key": self.pixabay_key,
                    "q": query[:100],
                    "video_type": "film",
                    "safesearch": "true",
                    "per_page": max(12, most),
                }
            )
        )
        req = urllib.request.Request(url, headers={"User-Agent": "content-lab"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        portrait, landscape = [], []
        for v in data.get("hits", []):
            if (v.get("duration") or 0) < 2:
                continue
            sizes = [
                f
                for f in (v.get("videos") or {}).values()
                if isinstance(f, dict)
                and f.get("url")
                and min(f.get("width") or 0, f.get("height") or 0) >= 720
            ]
            if not sizes:
                continue
            best = min(sizes, key=lambda f: (f.get("width") or 0) * (f.get("height") or 0))
            item = {
                "id": v["id"],
                "source": "pixabay",
                "tags": v.get("tags") or "",
                "source_name": "Pixabay",
                "url": v.get("pageURL", ""),
                "image": best.get("thumbnail", ""),
                "duration": v.get("duration") or 0,
                "file": best["url"],
                **_other_sizes(v.get("videos") or {}),
                "user": v.get("user", ""),
                "user_url": f"https://pixabay.com/users/{v.get('user', '')}-{v.get('user_id', '')}/",
            }
            # Upright clips fill a reel; wide ones are cropped to the middle, so come second.
            (
                portrait if (best.get("height") or 0) > (best.get("width") or 0) else landscape
            ).append(item)
        if most > 6:
            # Everything the library has, in its own order: how well it fits matters more than its shape.
            best_first = {v["id"]: n for n, v in enumerate(data.get("hits", []))}
            return sorted(portrait + landscape, key=lambda v: best_first[v["id"]])[:most]
        return (portrait + landscape)[:6]

    def _pexels(self, query: str) -> list[dict[str, Any]]:
        url = (
            PEXELS_SEARCH
            + "?"
            + urllib.parse.urlencode(
                {"query": query, "orientation": "portrait", "size": "medium", "per_page": 8}
            )
        )
        req = urllib.request.Request(
            url, headers={"Authorization": self.pexels_key, "User-Agent": "content-lab"}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = []
        for v in data.get("videos", []):
            files = [
                f
                for f in v.get("video_files", [])
                if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= 960
            ]
            if not files or (v.get("duration") or 0) < 2:
                continue
            best = min(files, key=lambda f: f.get("height") or 0)
            out.append(
                {
                    "id": v["id"],
                    "source": "pexels",
                    "source_name": "Pexels",
                    "url": v.get("url", ""),
                    "image": v.get("image", ""),
                    "duration": v.get("duration") or 0,
                    "file": best["link"],
                    "user": (v.get("user") or {}).get("name", ""),
                    "user_url": (v.get("user") or {}).get("url", ""),
                }
            )
        return out[:6]

    def _pick(self, found: list[dict[str, Any]], description: str, reel_id: str) -> int | None:
        if not (self.writer and self.writer.enabled):
            return 0
        with tempfile.TemporaryDirectory(prefix="pick-") as tmp:

            def thumbnail(item: tuple[int, dict[str, Any]]) -> Path | None:
                i, v = item
                if not v["image"]:
                    return None
                p = Path(tmp) / f"{i}.jpg"
                try:
                    req = urllib.request.Request(v["image"], headers={"User-Agent": "content-lab"})
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        p.write_bytes(resp.read())
                    return p
                except Exception:  # noqa: BLE001 - a missing thumbnail just isn't shown
                    return None

            # Preserve ranking and original indices even when downloads finish out of order.
            with ThreadPoolExecutor(max_workers=4, thread_name_prefix="stock") as pool:
                thumbs = [p for p in pool.map(thumbnail, enumerate(found)) if p is not None]
            if not thumbs:
                return 0
            try:
                answer = self.writer.structured(
                    purpose="pick_clip",
                    model="claude-haiku-5-5",
                    system=PICK_SYSTEM,
                    prompt=f"Shot needed: {description}\n{len(thumbs)} clips, numbered 1-"
                    f"{len(thumbs)} in order.",
                    output=Pick,
                    images=thumbs,
                    subject=reel_id,
                    max_tokens=400,
                    effort="low",
                    estimate_input_tokens=300,
                )
            except (WriterUnavailable, SpendBlocked):
                return 0
            except Exception:  # noqa: BLE001
                return 0
        if answer.best <= 0 or answer.best > len(thumbs):
            return None
        return int(thumbs[answer.best - 1].stem)

    def _save_stock(
        self,
        video: dict[str, Any],
        *,
        query: str,
        tags: dict[str, list[str]],
        page_id: str | None,
        seconds: float,
    ) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="clip-") as tmp:
            raw = Path(tmp) / "raw.mp4"
            req = urllib.request.Request(video["file"], headers={"User-Agent": "content-lab"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw.write_bytes(resp.read())
            source = video.get("source", "pexels")
            # Keep enough silent footage for this beat and later shorter edits.
            # The line uses consecutive slices of the cache, ending at the beat boundary.
            length = min(video["duration"], max(CLIP_MAX_SECONDS, seconds))
            out = self.trim(raw, Path(tmp) / f"{source}-{video['id']}.mp4", seconds=length)
            return self.bank.create(
                kind="clip",
                title=f"Stock: {query}"[:120],
                file=out,
                tags={**tags, "shot": sorted({*tags.get("shot", []), *query.split()})},
                page_id=None,  # stock footage is useful to every page
                rights={
                    "source": video.get("source_name", "Pexels"),
                    "licence": LICENCES[source],
                    "credit": video["user"],
                    "credit_url": video["user_url"],
                    "url": video["url"],
                },
                provenance={"provider": source, "id": video["id"], "query": query},
                attrs={"duration": length},
            )

    def keep(
        self, video: dict[str, Any], file: Path, work: Path, *, at: float, seconds: float, shows: str
    ) -> dict[str, Any]:
        """The moment of a clip that a reel used, in the bank, with its maker and licence."""

        source = video["source"]
        out = work / f"{source}-{video['id']}.mp4"
        subprocess.run(
            [
                *(self.ffmpeg, "-y", "-v", "error", "-ss", f"{at:.3f}", "-i", str(file)),
                *("-t", f"{seconds:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast"),
                *("-crf", "20", "-pix_fmt", "yuv420p", str(out)),
            ],
            check=True,
            capture_output=True,
            timeout=300,
        )
        return self.bank.create(
            kind="clip",
            title=f"Stock: {shows}"[:120],
            file=out,
            tags={"shot": search_words(shows).split()},
            page_id=None,  # stock footage is useful to every page
            rights={
                "source": video.get("source_name", ""),
                "licence": LICENCES[source],
                "credit": video.get("user", ""),
                "credit_url": video.get("user_url", ""),
                "url": video.get("url", ""),
            },
            provenance={"provider": source, "id": video["id"], "from": round(at, 2)},
            attrs={"duration": seconds},
        )

    def trim(self, src: Path, out: Path, *, seconds: float = CLIP_MAX_SECONDS) -> Path:
        """Keep a short extract, no audio, 1080 wide at most: small and quick to cut."""

        subprocess.run(
            [
                self.ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(src),
                "-t",
                f"{seconds:.3f}",
                "-an",
                "-vf",
                "scale='min(1080,iw)':-2",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                str(out),
            ],
            check=True,
            capture_output=True,
            timeout=300,
        )
        return out

    # ---- 3. AI video -------------------------------------------------------------------
    @property
    def ai_video_on(self) -> bool:
        return bool(self.db.get_setting(AI_VIDEO_SETTING, False)) and bool(
            self.env.get("GEMINI_API_KEY") or self.env.get("GOOGLE_API_KEY")
        )

    def from_still(
        self,
        *,
        picture: Path,
        prompt: str,
        tags: dict[str, list[str]],
        page_id: str | None,
        reel_id: str,
        seconds: int = 4,
    ) -> ClipChoice | None:
        """Animate a still with Veo (image-to-video). Never runs unless switched on, and the
        spend guard blocks it when it would pass the reel's or the month's limit."""

        if not self.ai_video_on:
            return None
        estimate = self.spend.to_gbp(AI_VIDEO_USD_PER_SECOND * seconds)
        try:
            reservation = self.spend.authorize(
                provider="gemini",
                model=AI_VIDEO_MODEL,
                purpose="ai_video",
                estimate_gbp=estimate,
                subject=reel_id,
            )
        except SpendBlocked:
            return None
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=self.env.get("GEMINI_API_KEY") or self.env.get("GOOGLE_API_KEY"),
                http_options={"retry_options": {"attempts": 1}},
            )
            op = gemini.request(
                lambda: client.models.generate_videos(
                    model=AI_VIDEO_MODEL,
                    source=types.GenerateVideosSource(
                        prompt=prompt,
                        image=types.Image(image_bytes=picture.read_bytes(), mime_type="image/jpeg"),
                    ),
                    config=types.GenerateVideosConfig(
                        aspect_ratio="9:16",
                        duration_seconds=seconds,
                        number_of_videos=1,
                        negative_prompt="faces, people's heads, text, watermark",
                    ),
                )
            )
            deadline = time.time() + 300
            while not op.done and time.time() < deadline:
                time.sleep(8)
                op = gemini.request(lambda current=op: client.operations.get(current))
            videos = (op.response.generated_videos if op.done and op.response else None) or []
            if not videos:
                raise RuntimeError("no video came back")
            with tempfile.TemporaryDirectory(prefix="veo-") as tmp:
                raw = Path(tmp) / "veo.mp4"
                gemini.request(lambda: client.files.download(file=videos[0].video))
                videos[0].video.save(str(raw))
                out = self.trim(raw, Path(tmp) / f"ai-{reel_id}.mp4")
                asset = self.bank.create(
                    kind="clip",
                    title=f"AI video: {prompt}"[:120],
                    file=out,
                    tags=tags,
                    page_id=page_id,
                    rights={"source": "generated", "licence": "own"},
                    provenance={"provider": "veo", "model": AI_VIDEO_MODEL, "prompt": prompt},
                    attrs={"duration": seconds},
                )
            self.spend.record(
                provider="gemini",
                model=AI_VIDEO_MODEL,
                purpose="ai_video",
                cost_usd=AI_VIDEO_USD_PER_SECOND * seconds,
                subject=reel_id,
                reservation=reservation,
            )
        except Exception:  # noqa: BLE001 - any failure falls back to a moving still
            self.spend.record(
                provider="gemini",
                model=AI_VIDEO_MODEL,
                purpose="ai_video",
                cost_usd=0.0,
                subject=reel_id,
                status="failed",
                reservation=reservation,
            )
            return None
        path = self.bank.file_path(asset["id"])
        if path is None:
            return None
        return ClipChoice(
            path, asset["id"], "ai_video", {"decision": "create", "reason": "AI video"}
        )
