"""A temporary, single-file origin and its dedicated Funnel listener."""

import json
import os
import re
import secrets
import shutil
import subprocess
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORTS = (443, 8443, 10000)


class DeliveryError(Exception):
    """Safe to display."""


@contextmanager
def origin(video):
    route = "/" + secrets.token_urlsafe(40) + ".mp4"
    size = video.stat().st_size

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def __getattr__(self, name):
            if name.startswith("do_"):
                return lambda: self.send_error(404)
            raise AttributeError(name)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if self.path != route:
                self.send_error(404)
                return
            start, end = 0, size - 1
            requested = self.headers.get("Range")
            if requested:
                m = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})", requested)
                if m and m[1]:
                    start = int(m[1])
                    if m[2]:
                        end = min(end, int(m[2]))
                elif m and m[2]:
                    start = max(0, size - int(m[2]))
                else:
                    start = size
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
            self.send_response(206 if requested else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if requested:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "GET":
                with video.open("rb") as src:
                    src.seek(start)
                    while start <= end:
                        chunk = src.read(min(65536, end - start + 1))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        start += len(chunk)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        port = server.server_port
        if port in (3000, 8000):
            raise DeliveryError("Try the video again.")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{port}", route
        finally:
            server.shutdown()
            thread.join()


def command(*args):
    exe = shutil.which("tailscale") or str(
        Path(os.getenv("PROGRAMFILES", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"
    )
    try:
        r = subprocess.run([exe, *args], check=False, capture_output=True, timeout=25)
        output = (r.stdout + r.stderr).decode(errors="replace")
        if not r.returncode and "https://login.tailscale.com/" not in output:
            return r.stdout.decode()
    except subprocess.TimeoutExpired as exc:
        output = ((exc.stdout or b"") + (exc.stderr or b"")).decode(errors="replace")
    except OSError:
        raise DeliveryError("Install Tailscale and sign in.") from None
    link = re.search(r"https://login\.tailscale\.com/[^\s\x1b]+", output)
    if link:
        raise DeliveryError("Allow video sharing here: " + link[0])
    raise DeliveryError("Check that Tailscale is running and allows Funnel.")


def status():
    config = json.loads(command("serve", "status", "--json")) or {}
    if not isinstance(config, dict):
        raise DeliveryError("Could not check Tailscale.")
    return config


def occupied(config):
    ports = set(config.get("TCP") or {})
    for key in ("Web", "AllowFunnel"):
        ports.update(host.split(":")[-1] for host in config.get(key) or {})
    for sub in (config.get("Foreground") or {}).values():
        ports.update(occupied(sub))
    return ports


def owned(config, port, target):
    hosts = config.get("Web") or {}
    if sum(h.endswith(f":{port}") for h in hosts) != 1:
        return None
    for host, web in hosts.items():
        if host.endswith(f":{port}") and web.get("Handlers") == {"/": {"Proxy": target}}:
            return host
    return None


def cleanup(db):
    lease = db.get_setting("video_funnel")
    if not lease:
        return
    port, target = lease
    if port in PORTS and owned(status(), port, target):
        command("funnel", f"--https={port}", "off")
    db.set_setting("video_funnel", None)


@contextmanager
def expose(db, video):
    cleanup(db)
    used = occupied(status())
    port = next((p for p in PORTS if str(p) not in used), None)
    if not port:
        raise DeliveryError("All video sharing ports are busy.")
    with origin(video) as (target, route):
        db.set_setting("video_funnel", [port, target])
        try:
            command("funnel", "--bg", f"--https={port}", target)
            config = status()
            host = owned(config, port, target)
            if (
                not host
                or not (config.get("AllowFunnel") or {}).get(host)
                or not re.fullmatch(r"[\w.-]+\.ts\.net:\d+", host)
            ):
                raise DeliveryError("Could not share this video.")
            yield "https://" + host + route
        finally:
            cleanup(db)
