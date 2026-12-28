"""The background sound of a drawn scene: what you would really hear there, in the reel's look.

Three things decide it, in this order:

* what the script says is happening ("rain on the window", "the crowd roars");
* where the drawn scene is and what time it is there (a park has birds by day and crickets
  at night; an office by day has a street somewhere outside, at night a clock);
* the reel's visual style, which decides how it is heard: far off and muffled in a noir reel,
  soft and round in a painted one, stepped back behind punchy effects in a comic.

A scene with nothing to hear gets nothing. Everything here is a real-world sound, never music.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from content_lab_factory.reels import staging

# Places with walls: what is outside is heard through them.
INDOORS = {
    "kitchen", "bedroom", "office", "cafe", "classroom", "gym", "stage", "living-room", "boardroom",
    "restaurant", "bathroom", "hallway", "supermarket", "shop", "library", "hospital", "studio",
    "room", "workshop", "garage", "bus", "car", "moving-car", "car-open-door", "plane", "airport", "club",
}  # fmt: skip

# The air of each drawn world, and how far under the scene's sounds it sits.
WORLD_AIR: dict[str, tuple[str, float]] = {
    "cafe": ("crowd", -10.0),
    "stage": ("crowd", -14.0),
    "classroom": ("crowd", -16.0),
    "gym": ("crowd", -15.0),
    "restaurant": ("crowd", -11.0),
    "supermarket": ("crowd", -16.0),
    "airport": ("crowd", -13.0),
    "market": ("crowd", -10.0),
    "club": ("crowd", -11.0),
    "shop": ("city", -15.0),
    "bus": ("city", -11.0),
    "car": ("city", -13.0),
    "moving-car": ("city", -13.0),
    "car-open-door": ("city", -11.0),
    "plane": ("wind", -13.0),
    "alley": ("city", -14.0),
    "rooftop": ("city", -14.0),
    "doorstep": ("birds", -12.0),
    "garden": ("birds", -9.0),
    "farm": ("birds", -10.0),
    "field": ("birds", -11.0),
    "playground": ("birds", -11.0),
    "outdoors": ("birds", -12.0),
    "camp": ("night", -10.0),
    "mountain": ("wind", -11.0),
    "snow": ("wind", -11.0),
    "park": ("birds", -9.0),
    "forest": ("birds", -9.0),
    "street": ("city", -9.0),
    "city": ("city", -11.0),
    "road": ("city", -13.0),
    "beach": ("waves", -8.0),
    "waves": ("waves", -9.0),
    "underwater": ("waves", -15.0),
    "rain-window": ("rain", -8.0),
    "fire": ("fire", -8.0),
    "mountains": ("wind", -11.0),
    "desert": ("wind", -10.0),
    "snowfield": ("wind", -10.0),
    "clouds": ("wind", -13.0),
}
# Rooms with no sound of their own: what reaches them at each hour. No hour given means the
# script gave no reason to hear anything, except in an office, where a street is a fair guess.
_ROOM_AIR: dict[str, dict[str, tuple[str, float]]] = {
    "kitchen": {"dawn": ("birds", -13.0), "day": ("birds", -15.0), "night": ("night", -17.0)},
    "bedroom": {"dawn": ("birds", -13.0), "day": ("birds", -15.0), "night": ("clock", -16.0)},
    "office": {
        "dawn": ("birds", -14.0),
        "day": ("city", -13.0),
        "dusk": ("city", -13.0),
        "night": ("clock", -16.0),
        "": ("city", -14.0),
    },
}
_ROOM_AIR["living-room"] = _ROOM_AIR["room"] = _ROOM_AIR["hallway"] = {
    "dawn": ("birds", -14.0),
    "day": ("birds", -16.0),
    "night": ("clock", -16.0),
}
_ROOM_AIR["library"] = {"": ("clock", -16.0), "day": ("clock", -16.0), "night": ("clock", -15.0)}
# Weather and creatures drawn over the scene. Embers and sparkles are decoration, not a fire.
_DRAWN_AIR: dict[str, tuple[str, float]] = {
    "rain": ("rain", -9.0),
    "snow": ("wind", -14.0),
    "fireflies": ("night", -12.0),
}
# Sounds the script names outright. Kept narrow: "waves hello" is not the sea.
_NAMED: list[tuple[str, str, float]] = [
    ("rain", r"rain|raining|rainy|rainfall|raindrops|downpour|thunderstorm|storm", -9.0),
    ("fire", r"fireplace|campfire|bonfire|log fire|crackling fire", -10.0),
    ("waves", r"ocean waves|crashing waves|waves crash\w*|seashore|shoreline", -9.0),
    ("crowd", r"crowd|audience|cheering fans|busy restaurant|packed room", -12.0),
    ("wind", r"windy|strong wind|howling wind|wind blows|gusts?", -11.0),
    ("night", r"crickets", -12.0),
    ("birds", r"birdsong|birds (?:sing|chirp|tweet)\w*", -10.0),
    ("city", r"traffic|busy street|honking", -11.0),
    ("clock", r"ticking|clock ticks", -14.0),
]
_NOBODY = re.compile(r"\b(?:alone|empty|deserted|nobody|no one|abandoned|closed)\b")

# How each kind of look is heard. ``air``/``hits``: dB on the background and on the edit's own
# sounds; ``*_top``: the highest frequencies let through (0 = all); ``fade``: how slowly the
# background comes and goes.
LOOK_SOUND: dict[str, dict[str, float]] = {
    "natural": {"air": 0.0, "hits": 0.0, "air_top": 0, "hits_top": 0, "fade": 0.4},
    "warm": {"air": 0.0, "hits": -1.5, "air_top": 5000, "hits_top": 6000, "fade": 0.7},
    "hushed": {"air": -2.0, "hits": -4.0, "air_top": 1800, "hits_top": 3500, "fade": 0.9},
    "punchy": {"air": -4.0, "hits": 1.5, "air_top": 0, "hits_top": 0, "fade": 0.15},
    "sparse": {"air": -80.0, "hits": -3.0, "air_top": 0, "hits_top": 0, "fade": 0.4},
}
HEARD_AS = {
    "natural": "heard as it is",
    "warm": "soft and rounded",
    "hushed": "far off and muffled",
    "punchy": "stepped back so the effects snap",
    "sparse": "left out, this look is nearly silent",
}
_PAPER = {"halftone", "riso", "paper"}
# Birds and crickets are all treble: muffled as hard as traffic they would simply vanish.
_TREBLE = {"birds", "night", "clock", "rain", "fire"}


@dataclass(frozen=True)
class Air:
    word: str
    gain_db: float
    top_hz: float = 0.0  # highest frequency let through; 0 = all


def look_of(style: dict[str, Any] | None) -> dict[str, float]:
    return LOOK_SOUND[str((style or {}).get("sound") or "natural")]


def papery(style: dict[str, Any] | None) -> bool:
    """Printed and cut-paper looks change scene like a page, not with a whoosh."""

    return (style or {}).get("fill") in _PAPER


def _named(story: str) -> tuple[str, float] | None:
    low = story.lower()
    found = []
    for word, pattern, gain in _NAMED:
        m = re.search(rf"\b(?:{pattern})\b", low)
        if m and not staging.denied(low[: m.start()]):
            found.append((m.start(), word, gain))
    return min(found)[1:] if found else None


def _made_air(made: dict[str, Any], hour: str) -> tuple[str, float] | None:
    """What a place nobody drew beforehand sounds like, from what it is made of."""

    far, ground = made.get("beyond") or [], made.get("ground")
    if "crowd" in far:
        return ("crowd", -11.0)
    if "sea" in far or ground in ("water", "deck"):
        return ("waves", -14.0 if made.get("indoor") else -10.0)
    if made.get("indoor"):
        return ("clock", -17.0) if hour == "night" else None
    if ground in ("sand", "snow", "ice", "rock", "cloud") or {"mountains", "cliffs", "dunes"} & set(far):  # fmt: skip
        return ("wind", -12.0)
    if ground in ("road", "concrete") or "city" in far:
        return ("city", -11.0)
    return ("night", -12.0) if hour in ("dusk", "night") else ("birds", -11.0)


def scene_air(
    scene: dict[str, Any],
    *,
    story: str = "",
    style: dict[str, Any] | None = None,
    heard: list[str] | None = None,
) -> Air | None:
    """The one background sound for a scene, or None when silence is truer.

    ``story``: the script's action and setting for it. ``heard``: background sounds picked for
    this beat before it was drawn, used only where the drawing itself settles nothing."""

    bg = scene.get("background") or {}
    world = str(bg.get("world") or "") if bg.get("kind") == "world" else ""
    hour = str(bg.get("time") or staging.time_of_day(story) or "")
    made = bg.get("made") or {}
    inside = world in INDOORS or bool(made.get("indoor"))
    hushed = (style or {}).get("sound") == "hushed"
    outside_source = True  # does the sound come from beyond the walls?

    pick = _named(story)
    if pick:
        outside_source = pick[0] not in ("fire", "crowd", "clock")
    if pick is None:
        for atm in scene.get("atmosphere") or []:
            kind = str(atm.get("kind") or "")
            # Snow or fireflies inside a room are decoration.
            if kind in _DRAWN_AIR and (kind == "rain" or not inside):
                pick = _DRAWN_AIR[kind]
                break
    if pick is None and made:
        pick = _made_air(made, hour)
        outside_source = bool(pick) and pick[0] not in ("crowd", "clock")
    elif pick is None and world in _ROOM_AIR:
        pick = _ROOM_AIR[world].get(hour)
        if pick and pick[0] == "clock":
            outside_source = False
            if hushed:  # a noir night is the city beyond the window
                pick, outside_source = ("city", -13.0), True
    elif pick is None and world in WORLD_AIR:
        pick = WORLD_AIR[world]
        outside_source = pick[0] != "crowd"
        if pick[0] == "birds" and hour in ("dusk", "night"):
            pick = ("night", pick[1] - 2)
        elif pick[0] == "city" and hour in ("dawn", "night"):
            pick = ("city", pick[1] - 3)  # the streets are emptier
        elif pick[0] == "crowd" and _NOBODY.search(story.lower()):
            pick = None
    elif pick is None and not world and heard:
        pick = (heard[0], -13.0)
    if pick is None:
        return None

    word, gain = pick
    look = look_of(style)
    gain += look["air"]
    if gain < -60:
        return None
    tops = [look["air_top"]] if look["air_top"] else []
    if inside and outside_source:
        tops.append(3000 if word in _TREBLE else 900)
    top = min(tops) if tops else 0.0
    if top and word in _TREBLE:
        top = max(top, 3000.0)
    return Air(word, gain, top)
