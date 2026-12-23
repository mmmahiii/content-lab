"""Run with pytest tests/test_screen_walkthrough.py in the factory environment
with Quick Reel, Playwright, Chromium and the workspace JS dependencies installed.
"""

import os
import re
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from content_lab_factory import server
from content_lab_factory.factory import Factory
from content_lab_factory.providers.images import PlaceholderImageProvider
from content_lab_quick_reel import server as quick_reel
from fastapi.testclient import TestClient
from PIL import Image
from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "apps/web"
SCREENS = sorted(
    "/"
    + str(p.parent.relative_to(APP / "app")).removeprefix("(lab)/").replace("(lab)", "")
    for p in (APP / "app").rglob("page.tsx")
)


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("lab")
    web = tmp / "apps/web"
    subprocess.run(
        [
            "git",
            "archive",
            "-o",
            str(tmp / "app.tar"),
            "HEAD",
            "apps/web",
            "packages/reel-templates",
            "tsconfig.base.json",
            "package.json",
        ],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(["tar", "xf", "app.tar"], cwd=tmp, check=True)
    for folder in ("", "apps/web", "packages/reel-templates"):
        (tmp / folder / "node_modules").symlink_to(
            ROOT / folder / "node_modules", target_is_directory=True
        )
    env = {
        "HOME": str(tmp),
        "PATH": os.environ["PATH"],
        "QUICK_REEL_DATA_DIR": str(tmp / "quick"),
        "CONTENT_LAB_DATA_DIR": str(tmp / "data"),
        "CONTENT_LAB_FACTORY_URL": "http://127.0.0.1:1",
        "NEXT_TELEMETRY_DISABLED": "1",
    }
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen(
        ["node_modules/.bin/next", "dev", "-H", "127.0.0.1", "-p", str(port)],
        cwd=web,
        env=env,
        start_new_session=True,
        stdout=(tmp / "next.log").open("w"),
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(200):
            with socket.socket() as sock:
                if not sock.connect_ex(("127.0.0.1", port)):
                    break
            time.sleep(0.1)
        else:
            pytest.fail((tmp / "next.log").read_text())
        with patch.dict(os.environ, env, clear=True), sync_playwright() as pw:
            f = Factory.build(image_provider=PlaceholderImageProvider(), resume=False)
            image = tmp / "sky.png"
            Image.new("RGB", (540, 960), "skyblue").save(image)
            asset = f.bank.create(kind="background", title="Sky", tags={}, file=image)
            with patch.object(server, "factory", return_value=f):
                client = TestClient(server.app)
                npc = client.get("/npcs").json()["npcs"][0]
                template = next(
                    t
                    for t in f.templates.text_templates(status="active")
                    if t["name"] == "The little things"
                )
                [rid] = f.line.queue(template_id=template["id"], run=False)
                f.line._set(rid, status="killed")
                ids = {
                    "assets": asset["id"],
                    "pages": npc["pages"][0]["id"],
                    "npcs": npc["id"],
                    "templates": template["id"],
                    "reels": rid,
                }
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
                yield browser, client, ids, f"http://127.0.0.1:{port}"
                browser.close()
                f.db.close()
    finally:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=15)


@pytest.mark.parametrize("width,height", [(390, 844), (1440, 900)])
@pytest.mark.parametrize("state", ["demo", "empty", "offline"])
@pytest.mark.parametrize("screen", SCREENS)
def test_screen(lab, screen, state, width, height, tmp_path):
    browser, client, ids, url = lab
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    requests = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def serve(route):
        req = route.request
        if not req.url.startswith(url + "/"):
            return route.abort()
        parsed = urlsplit(req.url)
        if not parsed.path.startswith("/api/"):
            return route.continue_()
        requests.append(req.url)
        if state == "offline":
            return route.fulfill(
                status=503,
                json={
                    "detail": "The Content Lab service is not running. Start it (see the README), then try again."
                },
            )
        path = parsed.path.removeprefix("/api/factory").removeprefix("/api/")
        if path in {
            "quick-reel/engine/hooks",
            "quick-reel/engine/branches",
            "quick-reel/engine/compose",
        }:
            # Use the engine's deterministic fallback, including speculative branch requests.
            with patch.object(quick_reel, "_llm", return_value=None):
                result = client.post(
                    path.replace("quick-reel/engine", "/quick-reel"),
                    json=req.post_data_json,
                )
            assert result.is_success, result.text
            return route.fulfill(json=result.json())
        if req.method != "GET":
            if path == "/settings" and req.method == "PUT":
                return route.fulfill(
                    json=client.put(path, json=req.post_data_json).json()
                )
            errors.append(path)
            return route.abort()
        response = client.get(path + "?" + parsed.query)
        if state == "empty" and path in (
            "/assets",
            "/pages",
            "/npcs",
            "/templates",
            "/reels",
        ):
            return route.fulfill(json={path[1:]: []})
        if response.status_code >= 400:
            errors.append(path + str(response.status_code))
        route.fulfill(
            status=response.status_code,
            body=response.content,
            content_type=response.headers.get("content-type"),
        )

    page.route("**/*", serve)
    try:
        page.goto(
            url + screen.replace("[id]", ids.get(screen.split("/")[1], "")),
            timeout=90000,
        )
        page.wait_for_load_state("networkidle", timeout=12000)
        main = page.locator("main").first
        if not main.count():
            main = page.locator("body")
        issues = []

        def check():
            expect(main).to_contain_text(
                re.compile(r"\S"), use_inner_text=True, timeout=8000
            )
            # Network idle can precede React committing the final response.
            try:
                main.locator(
                    ".animate-shimmer:visible,.animate-spin:visible"
                ).first.wait_for(state="hidden", timeout=5000)
            except BrowserTimeout:
                issues.append("loading")
            body = main.inner_text()
            assert body.strip(), "blank screen"
            assert not errors, errors
            assert not re.search(
                r"TypeError|undefined|\[object Object\]|Request failed \(|Internal Server Error|Application error|Failed to fetch|Traceback|This page could not be found",
                body,
                re.IGNORECASE,
            )
            if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                issues.append("overflow")
            if "Loading…" in body:
                issues.append("loading")
            if state == "offline" and requests and "service is not running" not in body:
                issues.append("silent")

        check()
        if issues:
            page.screenshot(path=tmp_path / "initial.png", full_page=True)
        if screen == "/make" and state == "offline":
            main.get_by_text("one quick win", exact=True).click()
            main.get_by_text("Try again", exact=True).wait_for(timeout=6000)
            check()
        if state == "demo":
            labels = {
                "/": "Make a batch",
                "/npcs": "New NPC",
                "/assets": "Add",
                "/assets/[id]": "Replace with a new version",
                "/control": "Pause everything",
                "/create": "Nova",
                "/ears": "Add a music track",
                "/eyes": "Hide",
                "/learn": "Try an example",
                "/make": "one quick win",
                "/npcs/[id]": "My week",
                "/npcs/new": "Orb",
                "/pages": "Add page",
                "/pages/[id]": "Page DNA",
                "/plan": "Works (",
                "/reels": "Make reels",
                "/reels/[id]": "Reels",
                "/routine": "@visionary.frames",
                "/settings": "Add key",
                "/templates": "Multi-scene",
                "/templates/[id]": "Add a role",
            }
            if screen in ("/templates/builder", "/templates/new"):
                main.locator("button.group").first.click()
            else:
                main.locator("button:visible,a:visible").filter(
                    has_text=re.compile(
                        r"^\s*" + re.escape(labels[screen]), re.IGNORECASE
                    )
                ).first.click(timeout=4000)
            if screen == "/control":
                page.get_by_text("Resume everything").click(timeout=4000)
            destination = {
                "/": "/create",
                "/npcs": "/npcs/new",
                "/ears": "/assets",
                "/npcs/[id]": "/routine",
                "/reels/[id]": "/reels",
            }.get(screen)
            if destination:
                page.wait_for_url(url + destination + "**", timeout=15000)
            # Let the new view paint, including any newly mounted loading indicators.
            page.evaluate(
                "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))"
            )
            page.wait_for_load_state("networkidle", timeout=12000)
            check()
        if issues:
            page.screenshot(path=tmp_path / "problem.png", full_page=True)
        if (
            screen == "/templates"
            and width == 390
            and state == "demo"
            and set(issues) == {"overflow"}
        ):
            pytest.xfail("Populated Templates list exceeds the phone viewport")
        if screen == "/create" and state == "offline" and issues == ["loading"]:
            pytest.xfail("Create keeps the loading placeholder after the service error")
        if (
            screen in ("/templates/builder", "/templates/new")
            and state == "offline"
            and issues == ["silent"]
            and all("/builder/assets/" in request for request in requests)
        ):
            pytest.xfail(
                "New template silently loses preview assets when the factory is offline"
            )
        assert not issues, issues
    except Exception:
        page.screenshot(path=tmp_path / "problem.png", full_page=True)
        raise
    finally:
        page.close()
