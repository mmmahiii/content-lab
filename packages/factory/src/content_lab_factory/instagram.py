"""Read public professional accounts through Meta Business Discovery only.

Reels doing far better than their own page's usual are opened: the first moments on screen
(or the cover, when Meta withholds the video) are read by the eyes like a pasted screenshot,
so the writer learns the picture and on-screen words. Captions are never taught as hooks.
"""

from __future__ import annotations

import http.client
import json
import re
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from typing import Any
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

from content_lab_factory.db import Database, now_iso
from content_lab_factory.factory import Factory

HANDLE = re.compile(r"[a-z0-9_](?:[a-z0-9_.]{0,28}[a-z0-9_])?")
ACCOUNT = re.compile(r"[0-9]{1,32}")
VERSION = "v24.0"
EXPIRY_SETTING = "instagram_reading_expires"
ACCOUNT_SETTING = "instagram_account_id"
BASE_FIELDS = "id,caption,permalink,timestamp,media_type,like_count,comments_count"
METRICS = ("likes", "comments", "views")
STANDOUT = 2.0
# Each opening read costs about 0.05p, so a day can never cost more than about 3p.
READS_PER_PAGE = 3
READS_PER_DAY = 60
# Field sets from richest to barest: some accounts and versions reject the whole query for
# one unsupported field.
EXTRA_FIELDS = (
    ",media_product_type,view_count,media_url,thumbnail_url",
    ",media_product_type,view_count,media_url",
    ",media_product_type,media_url,thumbnail_url",
    ",media_product_type",
    "",
)
MEDIA_HOSTS = (".cdninstagram.com", ".fbcdn.net")
MAX_VIDEO_BYTES = 80 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024


class DiscoveryError(Exception):
    """Only safe, owner-facing messages. Meta errors can contain credentials."""


def _request(account: str, token: str, fields: str) -> dict[str, Any]:
    conn = http.client.HTTPSConnection("graph.facebook.com", timeout=20)
    try:
        path = f"/{VERSION}/{account}?" + urlencode({"fields": fields})
        conn.request("GET", path, headers={"Authorization": f"Bearer {token}"})
        return json.loads(conn.getresponse().read())
    finally:
        conn.close()


def discover(
    account: str, token: str, handle: str, *, ownership: bool = False
) -> list[dict[str, Any]]:
    if not ACCOUNT.fullmatch(account) or not HANDLE.fullmatch(handle):
        raise DiscoveryError("Check the Instagram account ID and page name.")
    extras = EXTRA_FIELDS
    if ownership:
        # Some versions only expose collaborators on our own media.
        extras = (
            tuple(
                ",username,collaborators{username}" + x for x in (EXTRA_FIELDS[0], EXTRA_FIELDS[2])
            )
            + extras
        )
    for extra in extras:
        fields = (
            f"business_discovery.username({handle})"
            "{username,media.limit(50){" + BASE_FIELDS + extra + "}}"
        )
        payload = _request(account, token, fields)
        error = payload.get("error") or {}
        code = error.get("code")
        if code == 190:
            raise DiscoveryError("Facebook access expired or was refused. Log in again in Settings.")
        if code in (4, 17, 32, 613):
            raise DiscoveryError("Meta's daily limit was reached. We'll check again tomorrow.")
        if extra and code in (100, 10):
            continue
        page = payload.get("business_discovery") or {}
        if error or not page or page.get("username", "").lower() != handle:
            raise DiscoveryError("Check the page name, professional account and Meta permissions.")
        posts = (page.get("media") or {}).get("data", [])
        if ownership and "collaborators" not in extra:
            for post in posts:  # Meta wouldn't say who shares these, so nobody may assume
                post["owners_unknown"] = True
        return posts
    raise DiscoveryError("Meta could not read this page.")


class NoPages(DiscoveryError):
    pass


class NoLinkedAccount(DiscoveryError):
    pass


def find_account(token: str) -> str:
    """The Instagram account linked to the token's Facebook Page, so nobody hunts for its ID."""

    try:
        payload = _request("me/accounts", token, "instagram_business_account")
    except Exception as exc:
        raise DiscoveryError("Could not reach Meta. Try again in a minute.") from exc
    if payload.get("error"):
        raise DiscoveryError("Facebook refused access. Log in again and allow access to your Page.")
    if not payload.get("data"):
        raise NoPages("Choose a Facebook Page you manage and log in again.")
    for page in payload["data"]:
        account = str((page.get("instagram_business_account") or {}).get("id") or "")
        if ACCOUNT.fullmatch(account):
            return account
    raise NoLinkedAccount(
        "No linked Instagram account found. Link your Instagram to a Facebook Page you manage,"
        " then log in again."
    )


def _download(url: str, dest: Path, limit: int) -> bool:
    """Fetch one file from Meta's own media hosts. Redirects are not followed."""

    parts = urlsplit(url)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(MEDIA_HOSTS):
        return False
    conn = http.client.HTTPSConnection(parts.hostname, timeout=30)
    try:
        conn.request("GET", parts.path + ("?" + parts.query if parts.query else ""))
        res = conn.getresponse()
        if res.status != 200:
            return False
        size = 0
        with dest.open("wb") as out:
            while chunk := res.read(1 << 18):
                size += len(chunk)
                if size > limit:
                    return False
                out.write(chunk)
        return size > 0
    finally:
        conn.close()


def _opening_strip(video: Path, dest: Path, ffmpeg: str) -> bool:
    """Frames at 0, 1 and 2 seconds side by side: what a viewer sees before scrolling on."""

    done = subprocess.run(
        [ffmpeg, "-y", "-v", "error", "-t", "3", "-i", str(video)]
        + ["-vf", "fps=1:round=up:start_time=0,scale=-2:960,tile=3x1", "-frames:v", "1"]
        + ["-q:v", "3", str(dest)],
        check=False,
        capture_output=True,
        timeout=120,
    )
    return done.returncode == 0 and dest.exists()


def opening(item: dict[str, Any], folder: Path, ffmpeg: str) -> tuple[Path, str] | None:
    """The picture to learn from, and whether it is the real "opening" or only the "cover"."""

    video, strip, cover = folder / "reel.mp4", folder / "opening.jpg", folder / "cover.jpg"
    try:
        if _download(item.get("media_url") or "", video, MAX_VIDEO_BYTES) and _opening_strip(
            video, strip, ffmpeg
        ):
            return strip, "opening"
    except (OSError, http.client.HTTPException, subprocess.SubprocessError):
        pass  # the cover is still worth reading
    if _download(item.get("thumbnail_url") or "", cover, MAX_IMAGE_BYTES):
        return cover, "cover"
    return None


def _count(value: Any) -> int | None:
    return (
        value
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**63
        else None
    )


def _reels(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    reels = {}
    for item in items:
        mid = str(item.get("id") or "")
        if not ACCOUNT.fullmatch(mid):
            continue
        product = item.get("media_product_type")
        link = urlsplit(item.get("permalink") or "")
        is_reel = link.path.startswith(("/reel/", "/reels/"))
        if product != "REELS" and (product or not is_reel):
            continue
        reels[mid] = {
            "media_id": mid,
            "published": str(item.get("timestamp") or ""),
            "caption": str(item.get("caption") or "").strip()[:2200],
            "likes": _count(item.get("like_count")),
            "comments": _count(item.get("comments_count")),
            "views": _count(item.get("view_count")),
        }
    return list(reels.values())


def score(reel: dict[str, Any], history: list[dict[str, Any]]) -> float | None:
    """Mean of available multiples of the page median. Never count missing data as zero."""
    ratios = []
    for key in METRICS:
        peers = [
            r[key] for r in history if r["media_id"] != reel["media_id"] and r[key] is not None
        ]
        if reel[key] is not None and len(peers) >= 3 and (usual := median(peers)) > 0:
            ratios.append(reel[key] / usual)
    return round(sum(ratios) / len(ratios), 4) if ratios else None


def _reads_left(db: Database) -> int:
    used = db.scalar(
        "SELECT COUNT(*) FROM sightings WHERE source='watchlist' AND updated_at >= ?",
        (now_iso()[:10],),
    )
    return READS_PER_DAY - int(used or 0)


def _learn(f: Factory, page: dict[str, Any], items: list[dict[str, Any]]) -> bool:
    """Open this page's best standouts it hasn't studied yet, strongest first."""

    by_id = {str(item.get("id")): item for item in items}
    rows = f.db.all(
        "SELECT * FROM instagram_reels WHERE handle=? AND learned=0 AND score>=?"
        " ORDER BY score DESC",
        (page["handle"], STANDOUT),
    )
    limit = min(READS_PER_PAGE, _reads_left(f.db))
    tried, added = 0, False
    for r in rows:
        broke = f.spend.learning_left() < 0.001
        if tried >= limit or broke or f.spend.paused or not f.writer.enabled:
            break
        with tempfile.TemporaryDirectory() as tmp:
            try:
                found = opening(by_id.get(r["media_id"], {}), Path(tmp), f.config.ffmpeg_bin)
            except (OSError, http.client.HTTPException):
                found = None
            if found is None:
                continue  # nothing to look at: a caption alone says nothing about the opening
            tried += 1
            facts = {key: str(r[key]) if r[key] is not None else "" for key in METRICS}
            seen = f.eyes.add_watched(
                f"IG_{r['media_id']}",
                found[0],
                shows=found[1],
                times_usual=r["score"],
                facts={
                    "page_handle": "@" + page["handle"],
                    "niche": page["niche"],
                    "caption_excerpt": r["caption"][:200],
                    **facts,
                },
            )
        if seen["status"] == "read":
            f.db.execute(
                "UPDATE instagram_reels SET learned=1 WHERE handle=? AND media_id=?",
                (page["handle"], r["media_id"]),
            )
            added = True
    return added


def _save(db: Database, page: dict[str, Any], items: list[dict[str, Any]]) -> bool:
    handle = page["handle"]
    with db.tx():
        if not db.one(
            "SELECT handle FROM instagram_pages WHERE handle=? AND last_day=?",
            (handle, page["last_day"]),
        ):
            return False  # removed while the request was in flight
        reels = _reels(items)
        for r in reels:
            db.execute(
                "INSERT INTO instagram_reels(handle,media_id,published,caption,likes,comments,views)"
                " VALUES(?,?,?,?,?,?,?) ON CONFLICT(handle,media_id) DO UPDATE SET "
                "caption=excluded.caption, likes=excluded.likes, comments=excluded.comments, views=excluded.views",
                (
                    handle,
                    r["media_id"],
                    r["published"],
                    r["caption"],
                    r["likes"],
                    r["comments"],
                    r["views"],
                ),
            )
        history = db.all(
            "SELECT * FROM instagram_reels WHERE handle=? ORDER BY published DESC LIMIT 60",
            (handle,),
        )
        db.execute(
            "DELETE FROM instagram_reels WHERE handle=? AND media_id NOT IN "
            "(SELECT media_id FROM instagram_reels WHERE handle=? ORDER BY published DESC LIMIT 60)",
            (handle, handle),
        )
        for r in history:
            r["score"] = score(r, history)
            db.execute(
                "UPDATE instagram_reels SET score=? WHERE handle=? AND media_id=?",
                (r["score"], handle, r["media_id"]),
            )
        db.execute(
            "UPDATE instagram_pages SET error=NULL,checked_at=? WHERE handle=?", (now_iso(), handle)
        )
    return True


def account_id(f: Factory) -> str:
    expiry = f.db.get_setting(EXPIRY_SETTING)
    if expiry and datetime.fromisoformat(expiry) <= datetime.now(UTC):
        return ""
    return f.db.get_setting(ACCOUNT_SETTING, f.config.env.get("INSTAGRAM_ACCOUNT_ID", ""))


def overview(f: Factory) -> dict[str, Any]:
    pages = f.db.all("SELECT * FROM instagram_pages ORDER BY handle")
    for page in pages:
        page["reels"] = f.db.all(
            "SELECT * FROM instagram_reels WHERE handle=? ORDER BY published DESC LIMIT 50",
            (page["handle"],),
        )
    return {
        "account_id": account_id(f),
        "token_set": bool(f.config.env.get("INSTAGRAM_ACCESS_TOKEN")),
        "paused": f.spend.paused,
        "pages": pages,
    }


def check_due(f: Factory, *, now: datetime | None = None) -> set[str]:
    """Claim each account once per local day, including across service restarts."""
    account = account_id(f)
    token = f.config.env.get("INSTAGRAM_ACCESS_TOKEN")
    if not account or not token or f.spend.paused:
        return set()
    day = (now or datetime.now(UTC)).astimezone(ZoneInfo(f.config.timezone)).date().isoformat()
    changed = set()
    for page in f.db.all(
        "SELECT * FROM instagram_pages WHERE last_day IS NULL OR last_day < ?", (day,)
    ):
        if f.spend.paused:
            break
        handle = page["handle"]
        claim = f.db.execute(
            "UPDATE instagram_pages SET last_day=?,error=NULL WHERE handle=? AND (last_day IS NULL OR last_day < ?)",
            (day, handle, day),
        )
        if not claim.rowcount:
            continue
        page["last_day"] = day
        try:
            items = discover(account, token, handle)
            if _save(f.db, page, items) and _learn(f, page, items):
                changed.add(page["niche"])
        except Exception as exc:
            message = (
                str(exc)
                if isinstance(exc, DiscoveryError)
                else "Could not read this page. We'll check again tomorrow."
            )
            f.db.execute("UPDATE instagram_pages SET error=? WHERE handle=?", (message, handle))
    return changed
