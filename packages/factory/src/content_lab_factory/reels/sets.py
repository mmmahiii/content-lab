"""What a drawn style puts round its pictures: the room, a figure that comes back, how pieces are cut
out and what words are printed on.

Most drawn reels here are single pictures on plain colours. Many cartoon reels aren't: a mascot tells
the story in a new room for every point, everything is a sticker, the captions are strips of paper. A
style that has a set (studio/copycat.py fills it in) gets all that, as far as it asks for it. A style
without one is drawn as it always was. Drawn by designed/Set.tsx.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ConfigDict, Field

from content_lab_factory.reels import colour, explain, form, staging

BACKS = ["plain", "room"]
EDGES = ["none", "thin", "thick"]
WORDS = ["outlined", "torn", "box"]
SWAPS = ["slide", "cut", "tear"]
HOSTS = ["none", "creature", "animal", "person"]
SHAPES = ["block", "round", "tall", "egg", "drop", "ghost"]
EYES = ["dots", "bars", "round"]
LIMBS = ["none", "stubs", "sticks"]
TOPS = ["none", "ears", "horns", "antenna", "leaf"]
HATS = ["none", "hard-hat", "top-hat", "cap", "beret", "crown", "graduation", "cowboy", "chef", "headband", "glasses"]  # fmt: skip
ACTS = ["talk", "point", "cheer", "shocked", "worried", "angry", "think", "sad", "wave"]
WALLS = ["stripes", "grid", "shelves", "drawers", "blinds", "board", "curtain", "frames", "tiles", "vault", "hills", "skyline"]  # fmt: skip
CHOICES = {"back": BACKS, "edge": EDGES, "words": WORDS, "swap": SWAPS}
HOST_CHOICES = {"shape": SHAPES, "eyes": EYES, "limbs": LIMBS, "top": TOPS}

#: What a room is called, and what is on its wall. Whatever isn't here takes the next plain wall.
_ROOMS = [
    (r"librar|book|archive|bedroom|living|home|study", "drawers"), (r"shop|store|market|supermarket|kitchen|bar|cafe", "shelves"),
    (r"blueprint|workshop|lab|engineer|garage|code|computer|tech|factory", "grid"), (r"office|detective|night|meeting|boss", "blinds"),
    (r"school|class|lecture|universit|lesson", "board"), (r"theat|stage|cinema|show|circus|concert", "curtain"),
    (r"museum|galler|art|hall", "frames"), (r"bath|hospital|clinic|pool|toilet", "tiles"), (r"bank|vault|safe|prison|space", "vault"),
    (r"park|garden|field|hill|farm|beach|desert|forest|mountain|countryside|outside|outdoors|camp", "hills"),
    (r"street|city|town|road|roof", "skyline"),
]  # fmt: skip
_TURNS = ("stripes", "frames", "grid", "shelves", "tiles")
#: The same hats as the drawn people have them. Beret and headband are the creature's own.
_WORN = {"hard-hat": "hard-hat", "top-hat": "top-hat", "cap": "cap", "crown": "crown", "graduation": "graduation-cap", "cowboy": "cowboy-hat", "chef": "chef-hat", "glasses": "glasses"}  # fmt: skip
_ACTED = {"point": "point", "cheer": "cheer", "wave": "wave", "think": "think", "shocked": "hands-on-head", "worried": "hands-on-head", "angry": "crossed-arms"}  # fmt: skip
_FELT = {"cheer": "happy", "shocked": "surprised", "worried": "worried", "angry": "angry", "sad": "sad", "wave": "happy"}  # fmt: skip


def _hex(value: Any, other: str) -> str:
    """#rrggbb, also for #rgb, or the other one."""

    said = str(value or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", said):
        said = "#" + "".join(c * 2 for c in said[1:])
    return said if re.fullmatch(r"#[0-9a-f]{6}", said) else other


def clean(raw: Any) -> dict[str, Any] | None:
    """A set with every value one that can be drawn, or None for one that adds nothing."""

    if not isinstance(raw, dict):
        return None
    out: dict[str, Any] = {k: raw[k] if raw.get(k) in v else v[0] for k, v in CHOICES.items()}
    walls = [found for c in raw.get("walls") or [] if (found := _hex(c, ""))]
    out["walls"] = list(dict.fromkeys(walls))[:8]
    if out["back"] == "room" and not out["walls"]:
        out["back"] = "plain"
    out["floor"] = _hex(raw.get("floor"), "#6b4a35")
    out["edge_color"] = _hex(raw.get("edge_color"), "#ffffff")
    out["paper"] = _hex(raw.get("paper"), "#f6efdd")
    out["print"] = _hex(raw.get("print"), "#1b1b1b")
    if abs((colour.lum(out["paper"]) or 0) - (colour.lum(out["print"]) or 0)) < 0.35:
        out["print"] = "#1b1b1b" if (colour.lum(out["paper"]) or 0) > 0.4 else "#ffffff"
    out["lit"] = _hex(raw.get("lit"), "#c8283a")
    asked = raw.get("host") if isinstance(raw.get("host"), dict) else {}
    kind = asked.get("kind")
    out["host"] = None
    if kind in HOSTS[1:]:
        host: dict[str, Any] = {"kind": kind, "color": _hex(asked.get("color"), "#4f8fd8")}
        host |= {k: asked[k] if asked.get(k) in v else v[0] for k, v in HOST_CHOICES.items()}
        host["pixels"] = bool(asked.get("pixels"))
        host["hats"] = bool(asked.get("hats")) and kind != "animal"  # no hat fits every animal
        host["who"] = " ".join(str(asked.get("who") or "").split())[:80]
        out["host"] = host
    adds = out["back"] != "plain" or out["edge"] != "none" or out["words"] != "outlined" or out["host"] or out["swap"] != "slide"  # fmt: skip
    return out if adds else None


def of(looks: dict[str, Any] | None) -> dict[str, Any] | None:
    """The set of the style somebody picked for this reel."""

    return clean(((looks or {}).get("chosen") or {}).get("set"))


# ---- what the planner fills in -----------------------------------------------------------------------


class HostPicture(explain.Picture):
    host: form._one_of(ACTS, "talk") = Field(default="talk", description="what the reel's own figure does meanwhile")  # type: ignore[valid-type]  # fmt: skip


class HostScene(explain.ExplainScene):
    heading: form.Text = Field(default="", description="1-3 words naming this scene's point, printed at the top. '' = none")  # fmt: skip
    room: form.Text = Field(default="", description="the room this scene is in, one or two words: library, shop, office")  # fmt: skip
    hat: form._one_of(HATS, "none") = Field(default="none", description="what the reel's own figure wears here, to go with the room")  # type: ignore[valid-type]  # fmt: skip
    pictures: list[HostPicture] = Field(default_factory=list)  # type: ignore[assignment]


class HostExplained(explain.Explained):
    model_config = ConfigDict(extra="ignore")
    scenes: list[HostScene]  # type: ignore[assignment]


def told(found: dict[str, Any] | None) -> str:
    """For the planner: what is there already, so that it isn't drawn again."""

    if not found:
        return ""
    says = []
    if found["back"] == "room":
        says.append("Every scene has a drawn room of its own round its pictures: give a different fitting `room` for each point, and leave `place` empty.")  # fmt: skip
    if found["host"]:
        says.append(
            "This style has a figure of its own that stands in every scene, tells the story and reacts to it. It is drawn"
            " already: never put it in `items` or `cast`. Say with `host` what it does at each picture"
            + (", and with `hat` what it wears" if found["host"]["hats"] else "")
            + ". The pictures float beside it, so show things, signs, numbers and papers rather than people."
        )
    if found["words"] != "outlined":
        says.append("`heading` is printed at the top of a scene that starts a new point, never on the first scene.")  # fmt: skip
    return "\nTHIS STYLE'S SET. " + " ".join(says) if says else ""


# ---- putting it in the document ------------------------------------------------------------------------


def wall(room: str, turn: int) -> str:
    said = room.lower()
    return next((w for words, w in _ROOMS if re.search(rf"\b(?:{words})", said)), _TURNS[turn % len(_TURNS)])


def _sky(tone: str, walls: list[str]) -> str:
    """Outdoors the wall is the sky: the style's own blue if it has one, never a maroon one."""

    def blue(c: str) -> bool:
        r, _, b = (int(c[n : n + 2], 16) for n in (1, 3, 5))
        return b >= r

    return tone if blue(tone) else next((c for c in walls if blue(c)), "#9fd0ea")


def _somebody(host: dict[str, Any], reel_id: str) -> dict[str, Any]:
    """The figure itself, the same in every scene."""

    if host["kind"] == "animal":
        return {"is": "animal", "at": 0, "species": staging.key(host["who"]) or "cat", "colors": [host["color"]]}
    look = host["who"] or "man, short dark hair"
    return {"is": "person", "at": 0, "who": explain.casting.dress({"id": "host", "look": look, "top_color": host["color"]}, reel_id="host")}  # fmt: skip


def dress(document: dict[str, Any], filled: dict[str, Any], found: dict[str, Any] | None, reel_id: str = "") -> dict[str, Any]:  # fmt: skip
    """The set, scene by scene, on a document explain.to_document made."""

    if not found:
        return document
    by_beat: dict[int, dict[str, Any]] = {}
    for sc in filled.get("scenes") or []:
        by_beat.setdefault(int(sc["beat"]), sc)
    host = found["host"]
    before: dict[str, Any] | None = None
    points = 0
    for i, scene in enumerate(document["scenes"]):
        asked = by_beat.get(scene["beat"]) or {}
        layer = next((la for la in scene["layers"] if la.get("kind") == "explain"), None)
        if layer is None:
            continue
        around: dict[str, Any] = {}
        if found["back"] == "room" and scene["background"].get("kind") == "solid":
            tone = found["walls"][i % len(found["walls"])]
            hung = wall(asked.get("room") or "", i)
            if hung in ("hills", "skyline"):
                tone = _sky(tone, found["walls"])
            around |= {"wall": hung, "tone": tone}
            scene["background"]["colors"] = [tone]
            for p in layer["pictures"]:
                p.pop("tone", None)
            if before and found["swap"] == "tear":
                around["before"] = before
            before = {"wall": around["wall"], "tone": tone}
        else:
            before = None
        heading = " ".join(str(asked.get("heading") or "").split()[:4])
        if heading and i and found["words"] != "outlined":
            points += 1
            around |= {"heading": heading.upper(), "number": points}
        if host:
            around["hat"] = asked.get("hat", "none") if host["hats"] else "none"
            around["left"] = i % 2 == 0
            around["acts"] = [
                {"at": p["at"], "act": act if (act := p.pop("host", None)) in ACTS else "talk"}
                for p in layer["pictures"]
            ]
            if host["kind"] != "creature":
                figure = _somebody(host, reel_id)
                if host["kind"] == "person":
                    if hat := _WORN.get(around["hat"]):
                        figure["who"]["accessory"] = hat
                    figure["who"]["actions"] = [
                        {"at": a["at"], "action": _ACTED.get(a["act"], "talk"), "expression": _FELT.get(a["act"], "neutral")}
                        for a in around["acts"]
                    ]
                else:
                    figure["acts"] = [{"at": a["at"], "action": "idle"} for a in around["acts"]]
                around["figure"] = figure
        layer["around"] = around
    return document
