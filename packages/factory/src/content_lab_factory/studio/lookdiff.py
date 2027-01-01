"""What a look is made of, in numbers: glow, colours, how thick, how big, how fine, how words come in.

The AI that writes and corrects a style's parts judges from small pictures, and there a weak glow or a line
that is too thin is easy to miss. This measures both, free, and says in words what differs. It knows nothing
about any style: only what the original has and ours hasn't. Lengths are on the 1080 by 1920 canvas.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

W, H = 540, 960
UP = 1080 / W
#: How far from the ground something must be to be a bright part of the picture, or a faint one.
STRONG, FAINT = 105, 14
#: More of the screen than this away from the ground: a painted scene, not things on a plain ground.
FULL = 0.2


def _blur(a: np.ndarray, r: float) -> np.ndarray:
    return np.asarray(Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)


def _grown(mask: np.ndarray, by: int) -> np.ndarray:
    img = Image.fromarray(mask.astype(np.uint8) * 255)
    for _ in range(by):
        img = img.filter(ImageFilter.MaxFilter(3))
    return np.asarray(img) > 0


def _hex(c: np.ndarray) -> str:
    return "#" + "".join(f"{int(max(0, min(255, round(float(v))))):02x}" for v in c)


def facts(img: Image.Image, without: tuple[float, float] | None = None) -> dict[str, Any]:
    """One finished moment. `without`: a band of rows (parts of the height) to leave out, where the words are."""

    a = np.asarray(img.convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32)
    # The ground can run from one colour into another, but not from side to side of a thing.
    rows = np.median(a, axis=1)
    k = 61
    padded = np.pad(rows, ((k // 2, k // 2), (0, 0)), mode="edge")
    ground = np.stack([np.median(padded[i : i + k], axis=0) for i in range(H)])[:, None, :]
    off = np.abs(a - ground).max(axis=2)
    inside = np.ones((H, W), bool)
    inside[: int(H * 0.04)] = inside[int(H * 0.96) :] = False
    if without:
        inside[max(0, int(without[0] * H)) : int(without[1] * H)] = False
    strong = (off > STRONG) & inside
    out: dict[str, Any] = {"ground": _hex(np.median(rows, axis=0)), "bright": round(float(strong.mean() * 100), 2)}
    near = _grown(strong, 3)
    # A scene painted from edge to edge has no ground to measure glow or lines against.
    filled = float((off > 24).mean())
    out["filled"] = round(filled, 2)
    if filled > FULL:
        small = np.asarray(img.convert("HSV").resize((108, 192)), dtype=np.float32)
        out |= {"mean": _hex(a.mean(axis=(0, 1))), "rich": round(float(small[:, :, 1].mean())), "edges": round(float((np.abs(a - _blur(a, 2.0)).max(axis=2) > 12).mean() * 100), 1)}  # fmt: skip
        return out | {"fine": 0.0}
    if strong.sum() > 40:
        core = a[strong]
        out["bright_colour"] = _hex(np.median(core, axis=0))
        rim = strong & ~(np.asarray(Image.fromarray(strong.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(3))) > 0)
        out["thick"] = round(float(2 * strong.sum() / max(1, rim.sum())) * UP, 1)
        ys, xs = np.nonzero(strong)
        x0, x1, y0, y1 = (float(np.percentile(v, p)) for v, p in ((xs, 2), (xs, 98), (ys, 2), (ys, 98)))
        out["box"] = [round(x0 / W, 3), round(y0 / H, 3), round(x1 / W, 3), round(y1 / H, 3)]
        # Light around the bright parts: how much is left 8 to 16 and 24 to 44 away from them.
        # At half the size, which is plenty for something soft.
        small, dim, where = strong[::2, ::2] | strong[1::2, 1::2], off[::2, ::2], inside[::2, ::2]
        grown = [_grown(small, 2)]
        for by in (2, 2, 5):
            grown.append(_grown(grown[-1], by))
        rings = [(grown[1] & ~grown[0]) & where, (grown[3] & ~grown[2]) & where]
        out["glow"] = [round(float(dim[r].mean()), 1) if r.any() else 0.0 for r in rings]
        ring = rings[0] & (dim > 10)
        if ring.sum() > 20:
            out["glow_colour"] = _hex(np.median(a[::2, ::2][ring], axis=0))
    # What is fine and faint: threads, grain, hairlines. Not the soft light, which has no edges.
    soft = _blur(np.clip(off, 0, 255), 2.2)
    fine = (np.abs(off - soft) > 3.5) & (off > FAINT * 0.5) & ~near & inside
    out["fine"] = round(float(fine.mean() * 100), 2)
    if fine.sum() > 600:
        top = fine & (off >= np.percentile(off[fine], 60))
        out["fine_colour"] = _hex(np.median(a[top], axis=0))
        out["fine_strength"] = round(float(off[top].mean()), 1)
        ys, xs = np.nonzero(fine)
        out["fine_box"] = [round(float(np.percentile(v, p)) / s, 3) for v, p, s in ((xs, 4, W), (ys, 4, H), (xs, 96, W), (ys, 96, H))]
    return out


def _warm(c: str) -> float:
    return int(c[1:3], 16) - int(c[5:7], 16)


def _apart(a: str, b: str) -> float:
    return max(abs(int(a[i : i + 2], 16) - int(b[i : i + 2], 16)) for i in (1, 3, 5))


def _size(b: list[float]) -> tuple[int, int]:
    return round((b[2] - b[0]) * 1080), round((b[3] - b[1]) * 1920)


def differences(theirs: dict[str, Any], ours: dict[str, Any]) -> list[tuple[float, str]]:
    """What somebody would see, each with how much it weighs. Nothing where the two are alike."""

    out: list[tuple[float, str]] = []

    def more(key: float, other: float, least: float) -> float:
        """How many times more one has than the other, 0 when both have next to nothing."""
        return 0.0 if max(key, other) < least else (key + least * 0.2) / (other + least * 0.2)

    if ("mean" in theirs) != ("mean" in ours):
        if abs(theirs["filled"] - ours["filled"]) < 0.12:
            return []  # both on the edge between the two: nothing can be compared
        return [(2.0, "the scene fills the whole screen there, and here things stand on a plain ground" if "mean" in theirs else "things stand on a plain ground there, and here the scene fills the whole screen")]  # fmt: skip
    if "mean" in theirs:
        if _apart(theirs["mean"], ours["mean"]) > 30:
            out.append((1.0, f"all colours together average {theirs['mean']} there and {ours['mean']} here"))
        if abs(theirs["rich"] - ours["rich"]) > 30:
            out.append((1.0, f"colours are {'stronger' if theirs['rich'] > ours['rich'] else 'paler'} there: saturation {theirs['rich']} of 255, {ours['rich']} here"))  # fmt: skip
        r = more(theirs["edges"], ours["edges"], 4.0)
        if r and not 0.66 < r < 1.5:
            out.append((abs(np.log2(r)), f"edges and texture cover {theirs['edges']}% of the screen there and {ours['edges']}% here"))  # fmt: skip
        return sorted(((round(float(w), 2), what) for w, what in out), reverse=True)
    if _apart(theirs["ground"], ours["ground"]) > 14:
        out.append((1.0, f"the ground is {theirs['ground']} there and {ours['ground']} here"))
    if "glow" in theirs and "glow" in ours:
        r = more(theirs["glow"][0], ours["glow"][0], 9)
        wide = more(theirs["glow"][1], ours["glow"][1], 7)
        if r and not 0.72 < r < 1.38:
            out.append((abs(np.log2(r)) * 1.3, f"light around the bright parts: strength {theirs['glow'][0]} close by and {theirs['glow'][1]} further out there, {ours['glow'][0]} and {ours['glow'][1]} here, so ours needs {'more' if r > 1 else 'less'} glow"))  # fmt: skip
        elif wide and not 0.6 < wide < 1.7:
            out.append((abs(np.log2(wide)), f"the glow reaches {'further' if wide > 1 else 'less far'} there: strength {theirs['glow'][1]} at some distance, {ours['glow'][1]} here"))  # fmt: skip
        if theirs.get("glow_colour") and ours.get("glow_colour") and abs(_warm(theirs["glow_colour"]) - _warm(ours["glow_colour"])) > 28:
            out.append((0.8, f"the glow is {theirs['glow_colour']} there and {ours['glow_colour']} here"))
    if "thick" in theirs and "thick" in ours:
        r = theirs["thick"] / max(0.5, ours["thick"])
        if not 0.72 < r < 1.38:
            out.append((abs(np.log2(r)) * 1.2, f"bright lines and letters are about {theirs['thick']} px thick there and {ours['thick']} px here"))  # fmt: skip
        if _apart(theirs["bright_colour"], ours["bright_colour"]) > 38:
            out.append((0.7, f"the bright parts are {theirs['bright_colour']} there and {ours['bright_colour']} here"))
        (w, h), (v, g) = _size(theirs["box"]), _size(ours["box"])
        if not 0.78 < (w * h + 1) / (v * g + 1) < 1.28:
            out.append((abs(np.log2((w * h + 1) / (v * g + 1))) * 0.9, f"the bright part of the picture measures {w} by {h} px there and {v} by {g} px here"))  # fmt: skip
        middle = (theirs["box"][1] + theirs["box"][3]) / 2 - (ours["box"][1] + ours["box"][3]) / 2
        if abs(middle) > 0.045:
            out.append((abs(middle) * 9, f"it sits {round(abs(middle) * 1920)} px {'higher' if middle < 0 else 'lower'} there"))  # fmt: skip
    elif ("thick" in theirs) != ("thick" in ours):
        out.append((2.0, "there are bright parts there and none here" if "thick" in theirs else "there are bright parts here and none there"))  # fmt: skip
    r = more(theirs["fine"], ours["fine"], 2.0)
    if r and not 0.66 < r < 1.5:
        out.append((abs(np.log2(r)), f"fine detail (threads, hairlines, grain) covers {theirs['fine']}% there and {ours['fine']}% here"))  # fmt: skip
    if "fine_colour" in theirs and "fine_colour" in ours:
        r = theirs["fine_strength"] / max(1.0, ours["fine_strength"])
        if not 0.72 < r < 1.38:
            out.append((abs(np.log2(r)) * 1.3, f"its fine detail stands out from the ground by {theirs['fine_strength']} there and {ours['fine_strength']} here, so ours is too {'faint' if r > 1 else 'bright'}"))  # fmt: skip
        if abs(_warm(theirs["fine_colour"]) - _warm(ours["fine_colour"])) > 16:
            out.append((1.1, f"that fine detail is {theirs['fine_colour']} there and {ours['fine_colour']} here"))
    return sorted(((round(float(w), 2), what) for w, what in out), reverse=True)


def gap(theirs: dict[str, Any], ours: dict[str, Any]) -> float:
    """How far apart two looks are, as one number: 0 is alike."""

    return round(sum(min(w, 2.5) for w, _ in differences(theirs, ours)), 2)


def told(f: dict[str, Any]) -> str:
    """One moment of the original for whoever draws it."""

    if "mean" in f:
        return f"a scene that fills the screen; all colours together average {f['mean']}, saturation {f['rich']} of 255, edges and texture on {f['edges']}% of it"
    said = [f"ground {f['ground']}"]
    if "thick" in f:
        w, h = _size(f["box"])
        said.append(f"bright parts {f['bright_colour']}, lines and letters about {f['thick']} px thick, {w} by {h} px in all")
        if f["glow"][0] >= 5:
            said.append(f"light around them {f.get('glow_colour', '')} of strength {f['glow'][0]} close by, {f['glow'][1]} further out")
        else:
            said.append("no glow")
    if "fine_colour" in f:
        w, h = _size(f["fine_box"])
        said.append(f"fine faint detail {f['fine_colour']} on {f['fine']}% of the screen, {f['fine_strength']} brighter than the ground, over {w} by {h} px")  # fmt: skip
    return "; ".join(said)


def words_come(frames: Iterable[Image.Image], rate: float, band: tuple[float, float]) -> dict[str, Any] | None:
    """How sentences arrive in a band of the screen: all at once, or one word after the other. None: can't tell."""

    top, low = int(band[0] * H), int(band[1] * H)
    if low - top < 20:
        return None
    # One picture at a time, and only the band is kept: a long reel has hundreds of them.
    rows = []
    for f in frames:
        a = np.asarray(f.convert("L").resize((W, H)), dtype=np.float32)[top:low]
        off = np.abs(a - np.median(a, axis=1, keepdims=True))
        rows.append(np.where(off < 40, 0, off).astype(np.uint8))
    if len(rows) < 8:
        return None
    ink = np.stack(rows)
    step = max(2, round(1.0 * rate))
    cell_w, cell_h = 45, max(16, (low - top) // max(1, round((low - top) / 30)))
    spreads, last = [], -99
    for i in range(1, len(ink) - step - 1):
        # A moment after which the band holds still, with something in it that wasn't there before.
        now, later = (ink[k].astype(np.float32) for k in (i + step, i + step + 1))
        full = float((now > 0).mean())
        if full < 0.015 or i - last < step or float(np.abs(now - later).mean()) > 0.06 * float(now.mean()):
            continue
        before = ink[i - 1]
        if float(np.minimum(before, now).sum()) > 0.45 * float(now.sum()):
            continue
        since = max(0, i - 1 - step)
        when = []
        for y in range(0, now.shape[0] - cell_h + 1, cell_h):
            for x in range(0, W, cell_w):
                cell = now[y : y + cell_h, x : x + cell_w]
                if (cell > 0).mean() < 0.06:
                    continue
                there = [float(np.minimum(ink[j][y : y + cell_h, x : x + cell_w], cell).sum()) / float(cell.sum()) for j in range(since, i + step + 1)]  # fmt: skip
                # From the last time it wasn't there.
                gone = max((j for j, v in enumerate(there) if v < 0.5), default=-1)
                when.append((since + gone + 1) / rate)
        if len(when) >= 4:
            spreads.append(float(np.percentile(when, 90) - np.percentile(when, 10)))
            last = i
    if len(spreads) < 2:
        return None
    spread = float(np.median(spreads))
    return {"how": "whole" if spread <= 1.3 / rate + 0.02 else "parts", "over": round(spread, 2), "seen": len(spreads)}
