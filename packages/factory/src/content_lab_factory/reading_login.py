"""Private Facebook Login for the watchlist and Reposts. No posting permissions."""

import json
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlencode
from weakref import WeakKeyDictionary

from content_lab_factory import delivery, instagram, instagram_login
from content_lab_factory.keys import write_private

log = logging.getLogger(__name__)

PATH = "/read-pages"
TARGET = "http://127.0.0.1:8000/reading/login/back"
# The existing Business Discovery scopes plus listing the user's Pages.
SCOPES = (
    "instagram_basic",
    "instagram_manage_insights",
    "pages_read_engagement",
    "pages_show_list",
)
# Meta leaves Pages owned by a business portfolio out of the list without this one.
# Only used to find the Page: nothing here ever writes to a portfolio.
PORTFOLIO = "business_management"
TEST_PAGE = "instagram"
EXPIRED = "This login is old or already used. Log in again from Content Lab."
PERMISSION = (
    "Log in again, select the linked Facebook Page and leave every requested permission ticked."
)
NO_PAGE = "Facebook didn’t share a Page with Content Lab. Log in again, press Edit settings if Facebook shows it, and tick your Page, its business portfolio and your Instagram account."
NO_PORTFOLIO = "Facebook didn’t let Content Lab see your business portfolio, so your Page is hidden. Log in again and leave every permission ticked, including managing your business."
ADDRESS = "In Facebook Login for Business → Settings, add the exact private address to Valid OAuth Redirect URIs. Save and try again."
SECRET = "Check the App ID and App Secret in Meta’s App settings → Basic. Use the Meta app values, not the Instagram ones."
RETRY = "Could not complete the connection. Check your internet connection and log in again."


class ReadingError(Exception):
    """Only fixed messages may cross the callback boundary."""


@dataclass
class Attempt:
    number: str
    state: str
    address: str
    deadline: datetime
    result: dict | None = None


# Scoped to the live database. Restarting or restoring a snapshot cannot replay a login.
_attempts = WeakKeyDictionary()


def _path(f):
    return f.config.data_dir / "reading-app.json"


def _app(f):
    try:
        return json.loads(_path(f).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_app(f, app_id, secret):
    if not isinstance(app_id, str) or not re.fullmatch(r"[0-9]{5,32}", app_id.strip()):
        raise ReadingError("Copy the numeric App ID from Meta’s App settings → Basic.")
    if not isinstance(secret, str) or not re.fullmatch(r"[A-Za-z0-9]{16,128}", secret.strip()):
        raise ReadingError(SECRET)
    with f.db.tx():
        write_private(_path(f), {"id": app_id.strip(), "secret": secret.strip()})
        _attempts.pop(f.db, None)


def overview(f):
    with f.db.tx():
        app = _app(f)
        now = datetime.now(UTC)
        expiry = f.db.get_setting(instagram.EXPIRY_SETTING)
        end = datetime.fromisoformat(expiry) if expiry else None
        attempt = _attempts.get(f.db)
        result = None
        if attempt:
            result = attempt.result
            if not result and now >= attempt.deadline:
                result = {"ok": False, "message": EXPIRED}
        return {
            "app_id": app.get("id") or f.db.get_setting(instagram_login.META_APP) or "",
            "ready": bool(app.get("id") and app.get("secret")),
            "connected": bool(
                instagram.account_id(f) and f.config.env.get("INSTAGRAM_ACCESS_TOKEN")
            ),
            "expires_at": expiry,
            "warning": bool(end and end <= now + timedelta(days=7)),
            "expired": bool(end and end <= now),
            "attempt": attempt.number if attempt else None,
            "result": result,
        }


def address():
    try:
        status = json.loads(delivery.command("status", "--json"))
        name = status["Self"]["DNSName"].rstrip(".").lower()
        if not re.fullmatch(r"[a-z0-9.-]+\.ts\.net", name):
            raise ValueError
        port = instagram_login.PORT
        delivery.command("serve", "--bg", f"--https={port}", f"--set-path={PATH}", TARGET)
        return f"https://{name}:{port}{PATH}"
    except (ValueError, TypeError, KeyError, AttributeError, delivery.DeliveryError):
        raise ReadingError(
            "Sign in to Tailscale on this computer and allow private HTTPS serving. Then try again."
        ) from None


def start(f):
    back = address()
    with f.db.tx():
        app = _app(f)
        if not app.get("secret"):
            raise ReadingError(SECRET)
        attempt = Attempt(
            secrets.token_hex(12),
            secrets.token_urlsafe(32),
            back,
            datetime.now(UTC) + timedelta(minutes=15),
        )
        _attempts[f.db] = attempt
        params = {
            "client_id": app["id"],
            "redirect_uri": back,
            "state": attempt.state,
            "response_type": "code",
            "scope": ",".join((*SCOPES, PORTFOLIO)),
            "auth_type": "rerequest",  # ask again for anything refused last time
        }
        return {
            "url": f"https://www.facebook.com/{instagram.VERSION}/dialog/oauth?"
            + urlencode(params),
            "attempt": attempt.number,
            "address": back,
        }


def _exchange(app, back, code):
    def exchange(**params):
        payload = instagram_login._send(
            "graph.facebook.com",
            "GET",
            f"/{instagram.VERSION}/oauth/access_token",
            {"client_id": app["id"], "client_secret": app["secret"], **params},
        )
        if payload.get("error") or not payload.get("access_token"):
            # Never reflect Meta's text. It can contain the app secret or the login code.
            message = str(payload.get("error", "")).lower()
            if re.search(r"redirect|\buri\b", message):
                raise ReadingError(ADDRESS)
            if "expired" in message or "already used" in message:
                raise ReadingError(EXPIRED)
            raise ReadingError(SECRET)
        return payload

    first = exchange(code=code, redirect_uri=back)
    long = exchange(grant_type="fb_exchange_token", fb_exchange_token=first["access_token"])
    seconds = int(long.get("expires_in") or 0)
    # Meta sometimes leaves the date out. These logins last about 60 days.
    lasts = timedelta(seconds=seconds) if seconds > 0 else timedelta(days=60)
    return long["access_token"], datetime.now(UTC) + lasts


def _shared_account(app, token):
    """The account behind the ticked Page, when Meta leaves that Page out of the user's list."""
    payload = instagram_login._send(
        "graph.facebook.com",
        "GET",
        f"/{instagram.VERSION}/debug_token",
        {"input_token": token, "access_token": f"{app['id']}|{app['secret']}"},
    )
    ticked = {}
    for row in (payload.get("data") or {}).get("granular_scopes") or []:
        ids = [str(i) for i in row.get("target_ids") or []]
        ticked[row.get("scope")] = [i for i in ids if instagram.ACCOUNT.fullmatch(i)]
    pages = dict.fromkeys(
        ticked.get("pages_show_list", []) + ticked.get("pages_read_engagement", [])
    )
    accounts = ticked.get("instagram_basic", [])
    log.info("Facebook login: %d Pages and %d accounts ticked", len(pages), len(accounts))
    for page in pages:
        found = instagram._request(page, token, "id,name,instagram_business_account")
        account = str((found.get("instagram_business_account") or {}).get("id") or "")
        if instagram.ACCOUNT.fullmatch(account):
            return account, True
    # Ticked Instagram accounts are named directly too. The test read below still has to pass.
    return (accounts[0] if accounts else None), bool(pages)


def _verify(app, token):
    response = instagram._request("me/permissions", token, "permission,status")
    granted = {
        row["permission"] for row in response.get("data", []) if row.get("status") == "granted"
    }
    if not granted.issuperset(SCOPES):
        raise ReadingError(PERMISSION)
    try:
        account = instagram.find_account(token)
    except (instagram.NoPages, instagram.NoLinkedAccount) as exc:
        listed = isinstance(exc, instagram.NoLinkedAccount)
        log.info(
            "Facebook login: %s, portfolio permission %s",
            "no listed Page is linked" if listed else "no Page listed",
            "granted" if PORTFOLIO in granted else "not granted",
        )
        account, ticked = _shared_account(app, token)
        if not account:
            if PORTFOLIO not in granted:
                raise ReadingError(NO_PORTFOLIO) from None
            if not (listed or ticked):
                raise ReadingError(NO_PAGE) from None
            raise ReadingError(
                "No linked professional account found. If Instagram is personal, switch to Creator or Business. Link it in your Facebook Page’s Linked accounts and log in again."
            ) from None
    except instagram.DiscoveryError:
        raise ReadingError(PERMISSION) from None
    try:
        posts = instagram.discover(account, token, TEST_PAGE)
    except instagram.DiscoveryError:
        posts = None
    if not posts:
        raise ReadingError(
            "Could not read @instagram. Check Instagram API with Facebook Login and the permissions in your Meta app, then try again. Your previous connection is unchanged."
        )
    return account


def install(f, account, token, expiry=None):
    """Keep the token in keys.json and the matching non-secret metadata in settings."""
    with f.db.tx():
        previous = f.keys.saved().get("instagram", "")
        try:
            f.db.set_setting(instagram.ACCOUNT_SETTING, account)
            f.db.set_setting(instagram.EXPIRY_SETTING, expiry)
            f.db.execute("UPDATE instagram_pages SET last_day=NULL WHERE error IS NOT NULL")
            f.db.execute("UPDATE repost_sources SET last_day=NULL WHERE error IS NOT NULL")
            if token is not None:
                f.keys.save({"instagram": token})
                f.apply_keys()
        except Exception:
            if token is not None and f.keys.saved().get("instagram", "") != previous:
                f.keys.save({"instagram": previous})
                f.apply_keys()
            raise
        _attempts.pop(f.db, None)


def finish(f, query):
    params = parse_qs(query)
    with f.db.tx():
        attempt = _attempts.get(f.db)
        given = params.get("state", [])
        if (
            not attempt
            or not attempt.state
            or len(given) != 1
            or not secrets.compare_digest(attempt.state.encode(), given[0].encode())
        ):
            raise ReadingError(EXPIRED)
        attempt.state = ""  # consume before any network I/O, including denial
        app = _app(f)
    try:
        if datetime.now(UTC) >= attempt.deadline:
            raise ReadingError(EXPIRED)
        codes = params.get("code", [])
        if "error" in params or len(codes) != 1:
            raise ReadingError(PERMISSION)
        token, expiry = _exchange(app, attempt.address, codes[0])
        account = _verify(app, token)
        with f.db.tx():
            if _attempts.get(f.db) is not attempt or datetime.now(UTC) >= attempt.deadline:
                raise ReadingError(EXPIRED)
            install(f, account, token, expiry.isoformat(timespec="seconds"))
            attempt.result = {"ok": True}
            _attempts[f.db] = attempt
        return
    except ReadingError as exc:
        message = str(exc)
    except Exception:  # noqa: BLE001 - no provider or file exception may escape
        message = RETRY
    with f.db.tx():
        attempt.result = {"ok": False, "message": message}
    raise ReadingError(message) from None
