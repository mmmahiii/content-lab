"""Connect one of our pages by logging in to Instagram, instead of copying a token by hand.

Instagram sends the browser back to a private address on this computer. Tailscale serves it over
HTTPS to the owner's own devices only (never Funnel), and only this one path is reachable there.
"""

from __future__ import annotations

import http.client
import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from content_lab_factory import delivery, own_results
from content_lab_factory.db import now_iso
from content_lab_factory.factory import Factory
from content_lab_factory.instagram import DiscoveryError
from content_lab_factory.keys import PageTokens, write_private

PORT = 8444  # Funnel only uses 443, 8443 and 10000, so this can never become public
PATH = "/instagram"
TARGET = "http://127.0.0.1:8000/instagram/login/back"
SCOPES = (
    "instagram_business_basic",
    "instagram_business_content_publish",
    "instagram_business_manage_insights",
)
PENDING = "instagram_logins"
RESULTS = "instagram_login_results"
ADDRESS = "instagram_login_address"
META_APP = "instagram_meta_app"
VALID_FOR = timedelta(hours=1)


def _path(f: Factory):
    return f.config.data_dir / "instagram-app.json"


def _app(f: Factory) -> dict[str, str]:
    try:
        return json.loads(_path(f).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def overview(f: Factory) -> dict[str, Any]:
    """What the screen may know. The secret itself never leaves this computer's file."""

    app = _app(f)
    return {
        "ready": bool(app.get("id") and app.get("secret")),
        "app_id": app.get("id", ""),
        "address": f.db.get_setting(ADDRESS) or "",
        "meta_app": f.db.get_setting(META_APP) or "",
        "results": f.db.get_setting(RESULTS) or {},
    }


def save_meta_app(f: Factory, link: str) -> None:
    """Remember which app on Meta's site is ours, so every step can open the right page."""

    found = re.search(r"/apps/(\d{5,32})(?:/|\?|#|$)", link.strip()) or re.fullmatch(
        r"(\d{5,32})", link.strip()
    )
    if not found:
        raise DiscoveryError("Open your app on Meta's site first, then copy that page's address.")
    f.db.set_setting(META_APP, found[1])


def save_app(f: Factory, app_id: str, secret: str) -> None:
    app_id, secret = app_id.strip(), secret.strip()
    if not re.fullmatch(r"\d{5,32}", app_id):
        raise DiscoveryError("The Instagram app ID is a long number.")
    if not re.fullmatch(r"[A-Za-z0-9]{16,128}", secret):
        raise DiscoveryError("That doesn't look like the Instagram app secret.")
    write_private(_path(f), {"id": app_id, "secret": secret})


def address(f: Factory) -> str:
    """Open the private way back in, and say where it is. Safe to repeat."""

    try:
        name = (json.loads(delivery.command("status", "--json")).get("Self") or {}).get("DNSName")
        name = str(name or "").rstrip(".").lower()
        if not re.fullmatch(r"[a-z0-9.-]+\.ts\.net", name):
            raise DiscoveryError("Could not find this computer's Tailscale name.")
        delivery.command("serve", "--bg", f"--https={PORT}", f"--set-path={PATH}", TARGET)
    except delivery.DeliveryError as exc:
        raise DiscoveryError(str(exc).replace("video sharing", "the login page")) from None
    except (ValueError, AttributeError):
        raise DiscoveryError("Could not check Tailscale.") from None
    found = f"https://{name}:{PORT}{PATH}"
    f.db.set_setting(ADDRESS, found)
    return found


def _fresh(pending: dict[str, str]) -> bool:
    return datetime.now(UTC) - datetime.fromisoformat(pending["at"]) < VALID_FOR


def start(f: Factory, page_id: str) -> str:
    """The Instagram page to send the owner to."""

    page = f.pages.require(page_id)
    if page["test_page"]:
        raise DiscoveryError("Test pages can't be connected.")
    app = _app(f)
    if not app.get("secret"):
        raise DiscoveryError("Add the Instagram app ID and secret first.")
    back = address(f)
    state = secrets.token_urlsafe(32)
    with f.db.tx():
        # A few at once, so a second tab or a reload never spoils the first login.
        waiting = [p for p in f.db.get_setting(PENDING) or [] if _fresh(p)][-4:]
        waiting.append({"state": state, "page_id": page_id, "back": back, "at": now_iso()})
        f.db.set_setting(PENDING, waiting)
        _record(f, page_id, None)
    query = {
        "client_id": app["id"],
        "redirect_uri": back,
        "response_type": "code",
        "scope": ",".join(SCOPES),
        "state": state,
        "enable_fb_login": "false",
    }
    return "https://www.instagram.com/oauth/authorize?" + urlencode(query)


def _send(host: str, method: str, path: str, form: dict[str, str]) -> dict[str, Any]:
    conn = http.client.HTTPSConnection(host, timeout=20)
    data = urlencode(form)
    try:
        if method == "POST":
            conn.request("POST", path, data, {"Content-Type": "application/x-www-form-urlencoded"})
        else:
            conn.request("GET", path + "?" + data)
        payload = json.loads(conn.getresponse().read())
        return payload if isinstance(payload, dict) else {}
    finally:
        conn.close()


def _token(app: dict[str, str], back: str, code: str) -> str:
    """Swap the one-use code for a token that lasts 60 days."""

    try:
        first = _send(
            "api.instagram.com",
            "POST",
            "/oauth/access_token",
            {
                "client_id": app["id"],
                "client_secret": app["secret"],
                "grant_type": "authorization_code",
                "redirect_uri": back,
                "code": code,
            },
        )
        # Meta's page shows the answer inside a list; it has also been sent without one.
        row = first["data"][0] if first.get("data") else first
        short = row.get("access_token")
        if not short:
            raise DiscoveryError(
                "Instagram did not accept the login. Check the app secret, then log in again."
            )
        long = _send(
            "graph.instagram.com",
            "GET",
            "/access_token",
            {
                "grant_type": "ig_exchange_token",
                "client_secret": app["secret"],
                "access_token": short,
            },
        ).get("access_token")
    except DiscoveryError:
        raise
    except Exception:  # noqa: BLE001 - never let a secret reach the screen or a log
        raise DiscoveryError("Could not reach Instagram. Log in again.") from None
    if not long:
        raise DiscoveryError("Instagram gave only a short login. Log in again.")
    return PageTokens.clean(long)


def _record(f: Factory, page_id: str, result: dict[str, Any] | None) -> None:
    """Kept per page, so two pages being connected at once don't hide each other's answer."""

    with f.db.tx():
        results = f.db.get_setting(RESULTS) or {}
        f.db.set_setting(RESULTS, {**results, page_id: result})


def finish(f: Factory, query: str) -> str:
    """Handle Instagram's answer. Returns the handle that is now connected."""

    got = {k: v[0] for k, v in parse_qs(query).items()}
    with f.db.tx():
        waiting = f.db.get_setting(PENDING) or []
        given = got.get("state", "").encode()
        pending = next(
            (p for p in waiting if secrets.compare_digest(p["state"].encode(), given)), None
        )
        if pending:  # one use only
            f.db.set_setting(PENDING, [p for p in waiting if p is not pending])
    if not pending or not _fresh(pending):
        raise DiscoveryError("This login is old or already used. Log in again from Content Lab.")
    page_id = pending["page_id"]
    try:
        handle = _connect(f, pending, got.get("code", ""))
    except (DiscoveryError, ValueError, KeyError) as exc:
        known = isinstance(exc, DiscoveryError)
        text = str(exc) if known else "Something went wrong. Log in again."
        _record(f, page_id, {"ok": False, "message": text})
        raise DiscoveryError(text) from None
    can_post = bool((f.db.get_setting(f"own_results:{page_id}") or {}).get("can_post"))
    _record(f, page_id, {"ok": True, "can_post": can_post})
    return handle


def _connect(f: Factory, pending: dict[str, str], code: str) -> str:
    if not code:
        raise DiscoveryError("Instagram access was not allowed. Log in again and press Allow.")
    page = f.pages.require(pending["page_id"])
    token = _token(_app(f), pending["back"], code.removesuffix("#_"))
    other = own_results.connect(f, pending["page_id"], token)
    if other:
        raise DiscoveryError(
            f"You logged in as {other}, but this page is {page['handle']}. "
            "Switch account on Instagram, then log in again."
        )
    return page["handle"]


def finish_address(f: Factory, pasted: str) -> str:
    """The same, from the address bar, for when the way back did not open."""

    return finish(f, urlsplit(pasted.strip()).query)
