"""One-off check that Instagram can fetch a video from this laptop. It never publishes."""

import sys
import time
from pathlib import Path

from content_lab_factory import delivery, own_results, post_video, publish
from content_lab_factory.config import FactoryConfig
from content_lab_factory.keys import PageTokens


class Memory(dict):
    """Stands in for the app's database, so nothing in the app changes."""

    get_setting = dict.get
    set_setting = dict.__setitem__


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, flush=True)


config = FactoryConfig.from_env()
token = PageTokens(config.data_dir).all()["PAGE_007"]
name, ig = own_results.identity(token)
if name != "deenmosaic" or not ig.isdecimal():
    sys.exit("Not the right account.")
say("account ok")
with (
    post_video.prepare(Path(sys.argv[1]), config) as (video, offset),
    delivery.expose(Memory(), video) as url,
):
    say("sharing")
    fields = {
        "media_type": "REELS",
        "video_url": url,
        "caption": "Quran 94:5-6",
        "share_to_feed": "true",
        "thumb_offset": offset,
        "is_ai_generated": "true",
    }
    end = time.monotonic() + publish.PATIENCE
    result = "not fetched in time"
    while result != "FINISHED" and time.monotonic() < end:
        try:
            container = publish.create(ig, fields, token)
            say("Instagram accepted the request")
            code = "IN_PROGRESS"
            while code == "IN_PROGRESS" and time.monotonic() < end + 300:
                time.sleep(15)
                code = publish.status(container, token)
                say("status", code)
            result = code
            if code != "FINISHED":
                say("Instagram code", publish.reason(container, token) or "none")
        except publish.FetchFailed as exc:
            say("not yet, Instagram code", exc)
        if result != "FINISHED":
            time.sleep(60)
say("RESULT", result, "(nothing was published)")
