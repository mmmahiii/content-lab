"""One-off: fetch one approved video from this laptop, then publish it exactly once."""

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
        "caption": "Quran 94:5\u20136 (Saheeh International)",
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
if result != "FINISHED":
    sys.exit(f"RESULT {result}: nothing was published")

# One go only. Even an error after this line may mean the post is public, so never run it twice.
with Path(sys.argv[2]).open("x") as marker:
    marker.write(container)
try:
    media = publish.identifier(
        publish.post(ig + "/media_publish", {"creation_id": container}, token)
    )
    say("PUBLISHED", media)
except Exception as exc:  # noqa: BLE001 - the listing below says what really happened
    say("UNCLEAR", type(exc).__name__)
time.sleep(10)
for item in publish.get("me/media", "id,permalink,timestamp", token).get("data", [])[:3]:
    say("on the page:", item.get("permalink"), item.get("timestamp"))
