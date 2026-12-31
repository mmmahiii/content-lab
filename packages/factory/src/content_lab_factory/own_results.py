"""Collect the numbers of our own posted reels through the Instagram API with Instagram Login.

Each page connects with its own token (no Facebook Page needed). Once a day, every posted reel
that is at least 48 hours old and has no numbers yet gets one reading: views, shares, saves,
watch time and how many people skipped in the first 3 seconds. It is free, and it lands in the
same results the owner can type in, which already feed the writer and the topic picker.
"""

from __future__ import annotations

import http.client
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

from content_lab_factory.db import now_iso
from content_lab_factory.factory import Factory
from content_lab_factory.instagram import DiscoveryError
from content_lab_factory.keys import PageTokens
from content_lab_factory.pilot.pages import PageError
from content_lab_factory.pilot.schedule import RESULTS_AFTER_HOURS

API = "/v24.0/"
# Meta marks the skip rate "in development": ask for it, but manage without it.
METRICS = "views,reach,likes,comments,shares,saved,ig_reels_avg_watch_time"
METRIC_SETS = (METRICS + ",reels_skip_rate", METRICS)
FIELDS = {"saved": "saves", "reels_skip_rate": "skip_pct"}
REFRESH_EVERY = timedelta(days=7)  # a token lasts 60 days and can be renewed after one
SHORTCODE = re.compile(r"^/(?:[^/]+/)?(?:reel|reels|p)/([A-Za-z0-9_-]+)")
MEDIA_PAGES = 4


def _get(path: str, params: dict[str, str], token: str) -> dict[str, Any]:
    conn = http.client.HTTPSConnection("graph.instagram.com", timeout=20)
    try:
        conn.request(
            "GET", path + "?" + urlencode(params), headers={"Authorization": f"Bearer {token}"}
        )
        return json.loads(conn.getresponse().read())
    finally:
        conn.close()


def _checked(payload: dict[str, Any]) -> dict[str, Any]:
    error = payload.get("error")
    if not error:
        return payload
    code = error.get("code") if isinstance(error, dict) else None
    if code == 190:
        raise DiscoveryError("Instagram rejected the token. Make a fresh one and paste it again.")
    if code in (4, 17, 32, 613):
        raise DiscoveryError("Instagram's limit was reached. We'll check again tomorrow.")
    raise DiscoveryError("Instagram could not share this page's numbers. Check its permissions.")


def _setting(page_id: str) -> str:
    return f"own_results:{page_id}"


def identity(token):
    me = _checked(_get(API + "me", {"fields": "user_id,username"}, token))
    name = str(me.get("username") or "").lower()
    if not re.fullmatch(r"[a-z0-9._]{1,30}", name) or token.lower() in name:
        raise DiscoveryError("Could not check this account.")
    return name, str(me.get("user_id") or "")


def connect(f: Factory, page_id: str, token: str, rename: str = "") -> str | None:
    """Save a page's token once Instagram confirms it belongs to that very page."""

    page = f.pages.require(page_id)
    tokens = PageTokens(f.config.data_dir)
    if not token.strip():
        tokens.save(page_id, "")
        f.db.set_setting(_setting(page_id), {})
        return
    clean = tokens.clean(token)
    try:
        username, ig_id = identity(clean)
    except DiscoveryError:
        raise
    except Exception as exc:
        raise DiscoveryError("Could not reach Instagram. Try again in a minute.") from exc
    can_post = False
    if re.fullmatch(r"\d{1,32}", ig_id):
        try:
            # Instagram only answers this for a token that is allowed to publish.
            limit = _get(API + ig_id + "/content_publishing_limit", {"fields": "config"}, clean)
            can_post = bool(_checked(limit).get("data"))
        except Exception:  # noqa: BLE001
            pass  # A results-only connection can still read insights.
    with f.db.tx():
        page = f.pages.require(page_id)
        if username != page["handle"].removeprefix("@").lower():
            handle = "@" + username
            if (
                page["test_page"]
                or f.db.scalar("SELECT 1 FROM pages WHERE lower(handle)=?", (handle,))
                or f.db.scalar(
                    "SELECT 1 FROM reels WHERE page_id=? AND status='posted'", (page_id,)
                )
                or f.db.scalar(
                    "SELECT 1 FROM instagram_posts WHERE page_id=? AND state NOT IN ('tested','failed')",
                    (page_id,),
                )
            ):
                raise DiscoveryError(f"That token is for @{username}, not {page['handle']}.")
            if rename != handle:
                return handle
            f.db.execute(
                "UPDATE pages SET handle=?,updated_at=? WHERE id=?", (handle, now_iso(), page_id)
            )
            f.db.set_setting("posting:" + page_id, {})
        tokens.save(page_id, clean)
        f.db.set_setting(
            _setting(page_id), {"renewed_at": now_iso(), "can_post": can_post, "username": username}
        )
    return None


def shortcode(url: str | None) -> str:
    match = SHORTCODE.match(urlsplit(url or "").path)
    return match[1] if match else ""


def _media(token: str, wanted: set[str]) -> dict[str, str]:
    """Shortcode -> media id for the posts we want, newest first, a few pages deep."""

    found: dict[str, str] = {}
    params = {"fields": "id,permalink", "limit": "50"}
    for _ in range(MEDIA_PAGES):
        payload = _checked(_get(API + "me/media", params, token))
        for item in payload.get("data") or []:
            code = shortcode(item.get("permalink"))
            if code in wanted and re.fullmatch(r"[0-9]{1,32}", str(item.get("id") or "")):
                found[code] = str(item["id"])
        paging = payload.get("paging") or {}
        after = (paging.get("cursors") or {}).get("after")
        if len(found) == len(wanted) or not after or not paging.get("next"):
            break
        params = {**params, "after": after}
    return found


def _insights(media_id: str, token: str) -> dict[str, float]:
    payload: dict[str, Any] = {}
    for metrics in METRIC_SETS:
        payload = _get(API + f"{media_id}/insights", {"metric": metrics}, token)
        if (payload.get("error") or {}).get("code") != 100:
            break
    out: dict[str, float] = {}
    for metric in _checked(payload).get("data") or []:
        values = metric.get("values") or []
        value = values[0].get("value") if values else None
        if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
            continue
        name = metric.get("name")
        if name == "ig_reels_avg_watch_time":
            # Sent in milliseconds, though Meta's page doesn't name the unit. Nobody averages
            # under a tenth of a second, so a small number can only be seconds.
            out["avg_watch_seconds"] = round(value / 1000 if value >= 100 else value, 2)
        elif name == "reels_skip_rate" and value > 100:
            continue
        else:
            out[FIELDS.get(name, name)] = value
    return out


def _waiting(f: Factory, page_id: str, now: datetime) -> list[dict[str, Any]]:
    cut = (now - timedelta(hours=RESULTS_AFTER_HOURS)).isoformat(timespec="seconds")
    return f.db.all(
        "SELECT id, post_url FROM reels r WHERE page_id=? AND status='posted' AND posted_at<=?"
        " AND NOT EXISTS (SELECT 1 FROM results WHERE reel_id=r.id) ORDER BY posted_at DESC",
        (page_id, cut),
    )


def _renew(f: Factory, page_id: str, token: str, state: dict[str, Any], now: datetime) -> str:
    renewed = state.get("renewed_at")
    if renewed and now - datetime.fromisoformat(renewed) < REFRESH_EVERY:
        return token
    try:
        fresh = _get(
            "/refresh_access_token",
            # Meta documents the token as a parameter here, not only as a header.
            {"grant_type": "ig_refresh_token", "access_token": token},
            token,
        ).get("access_token")
        if fresh:
            token = PageTokens.clean(fresh)
            PageTokens(f.config.data_dir).save(page_id, token)
            state["renewed_at"] = now.isoformat(timespec="seconds")
    except Exception:  # noqa: BLE001 - the old token still works; tomorrow tries again
        pass
    return token


def check_due(f: Factory, *, now: datetime | None = None) -> int:
    """Read each connected page once per local day. Returns how many reels got numbers."""

    now = now or datetime.now(UTC)
    day = now.astimezone(ZoneInfo(f.config.timezone)).date().isoformat()
    added = 0
    for page_id, token in PageTokens(f.config.data_dir).all().items():
        state = dict(f.db.get_setting(_setting(page_id)) or {})
        if state.get("last_day") == day or not f.pages.get(page_id):
            continue
        if f.spend.paused:
            # Posting carries on while spending is paused, so its access must not run out.
            if state.get("kept_alive") != day:
                state["kept_alive"] = day
                _renew(f, page_id, token, state, now)
                f.db.set_setting(_setting(page_id), state)
            continue
        state.update(last_day=day, error=None)
        f.db.set_setting(_setting(page_id), state)
        try:
            token = _renew(f, page_id, token, state, now)
            reels = {
                c: r["id"] for r in _waiting(f, page_id, now) if (c := shortcode(r["post_url"]))
            }
            media = _media(token, set(reels)) if reels else {}
            state["checked_at"] = now_iso()
            for code, media_id in media.items():
                try:
                    numbers = _insights(media_id, token)
                except DiscoveryError as exc:
                    state["error"] = str(exc)  # maybe only this reel; still try the others
                    continue
                if numbers.get("views") is None:
                    continue  # Meta sends nothing, not 0, until numbers are ready
                f.pilot.add_result(reels[code], numbers, note="Read from Instagram")
                added += 1
        except Exception as exc:  # noqa: BLE001 - one page never stops the others
            state["error"] = (
                str(exc)
                if isinstance(exc, DiscoveryError | PageError)
                else "Could not read this page. We'll check again tomorrow."
            )
        f.db.set_setting(_setting(page_id), state)
    return added


def overview(f: Factory) -> dict[str, Any]:
    connected = PageTokens(f.config.data_dir).all()
    out = []
    for page in f.pages.list():
        state = f.db.get_setting(_setting(page["id"])) or {}
        posted = f.db.all(
            "SELECT post_url, EXISTS(SELECT 1 FROM results WHERE reel_id=r.id) AS measured"
            " FROM reels r WHERE page_id=? AND status='posted'",
            (page["id"],),
        )
        out.append(
            {
                "page_id": page["id"],
                "handle": page["handle"],
                "connected": page["id"] in connected,
                "test_page": page["test_page"],
                "can_post": bool(
                    page["id"] in connected
                    and state.get("can_post")
                    and not page["test_page"]
                    and page["handle"].lower() == "@" + state.get("username", "")
                ),
                "checked_at": state.get("checked_at"),
                "error": state.get("error"),
                "posted": len(posted),
                "measured": sum(1 for r in posted if r["measured"]),
                "missing_link": sum(
                    1 for r in posted if not r["measured"] and not shortcode(r["post_url"])
                ),
            }
        )
    return {"pages": out, "paused": f.spend.paused}
