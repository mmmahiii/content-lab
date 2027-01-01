"""Styles copied from a reel somebody uploaded, as the reel line uses them.

studio/copycat.py studies the reel once and writes the style down. From then on it is a choice like
any other: how the reel is told and drawn, whose kind of voice, how fast, what is heard and when.
Only the style is kept. What the uploaded reel said, its footage, its music and its narrator's own
voice are not.
"""

from __future__ import annotations

import json
from typing import Any

from content_lab_factory.reels import kits, linelook, neon

_KEY = "copied_style:"
STUDYING, READY, FAILED = "studying", "ready", "failed"
CANNOT = "cannot"  # a kind of reel nothing in the app can make: nothing to pick

#: Voices a style can have: who they are, and the feel Google gives them. pick_voice() has a list of
#: its own, because a page's narrator follows from its order.
VOICES: dict[str, tuple[str, str]] = {
    "Puck": ("male", "upbeat"), "Achird": ("male", "friendly"), "Zubenelgenubi": ("male", "casual"), "Sadachbia": ("male", "lively"),
    "Charon": ("male", "informative"), "Algieba": ("male", "smooth"), "Iapetus": ("male", "clear"), "Fenrir": ("male", "excitable"),
    "Algenib": ("male", "gravelly, deep"), "Enceladus": ("male", "breathy, soft"), "Orus": ("male", "firm"), "Sadaltager": ("male", "knowledgeable"),
    "Sulafat": ("female", "warm"), "Kore": ("female", "firm"), "Aoede": ("female", "breezy"), "Laomedeia": ("female", "upbeat"),
    "Gacrux": ("female", "mature"), "Leda": ("female", "youthful"), "Despina": ("female", "smooth"), "Vindemiatrix": ("female", "gentle"), "Zephyr": ("female", "bright"),
}  # fmt: skip

#: Short sounds a style may use, all in the app already. Nothing airy: no whoosh, wind or swish (Mahi, 29 Dec).
SOUNDS = ["pop", "tap", "press", "thud", "boom", "knock", "clap", "ding", "coin", "marker", "chalk", "paper", "slide", "set down", "zap", "glass"]  # fmt: skip
MOMENTS = ("word", "drawing", "point", "cross", "stamp")
SLOWEST, FASTEST = 2.3, 3.8


def every(db: Any) -> list[dict[str, Any]]:
    rows = db.all("SELECT value FROM settings WHERE key LIKE ? ORDER BY key", (f"{_KEY}%",))
    found = [json.loads(r["value"]) if isinstance(r["value"], str) else r["value"] for r in rows]
    return sorted((s for s in found if isinstance(s, dict)), key=lambda s: s.get("created", ""), reverse=True)  # fmt: skip


def get(db: Any, ident: str | None) -> dict[str, Any] | None:
    value = db.get_setting(_KEY + ident) if ident else None
    return value if isinstance(value, dict) else None


def keep(db: Any, style: dict[str, Any]) -> dict[str, Any]:
    db.set_setting(_KEY + style["id"], style)
    return style


def remove(db: Any, ident: str) -> None:
    db.execute("DELETE FROM settings WHERE key = ?", (_KEY + ident,))


def of_reel(db: Any, reel_id: str) -> dict[str, Any] | None:
    """The copied style this reel is made in. One that was deleted since leaves the reel as it would
    be without."""

    found = get(db, (db.get_setting(f"reel_brief:{reel_id}") or {}).get("reel_style"))
    return found if found and found.get("status") == READY else None


def of_template(db: Any, template_id: str | None) -> dict[str, Any] | None:
    """The copied style a text template was made for."""

    return next((s for s in every(db) if template_id and s.get("template_id") == template_id), None)


def for_brief(style: dict[str, Any]) -> dict[str, Any]:
    """What a new reel's brief says when this style is picked."""

    out = {"reel_style": style["id"]}
    if style["made"] not in ("text", "pictures"):
        out["telling"] = style["made"]
    if style["made"] in ("informative", "acted"):
        out |= {k: v for k, v in (("style", style.get("drawn_as")), ("quality", style.get("quality"))) if v}
    if style.get("kit"):
        out["can_show"] = kits.can_show(style["kit"])
    if manner := str(style.get("manner") or "").strip():
        out["manner"] = manner
    return out


def manner_line(brief: dict[str, Any]) -> list[str]:
    """How the narrator of this style talks, for the writer. A way of talking, never a structure."""

    if not brief.get("manner"):
        return []
    line = (
        "HOW THIS STYLE TALKS (picked for this reel; it says how to talk, not what to say or in what order,"
        f" and nothing in it is text to use): {brief['manner']}"
    )
    return [line]


# ---- what each step of making a reel asks ---------------------------------------------------------


def drawing(style: dict[str, Any] | None) -> dict[str, Any]:
    """For the planner of glowing lines."""

    if not style or style["made"] != "neon":
        return {}
    return {
        "line_look": linelook.clean(style.get("look")), "line_notes": str(style.get("pictures") or ""),
        **({"line_kit": style["kit"]} if style.get("kit") else {}),
    }  # fmt: skip


def voice(style: dict[str, Any] | None) -> dict[str, Any]:
    """The narrator: name ('' = the page's own), how it talks, and how fast in words a second."""

    v = (style or {}).get("voice") or {}
    pace = v.get("pace")
    return {
        "name": v["name"] if v.get("name") in VOICES else "",
        "talks": str(v.get("talks") or ""),
        "pace": min(FASTEST, max(SLOWEST, float(pace))) if pace else None,
    }


def heard_at(style: dict[str, Any] | None) -> dict[str, str] | None:
    """Which short sound lands on what. None: the usual ones."""

    if not style:
        return None
    effects = style.get("effects") or {}
    much = effects.get("much")
    if much == "none":
        return {}
    given = {m: s for m, s in (effects.get("at") or {}).items() if m in MOMENTS and s in SOUNDS}
    if much == "many":
        given = {"word": "tap", "drawing": "pop", **given}
    return {**{k: v for k, v in neon.HEARD.items() if v}, **given}


def music(style: dict[str, Any] | None) -> dict[str, Any] | None:
    """None: nothing was said about music. want: none | under | leads."""

    return (style or {}).get("music") or None
