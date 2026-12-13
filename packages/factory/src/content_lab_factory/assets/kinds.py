"""The kinds of part a reel is built from.

A kind fixes the id prefix, whether the asset is a file (and which media) or a piece of
text/structure, which render-time transforms make a reuse look fresh, and how many of a
page's recent reels must pass before the same asset may appear again unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Media = Literal["image", "video", "audio", "text", "spec"]


@dataclass(frozen=True)
class AssetKind:
    name: str
    prefix: str
    media: Media
    family: Literal["visual", "text", "audio", "structure"]
    label: str
    description: str
    # Render-time transforms that make a reuse distinct (see resolve.TRANSFORMS).
    transforms: tuple[str, ...] = ()
    # Reels on the same page before an unchanged reuse is allowed again.
    cooldown_reels: int = 3
    needs_alpha: bool = False


KINDS: dict[str, AssetKind] = {
    k.name: k
    for k in (
        AssetKind(
            "background",
            "BG",
            "image",
            "visual",
            "Background",
            "A still or moving place: apartment, street, car interior, restaurant.",
            ("mirror", "crop_zoom", "reframe", "grade", "grain", "camera"),
            cooldown_reels=4,
        ),
        AssetKind(
            "scene",
            "SCENE",
            "image",
            "visual",
            "Scene still",
            "A finished still of the cast in a place, made from registered parts.",
            ("mirror", "crop_zoom", "reframe", "grade", "grain", "camera"),
            cooldown_reels=6,
        ),
        AssetKind(
            "character",
            "CAST",
            "image",
            "visual",
            "Character cut-out",
            "A recurring character, posed, with a transparent background.",
            ("mirror", "scale", "reframe", "shadow"),
            cooldown_reels=2,
            needs_alpha=True,
        ),
        AssetKind(
            "object",
            "OBJ",
            "image",
            "visual",
            "Object / prop",
            "A transparent cut-out object or prop: watch, bag, flowers, coffee.",
            ("mirror", "scale", "reframe", "shadow"),
            cooldown_reels=2,
            needs_alpha=True,
        ),
        AssetKind(
            "overlay",
            "OVL",
            "image",
            "visual",
            "Overlay / effect",
            "Light leaks, grain plates, frames, stickers laid over the picture.",
            ("mirror", "grade"),
            cooldown_reels=1,
        ),
        AssetKind(
            "clip",
            "CLIP",
            "video",
            "visual",
            "Video clip",
            "A short moving shot or B-roll.",
            ("mirror", "crop_zoom", "reframe", "grade", "grain", "speed"),
            cooldown_reels=5,
        ),
        AssetKind(
            "hook",
            "HOOK",
            "text",
            "text",
            "Hook",
            "Opening line or on-screen text for the first seconds.",
            ("restyle",),
            cooldown_reels=30,
        ),
        AssetKind(
            "caption",
            "CAP",
            "text",
            "text",
            "Caption",
            "Post caption text.",
            (),
            cooldown_reels=30,
        ),
        AssetKind(
            "cta",
            "CTA",
            "text",
            "text",
            "Call to action",
            "Closing line asking for a follow, save, share or comment.",
            ("restyle",),
            cooldown_reels=4,
        ),
        AssetKind(
            "music",
            "MUS",
            "audio",
            "audio",
            "Music",
            "A track you may use: licensed, royalty-free or made for you.",
            ("trim", "fade"),
            cooldown_reels=3,
        ),
        AssetKind(
            "sound",
            "SND",
            "audio",
            "audio",
            "Sound effect",
            "Whoosh, hit, room tone, camera shutter, heartbeat.",
            ("trim", "fade"),
            cooldown_reels=0,
        ),
        AssetKind(
            "format",
            "FMT",
            "spec",
            "structure",
            "Format / structure",
            'A reusable shape for a reel: "3 tips", POV, before/after, timing pattern.',
            (),
            cooldown_reels=0,
        ),
    )
}

PREFIXES = {k.prefix: k for k in KINDS.values()}

# Tag groups every asset may carry. Free-form values; the groups keep them comparable.
TAG_GROUPS: tuple[str, ...] = ("niche", "emotion", "theme", "topic", "style", "setting", "mood")


def get_kind(name: str) -> AssetKind:
    try:
        return KINDS[name]
    except KeyError as exc:
        raise ValueError(f"unknown asset kind {name!r}") from exc
