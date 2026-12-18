"""Read public professional accounts through Meta Business Discovery only."""

from __future__ import annotations

import http.client
import json
import re
from datetime import UTC, datetime
from statistics import median
from typing import Any
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.eyes import ReelReading
from content_lab_factory.factory import Factory
from content_lab_factory.studio.hookdrop import shape_of

HANDLE = re.compile(r"[a-z0-9_](?:[a-z0-9_.]{0,28}[a-z0-9_])?")
ACCOUNT = re.compile(r"[0-9]{1,32}")
ACCOUNT_SETTING = "instagram_account_id"
BASE_FIELDS = "id,caption,permalink,timestamp,media_type,like_count,comments_count"
METRICS = ("likes", "comments", "views")
STANDOUT = 2.0


class DiscoveryError(Exception):
    """Only safe, owner-facing messages. Meta errors can contain credentials."""


def _request(account: str, token: str, fields: str) -> dict[str, Any]:
    conn = http.client.HTTPSConnection("graph.facebook.com", timeout=20)
    try:
        path = f"/v24.0/{account}?" + urlencode({"fields": fields})
        conn.request("GET", path, headers={"Authorization": f"Bearer {token}"})
        return json.loads(conn.getresponse().read())
    finally:
        conn.close()


def discover(account: str, token: str, handle: str) -> list[dict[str, Any]]:
    if not ACCOUNT.fullmatch(account) or not HANDLE.fullmatch(handle):
        raise DiscoveryError("Check the Instagram account ID and page name.")
    # Public media usually omit views. Some versions reject the entire query
    # for an unsupported field, so fall back to public counts and reel links.
    for extra in (",media_product_type,views", ",media_product_type", ""):
        fields = (
            f"business_discovery.username({handle})"
            "{username,media.limit(50){" + BASE_FIELDS + extra + "}}"
        )
        payload = _request(account, token, fields)
        error = payload.get("error") or {}
        code = error.get("code")
        if code == 190:
            raise DiscoveryError("Meta rejected the token. Save a fresh access token.")
        if code in (4, 17, 32, 613):
            raise DiscoveryError("Meta's daily limit was reached. We'll check again tomorrow.")
        if extra and code in (100, 10):
            continue
        page = payload.get("business_discovery") or {}
        if error or not page or page.get("username", "").lower() != handle:
            raise DiscoveryError("Check the page name, professional account and Meta permissions.")
        return (page.get("media") or {}).get("data", [])
    raise DiscoveryError("Meta could not read this page.")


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
            "views": _count(item.get("views")),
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


def _learn(db: Database, page: dict[str, Any], reel: dict[str, Any]) -> bool:
    hook = reel["caption"].splitlines()[0][:300].strip()
    if not hook or hook.startswith("#"):
        return False
    mid = reel["media_id"]
    reading = ReelReading(
        is_reel=True,
        page_handle="@" + page["handle"],
        niche=page["niche"],
        hook_text=hook,
        hook_style=shape_of(hook),
        caption_excerpt=reel["caption"][:200],
        why_it_works=f"Watchlist · {reel['score']:.1f}× this page's usual numbers.",
        **{key: str(reel[key]) if reel[key] is not None else "" for key in METRICS},
    )
    stamp = now_iso()
    added = db.execute(
        "INSERT OR IGNORE INTO sightings(id,source,status,reading,created_at,updated_at)"
        " VALUES(?, 'watchlist', 'read', ?, ?, ?)",
        (f"IG_{mid}", dumps(reading.model_dump()), stamp, stamp),
    )
    db.execute(
        "UPDATE instagram_reels SET learned=1 WHERE handle=? AND media_id=?", (page["handle"], mid)
    )
    return bool(added.rowcount)


def _save(db: Database, page: dict[str, Any], items: list[dict[str, Any]]) -> bool:
    handle = page["handle"]
    added = False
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
            if (r["score"] or 0) >= STANDOUT and r["caption"] and not r["learned"]:
                added |= _learn(db, page, r)
        db.execute(
            "UPDATE instagram_pages SET error=NULL,checked_at=? WHERE handle=?", (now_iso(), handle)
        )
    return added


def account_id(f: Factory) -> str:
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
            if _save(f.db, page, discover(account, token, handle)):
                changed.add(page["niche"])
        except Exception as exc:
            message = (
                str(exc)
                if isinstance(exc, DiscoveryError)
                else "Could not read this page. We'll check again tomorrow."
            )
            f.db.execute("UPDATE instagram_pages SET error=? WHERE handle=?", (message, handle))
    return changed
