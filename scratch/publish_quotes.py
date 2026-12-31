"""One-off: publish eight owner-approved quote videos, in order, each at most once."""

import json
import sys
import time
from pathlib import Path

from content_lab_factory import delivery, own_results, post_video, publish
from content_lab_factory.config import FactoryConfig
from content_lab_factory.keys import PageTokens

GAP = 180  # seconds between posts, so a new account isn't hit with a burst


class Memory(dict):
    """Stands in for the app's database, so nothing in the app changes."""

    get_setting = dict.get
    set_setting = dict.__setitem__


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, flush=True)


folder = Path(sys.argv[1])
config = FactoryConfig.from_env()
token = PageTokens(config.data_dir).all()["PAGE_007"]
name, ig = own_results.identity(token)
if name != "deenmosaic" or not ig.isdecimal():
    sys.exit("Not the right account.")


def fetched(video_path, caption):
    """Have Instagram fetch and check the video. Returns the unpublished container."""

    with (
        post_video.prepare(video_path, config) as (video, offset),
        delivery.expose(Memory(), video) as url,
    ):
        fields = {
            "media_type": "REELS",
            "video_url": url,
            "caption": caption,
            "share_to_feed": "true",
            "thumb_offset": offset,
            "is_ai_generated": "true",
        }
        end = time.monotonic() + publish.PATIENCE
        while time.monotonic() < end:
            try:
                container = publish.create(ig, fields, token)
                code = "IN_PROGRESS"
                while code == "IN_PROGRESS" and time.monotonic() < end + 300:
                    time.sleep(15)
                    code = publish.status(container, token)
                if code == "FINISHED":
                    return container
                say("status", code, publish.reason(container, token))
            except publish.FetchFailed as exc:
                say("not yet, Instagram code", exc)
            time.sleep(60)
    return None


first = True
for number, caption in json.loads((folder / "list.json").read_text(encoding="utf-8")):
    marker = folder / f"post{number}.marker"
    if marker.exists():
        if marker.read_text(encoding="utf-8").startswith("published"):
            say(number, "already published")
            continue
        sys.exit(f"STOP: post {number} may already be public. Check the page first.")
    if not first:
        time.sleep(GAP)
    first = False
    container = fetched(folder / f"p{number}.mp4", caption)
    if not container:
        sys.exit(f"STOP: post {number} was not fetched, so it was not published.")
    marker.write_text("sending " + container, encoding="utf-8")  # before asking, never after
    try:
        answer = publish.post(ig + "/media_publish", {"creation_id": container}, token)
        media = publish.identifier(answer)
    except Exception as exc:  # noqa: BLE001 - it may be public, so stop instead of trying again
        sys.exit(f"STOP: post {number} is unclear ({type(exc).__name__}). Check the page.")
    marker.write_text("published " + media, encoding="utf-8")
    say("PUBLISHED", number, caption)

time.sleep(10)
for item in publish.get("me/media", "id,permalink,caption,timestamp", token).get("data", [])[:12]:
    say("on the page:", item.get("permalink"), item.get("caption"), item.get("timestamp"))
