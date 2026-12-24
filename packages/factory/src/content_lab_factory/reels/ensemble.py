"""Who a page has drawn before, so they can come back looking like themselves.

Every drawn reel leaves its people, animals and living things here, with the place they were in.
The art director sees the list and may bring somebody back (``back``) when the script is about
the same somebody, such as a storyline's returning character. Nothing has to come back: a reel
about anyone else draws someone new.
"""

from __future__ import annotations

from typing import Any

from content_lab_factory.reels import staging
from content_lab_factory.reels.storyline import SEEN

_KEY = "page_cast:"
KEPT = 40  # remembered for a page
SHOWN = 10  # offered to the art director

_PERSON = (
    "age", "build", "skin", "hair", "hair_color", "top_color", "bottom_color", "shoe_color",
    "outfit", "accessory", "beard", "accent",
)  # fmt: skip
_BEAST = ("species", "color", "accent")
_THING = ("colors", "accessory", "accent", "shoe_color")
# A drawing made for this one thing: what the renderer calls it, and what the cast calls it.
_DRAWING = {"markup": "svg", "mw": "w", "mh": "h", "face_at": "face"}
# The story may put somebody in other clothes, and they are still the same somebody.
_MAY_CHANGE = ("outfit", "accessory", "top_color", "bottom_color", "says", "size")


def look_of(layer: dict[str, Any]) -> dict[str, Any]:
    """How somebody in a finished design looks, in the words of the storyboard's ``cast``."""

    if layer.get("kind") == "animal":
        return {k: layer[k] for k in _BEAST if layer.get(k)}
    if layer.get("kind") != "character":
        return {}
    if layer.get("being"):
        drawing = {mine: layer[k] for k, mine in _DRAWING.items() if layer.get(k)}
        return {"thing": layer["being"]} | {k: layer[k] for k in _THING if layer.get(k)} | drawing
    return {k: layer[k] for k in _PERSON if layer.get(k)}


def _everyone(db: Any, page_id: str) -> dict[str, dict[str, Any]]:
    found = db.get_setting(_KEY + page_id)
    return dict(found) if isinstance(found, dict) else {}


def remember(db: Any, page_id: str | None, reel_id: str, design: dict[str, Any]) -> list[str]:
    """Keep everyone in a reel's design. Returns the names they are kept under."""

    if not page_id:
        return []
    kept = {}
    for name, v in _everyone(db, page_id).items():
        # Drawn again: whoever was only in the version thrown away was never seen.
        reels = [r for r in v.get("reels") or [] if r != reel_id]
        if reels:
            kept[name] = {**v, "reels": reels}
    names = []
    met: set[str] = set()
    for scene in design.get("scenes") or []:
        for layer in scene.get("layers") or []:
            who, look = staging.key(layer.get("id")), look_of(layer)
            if not who or not look or who in met:
                continue
            met.add(who)
            name, n = who, 1
            # Another mum is another mum: she gets a name of her own.
            while name in kept and kept[name].get("look") != look:
                n += 1
                name = f"{who}-{n}"
            was = kept.pop(name, {})
            back = scene.get("background") or {}
            place = (back.get("made") or {}).get("name") or back.get("world")
            reels = [*(was.get("reels") or []), reel_id]
            kept[name] = {"look": look, "place": place, "reels": reels[-12:]}
            names.append(name)
    # The newest are last; whoever was only ever in one old reel goes first.
    while len(kept) > KEPT:
        kept.pop(next((k for k, v in kept.items() if len(v["reels"]) < 2), next(iter(kept))))
    db.set_setting(_KEY + page_id, kept)
    return names


def known(db: Any, page_id: str | None, storyline_reels: list[str] | None = None) -> dict[str, dict[str, Any]]:  # fmt: skip
    """Everyone viewers of this page have seen, the likeliest to return first."""

    if not page_id:
        return {}
    everyone = _everyone(db, page_id)
    ids = sorted({r for v in everyone.values() for r in v["reels"]})
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = db.all(f"SELECT id, status FROM reels WHERE id IN ({marks})", tuple(ids))
    seen = {r["id"] for r in rows if r["status"] in SEEN}
    ours = set(storyline_reels or [])
    out = {}
    for name, v in everyone.items():
        reels = [r for r in v["reels"] if r in seen]
        if reels:
            out[name] = {**v, "reels": reels, "returns": bool(ours & set(reels))}
    order = list(out)[::-1]  # the newest first, where nothing else decides
    order.sort(key=lambda n: (not out[n]["returns"], -len(out[n]["reels"])))
    return {n: out[n] for n in order}


def _told(name: str, v: dict[str, Any]) -> str:
    look = v["look"]
    if look.get("thing"):
        what = f"a living {str(look['thing']).replace('-', ' ')}"
    elif look.get("species"):
        what = f"a {str(look['species']).replace('-', ' ')}"
    else:
        hair = str(look.get("hair") or "")
        parts = (
            look.get("age") if look.get("age") != "adult" else None,
            f"{hair} hair" if hair and hair != "bald" else hair,
            look.get("outfit"),
            *(look.get(k) if look.get(k) != "none" else None for k in ("beard", "accessory")),
        )
        what = ", ".join(str(p) for p in parts if p)
    times = f"{len(v['reels'])} reels" if len(v["reels"]) > 1 else "1 reel"
    where = f", last in the {v['place']}" if v.get("place") else ""
    mark = "; RETURNS in this storyline" if v.get("returns") else ""
    return f"- {name}: {what} ({times}{where}{mark})"


def brief(cast: dict[str, dict[str, Any]]) -> str:
    """The list, for the art director."""

    if not cast:
        return ""
    return (
        "DRAWN ON THIS PAGE BEFORE. Anyone here can come back exactly as they were: put them in"
        ' `cast` as {"id": "mum", "back": "mum"} and leave out how they look (new clothes are'
        " fine: give `outfit`, `top_color` or `accessory`). Do it only when this script is about"
        " that same somebody. Everyone else is new, and looks nothing like these:\n"
        + "\n".join(_told(n, v) for n, v in list(cast.items())[:SHOWN])
    )


def bring_back(board: dict[str, Any], cast: dict[str, dict[str, Any]]) -> list[str]:
    """Give everyone the storyboard brings back the look they had. Returns who came back."""

    back = []
    for i, p in enumerate(board.get("cast") or []):
        name = staging.key(p.pop("back", None))
        if name not in cast:
            continue
        new = {k: p[k] for k in _MAY_CHANGE if p.get(k) is not None}
        board["cast"][i] = {**cast[name]["look"], **new, "id": p.get("id") or name}
        back.append(name)
    return back
