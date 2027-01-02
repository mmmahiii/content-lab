"""Reels drawn by a style's own parts.

A style picked from fixed choices (linelook.py) is a family likeness: whatever isn't on the list gets
lost. A good copy has a kit instead: drawing functions written for that one style after looking at the
reel (studio/kitmaker.py), for its ground, its words and every kind of picture it shows. This module fills
them for one reel: a planner says which picture is shown at which words and what is in it, and the
times come from the narrator's voice. packages/reel-templates/src/designed/kit draws them.

A mode, never a template: what is said, in which order and with which pictures is the topic's.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.reels import neon, staging, stock
from content_lab_factory.reels.explain import _said, moment
from content_lab_factory.reels.form import Text, Yes

if TYPE_CHECKING:
    from content_lab_factory.reels.neon import Fitting

FPS = 30
MOST_ITEMS = 24
NOTHING = "none"


class _Box(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Item(_Box):
    text: Text = Field(default="", description="a few words of its own, '' if the picture doesn't use it")
    value: Text = Field(default="", description="its number as it should be read: '12', '£3.40', '40%'")
    label: Text = Field(default="", description="what it is, 1 to 3 words")
    also: Text = Field(default="", description="the label in the second language, if the style has one")
    thing: Text = Field(default="", description="a plain thing everybody can draw: 'clock', 'frying pan'")
    from_words: Text = Field(default="", description="the words, copied, at which the narrator gets to it")


class Picture(_Box):
    kind: Text = Field(description="one of the PICTURES, or 'none' to clear the screen down to the words")
    from_words: Text = Field(default="", description="comes up at these words, copied from this scene. '' for its start")
    lands_words: Text = Field(default="", description="the words, copied, at which `value` is said or the point lands")
    value: Text = Field(default="", description="the big number or word of this picture")
    label: Text = Field(default="", description="what the value is, 1 to 3 words")
    note: Text = Field(default="", description="one short line under it, under 8 words, '' if nothing needs saying")
    also: Text = Field(default="", description="the label in the second language, if the style has one")
    items: list[Item] = Field(default_factory=list)


class Scene(_Box):
    beat: int = Field(description="Which script beat this scene shows (0-based)")
    marks: list[Text] = Field(default_factory=list, description="the words that carry each sentence, copied, 1 to 3 words each")
    also: list[Text] = Field(default_factory=list, description="each sentence of this beat in the second language, in order. Empty without one")
    stays: Yes = Field(default=False, description="true: the last picture goes on through this scene, and `pictures` is empty")
    pictures: list[Picture] = Field(default_factory=list)


class Direction(_Box):
    name: Text = Field(description="2-4 words for this reel's idea in pictures")
    why: Text = Field(default="", description="the picture it keeps coming back to, under 15 words")


class Planned(_Box):
    BY_TOOL: ClassVar[bool] = True
    direction: Direction
    scenes: list[Scene]


ROOMS = (4500, 3600, 2800, 2200)
COUNTED = 1.7

SYSTEM = """You plan the pictures of a short vertical video. A narrator talks, every sentence is on screen as it \
is said, and with it one picture at a time. The video is made in a style with picture kinds of its own, listed \
under PICTURES. You get the finished script (never rewrite it) and fill in a form; an engine draws exactly that.

- For each scene choose the kind that makes the sentence plain with the sound off: how much, which of two, how many, \
in what order, what belongs to what. Never one that only decorates. One picture to a scene, two when the scene turns. \
Vary the kinds: the same one twice running only if it goes on (`stays`).
- Fill only the boxes that kind reads, in the way its example does, with as many items as it takes. Leave the others empty.
- `from_words`, `lands_words` and `marks` are copied from that scene's narration, word for word. A surprise is not shown \
before it is said: give the number or answer its `lands_words`.
- Numbers are the ones the narrator says, never made up, and never rounded. What is counted out loud is shown in that number. \
A scene without a number uses a kind that needs none.
- Labels are 1 to 3 words and never repeat the sentence.
- `thing` is a plain thing everybody can draw, no feelings, actions or whole scenes. Draw the thing itself, not a sign for it.
- The opening stops people or nobody sees the rest: scene 0 has a picture from its first word, large, showing the claim itself.
- Something new happens about every two seconds: an item comes in at its own `from_words`, a number lands, a picture changes."""

PICTURES = """THE PICTURES change with the words, about every one to three seconds. A scene is one step of the
telling, usually 3 to 5 seconds, and its `action` says what is shown in it and at which words, using what this style
can show. Show what the sentence means: how much, which one of two, how many, what leads to what. A surprise isn't shown
before it is said. `setting` is always "the style's own"."""


def can_show(kit: dict[str, Any]) -> str:
    """For whoever writes the script: what there can be to see."""

    kinds = "; ".join(s["use"].rstrip(".") for s in kit["shapes"].values())
    return (
        "The pictures are drawn in a style of their own, one at a time, with every sentence on screen as it is said."
        f" It can show: {kinds}. Nothing else: no filmed footage or photographs."
    )[:1800]


#: Whatever page it is for: nobody but the saved Quran writes the Quran's Arabic.
ARABIC = (
    " The Quran's own words are the one exception: never write them, or your translation of them. Beside a sentence that tells"
    " one verse put only its number, like 61:4, and the real Arabic is put there. Beside any other sentence about Allah, the"
    " Quran, a hadith or a prophet put ''."
)


def arabic(kit: dict[str, Any]) -> bool:
    return "arab" in str(kit.get("also") or "").casefold()


def told(kit: dict[str, Any], notes: str = "") -> str:
    second = kit.get("also") or ""
    return (
        SYSTEM
        + (f"\n- This style writes a second language under the first: {second}. Fill every `also` with a correct, natural {second}"
           " translation: of each sentence in the scene's list, and of labels. Never leave it in the first language."
           + (ARABIC if arabic(kit) else "")
           if second else "\n- This style has one language: leave every `also` empty.")
        + (f"\n\nHOW THIS STYLE USES ITS PICTURES: {notes}" if notes else "")
    )  # fmt: skip


def menu(kit: dict[str, Any]) -> str:
    import json

    rows = []
    for name, s in kit["shapes"].items():
        example = {k: v for k, v in s["example"].items() if v and k not in ("from_words", "lands_words")}
        rows.append(f"- {name}: {s['use']}\n  filled in: {json.dumps(example, ensure_ascii=False)}")
    return "PICTURES of this style (the examples are from another subject; never copy what they say):\n" + "\n".join(rows)


def names(filled: dict[str, Any]) -> list[str]:
    return [it["thing"] for sc in filled.get("scenes") or [] for p in sc.get("pictures") or [] for it in p.get("items") or [] if it.get("thing")]  # fmt: skip


# ---- when things happen ---------------------------------------------------------------------------

_END = re.compile(r"[.!?…]['\"”’)]*$")
_PAUSE = re.compile(r"[,;:–—]$")


def sentences(timed: list[tuple[str, float]], most: int) -> list[list[int]]:
    """Which words are on screen together: a sentence, or the parts of a long one."""

    whole: list[list[int]] = [[]]
    for i, (w, _) in enumerate(timed):
        whole[-1].append(i)
        if _END.search(w) and i < len(timed) - 1:
            whole.append([])
    out: list[list[int]] = []
    for s in whole:
        while len(s) > most:
            middle = len(s) / 2 if len(s) <= 2 * most else most * 0.8
            # After a comma, or before a word a new part starts with, near the middle.
            cuts = [n for n in range(2, len(s) - 1) if n <= most and (_PAUSE.search(timed[s[n - 1]][0]) or timed[s[n]][0].lower() in neon._BREAKS)]  # fmt: skip
            n = min(cuts, key=lambda c: abs(c - middle)) if cuts else round(middle)
            out.append(s[:n])
            s = s[n:]
        if s:
            out.append(s)
    return out


def _number(text: str) -> float | None:
    found = re.search(r"-?\d[\d,]*(?:\.\d+)?", text)
    return float(found[0].replace(",", "")) if found else None


def _keys(timed: list[tuple[str, float]], marks: list[str]) -> set[int]:
    out: set[int] = set()
    heard = [(q[0] if (q := _said(w)) else "") for w, _ in timed]
    for m in marks:
        want = _said(m)[:4]
        for i in range(len(heard) - len(want) + 1):
            if want and heard[i : i + len(want)] == want:
                out |= set(range(i, i + len(want)))
                break
    return out


def _art(thing: str, icons: dict[str, dict[str, Any]], drawn: bool, fitting: Fitting | None, art: dict[str, str]) -> dict[str, Any]:  # fmt: skip
    """What an item's thing is drawn with: a line icon, and where the style has solid drawings a ready one."""

    out: dict[str, Any] = {}
    key = staging.key(thing)
    if icon := icons.get(key):
        out["icon"] = {"d": icon["d"]}
    if drawn and (not fitting or fitting(key) == key) and (ready := stock.drawing(thing)):
        # An image of its own needs a size and a namespace to load.
        svg = re.sub(r"^<svg", f"<svg xmlns='http://www.w3.org/2000/svg' width='{float(ready['w']) * 4:.0f}' height='{float(ready['h']) * 4:.0f}'", ready["markup"], count=1)  # fmt: skip
        art[key] = svg
        out["art"] = key
    return out


def _filled(pic: dict[str, Any], at: float, until: float, timed: list[tuple[str, float]], index: int, things: Any) -> dict[str, Any]:  # fmt: skip
    """One picture's boxes as its drawing function gets them, with times counted from when it comes up."""

    length = max(0.3, until - at)

    def when(words: str, usual: float) -> float:
        found = moment(words, timed) if words else None
        return round(min(max(0.0, (found[0] if found else at + usual) - at), max(0.0, length - 0.4)), 2)

    items, last = [], 0.0
    given = (pic.get("items") or [])[:MOST_ITEMS]
    for n, it in enumerate(given):
        own = it.get("from_words") or ""
        start = when(own, last + (0.3 if n else 0.1)) if own else min(last + (0.3 if n else 0.1), max(0.0, length - 0.5))
        last = max(last, start) if n else start
        items.append({
            "text": it.get("text", ""), "value": it.get("value", ""), "num": _number(it.get("value", "")),
            "label": it.get("label", ""), "also": it.get("also", ""), "at": round(start, 2),
            **(things(it["thing"]) if it.get("thing") else {}),
        })  # fmt: skip
    value = pic.get("value", "")
    lands = pic.get("lands_words") or value
    return {
        "value": value, "num": _number(value), "label": pic.get("label", ""), "note": pic.get("note", ""), "also": pic.get("also", ""),
        "items": items, "hit": when(lands, min(1.2, length * 0.45)), "seconds": round(length, 2), "index": index, "seed": index + 1,
    }  # fmt: skip


def runtime(kit: dict[str, Any]) -> dict[str, Any]:
    return {"parts": kit["parts"], "shapes": {n: s["code"] for n, s in kit["shapes"].items()}, "fonts": kit["fonts"]}


def to_document(filled: dict[str, Any], scenes: list[dict[str, Any]], kit: dict[str, Any], icons: dict[str, dict[str, Any]], fitting: Fitting | None = None) -> dict[str, Any]:  # fmt: skip
    """The form as what is shown and said when, in seconds of the whole reel."""

    by_beat = {sc["beat"]: sc for sc in reversed(filled.get("scenes") or [])}
    most = 7 if kit.get("speech") == "phrase" else 15
    drawn = kit.get("things") == "drawn"
    art: dict[str, str] = {}
    shows: list[dict[str, Any]] = []
    says: list[dict[str, Any]] = []
    out, start = [], 0.0
    spoken: list[tuple[dict[str, Any], float, float, list[tuple[str, float]]]] = []
    for i, spec in enumerate(scenes):
        sc = by_beat.get(i) or {}
        timed = list(spec.get("timed") or []) or [(w, 0.15 + n * 0.32) for n, w in enumerate(" ".join(spec.get("lines") or []).split())]
        length = max(1, round(float(spec["seconds"]) * FPS)) / FPS
        keys = _keys(timed, [str(m) for m in sc.get("marks") or []])
        texts = [str(a) for a in sc.get("also") or []] if kit.get("also") else []
        pages, sentence = [], 0
        for part in sentences(timed, most):
            words = [{"t": timed[n][0], "at": round(start + max(0.0, timed[n][1] - 0.06), 2), "key": n in keys} for n in part]
            says.append({"words": words, "also": texts[sentence] if sentence < len(texts) else "", "at": words[0]["at"]})
            pages.append({"at": round(words[0]["at"] - start, 2), "lines": [{"words": [{"t": w["t"], "at": round(w["at"] - start, 2), "look": "big" if w["key"] else "plain"} for w in words]}]})  # fmt: skip
            sentence += bool(_END.search(timed[part[-1]][0]))
        for p, after in zip(pages, [*pages[1:], None], strict=False):
            p["out"] = after["at"] if after else round(length, 2)
        for n, pic in enumerate(sc.get("pictures") or []):
            if not (pic.get("kind") == NOTHING or pic.get("kind") in kit["shapes"]):
                continue
            found = moment(pic.get("from_words") or "", timed) if pic.get("from_words") else None
            # A picture is there a moment before the words it belongs to.
            at = start + (max(0.0, found[0] - 0.15) if found else 0.0 if not n else min(length * n / len(sc["pictures"]), length))
            spoken.append((pic, at if spoken else 0.0, start, timed))
        out.append({"beat": i, "seconds": float(spec["seconds"]), "pages": pages})
        start += length
    total = start
    # In order, none so short that nobody sees it.
    spoken.sort(key=lambda s: s[1])
    kept: list[tuple[dict[str, Any], float, float, list[tuple[str, float]]]] = []
    for s in spoken:
        if kept and s[1] - kept[-1][1] < 1.0:
            kept[-1] = (s[0], kept[-1][1], s[2], s[3])
        else:
            kept.append(s)
    for n, (pic, at, since, timed) in enumerate(kept):
        until = kept[n + 1][1] if n + 1 < len(kept) else total + 0.1
        if pic["kind"] == NOTHING:
            continue
        whole = [(w, t + since) for w, t in timed]
        d = _filled(pic, at, until, whole, n, lambda thing: _art(thing, icons, drawn, fitting, art))
        shows.append({"at": round(at, 2), "until": round(until, 2), "kind": pic["kind"], "d": d})
    for n, s in enumerate(says):
        until = says[n + 1]["at"] if n + 1 < len(says) else total + 0.1
        s |= {"seconds": round(max(0.1, until - s["at"]), 2), "first": n == 0, "last": n == len(says) - 1}
    done, start = [], 0.0
    for sc in out:
        length = max(1, round(sc["seconds"] * FPS)) / FPS
        figures = [
            {"kind": "kit", "at": round(max(0.0, s["at"] - start), 2), "text": s["d"]["value"], "label": s["d"]["label"], "title": s["d"]["note"],
             "items": [{"at": it["at"], "text": it["text"] or it["value"], "label": it["label"]} for it in s["d"]["items"]]}
            for s in shows if start - 0.01 <= s["at"] < start + length - 0.01
        ]  # fmt: skip
        done.append({"beat": sc["beat"], "seconds": sc["seconds"], "layers": [{"kind": "neon", "index": sc["beat"], "pages": sc["pages"], "figures": figures}]})  # fmt: skip
        start += length
    asked = filled.get("direction") or {"name": "In the style's own pictures", "why": ""}
    return {"neon": True, "direction": dict(asked), "scenes": done, "kit": runtime(kit) | {"shows": shows, "says": says, "art": art}, "colours": kit["colours"]}  # fmt: skip


def police(document: dict[str, Any], scenes: list[dict[str, Any]]) -> dict[str, Any]:
    """The finished design, for the drawing and for whoever checks it."""

    made = neon.police(document, scenes)
    colours = list(document["colours"])
    made["direction"] |= {"palette": (colours * 6)[:6], "kit": document["kit"]}
    for sc in made["scenes"]:
        sc["background"] = {"kind": "gradient", "colors": made["direction"]["palette"][:2]}
    return made
