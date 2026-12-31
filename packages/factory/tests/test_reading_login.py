import json
import logging
import secrets
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from uvicorn.protocols.utils import get_path_with_query_string

from content_lab_factory import delivery, instagram, instagram_login, reading_login, reposts, server
from content_lab_factory.backups import Backups
from content_lab_factory.keys import PageTokens

ROOT = "/reading/login"
BACK = "https://machine.example.ts.net:8444/read-pages"


@pytest.fixture
def world(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(instagram.http.client, "HTTPSConnection", Mock(side_effect=AssertionError))
    command = Mock(return_value=json.dumps({"Self": {"DNSName": "Machine.example.ts.net."}}))
    monkeypatch.setattr(delivery, "command", command)
    secret, code, short, long, old = (secrets.token_hex(24) for _ in range(5))
    tokens = [{"access_token": short}, {"access_token": long, "expires_in": 5184000}]
    send = Mock(side_effect=tokens)
    monkeypatch.setattr(instagram_login, "_send", send)
    asked = (*reading_login.SCOPES, reading_login.PORTFOLIO)
    permissions = {"data": [{"permission": s, "status": "granted"} for s in asked]}
    pages = {"data": [{"instagram_business_account": {"id": "765"}}]}
    test = {"business_discovery": {"username": "instagram", "media": {"data": [{"id": "88"}]}}}
    get = Mock(side_effect=[permissions, pages, test])
    monkeypatch.setattr(instagram, "_request", get)
    client = TestClient(server.app)
    factory.db.set_setting(instagram_login.META_APP, "123456")
    assert client.get(ROOT).json()["app_id"] == "123456"
    assert not client.get(ROOT).json()["connected"]
    app = client.put(ROOT, json={"app_id": "123456", "secret": secret})
    assert app.is_success and secret not in app.text
    assert client.post(ROOT + "/address").json()["address"] == BACK
    start = client.post(ROOT + "/start").json()
    assert not any(value in str(start) for value in (secret, code, short, long, old))
    query = parse_qs(urlsplit(start["url"]).query)
    return locals()


def back(w, **overrides):
    params = {"state": w["query"]["state"][0], "code": w["code"], **overrides}
    return w["client"].get(ROOT + "/back", params=params)


def test_only_reading_and_verified_before_install(world, caplog):
    w = world
    f, api = w["factory"], w["client"]
    assert w["query"]["redirect_uri"] == [BACK]
    assert set(w["query"]["scope"][0].split(",")) == {
        "instagram_basic",
        "instagram_manage_insights",
        "pages_show_list",
        "pages_read_engagement",
        "business_management",
    }
    assert w["query"]["auth_type"] == ["rerequest"]
    assert urlsplit(w["start"]["url"]).hostname == "www.facebook.com"
    assert all(c.args[0] in ("status", "serve") for c in w["command"].call_args_list)
    w["command"].assert_called_with(
        "serve", "--bg", "--https=8444", "--set-path=/read-pages", reading_login.TARGET
    )
    posting = PageTokens(f.config.data_dir)
    posting.save("mine", w["old"])
    assert not f.keys.saved()
    # Check the actual path Uvicorn uses for the access log, without a client logging its own URL.
    scope = {
        "type": "http",
        "method": "GET",
        "path": ROOT + "/back",
        "raw_path": (ROOT + "/back").encode(),
        "query_string": urlencode({"state": w["query"]["state"][0], "code": w["code"]}).encode(),
    }
    with caplog.at_level(logging.INFO):
        response = server.reading_callback(Request(scope))
        logging.getLogger("uvicorn.access").info("%s", get_path_with_query_string(scope))
    assert b"Connected" in response.body and response.headers["cache-control"] == "no-store"
    assert get_path_with_query_string(scope) == ROOT + "/back"
    assert w["send"].call_args_list[0].args[3]["code"] == w["code"]
    assert w["send"].call_args_list[1].args[3]["fb_exchange_token"] == w["short"]
    assert [c.args[0] for c in w["get"].call_args_list] == ["me/permissions", "me/accounts", "765"]
    assert "business_discovery.username(instagram)" in w["get"].call_args.args[2]
    assert all(c.args[1] == w["long"] for c in w["get"].call_args_list)
    assert f.keys.saved()["instagram"] == w["long"] and reposts.connected(f)
    assert posting.all() == {"mine": w["old"]}
    status = api.get(ROOT).json()
    assert status["connected"] and status["result"]["ok"] and not status["warning"]
    assert datetime.fromisoformat(status["expires_at"]) > datetime.now(UTC) + timedelta(days=59)
    assert api.get("/eyes/watchlist").json()["account_id"] == "765"
    assert api.get("/settings/keys").json()["keys"]["instagram"]["hint"] is None
    copies = Backups(f.db, f.config.data_dir)
    copies.save()
    observed = (
        response.body
        + str(status).encode()
        + caplog.text.encode()
        + api.get("/eyes/watchlist").content
        + api.get("/settings/keys").content
    )
    observed += b"".join(p.read_bytes() for p in copies.folder.rglob("*") if p.is_file())
    for name in ("long", "short", "secret", "old", "code"):
        assert w[name].encode() not in observed
    assert w["query"]["state"][0].encode() not in observed
    assert "already used" in back(w).text
    assert w["send"].call_count == 2


def test_missing_expiry_date_still_connects(world):
    w = world
    w["send"].side_effect = [{"access_token": w["short"]}, {"access_token": w["long"]}]
    assert "Connected" in back(w).text
    ends = datetime.fromisoformat(w["client"].get(ROOT).json()["expires_at"])
    assert timedelta(days=59) < ends - datetime.now(UTC) <= timedelta(days=60)


def ticked(w, **scopes):
    rows = [{"scope": s, "target_ids": ids} for s, ids in scopes.items()]
    w["send"].side_effect = [*w["tokens"], {"data": {"granular_scopes": rows}}]
    w["pages"]["data"] = []


@pytest.mark.parametrize("scope", ["pages_show_list", "pages_read_engagement"])
def test_page_in_a_business_portfolio_is_found_from_the_ticked_ids(world, scope, caplog):
    w = world
    ticked(w, **{scope: ["me/accounts", "444", "555"]})
    linked = {"id": "555", "name": "Mine", "instagram_business_account": {"id": "765"}}
    w["get"].side_effect = [w["permissions"], w["pages"], {"error": {}}, linked, w["test"]]
    with caplog.at_level(logging.INFO):
        page = back(w).text
    assert "Connected" in page
    host, method, path, form = w["send"].call_args.args
    assert (host, method) == ("graph.facebook.com", "GET") and path.endswith("/debug_token")
    assert form == {"input_token": w["long"], "access_token": "123456|" + w["secret"]}
    asked = [c.args[0] for c in w["get"].call_args_list]
    assert asked == ["me/permissions", "me/accounts", "444", "555", "765"]
    assert w["get"].call_args_list[3].args[2] == "id,name,instagram_business_account"
    assert instagram.account_id(w["factory"]) == "765"
    assert "no Page listed" in caplog.text
    # The test client logs its own request, so only this module's lines are checked.
    lines = " ".join(r.getMessage() for r in caplog.records if r.name == reading_login.__name__)
    assert all(w[k] not in page + lines for k in ("secret", "long", "short", "code"))


def test_ticked_instagram_account_still_has_to_pass_the_test_read(world):
    w = world
    ticked(w, instagram_basic=["765"])
    w["test"]["error"] = {"message": "no"}
    assert "Could not read" in back(w).text
    assert not reposts.connected(w["factory"])


def test_portfolio_permission_is_not_needed_when_the_page_is_listed(world):
    world["permissions"]["data"][-1]["status"] = "declined"
    assert "Connected" in back(world).text


def test_security_is_not_an_address_problem(world):
    world["send"].side_effect = [{"error": {"message": "Security check failed"}}]
    assert "App Secret" in back(world).text


def test_expired_or_wrong_state(world):
    w = world
    assert "Not connected" in back(w, state="other").text
    reading_login._attempts[w["factory"].db].deadline = datetime.now(UTC) - timedelta(seconds=1)
    assert "old" in back(w).text
    assert "already used" in back(w).text
    w["send"].assert_not_called()


@pytest.mark.parametrize(
    "scenario,expected",
    [
        ("secret", "App Secret"),
        ("redirect", "Valid OAuth"),
        ("permission", "permission"),
        ("page", "share a Page"),
        ("portfolio", "business portfolio, so"),
        ("link", "Creator or Business"),
        ("test", "Could not read"),
        ("network", "internet connection"),
        ("denied", "permission"),
    ],
)
def test_failed_login_preserves_existing_connection(world, scenario, expected, caplog):
    w = world
    f, api = w["factory"], w["client"]
    expiry = (datetime.now(UTC) + timedelta(days=4)).isoformat()
    f.keys.save({"instagram": w["old"]})
    f.apply_keys()
    f.db.set_setting(instagram.ACCOUNT_SETTING, "999")
    f.db.set_setting(instagram.EXPIRY_SETTING, expiry)
    private = " ".join(w[k] for k in ("secret", "code", "long", "short", "old"))
    if scenario in ("secret", "redirect"):
        w["send"].side_effect = [{"error": {"message": scenario + " " + private}}]
    if scenario == "permission":
        w["permissions"]["data"][0]["status"] = "declined"
    if scenario in ("page", "portfolio", "link"):
        w["send"].side_effect = [*w["tokens"], {"error": {"message": private}}]
    if scenario in ("page", "portfolio"):
        w["pages"]["data"] = []
    if scenario == "portfolio":
        w["permissions"]["data"][-1]["status"] = "declined"
    if scenario == "link":
        w["pages"]["data"] = [{"id": "555"}]
    if scenario == "test":
        w["test"]["error"] = {"message": private}
    if scenario == "network":
        w["send"].side_effect = OSError(private)
    res = back(w, **({"error": "access_denied"} if scenario == "denied" else {}))
    assert expected in res.text
    assert "already used" in back(w).text
    status = api.get(ROOT)
    assert status.json()["warning"] and not status.json()["result"]["ok"]
    assert status.json()["expires_at"] == expiry
    assert instagram.account_id(f) == "999"
    assert f.keys.saved()["instagram"] == f.config.env["INSTAGRAM_ACCESS_TOKEN"] == w["old"]
    observed = caplog.text + res.text + status.text + str(f.db.all("SELECT * FROM settings"))
    assert all(s not in observed for s in private.split())


def test_expiry_and_disconnect(world):
    f, api = world["factory"], world["client"]
    assert "Connected" in back(world).text
    for days in [8, 7, -1]:
        f.db.set_setting(
            instagram.EXPIRY_SETTING, (datetime.now(UTC) + timedelta(days=days)).isoformat()
        )
        status = api.get(ROOT).json()
        assert status["warning"] == (days <= 7)
        assert status["expired"] == (days < 0)
        assert status["connected"] == reposts.connected(f) == (days > 0)
    api.put("/eyes/watchlist/connection", json={"account_id": "", "token": ""})
    assert not api.get(ROOT).json()["warning"] and not reposts.connected(f)


def test_malformed_input_is_never_echoed(world):
    for payload in [
        {"secret": world["secret"]},
        [world["secret"]],
        {"app_id": "123456", "secret": [world["secret"]]},
    ]:
        response = world["client"].put(ROOT, json=payload)
        assert response.status_code == 422 and world["secret"] not in response.text


def test_restore_keeps_new_account_and_expiry_with_the_key(world):
    f = world["factory"]
    copies = Backups(f.db, f.config.data_dir)
    snapshot = copies.save()[0]
    assert "Connected" in back(world).text
    expiry = f.db.get_setting(instagram.EXPIRY_SETTING)
    copies.restore(snapshot)
    assert instagram.account_id(f) == "765"
    assert f.db.get_setting(instagram.EXPIRY_SETTING) == expiry
    assert f.keys.saved()["instagram"] == world["long"]


def test_disconnect_while_testing_cannot_reinstall_token(world):
    f = world["factory"]

    def check(*args):
        reading_login.install(f, "", "")
        return [{"id": "88"}]

    world["monkeypatch"].setattr(instagram, "discover", check)
    assert "Not connected" in back(world).text
    assert not reposts.connected(f) and "instagram" not in f.keys.saved()
