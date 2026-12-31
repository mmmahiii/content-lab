import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from content_lab_factory import delivery, instagram_login, own_results, server

SECRET = "a1b2c3d4" * 4
LONG = "long-lived-token-" * 4
BACK = "https://laptop.tail1.ts.net:8444/instagram"


@pytest.fixture
def api(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    return TestClient(server.app)


@pytest.fixture
def page(factory):
    return factory.pages.create("@Rice.Pan")["id"]


@pytest.fixture
def world(monkeypatch):
    seen = {"commands": [], "sent": [], "username": "rice.pan"}

    def command(*args):
        seen["commands"].append(args)
        return json.dumps({"Self": {"DNSName": "Laptop.tail1.ts.net."}})

    def send(host, method, path, form):
        seen["sent"].append((host, method, path, form))
        if host == "api.instagram.com":
            return {"data": [{"access_token": "short", "user_id": "9"}]}
        return {"access_token": LONG, "expires_in": 5183944}

    def get(path, params, token):
        if path.endswith("/me"):
            return {"username": seen["username"], "user_id": "42"}
        return {"data": [{"config": {}}]}

    monkeypatch.setattr(delivery, "command", command)
    monkeypatch.setattr(instagram_login, "_send", send)
    monkeypatch.setattr(own_results, "_get", get)
    return seen


def begin(api, page):
    assert api.put("/instagram/login", json={"app_id": "123456", "secret": SECRET}).is_success
    res = api.post(f"/instagram/login/start/{page}")
    assert res.status_code == 200, res.text
    return {k: v[0] for k, v in parse_qs(urlsplit(res.json()["url"]).query).items()}


def back(api, **query):
    return api.get("/instagram/login/back", params=query)


def test_logging_in_connects_the_page_and_keeps_secrets_private(api, factory, page, world):
    asked = begin(api, page)
    assert asked["redirect_uri"] == BACK and asked["client_id"] == "123456"
    assert "instagram_business_content_publish" in asked["scope"]
    assert ("serve", "--bg", "--https=8444", "--set-path=/instagram", instagram_login.TARGET) in (
        world["commands"]
    )
    assert not any("funnel" in c for c in world["commands"])
    res = back(api, code="CODE", state=asked["state"])
    assert "@rice.pan is connected" in res.text
    assert world["sent"][0][3]["code"] == "CODE" and world["sent"][0][3]["redirect_uri"] == BACK
    row = next(p for p in own_results.overview(factory)["pages"] if p["page_id"] == page)
    assert row["connected"] and row["can_post"]
    everything = res.text + api.get("/instagram/login").text + api.get("/instagram/pages").text
    everything += str(factory.db.all("SELECT * FROM settings"))
    assert SECRET not in everything and LONG not in everything
    # The same answer can't be used twice.
    assert "already used" in back(api, code="CODE", state=asked["state"]).text


def test_answers_we_did_not_ask_for_are_refused(api, factory, page, world):
    assert "Not connected" in back(api, code="CODE", state="guess").text
    asked = begin(api, page)
    assert "Not connected" in back(api, code="CODE", state="guess").text
    assert "Not connected" in back(api, code="CODE").text
    pending = factory.db.get_setting(instagram_login.PENDING)
    old = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    factory.db.set_setting(instagram_login.PENDING, [p | {"at": old} for p in pending])
    assert "old" in back(api, code="CODE", state=asked["state"]).text
    assert not world["sent"]


def test_refusing_access_and_the_wrong_account(api, factory, page, world):
    asked = begin(api, page)
    assert "not allowed" in back(api, error="access_denied", state=asked["state"]).text
    asked = begin(api, page)
    world["username"] = "someone.else"
    res = back(api, code="CODE", state=asked["state"])
    assert "@someone.else" in res.text and "@rice.pan" in res.text
    assert factory.pages.get(page)["handle"] == "@rice.pan"
    assert not own_results.PageTokens(factory.config.data_dir).all()


def test_the_address_can_be_pasted_instead(api, page, world):
    asked = begin(api, page)
    address = f"{BACK}?code=CODE&state={asked['state']}#_"
    res = api.post("/instagram/login/finish", json={"address": address})
    assert res.status_code == 200, res.text
    assert next(p for p in res.json()["pages"] if p["page_id"] == page)["can_post"]
    assert world["sent"][0][3]["code"] == "CODE"


def test_setup_problems_are_plain(api, factory, page, world, monkeypatch):
    assert "first" in api.post(f"/instagram/login/start/{page}").json()["detail"]
    bad = api.put("/instagram/login", json={"app_id": "abc", "secret": SECRET})
    assert bad.status_code == 422 and SECRET not in bad.text
    monkeypatch.setattr(instagram_login, "_send", lambda *a: {"error_message": SECRET})
    asked = begin(api, page)
    res = back(api, code="CODE", state=asked["state"])
    assert "did not accept" in res.text and SECRET not in res.text

    def refuse(*args):
        raise delivery.DeliveryError("Allow video sharing here: https://login.tailscale.com/x")

    monkeypatch.setattr(delivery, "command", refuse)
    detail = api.post("/instagram/login/address").json()["detail"]
    assert detail == "Allow the login page here: https://login.tailscale.com/x"


def test_the_app_can_follow_a_login_and_open_the_right_meta_page(api, page, world):
    bad = api.put("/instagram/login/app", json={"link": "https://developers.facebook.com/apps/"})
    assert bad.status_code == 422 and "Open your app" in bad.json()["detail"]
    link = "https://developers.facebook.com/apps/793602970054724/dashboard/?business_id=1"
    assert api.put("/instagram/login/app", json={"link": link}).json()["meta_app"] == (
        "793602970054724"
    )
    first, second = begin(api, page), begin(api, page)  # a reload must not spoil the first tab
    assert api.get("/instagram/login").json()["result"] is None
    back(api, error="access_denied", state=second["state"])
    result = api.get("/instagram/login").json()["result"]
    assert result["page_id"] == page and not result["ok"] and "not allowed" in result["message"]
    back(api, code="CODE", state=first["state"])
    assert api.get("/instagram/login").json()["result"] == {
        "page_id": page,
        "ok": True,
        "can_post": True,
    }
