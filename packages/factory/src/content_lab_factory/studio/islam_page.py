"""The Islam page: the first page whose reels are really posted (Mahi, 30 December 2026: "I'm going
to start with islam page"; asked what about, "Mix").

Set up once, by hand and for free. It is a real page, not a test or demo page, because those are never
posted. The handle is a working name until Mahi has the Instagram account. What makes the page safe is
in reels/faith.py and goes by the page's subject, so editing what is written here can't switch it off.
"""

from __future__ import annotations

from typing import Any

from content_lab_factory.pilot.pages import MIX, PageError
from content_lab_factory.reels.faith import NICHE

SETUP = "islam_page_setup"
HANDLE = "@small.deeds.daily"

DNA: dict[str, Any] = {
    "niche": "Islam for everyday life: short reminders, true stories from Islamic history, and what a verse or hadith means",
    "niche_tags": ["islam", "quran", "hadith", "islamic history", "reminders"],
    "audience": "English-speaking Muslims aged 16-35, and anybody curious about Islam",
    "language": "English (UK)",
    "voice": "warm, calm and plain, like a friend sharing something beautiful they just learned; never preachy, never scary",
    "personas": [],
    "visual_style": "warm drawn places and objects: desert nights, lamps, wells, doors, books, city streets; no prophet, companion or angel in any form",
    "sound_style": "the narrator and nothing else: no music",
    "posting_rhythm": "3 to 4 a week, each one approved by Mahi first",
    "caption_style": "one or two plain sentences on what it means today; the sources are added underneath",
    "hashtags": ["#islam", "#quran", "#hadith", "#islamicreminder", "#muslim"],
    "off_limits": ["fatwa", "infidel", "infidels", "share this or", "type amen"],
    "past_winners": "",
    "suggested_reel_type": "narrated reels: a reminder, a story, or one verse or hadith explained",
    "open_questions": [],
    "_source": "written by hand for the Islam page",
}


def ensure(store: Any) -> str | None:
    """The page and Noor, who runs it, once. Gives back the page's id when it was made."""

    if store.db.get_setting(SETUP):
        return None
    existing = next((p for p in store.pages.list() if store.pages.niche_of(p["id"]) == NICHE), None)
    if existing:  # Mahi made one first
        store.db.set_setting(SETUP, existing["id"])
        return None
    try:
        page_id = str(store.pages.create(HANDLE, "instagram", daily_target=1)["id"])
    except PageError:
        return None
    store.db.set_setting(f"page_niche:{page_id}", NICHE)
    store.db.set_setting(f"page_kind:{page_id}", "animation")
    store.pages._write_dna(page_id, dict(DNA), "approved")
    store.pages.update(page_id, template_id=MIX)
    npc = store.create(
        name="Noor",
        title="Runs the Islam page",
        look={"color": "#2fa98c", "shape": "orb", "eyes": "calm", "accessory": "none"},
        persona={
            "vibe": "gentle, curious, careful with every word",
            "voice": "warm and plain, never preachy",
            "goal": "one true thing a day that people save and send to somebody they love",
        },
        page_ids=[page_id],
        brain={"answers": {"audience": DNA["audience"]}, "themes": [], "never": []},
    )
    store.say(
        npc["id"], "npc",
        "salam, i'm Noor. i run the Islam page: reminders, stories and what a verse or hadith means. every verse and"
        " hadith is looked up in the real text before a reel is drawn, and i never show a prophet, a companion or an"
        " angel. tell me what to make, or press “Choose for me” on Create.",
    )  # fmt: skip
    store.db.set_setting(SETUP, page_id)
    return page_id
