"""Anonymous, single-post Instagram downloads. No CLI or user configuration."""

import re
import time
from threading import Lock

from yt_dlp import YoutubeDL
from yt_dlp.networking.exceptions import HTTPError

from content_lab_factory.instagram import MAX_VIDEO_BYTES

_lock = Lock()
DAILY = 3
PAUSE = 10
STOP = "Instagram blocked public downloads, limited requests or asked for login. Stopped for today."
LIMIT = "The daily limit of three public downloads was reached."
FAILED = "Couldn’t download a public video."
INVALID = "The public file isn’t a usable Instagram video."


class Unavailable(Exception):
    pass


def check_message(message):
    if re.search(
        r"login|log in|sign in|rate.limit|blocked|not granting access|too many requests|challenge|checkpoint|please wait|try again later|401|403|429",
        str(message),
        re.IGNORECASE,
    ):
        raise Unavailable(STOP)


class Logger:
    def debug(self, message):
        pass

    warning = staticmethod(check_message)
    error = staticmethod(check_message)


class Anonymous(YoutubeDL):
    # Stop before the extractor can retry a login page via its embed route.
    def urlopen(self, request):
        try:
            response = super().urlopen(request)
        except HTTPError as exc:
            if exc.status in (401, 403, 429):
                raise Unavailable(STOP) from None
            raise
        if "/accounts/login" in response.url or "/challenge/" in response.url:
            response.close()
            raise Unavailable(STOP)
        return response


def download(link, video):
    with Anonymous(
        {
            "proxy": "",
            "cachedir": False,
            "logger": Logger(),
            "quiet": True,
            "retries": 0,
            "fragment_retries": 0,
            "extractor_retries": 0,
            "socket_timeout": 20,
            "noplaylist": True,
            "playlistend": 1,
            "format": "best[ext=mp4][protocol=https]",
            "max_filesize": MAX_VIDEO_BYTES,
            "outtmpl": str(video).replace("%", "%%"),
        }
    ) as client:
        client.extract_info(link, download=True)


def fetch(db, day, link, video, permitted):
    with _lock:
        state = db.get_setting("public_video") or {}
        if state.get("day") != day:
            state = dict(day=day, count=0)
        if state.get("stop"):
            raise Unavailable(STOP)
        if state["count"] >= DAILY:
            raise Unavailable(LIMIT)
        if delay := max(0, state.get("after", 0) - time.time()):
            time.sleep(min(delay, PAUSE))
        if not permitted():
            raise Unavailable("Permission removed or search paused.")
        state["count"] += 1
        db.set_setting("public_video", state)
        try:
            try:
                download(link, video)
            except Unavailable:
                raise
            except Exception as exc:
                check_message(exc)
                raise Unavailable(FAILED) from None
        except Unavailable as exc:
            state["stop"] = str(exc) == STOP
            raise
        finally:
            state["after"] = time.time() + PAUSE
            db.set_setting("public_video", state)
        if not video.is_file() or not 0 < video.stat().st_size <= MAX_VIDEO_BYTES:
            raise Unavailable(FAILED)
