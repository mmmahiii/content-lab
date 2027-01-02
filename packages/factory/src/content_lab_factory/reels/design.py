"""The art director: designs every reel from scratch, so no two reels look alike.

Templates only give a reel its story shape. How it LOOKS is decided here, per reel: a
free-form scene document (see packages/reel-templates/src/designed/schema.ts) that says,
scene by scene, what is behind (footage, a picture, a code-drawn animated world, a pattern,
a gradient), what moves in the air, and which layers sit on top: text in any of 57 fonts,
placed anywhere, with any treatment and motion; shapes that draw themselves; chats; notes;
lists; counters; hand-written animated SVG.

Variety is engineered, not hoped for: code draws a different creative seed for every reel
(an art movement, a layout idea, a motion personality, a palette mood) and tells the
designer which looks the page used recently, so it moves on. Without a writer key a
procedural designer builds the document from the same seed, so reels still vary.

Code always polices the result: fonts exist, text stays inside the safe area and comes
from the script word for word, the hook is fully readable on the first frame, SVG is
sanitised, numbers are clamped.
"""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
import logging
import math
import random
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, model_validator
from pydantic.json_schema import SkipJsonSchema

from content_lab_factory.providers.llm import NoConnection, WriterUnavailable, input_allowance
from content_lab_factory.reels import (
    colour,
    ensemble,
    explain,
    faith,
    form,
    kits,
    neon,
    places,
    propmaker,
    sets,
    shorthand,
    staging,
    storyboard,
    styles,
    talk,
)
from content_lab_factory.reels.asked import gist
from content_lab_factory.reels.subject_icons import ICONS, fallback
from content_lab_factory.spend import SCENES_MODEL, SpendBlocked

ROOT = Path(__file__).resolve().parents[5]
FONTS_CATALOG = ROOT / "packages" / "reel-templates" / "assets" / "fonts" / "catalog.json"

W, H = 1080, 1920
SAFE = {"left": 80, "right": 930, "top": 250, "bottom": 1450}


def font_catalog() -> list[dict[str, Any]]:
    try:
        return json.loads(FONTS_CATALOG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [{"id": "inter", "family": "Inter", "min": 100, "max": 900, "vibe": "neutral"}]


FONT_IDS = {f["id"] for f in font_catalog()}

EFFECTS = [
    "none",
    "settle",
    "fade",
    "rise",
    "drop",
    "slide-left",
    "slide-right",
    "slide-up",
    "slide-down",
    "pop",
    "slam",
    "zoom-out",
    "blur-in",
    "typewriter",
    "word-pop",
    "word-rise",
    "word-slam",
    "word-blur",
    "letter-cascade",
    "letter-flip",
    "letter-rain",
    "wave",
    "glitch",
    "scramble",
    "wipe-right",
    "wipe-up",
    "iris",
    "stamp",
    "spin-in",
    "bounce",
    "elastic",
    "split-lines",
    "stretch",
    "flicker",
    "line-stagger",
    "skew-in",
]
# Effects where the whole text is readable on the first frame of the scene.
VISIBLE_AT_ZERO = {"none", "settle"}
IDLES = [
    "none",
    "float",
    "pulse",
    "wiggle",
    "shake",
    "breathe",
    "sway",
    "glow-pulse",
    "jitter",
    "drift",
    "spin",
    "flicker",
    "rainbow",
]
EXITS = ["none", "fade", "drop", "blur", "zoom", "slide-left", "slide-up", "shrink"]
TRANSITIONS = [
    "cut",
    "fade",
    "flash",
    "dip-black",
    "slide-left",
    "slide-up",
    "push-left",
    "zoom-in",
    "zoom-out",
    "whip",
    "wipe",
    "iris",
    "shutter",
    "glitch",
    "spin",
    "blinds",
    "diagonal",
    "circle-burst",
    "flip",
    "cube",
    "swing",
    "fold",
    "squash",
    "zoom-blur",
    "bubbles",
    "stripes",
]
PLATES = [
    "none",
    "box",
    "pill",
    "highlight",
    "bar",
    "tape",
    "glass",
    "outline-box",
    "sticker",
    "card",
    "brush",
    "underline",
    "stamp-frame",
    "speech",
    "thought",
    "shout",
]
SHADOWS = ["none", "soft", "hard", "glow", "long", "lift", "neon", "outline"]
EMPHASIS = [
    "colour",
    "highlight",
    "underline",
    "circle",
    "strike",
    "box",
    "bigger",
    "italic",
    "font",
]
SHAPES = [
    "circle",
    "ring",
    "rect",
    "rounded",
    "line",
    "arrow",
    "curved-arrow",
    "underline-scribble",
    "circle-scribble",
    "star",
    "burst",
    "blob",
    "triangle",
    "wave",
    "cross",
    "heart",
    "sparkle",
    "dots",
    "zigzag",
    "bracket",
]
WORLDS = [
    "city",
    "waves",
    "stars",
    "mountains",
    "sunburst",
    "blobs",
    "aurora",
    "synthwave",
    "tunnel",
    "bokeh",
    "road",
    "rain-window",
    "clouds",
    "desert",
    "liquid",
    "geometric",
    "fire",
    "snowfield",
    # and every drawn place people can act in
    *staging.PLACES,
]
ABSTRACT = [w for w in WORLDS if w not in staging.PLACES]
PATTERNS = [
    "dots",
    "grid",
    "stripes",
    "checker",
    "rays",
    "waves",
    "halftone",
    "zigzag",
    "plus",
    "memphis",
    "paper",
    "topography",
]
ATMOSPHERES = [
    "rain",
    "snow",
    "dust",
    "sparks",
    "bubbles",
    "confetti",
    "stars",
    "fireflies",
    "embers",
    "petals",
    "light-rays",
    "fog",
    "lightning",
    "scanlines",
    "glitch",
    "light-leak",
    "bokeh",
    "hearts",
    "steam",
    "smoke",
    "flicker-lights",
    "sun-flare",
    "lens-dirt",
]
CHAT_SKINS = ["imessage", "whatsapp", "instagram", "sms-dark", "discord", "tinder", "minimal"]
NOTE_SKINS = [
    "apple-notes",
    "sticky",
    "paper",
    "terminal",
    "typewriter",
    "receipt",
    "index-card",
    "phone-dark",
]
LIST_SKINS = [
    "numbered",
    "ranked",
    "checklist",
    "tier",
    "bullets",
    "versus",
    "receipt",
    "scoreboard",
]
STICKERS = [
    *ICONS,
    "potato",
    "apple",
    "heart",
    "star",
    "fire",
    "bolt",
    "rocket",
    "coin",
    "cash",
    "clock",
    "phone",
    "bubble",
    "crown",
    "trophy",
    "bulb",
    "check",
    "cross",
    "arrow",
    "sparkle",
    "eyes",
    "coffee",
    "pizza",
    "egg",
    "chili",
    "mic",
    "camera",
    "popcorn",
    "film",
    "planet",
]
WORDWALL_STYLES = ["slam", "slide", "drop", "flash", "karaoke"]
ANIMALS = list(staging.CREATURES)
ANIMAL_ACTIONS = staging.CREATURE_ACTIONS
# What a person would do, as an animal does it.
STICKER_LOOPS = ["none", "bob", "spin", "pulse", "wiggle", "float"]
STICKER_STYLES = ["diecut", "flat", "shadow"]
CARD_SKINS = ["post", "search", "notify", "headline", "poll", "review", "comments"]
CHART_SKINS = ["bar", "race", "line", "pie"]
FRAMES = [
    "none",
    "rounded",
    "circle",
    "polaroid",
    "phone",
    "torn",
    "film",
    "blob",
    "arch",
    "tilted-card",
    "window",
]
FILTERS = [
    "none",
    "bw",
    "duotone",
    "high-contrast",
    "faded",
    "warm",
    "cool",
    "blur",
    "posterize",
    "invert",
    "halftone",
    "sepia",
]
MOVES = ["none", "push", "pull", "pan-left", "pan-right", "rise", "sink", "handheld"]
CHAR_ACTIONS = staging.ACTIONS
CHAR_HAIR = staging.HAIR
CHAR_EXPRESSIONS = staging.FEELINGS
CHAR_ACCESSORIES = staging.ACCESSORIES
CHAR_OUTFITS = staging.OUTFITS
_ALSO_WORN = {
    "dressing-gown": "coat", "raincoat": "coat", "trench-coat": "coat", "t-shirt": "tee", "tshirt": "tee",
    "jumper": "sweater", "cardigan": "sweater", "blazer": "suit", "polo-neck": "turtleneck",
    "dungarees": "overalls", "tracksuit": "hoodie", "blouse": "shirt", "pajamas": "pyjamas", "waistcoat": "vest",
    "ball-gown": "gown", "wedding-dress": "gown", "dinner-suit": "tuxedo", "astronaut": "spacesuit", "space-suit": "spacesuit",
    "knight": "armour", "armor": "armour", "superhero-suit": "superhero", "costume": "superhero", "wizard": "robe", "wizard-robe": "robe",
    "cloak": "robe", "monk": "robe", "police": "uniform", "pilot": "uniform", "security": "uniform", "nurse": "scrubs", "doctor": "lab-coat",
    "football-shirt": "football-kit", "sportswear": "football-kit", "jersey": "football-kit", "kit": "football-kit",
    "builder": "hi-vis", "high-vis": "hi-vis", "hi-viz": "hi-vis", "jumpsuit": "overalls", "chef-whites": "chef", "gi": "ninja",
}  # fmt: skip
_ALSO_ON = {
    "space-helmet": "helmet", "bike-helmet": "helmet", "cycling-helmet": "helmet", "builders-hat": "hard-hat", "stetson": "cowboy-hat",
    "fedora": "detective-hat", "trilby": "detective-hat", "straw-hat": "sun-hat", "mortarboard": "graduation-cap", "christmas-hat": "santa-hat",
    "sweatband": "headband", "mask": "eye-mask", "cloak": "cape", "tiara": "crown", "ribbon": "bow", "hair-bow": "bow", "devil-horns": "horns",
    "shades": "sunglasses", "specs": "glasses", "rucksack": "backpack", "earphones": "headphones", "birthday-hat": "party-hat",
}  # fmt: skip
CHAR_BUILDS = ["slim", "regular", "broad", "mighty"]
CHAR_PROPS = ["none", *staging.THINGS]
SKIN_TONES = ["#8d5524", "#c68642", "#e0ac69", "#f1c27d", "#ffdbac", "#5c3a21"]

CAMERAS = [
    "none",
    "push",
    "pull",
    "drift",
    "shake",
    "tilt",
    "spin-slow",
    "bounce-beat",
    "punch",
    "handheld",
    "orbit",
    "float3d",
    "crash-zoom",
    "dolly",
    "whip-pan",
    "close-up",
    "reaction-zoom",
]
# Shot sizes that frame a drawn character or animal (words stay put; the camera moves in).
FIGURE_CAMERAS = {"close-up", "reaction-zoom"}
TEXTURES = ["none", "grain", "halftone", "scanlines", "paper", "vhs", "dust", "risograph", "crt"]
FURNITURE = [
    "none",
    "progress-bar",
    "border",
    "corner-marks",
    "ticker",
    "letterbox",
    "handle",
]
GRADIENTS = ["linear", "radial", "conic", "mesh", "aurora"]

# ---- the creative seed: thousands of combinations, a different one every reel ---------

MOVEMENTS = [
    "Swiss International poster: grid, huge sans, red/black/white, flush-left",
    "Y2K chrome and bubble type, glossy gradients, sparkles",
    "brutalist zine: clashing sizes, stark black/white, tape, cut-outs",
    "risograph print: two inks, misregistered, grainy, playful",
    "luxury magazine: thin serif, tons of space, small caps labels",
    "1970s funk poster: fat script, warm oranges, sunburst",
    "comic book: halftone, speech-bubble energy, bold outlined caps, action bursts",
    "vaporwave: pastel pinks and cyans, grids, retro computer type",
    "film title sequence: letterbox, slow tracking, elegant caps, dissolves",
    "neon sign at night: glowing tubes, dark brick, flicker",
    "newspaper front page: condensed headlines, columns, ink black",
    "ransom-note collage: every word a different font and plate",
    "handwritten journal: pen notes, paper, doodled arrows and circles",
    "8-bit video game: pixel fonts, scoreboards, chunky colours",
    "terminal hacker: green on black, typing, scanlines",
    "minimal Apple keynote: one idea per frame, big white type on black",
    "sticker bomb: tilted stickers, thick white borders, bright pops",
    "Bauhaus: primary colours, circles and triangles, geometric sans",
    "art deco: gold on navy, symmetric, tall caps",
    "kawaii pastel: rounded fonts, hearts, soft bounces",
    "sports broadcast: tickers, scoreboards, slanted condensed type",
    "cinematic documentary: muted grade, lower-thirds, quiet confidence",
    "pop-art: Lichtenstein dots, primary colours, exclamation energy",
    "editorial collage: framed photos, torn paper, serif headlines",
    "cyberpunk: magenta/cyan glitch, angular tech type, rain",
    "scrapbook: polaroids, washi tape, handwriting",
    "data visual: big counters, clean labels, progress bars",
    "western wanted-poster: slab serif, sepia, stamps",
    "dreamy aurora: blurred gradients, soft serif, floating type",
    "street poster: wheat-paste, stencil, spray colours",
    "receipt/spreadsheet deadpan: mono type, lists, totals",
    "nature documentary: big landscape worlds, calm serif captions",
    "tabloid shock: red bars, yellow highlights, stamped captions",
    "children's picture book: warm illustrated worlds, rounded type",
    "space opera: starfields, planets, wide futuristic caps",
    "chalkboard teacher: marker type, arrows, underlines",
    "fashion lookbook: split screens, thin italics, monochrome",
    "retro diner menu: script logos, checker floors, pastel",
    "glassmorphism UI: frosted cards, soft colour blobs, clean sans",
    "horror VHS: grain, red type, flicker, slow push",
]
LAYOUTS = [
    "giant word filling the frame, the rest tiny",
    "flush-left editorial column with lots of empty space",
    "text stacked in the top third, picture breathing below",
    "split screen: two halves that compare",
    "framed photo (polaroid/phone/arch) floating on a designed background",
    "text on a tilted sticker over full-bleed footage",
    "centred card with a list that builds item by item",
    "diagonal composition, text rotated a few degrees",
    "lower-third caption bar like a documentary",
    "one huge number counting up with a small label",
    "collage of 2-3 framed pictures with handwritten notes",
    "chat thread that plays out message by message",
    "notes-app/receipt/terminal card being typed",
    "word-by-word kinetic type, each word its own size",
    "circle frame portrait with text wrapping around it",
    "full-bleed code-drawn animated world with type on top",
    "the story told through phone screens: a post, a search, a notification, a poll",
    "a news headline card dropping in, then the twist underneath it",
    "a chart or bar race that builds while the line lands",
    "a drawn character acting the line out in a drawn place, speech bubble above",
    "full-width poster rows of type slamming in one by one",
]
MOTIONS = [
    "snappy and punchy: slams, pops, quick cuts",
    "floaty and calm: blur-ins, slow drifts, fades",
    "glitchy: scrambles, glitch transitions, jitter",
    "elastic and bouncy: bounce, elastic, wave letters",
    "typewriter: typing, caret, line by line",
    "cinematic: slow pushes, wipes, dissolves",
    "stop-motion: jitter idle, stamps, hard cuts",
    "editorial: line staggers, wipes, restrained",
]
PALETTE_MOODS = [
    "midnight navy with warm gold",
    "acid green and black",
    "bubblegum pink and cherry red",
    "cream paper and ink black with one red",
    "sunset orange to violet",
    "monochrome black/white with one electric accent",
    "mint, lilac and butter yellow pastels",
    "deep forest green and brass",
    "hot magenta and cyan on near-black",
    "terracotta, sand and olive",
    "primary red, blue, yellow",
    "ice blue and silver",
    "candlelight amber and brown",
    "lime, cobalt and white",
]


# Animation reels start from looks that suit drawn, moving cartoons, and from layouts where
# a character acts in a drawn place. (A receipt or counter seed made the designer build
# animation reels as text cards over still pictures: Mahi 2026-12-20 "just still images".)
ANIM_MOVEMENTS = [
    m
    for m in MOVEMENTS
    if m.split(":")[0]
    in {
        "Y2K chrome and bubble type, glossy gradients, sparkles",
        "risograph print",
        "1970s funk poster",
        "comic book",
        "vaporwave",
        "neon sign at night",
        "handwritten journal",
        "8-bit video game",
        "sticker bomb",
        "kawaii pastel",
        "pop-art",
        "scrapbook",
        "nature documentary",
        "children's picture book",
        "space opera",
        "chalkboard teacher",
        "retro diner menu",
        "cyberpunk",
        "street poster",
        "dreamy aurora",
    }
]
ANIM_LAYOUTS = [
    "one person and one object that keeps changing what it means",
    "two people who want different things in the same place",
    "open close on a thing nobody expects there, then show where we are",
    "an object is the hero: nobody on screen, things move by themselves",
    "an imagined scene breaks in: the same person on the moon, under the sea, on a stage",
    "an animal does what the person can't",
    "something piles up, grows or multiplies from shot to shot",
    "the same person in three places, a different job in each",
    "somebody follows a thing through different places",
    "the camera travels with someone who never stops moving",
    "the same spot at four times of day",
    "big thing, tiny person: play with size",
]


def creative_seed(
    reel_id: str, recent: list[str] | None = None, kind: str = "text"
) -> dict[str, str]:
    """A different creative starting point for every reel (stable for the same reel)."""

    rng = random.Random(int(hashlib.sha256(reel_id.encode()).hexdigest(), 16))
    recent_l = [r.lower() for r in recent or []]
    looks = ANIM_MOVEMENTS if kind == "animation" else MOVEMENTS
    fresh = [m for m in looks if not any(m.split(":")[0].lower() in r for r in recent_l)]
    return {
        "kind": kind,
        "movement": rng.choice(fresh or looks),
        "layout": rng.choice(ANIM_LAYOUTS if kind == "animation" else LAYOUTS),
        "motion": rng.choice(MOTIONS),
        "palette": rng.choice(PALETTE_MOODS),
        "theme": colour.pick_theme(reel_id, recent),
    }


# ---- the document the designer writes (mirrors schema.ts; all optional but kind) ------


class DMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_: str = Field(alias="from", description="me or them")
    text: str
    at: float | None = Field(
        default=None,
        description="Seconds into the scene it arrives; negative = already there (earlier messages)",
    )


class DAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    at: float = Field(description="seconds into the scene this action starts")
    action: str
    expression: str | None = None
    facing: str | None = None
    to: float | None = None
    target: str | None = None


class DLayer(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    kind: str = Field(
        description="text | shape | svg | chat | note | list | counter | media | character | wordwall | card | chart | sticker | animal"
    )
    x: float = 90
    y: float = 400
    w: float = 840
    h: float | None = None
    # text
    text: str | None = None
    font: str | None = None
    weight: int | None = None
    italic: bool | None = None
    size: float | None = None
    max_h: float | None = None
    color: str | None = None
    gradient: list[str] | None = None
    gradient_angle: float | None = None
    stroke: str | None = None
    stroke_width: float | None = None
    shadow: str | None = None
    shadow_color: str | None = None
    plate: str | None = None
    plate_color: str | None = None
    tail: str | None = Field(
        default=None, description="speech/thought/shout pointer: left|center|right"
    )
    align: str | None = None
    case: str | None = None
    tracking: float | None = None
    line_height: float | None = None
    rotate: float | None = None
    emphasis: list[str] | None = None
    emphasis_color: str | None = None
    emphasis_style: str | None = None
    emphasis_font: str | None = None
    opacity: float | None = None
    # motion
    effect: str | None = None
    delay: float | None = None
    duration: float | None = None
    idle: str | None = None
    exit: str | None = None
    until: float | None = None
    # shape
    shape: str | None = None
    fill: bool | None = None
    draw: bool | None = None
    # svg
    markup: str | None = None
    # chat / note / list
    messages: list[DMessage] | None = None
    skin: str | None = None
    title: str | None = None
    lines: list[str] | None = None
    typing: bool | None = None
    items: list[str] | None = None
    accent: str | None = None
    stagger: float | None = None
    # counter
    from_n: float | None = Field(default=None, alias="from_number")
    to_n: float | None = Field(default=None, alias="to_number")
    prefix: str | None = None
    suffix: str | None = None
    label: str | None = None
    # media
    media: int | None = None
    frame: str | None = None
    frame_color: str | None = None
    filter: str | None = None
    duo: list[str] | None = None
    move: str | None = None
    # character (skin = skin colour for a character)
    actions: list[DAction] | None = None
    expression: str | None = None
    facing: str | None = None
    hair: str | None = None
    hair_color: str | None = None
    top_color: str | None = None
    bottom_color: str | None = None
    accessory: str | None = None
    prop: str | None = None
    outfit: str | None = None
    build: str | None = None
    age: str | None = None
    beard: str | None = None
    shoe_color: str | None = None
    # object (a drawn thing) and anyone an action or a shot refers to
    id: str | None = None
    thing: str | None = None
    place: str | None = None
    says: str | None = None
    on: bool | None = None
    moves: list[dict[str, Any]] | None = None
    # card / chart / sticker
    values: list[float] | None = None
    sticker: str | None = None
    loop: str | None = None
    species: str | None = None
    theme: str | None = None
    # wordwall
    colors: list[str] | None = None
    outline_rows: list[int] | None = None
    interval: float | None = None
    style: str | None = None


class DBackground(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(description="media | gradient | solid | pattern | world | split | grid")
    tiles: list[int] | None = Field(
        default=None, description="grid: 2-4 media indexes, a collage that lands tile by tile"
    )
    gutter: float | None = None
    radius: float | None = None
    scrim: str | None = Field(
        default=None, description="dark fade behind captions: none|top|bottom|both"
    )
    colors: list[str] | None = None
    style: str | None = None
    angle: float | None = None
    pattern: str | None = None
    world: str | None = None
    media: int | None = None
    media2: int | None = None
    split: str | None = None
    filter: str | None = None
    duo: list[str] | None = None
    move: str | None = None
    dim: float | None = None
    blur: float | None = None
    speed: float | None = None
    # drawn places
    time: str | None = None
    view: str | None = None
    front: str | None = None


class DAtmosphere(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    intensity: float | None = None
    color: str | None = None


class DScene(BaseModel):
    model_config = ConfigDict(extra="forbid")
    beat: int = Field(description="Which script beat this scene shows (0-based)")
    background: DBackground
    atmosphere: list[DAtmosphere] = Field(default_factory=list)
    layers: list[DLayer]
    transition: str = "cut"
    camera: str = "none"
    cuts: list[float] | None = Field(
        default=None,
        description="Edit points: seconds into the scene where the editor cuts to a new"
        " framing (a punch-in or back out), one every 1.5-2 s on longer scenes",
    )
    tint: str | None = None
    shots: list[dict[str, Any]] | None = None


class DDirection(BaseModel):
    subject_path: str = Field(
        default="",
        description="For a subject without a matching sticker, draw its distinctive silhouette "
        "as a simple closed SVG path d on a 200 by 200 canvas, inset 12. No markup, logos, "
        "brands or existing characters. Otherwise leave empty.",
    )
    model_config = ConfigDict(extra="forbid")
    name: str = Field(description="A short name for this reel's look, e.g. 'riso funk zine'")
    why: str = Field(default="", description="One sentence: why this look fits this script")
    palette: list[str] = Field(
        description="six hex colours for background, surface, ink, two accents and a detail"
    )
    texture: str = "none"
    furniture: str = "none"
    style: styles.DStyle | None = None


class ReelDesign(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction: DDirection
    scenes: list[DScene]


class BScene(BaseModel):
    """One scene of an animation reel, as a director writes it (storyboard.py)."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    beat: int = Field(description="Which script beat this scene shows (0-based)")
    place: str | None = Field(default=None, description="one of PLACES")
    time: str | None = None
    colors: list[str] | None = Field(
        default=None, description="optional: main wall, second wall, detail, floor (hex)"
    )
    front: str | None = None
    background: Annotated[DBackground | None, WithJsonSchema({"type": "object"})] = Field(
        default=None, description="only when the scene is in no place at all"
    )
    same: bool = Field(
        default=False, description="true: the scene before, a moment later; list only what is new"
    )
    here: storyboard.HereLines = Field(default_factory=list, description="who and what is there")
    gone: list[str] = Field(default_factory=list, description="with same: what has gone")
    acts: storyboard.ActLines = Field(default_factory=list, description="who does what, when")
    shots: storyboard.ShotLines = Field(default_factory=list, description="the camera")
    weather: storyboard.AirLines = Field(default_factory=list)
    footage: bool = Field(default=False, description="this scene is a recording somebody watches")
    layers: Annotated[
        list[DLayer], WithJsonSchema({"type": "array", "items": {"type": "object"}})
    ] = Field(default_factory=list, description="words on the glass, optional")
    # The same, spelled out as objects: still read, no longer asked for.
    people: SkipJsonSchema[list[storyboard.Present]] = Field(default_factory=list)
    animals: SkipJsonSchema[list[storyboard.Animal]] = Field(default_factory=list)
    things: SkipJsonSchema[list[storyboard.Thing]] = Field(default_factory=list)
    transition: str = "cut"
    tint: str | None = None


class BDirection(DDirection):
    model_config = ConfigDict(extra="ignore")
    subject_path: SkipJsonSchema[str] = ""
    furniture: SkipJsonSchema[str] = "none"


class Board(BaseModel):
    """What the art director writes for an animation reel."""

    model_config = ConfigDict(extra="ignore")
    direction: BDirection
    cast: list[storyboard.Person] = Field(default_factory=list)
    draw: list[str] = Field(
        default_factory=list,
        description="objects that must look a particular way: 'name: what it looks like'",
    )
    scenes: list[BScene]

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data: Any) -> Any:
        return shorthand.tidy(data)


# ---- prompt ----------------------------------------------------------------------------

SYSTEM = """You are the art director and motion designer for short vertical reels (1080x1920, \
30fps). You design each reel from scratch: no house style, no template look. Your reels \
should feel like they were made by a sharp human editor in CapCut/After Effects, and two \
reels from you should never look alike.

You get the finished script (do not rewrite it) and design every scene: background, \
atmosphere, and layers, with exact positions, fonts, colours and motion.

Craft rules:
- Legibility first: text over pictures always gets a plate, a stroke/outline, a strong \
shadow, or a dimmed/blurred background. Never thin light text on a busy picture.
- Optional hierarchy ideas: one dominant element per scene. Mix sizes boldly (a 200px word next to a 48px \
line). Emphasise 1-2 key words per line with colour, highlight, a different font, a circle.
- Composition ideas: Left-aligned, diagonal, top-third, \
split, framed pictures, collage. Keep ALL text inside x 80..930 and y 250..1450 (Instagram's \
buttons cover the rest); pictures/backgrounds may bleed everywhere.
- Motion with intent: entrances timed to the reading (delay in seconds from the scene \
start), a little idle life, transitions that suit the cut. Don't put everything on fade.
- Real animation: backgrounds can be code-drawn animated worlds (they move every frame), \
atmosphere particles, shapes that draw themselves, counters, chats that play out, notes \
that type, and your own animated SVG (inline <svg> with a <style> of @keyframes; no \
scripts, no external links, no <image>). Use these to make scenes MOVE.
- Fonts: choose by personality from the catalogue; usually one display font + one plain \
font per reel, occasionally a third for emphasis.
- Colour: commit to the palette; high contrast between text and what's behind it.
- Text layers must use the script's own words (you may split a line across several layers \
and choose case). Labels like a number, 'pov', '01' or a short kicker are fine.
- Any opening text must be FULLY readable on its very first frame (effect 'none' or \
'settle'): it is the thumbnail. Scene 0 is fully built at 0 seconds (its main picture, \
character or object is already there, mid-action), and it is the most striking frame in \
the reel: a thumb has to stop on it with the sound off.
- Edit rhythm: this is a reel, not a picture book. Something visibly changes at least \
every 2 seconds: a new layer lands, a character acts, or the editor cuts (scene `cuts`: \
seconds where the frame punches in or back out, like a jump cut). Never let a narrator talk \
over a frame that sits still.
- The loop: the last scene ends on a frame that flows back into scene 0 (same place, same \
layout or the same object), with nothing fading out at the very end.
- Act stories out: when a script is a moment between people (a conversation, a reaction, \
a little sketch), CHARACTER layers in a drawn place, with speech bubbles, usually beat \
text over pictures.

Two scenes at the level expected (different reels; never copy them):
1) a fact page, payoff beat: background solid #0b0b0b, atmosphere glitch 0.6 + scanlines; \
camera shake; text "they voted to kill him" black-ops 120px #ff2d2d upper, effect glitch, idle \
jitter, at y 330; counter 0->5343 big-shoulders 280px white at y 640, delay 0.6; text \
"to 5,271" space-mono-bold 90px grey, typewriter, delay 1.6.
2) an animation page, turn beat: background world cafe in the reel palette; camera shake; \
character (curly hair, glasses, coral top) x 90 y 880 doing shock then facepalm at 1.1s; \
character (bob hair, blue top, facing left) x 570 y 880 doing shrug with expression smug; \
text "so... a calendar?" plate speech, tail right, bricolage 76px, at x 470 y 560, pop."""


def _catalogue() -> str:
    fonts = "; ".join(f"{f['id']} ({f['vibe']})" for f in font_catalog())
    return "\n".join(
        [
            f"FONTS (id: personality): {fonts}",
            f"TEXT EFFECTS (entrance): {', '.join(EFFECTS)}",
            f"IDLE (while on screen): {', '.join(IDLES)}",
            f"EXITS (with `until` seconds): {', '.join(EXITS)}",
            (
                f"PLATES behind text: {', '.join(PLATES)} (plate_color; speech/thought/shout are comic"
                " bubbles with `tail` left/center/right: put them above a character's head)"
            ),
            f"SHADOWS: {', '.join(SHADOWS)} (shadow_color); stroke + stroke_width for outlines",
            f"EMPHASIS STYLES: {', '.join(EMPHASIS)} (emphasis: list of words; emphasis_color; emphasis_font for 'font')",
            f"SHAPES: {', '.join(SHAPES)} (draw: true draws strokes on; fill)",
            (
                f"ANIMATED WORLDS (background kind 'world'): {', '.join(WORLDS)} (colors = palette, speed;"
                " kitchen, office, street and the like are drawn places people can act in, and also"
                f" take time: {'/'.join(staging.TIMES)})"
            ),
            f"PATTERNS (background kind 'pattern'): {', '.join(PATTERNS)}",
            f"GRADIENT styles: {', '.join(GRADIENTS)}",
            f"ATMOSPHERE: {', '.join(ATMOSPHERES)} (intensity 0-1, color)",
            f"CHAT skins: {', '.join(CHAT_SKINS)} (messages: from me/them)",
            f"NOTE skins: {', '.join(NOTE_SKINS)} (title, lines, typing)",
            f"LIST skins: {', '.join(LIST_SKINS)} (title, items, stagger)",
            (
                f"CARD layer (phone screens, drawn generically): skins {', '.join(CARD_SKINS)}. "
                "post: title=name, label=@handle, lines=post text, values=[likes, shares, replies] "
                "count up; search: title=query typed letter by letter, lines=suggestions; notify: "
                "lines 'Sender: message' drop in one by one; headline: label=kicker, title=headline, "
                "lines=standfirst; poll: title=question, lines=options, values=votes (bars fill); "
                "review: values=[stars], lines=[quote, detail], title=reviewer; comments: lines "
                "'name: comment', values=likes. theme light/dark, accent, stagger, w ~800-920. "
                "Names on posts, reviews and comments are invented viewers or this page itself: "
                "never a real person or brand, and never words a real person didn't say."
            ),
            (
                f"ANIMAL layer (drawn, animated pet, side on): species {', '.join(ANIMALS)}; "
                "x, y = top-left, w 280-560 (height 0.8w, feet at the bottom); color, accent "
                f"(patch/ears/wing), facing; actions = [{{at, action}}]: {', '.join(ANIMAL_ACTIONS)}."
            ),
            (
                f"STICKER layer (drawn die-cut stickers that loop: a flame flickers, a clock "
                f"ticks): sticker {', '.join(STICKERS)}; x, y = centre; size 120-400; colors "
                f"(main, second); style {', '.join(STICKER_STYLES)}; loop {', '.join(STICKER_LOOPS)}; "
                "rotate. Use 1-3 as accents beside words, never covering them."
            ),
            (
                f"CHART layer (builds itself): skins {', '.join(CHART_SKINS)}; items=labels, "
                "values=numbers (true ones from the script only), prefix/suffix (e.g. '$', 'M'), "
                "title, colors, color (text), x, y, w, h. race re-sorts bars as they grow."
            ),
            f"MEDIA FRAMES (layer kind 'media'): {', '.join(FRAMES)}",
            f"MEDIA FILTERS: {', '.join(FILTERS)} (duo: 2 colours for duotone)",
            f"MEDIA MOVES: {', '.join(MOVES)}",
            (
                f"SCENE CAMERA: {', '.join(CAMERAS)} (close-up = hold on the character's face; "
                "reaction-zoom = snap in on their face just after the scene starts, for the turn "
                "or a reaction; both need a character or animal layer, and words stay in place)"
            ),
            f"TRANSITIONS (into a scene): {', '.join(TRANSITIONS)}",
            f"TEXTURE (whole reel): {', '.join(TEXTURES)}",
            f"FURNITURE (whole reel): {', '.join(FURNITURE)}",
            "COUNTER layer: from_number, to_number, prefix, suffix, label, font, size.",
            (
                "WORDWALL layer (kinetic poster type: the line becomes full-width rows that "
                "slam in one by one): text, y, font, colors (row colours, cycled), "
                "outline_rows (row indexes drawn as outlines), interval, style slam/slide/drop "
                "(rows stack up), flash (one huge chunk at a time, each replacing the last: "
                "fast-cut captions), karaoke (all rows dim, lit in turn)."
            ),
            (
                "CHARACTER layer (a drawn, fully animated person; w~380-460, h~760-860, feet at "
                "y+h): actions = [{at, action, expression}] choreographing the scene; ACTIONS: "
                f"{', '.join(CHAR_ACTIONS)}; EXPRESSIONS: {', '.join(CHAR_EXPRESSIONS)}; "
                f"hair: {', '.join(CHAR_HAIR)}; hair_color, skin (a skin-tone colour), "
                f"top_color, bottom_color, accessory: {', '.join(CHAR_ACCESSORIES)}; prop held: "
                f"{'none, phone, mug, book, laptop, sign, any other thing'}; outfit: {', '.join(CHAR_OUTFITS)}; build: "
                f"{', '.join(CHAR_BUILDS)}; facing "
                "left/right. Use two characters for a conversation; walk/run travel sideways. "
                "handshake, high-five and hug need TWO characters, both with that action at the same time."
            ),
            "Sizes: text `size` is px (hook 90-220, lines 56-120, labels 34-50); x/y/w/h px.",
        ]
    )


KIND_GUIDE = {
    "text": (
        "This is a TEXT reel: the words carry it. Be bold with typography, chats, notes, "
        "lists, counters, kinetic type, word walls, phone-screen cards and charts. Pictures are optional backdrops: often better as a "
        "framed picture, a blurred/duotone background, or replaced by a pattern, gradient or "
        "animated world."
    ),
    "animation": (
        "This is an ANIMATION reel: everything on screen is DRAWN and MOVES. Every scene has "
        "something that acts (people, animals, things, or your own animated drawing); words "
        "moving over a still picture is not an animation. Draw the exact event in 'what "
        "happens': its people, its things with their words on them, its place and its hour."
    ),
    "real": (
        "This is a REAL-LIFE VIDEO reel: the footage is the star. Mostly full-bleed media "
        "backgrounds with clean, confident type; for editing range use split screens, grid "
        "collages (background kind 'grid' with tiles), framed footage, filters, and punch / "
        "handheld cameras on the beat."
    ),
}


def _beat_rows(scenes: list[dict[str, Any]], kind: str) -> str:
    rows = []
    for i, s in enumerate(scenes):
        row = (
            f"Beat {i} ({s['role']}, {s['seconds']:.1f}s): lines:"
            f" {json.dumps(s['lines'], ensure_ascii=False)}"
        )
        if any(t["who"] for t in s.get("talk") or []):
            row += " | heard: " + "; ".join(
                f"{t['at']}-{t['until']}s {t['who'] or 'voice over'}"
                + (f" ({t['how']})" if t.get("how") else "")
                + f": {json.dumps(t['words'], ensure_ascii=False)}"
                for t in s["talk"]
            )
            if s.get("quiet"):
                row += " | nobody speaks: " + ", ".join(f"{a}-{b}s" for a, b in s["quiet"])
        elif s.get("said"):
            row += f" | narrator says: {json.dumps(s['said'], ensure_ascii=False)}"
        if kind == "animation":
            row += f" | what happens (draw it): {s.get('action') or s['picture']}"
            if len(steps := s.get("steps") or []) > 1:
                row += f" | in this order: {'; '.join(steps)}"
            row += f" | where: {s.get('setting') or 'your choice'}"
            if s.get("who"):
                row += f" | who is in it: {', '.join(s['who'])}"
        else:
            row += f" | media {s['media']}: {s['picture']}"
        rows.append(row)
    return "\n".join(rows)


def _point(script: dict[str, Any]) -> str:
    if not script.get("intention"):
        return ""
    return (
        "The one thing a first-time viewer must get from what you DRAW (not from the notes):"
        f" {script['intention']}. Every object, word and action the point depends on must be"
        " visible: if it hinges on what a note, screen or sign says, draw those words on it."
    )


def _explains(script: dict[str, Any]) -> bool:
    """Drawn as pictures for a narrator (explain.py) instead of scenes people act in (form.py)."""

    return bool(script.get("explains"))


def _glows(script: dict[str, Any]) -> bool:
    """Drawn as glowing words and lines on black (neon.py)."""

    return bool(script.get("glows"))


def _told(script: dict[str, Any]) -> str:
    notes = script.get("line_notes", "")
    kit = script.get("line_kit")
    return kits.told(kit, notes) if kit else neon.told(script.get("line_look"), notes)


def _glowing(filled: dict[str, Any], scenes: list[dict[str, Any]], script: dict[str, Any], fitting: Any, **who: Any) -> dict[str, Any]:  # fmt: skip
    """The planned words and drawings, in Glowing lines, a copied look, or a style's own parts."""

    kit = script.get("line_kit")
    if kit and kits.arabic(kit):
        filled = faith.real_arabic(filled, scenes, script.get("scripture"))
    icons = neon.draw_icons((kits if kit else neon).names(filled), fitting=fitting, **who)
    if kit:
        return kits.to_document(filled, scenes, kit, icons, fitting)
    return neon.to_document(filled, scenes, icons, script.get("line_look"), fitting)


def _who_talks(script: dict[str, Any], scenes: list[dict[str, Any]]) -> str:
    names = list(dict.fromkeys(t["who"] for s in scenes for t in s.get("talk") or [] if t["who"]))
    if not names:
        return ""
    sounds = {v["who"]: v["sounds"] for v in script.get("voices") or []}
    who = "; ".join(f"{n} ({sounds[n]})" if sounds.get(n) else n for n in names)
    return (
        f"WHO SPEAKS: {who}. Give each of them exactly that id in `cast`. Their mouths move by"
        " themselves on their own lines, whatever they are doing, so their acts are what they do while"
        " they say it and how it is received."
    )


def board_prompt(
    *,
    script: dict[str, Any],
    scenes: list[dict[str, Any]],
    seed: dict[str, str],
    recent_looks: list[str],
    page: dict[str, Any] | None,
    looks: dict[str, Any] | None = None,
) -> str:
    """What the director of an animation reel is given: the script, and what can be drawn."""

    if _glows(script):
        kit = script.get("line_kit")
        return "\n\n".join(
            p
            for p in (
                kits.menu(kit) if kit else neon.EXAMPLE,
                "" if kit else neon.ready(scenes, script.get("subject", "")),
                script.get("ideas", ""),
                f"What it tells: {script.get('story', '')}",
                _point(script),
                str(script.get("drawing_feedback") or ""),
                f"The subject is {script.get('subject', '')}. Opening: {script.get('first_frame', '')}",
                "Scenes, one per beat, same order:\n" + _beat_rows(scenes, "animation"),
                "Fill in the form: direction, and for every beat its marks and pictures in the order of the words."
                if kit
                else "Fill in the form: direction, and for every beat its marks and figures in the order of the words.",
            )
            if p
        )
    explains = _explains(script)
    dna = (page or {}).get("dna") or {}
    about = {k: dna.get(k) for k in ("niche", "tone", "audience") if dna.get(k)}
    parts = [
        explain.catalogue(CHAR_HAIR, CHAR_OUTFITS) if explains else form.catalogue(hair=CHAR_HAIR, outfits=CHAR_OUTFITS),
        explain.EXAMPLE if explains else form.EXAMPLE,
        explain.ready(scenes, script.get("subject", ""), gist(script.get("asked", ""))) if explains else "",
        # They are for the writer, who has used them already.
        "" if explains else script.get("ideas", ""),
        explain.GUIDE if explains else KIND_GUIDE["animation"],
        f"Story and action to show: {script.get('story', '')}",
        _point(script),
        str(script.get("drawing_feedback") or ""),
        str(script.get("returning") or ""),
        ensemble.brief(script.get("known_cast") or {}),
        f"Opening: {script.get('first_frame', '')}." + ("" if explains else f" Reaction wanted: {script.get('reaction', '')}"),
        # How it is drawn may be a surprise. Who does what is the script's alone: a drawn lot like
        # "the same person in three places" used to be handed in here, and turned up on screen.
        "" if explains else f"An optional idea for the look, freely ignored: {seed['movement']}",
        "direction.palette: six colours with real contrast between them, chosen for this story"
        " (not dark by default).\n\n"
        + styles.brief(
            (looks or {}).get("home"),
            (looks or {}).get("chosen"),
            (looks or {}).get("others") or [],
            (looks or {}).get("recent"),
            short=explains,
        )
        + " The page's look is line, colour and how people are drawn. The script alone decides"
        " the place, the hour, the light and what is in the scene.",
        "Looks this page used recently (do something else): "
        + (" | ".join(recent_looks[:12]) or "none"),
        f"Page: {(page or {}).get('handle', '')} {json.dumps(about, ensure_ascii=False)}",
        (
            f"The subject is {script.get('subject', '')}: show it in the first frame. "
            f"Recognisable visuals: {script.get('subject_visuals', [])}."
            + (
                ""  # its narrator says all of it, word for word, below
                if explains
                else f" Hook {json.dumps(script.get('hook', ''), ensure_ascii=False)}; "
                f"concept: {script.get('concept', '')}"
            )
        ),
        _who_talks(script, scenes),
        "Scenes to stage (one per beat, same order):\n" + _beat_rows(scenes, "animation"),
        (
            "Fill in the form: direction, cast, title and one scene per beat, its pictures in the order"
            " of the words."
            if explains
            else "Fill in the form: direction, cast, title and one scene per beat. Time the acts and shots"
            " to the words: we look at whoever is speaking or at whoever it lands on."
        ),
    ]
    return "\n\n".join(p for p in parts if p)


def design_prompt(
    *,
    script: dict[str, Any],
    scenes: list[dict[str, Any]],
    kind: str,
    seed: dict[str, str],
    recent_looks: list[str],
    page: dict[str, Any] | None,
    looks: dict[str, Any] | None = None,
) -> str:
    if kind == "animation":
        return board_prompt(
            script=script,
            scenes=scenes,
            seed=seed,
            recent_looks=recent_looks,
            page=page,
            looks=looks,
        )
    dna = (page or {}).get("dna") or {}
    return "\n\n".join(
        [
            _catalogue(),
            script.get("ideas", ""),
            f"Story and action to show: {script.get('story', '')}",
            _point(script),
            str(script.get("drawing_feedback") or ""),
            str(script.get("returning") or ""),
            f"Opening intention: {script.get('first_frame', '')}. Reaction: {script.get('reaction', '')}",
            KIND_GUIDE.get(kind, KIND_GUIDE["text"]),
            (
                "Optional starting ideas, freely ignore or adapt:\n- look: "
                f"{seed['movement']}\n- layout: {seed['layout']}\n- motion: {seed['motion']}"
            ),
            colour.theme_brief(seed.get("theme") or colour.pick_theme(str(seed))),
            "Looks this page used recently (consider alternatives): "
            + (" | ".join(recent_looks[:12]) or "none"),
            f"Page: {(page or {}).get('handle', '')} {json.dumps({k: dna.get(k) for k in ('niche', 'tone', 'visual_style', 'audience') if dna.get(k)}, ensure_ascii=False)}",
            (
                f"Show {script.get('subject', '')} immediately in words or pictures. "
                "Use original generic drawings only. No brands, logos or existing characters. "
                "For unlisted subjects provide direction.subject_path and show the object with "
                "your own SVG where appropriate. "
                f"Recognisable visuals: {script.get('subject_visuals', [])}. "
                f"Script: hook {json.dumps(script.get('hook', ''), ensure_ascii=False)}; "
                f"concept: {script.get('concept', '')}"
            ),
            "Scenes to design (one scene per beat, same order; `media` is the index of the "
            "footage/picture available for that beat, use it via background kind 'media' or "
            "a media layer, or don't use it):\n" + _beat_rows(scenes, kind),
            (
                "Return the direction and one scene per beat. Choose layout and treatment across "
                "scenes while keeping one coherent look. Something new every 2 seconds: in a "
                "longer scene this could be a new layer, an action or an editor cut. Show what the narrator says at "
                "that moment. Spoken words appear automatically as captions in the lower middle "
                "(y 1180-1420): keep that band free of other words."
            ),
        ]
    )


DESIGN_INPUT_TOKENS = 5000
DESIGN_OUTPUT_TOKENS = 16000
CHEAP_DESIGNER = "claude-haiku-5-5"
# An animation storyboard is short lines (shorthand.py), about 2,500 tokens with the thinking,
# so a stronger director fits inside the reel's own limit.
BOARD_DESIGNER = SCENES_MODEL
# The room it is given, most first. The script takes four to five pence of a reel's ten, so the
# last one has to be small enough to fit what that leaves (above CUT_OFF_RETRY_LIMIT in llm.py:
# a storyboard cut short is not bought twice).
BOARD_ROOMS = (6000, 4500, 3400)
CHEAP_BOARD_TOKENS = 8000
# Left for what comes after: drawing new things, the read by a stranger, a cheap second design.
AFTER_DESIGN_GBP = 0.005
# What the checks of a narrated reel really cost, with some over.
AFTER_PLAN_GBP = 0.0025


def board_designer(
    writer: Any, budget: float, prompt: str, plan: Any = form, answer: Any = form.Form, drawings: float = 0.0
) -> tuple[str | None, int]:
    """Who storyboards an animation reel, and how long the answer may be.

    The whole storyboard hangs on this one call, and the cheap model wrote reels where little
    happened (REEL_0044), so the strong one does it whenever it fits what the reel has left.

    ``drawings``: what the sheet painted afterwards costs. All but one of the narrated reels up to 87 were
    planned by the cheap model, because the most either could cost had to fit."""

    model = str(getattr(writer, "model", ""))
    if not model.startswith("claude-"):
        return None, DESIGN_OUTPUT_TOKENS
    # Lists of names and a schema run at fewer characters a token than prose: 7,000 were
    # expected for REEL_0045 and 10,900 were counted.
    asked = round(getattr(plan, "COUNTED", 1.5) * input_allowance(0 if drawings else DESIGN_INPUT_TOKENS, plan.SYSTEM, prompt, answer))
    if drawings:
        usual = writer.estimate_gbp(input_tokens=asked, output_tokens=plan.USUAL, model=BOARD_DESIGNER)
        if usual > budget - drawings - AFTER_PLAN_GBP:
            return CHEAP_DESIGNER, CHEAP_BOARD_TOKENS
    for room in getattr(plan, "ROOMS", BOARD_ROOMS):
        most = writer.estimate_gbp(input_tokens=asked, output_tokens=room, model=BOARD_DESIGNER)
        if most <= budget - AFTER_DESIGN_GBP:
            return BOARD_DESIGNER, room
    return CHEAP_DESIGNER, CHEAP_BOARD_TOKENS


def strong_again(writer: Any, budget: float) -> bool:
    """Can the strong designer have a second go at a storyboard of the usual length?"""

    return board_designer(writer, budget, " " * 16_000)[0] == BOARD_DESIGNER


def design_cost(writer: Any, budget: float) -> tuple[str | None, float]:
    """The model that can design within ``budget`` pounds, and the most it could cost.

    One design from Sonnet or Opus is dearer than the whole per-reel limit, so with either
    chosen in Settings the art director could never run. Haiku designs those reels instead.
    None means the selected model.
    """

    tokens = {"input_tokens": DESIGN_INPUT_TOKENS, "output_tokens": DESIGN_OUTPUT_TOKENS}
    cost = writer.estimate_gbp(**tokens)
    if cost <= budget or not str(writer.model).startswith("claude-"):
        return None, cost
    return CHEAP_DESIGNER, writer.estimate_gbp(**tokens, model=CHEAP_DESIGNER)


def design_reel(
    *,
    writer: Any,
    script: dict[str, Any],
    scenes: list[dict[str, Any]],
    kind: str,
    reel_id: str,
    recent_looks: list[str],
    page: dict[str, Any] | None,
    budget: float = float("inf"),
    scenes_budget: float = 0.0,
    looks: dict[str, Any] | None = None,
    props: propmaker.Shelf | None = None,
    board: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str, dict[str, str]]:
    """The reel's design document, who designed it, and the seed it started from.

    When a working writer still gave no design, the seed's ``fallback`` says why.
    """

    seed = creative_seed(reel_id, recent_looks, kind)
    fitting = faith.fitting if faith.applies(page) else None
    if board and _glows(script):
        # Planned and paid for already, by the reel this one reads out again.
        return _glowing(board, scenes, script, fitting, db=getattr(props, "db", None), writer=None, model=None, reel_id=reel_id) | {"board": board}, "kept", seed  # fmt: skip
    reason = "writer disabled or missing"
    if writer is not None and getattr(writer, "enabled", False):
        from content_lab_factory.providers.openai_llm import OpenAIWriter

        # One provider for the whole design, even if Settings changes meanwhile.
        writer = getattr(writer, "active", writer)
        provider = "openai" if isinstance(writer, OpenAIWriter) else "claude"
        model, _ = design_cost(writer, budget)
        prompt = design_prompt(
            script=script,
            scenes=scenes,
            kind=kind,
            seed=seed,
            recent_looks=recent_looks,
            page=page,
            looks=looks,
        )
        if guarded := faith.applies(page):
            prompt += "\n\n" + faith.DRAW
        kit = script.get("line_kit")
        plan, answer = (kits, kits.Planned) if kit and _glows(script) else (neon, neon.Neon) if _glows(script) else (explain, explain.Explained) if _explains(script) else (form, form.Form)  # fmt: skip
        around = sets.of(looks) if _explains(script) else None
        if around:
            answer = sets.HostExplained
            prompt += sets.told(around)
        room = DESIGN_OUTPUT_TOKENS
        if kind == "animation":
            # An allowance of its own needn't leave anything over for props and checks.
            painter = props.painter if props and _explains(script) else None
            model, room = board_designer(
                writer,
                max(budget, scenes_budget + AFTER_DESIGN_GBP),
                prompt, plan, answer,
                # The drawings are where the cheap model fails (REEL_0076), so their money is kept.
                painter.price_gbp() if painter and scenes_budget <= 0 else 0.0,
            )  # fmt: skip
        # An unusable answer gets one more go before settling for the weaker layout.
        for attempt in range(2):
            if attempt and kind == "animation" and model == BOARD_DESIGNER:
                # What is left may not pay for the strong one twice.
                model, room = CHEAP_DESIGNER, CHEAP_BOARD_TOKENS
            try:
                design = writer.structured(
                    purpose="design_reel",
                    system=(_told(script) if _glows(script) else plan.SYSTEM) if kind == "animation" else SYSTEM,
                    prompt=prompt,
                    output=answer if kind == "animation" else ReelDesign,
                    subject=reel_id,
                    max_tokens=room,
                    effort="low",
                    estimate_input_tokens=DESIGN_INPUT_TOKENS,
                    **({"model": model} if model else {}),
                )
                if not any(0 <= scene.beat < len(scenes) for scene in design.scenes):
                    raise WriterUnavailable("no usable scenes")
                document = design.model_dump(by_alias=True, exclude_none=True)
                if guarded and (gone := faith.cover(document, [str(s.get("said") or "") for s in scenes])):
                    seed["left_out"] = ", ".join(gone)
                if kind == "animation" and _glows(script):
                    made = _glowing(document, scenes, script, fitting, db=getattr(props, "db", None), writer=writer, model=model, reel_id=reel_id)  # fmt: skip
                    seed["model"] = model or str(getattr(writer, "model", ""))
                    return made | {"board": document}, provider, seed
                if kind == "animation" and _explains(script):
                    filled = copy.deepcopy(document)
                    look = str(((document.get("direction") or {}).get("style") or {}).get("look") or "")  # fmt: skip
                    settled = explain.settle_looks(document, reel_id=reel_id)
                    document = explain.to_document(settled, scenes, reel_id=reel_id, about=str(script.get("asked") or ""))
                    sets.dress(document, settled, around, reel_id)
                    if guarded:
                        faith.set_right(document)
                    explain.furnish(document, looks=explain.special(settled), shelf=props or propmaker.Shelf(), writer=writer, reel_id=reel_id, look=look)  # fmt: skip
                    seed["model"] = model or str(getattr(writer, "model", ""))
                    return _themed(document, seed) | {"board": filled, "painted": explain.special(settled)}, provider, seed
                if kind == "animation":
                    board = Board.model_validate(
                        form.to_board(document, scenes, script.get("subject_visuals"))
                    )
                    document = board.model_dump(by_alias=True, exclude_none=True)
                    special = propmaker.described(document.get("draw") or [])
                    look = str(((document.get("direction") or {}).get("style") or {}).get("look") or "")  # fmt: skip
                    came_back = ensemble.bring_back(document, script.get("known_cast") or {})
                    if came_back:
                        seed["back"] = ", ".join(came_back)
                    board = copy.deepcopy(document)
                    document = storyboard.compile_board(document, reel_id=reel_id, script=scenes, subject=str(script.get("subject") or ""), voices={staging.key(v["who"]): v["sounds"] for v in script.get("voices") or []}, exact=True)  # fmt: skip
                    document["exact"] = True
                    propmaker.furnish(document, special=special, shelf=props or propmaker.Shelf(), writer=writer, reel_id=reel_id, look=look)  # fmt: skip
                    seed["model"] = model or str(getattr(writer, "model", ""))
                    return _themed(document, seed) | {"board": board}, provider, seed
                return _themed(document, seed), provider, seed
            except NoConnection:
                raise  # the reel waits for the internet; made-up drawings are no use to anybody
            except WriterUnavailable as exc:
                reason = str(exc)
            except SpendBlocked as exc:
                if exc.reason != "reel_cap":
                    raise
                # A retry that no longer fits keeps the first attempt's reason.
                if reason == "writer disabled or missing":
                    reason = "reel spending limit"
                break
        seed["fallback"] = reason
    logging.getLogger(__name__).warning(
        "Reel %s using built-in procedural_design fallback: %s", reel_id, reason
    )
    if kind == "animation" and _glows(script):
        if script.get("line_kit"):
            return kits.to_document({}, scenes, script["line_kit"], {}, fitting), "built-in", seed
        return neon.plain(scenes, script.get("line_look"), fitting), "built-in", seed
    fallback_design = _themed(
        procedural_design(
            scenes,
            kind=kind,
            seed=seed,
            reel_id=reel_id,
            subject=script.get("subject", ""),
            subject_visuals=script.get("subject_visuals"),
        ),
        seed,
        procedural=True,
    )
    look = (looks or {}).get("chosen") or (looks or {}).get("home") or {}
    if kind == "animation" and look.get("palette"):
        fallback_design["direction"]["palette"] = list(look["palette"])
    return fallback_design, "built-in", seed


def _themed(
    design: dict[str, Any], seed: dict[str, str], *, procedural: bool = False
) -> dict[str, Any]:
    """Keep the art director's own colour system on the open canvas."""
    if seed.get("kind") == "animation" and not procedural:
        return design

    theme = seed.get("theme") or colour.pick_theme(json.dumps(seed, sort_keys=True))
    direction = dict(design.get("direction") or {})
    direction["palette"] = colour.theme_palette(theme)
    name = str(direction.get("name") or "untitled")
    if theme not in name:
        direction["name"] = f"{name} · {theme}"[:80]
    design["direction"] = direction
    return design


# ---- the procedural designer (no key needed; same vocabulary, seeded) ------------------

_SEED_PALETTES = {
    "midnight navy with warm gold": ["#0b1230", "#1d2b5a", "#f5c04a", "#fff4d6"],
    "acid green and black": ["#0a0a0a", "#1d1d1d", "#c6ff00", "#ffffff"],
    "bubblegum pink and cherry red": ["#ffd1e1", "#ff7eb6", "#d7263d", "#ffffff"],
    "cream paper and ink black with one red": ["#f4eee1", "#d9cfbb", "#e63022", "#151515"],
    "sunset orange to violet": ["#2a0f45", "#ff6b35", "#ffb347", "#fff2e0"],
    "monochrome black/white with one electric accent": ["#0d0d0d", "#2b2b2b", "#2f6bff", "#ffffff"],
    "mint, lilac and butter yellow pastels": ["#e9f7ef", "#c8b6ff", "#ffe066", "#3a3a5a"],
    "deep forest green and brass": ["#0f2a22", "#1f4a3c", "#c9a227", "#f1ead2"],
    "hot magenta and cyan on near-black": ["#0b0612", "#ff2bd6", "#00e5ff", "#ffffff"],
    "terracotta, sand and olive": ["#e9d8c0", "#c8553d", "#6b7f3a", "#2b1d14"],
    "primary red, blue, yellow": ["#f7f3e8", "#e63946", "#1d4ed8", "#ffcf00"],
    "ice blue and silver": ["#0e1a2b", "#9ec9ff", "#e8f1ff", "#ffffff"],
    "candlelight amber and brown": ["#1b0f07", "#5c3a1e", "#ffb547", "#fff1d6"],
    "lime, cobalt and white": ["#1e3aff", "#0b1a7a", "#c8ff3d", "#ffffff"],
}

_LOUD = {
    "press-start",
    "bungee",
    "monoton",
    "rubik-mono",
    "climate-crisis",
    "ultra",
    "shrikhand",
    "bangers",
    "permanent-marker",
    "silkscreen",
    "sixtyfour",
    "major-mono",
}

_FONT_PAIRS = [
    ("anton", "inter"),
    ("bebas", "dm-sans"),
    ("archivo-black", "space-mono"),
    ("dm-serif", "manrope"),
    ("playfair-italic", "inter"),
    ("fraunces", "rubik"),
    ("instrument-serif-italic", "dm-sans"),
    ("bricolage", "space-grotesk"),
    ("syne", "inter"),
    ("unbounded", "manrope"),
    ("bungee", "rubik"),
    ("permanent-marker", "kalam"),
    ("shrikhand", "poppins"),
    ("righteous", "dm-sans"),
    ("bangers", "luckiest-guy"),
    ("abril", "cormorant"),
    ("gloock", "inter"),
    ("big-shoulders", "space-mono"),
    ("climate-crisis", "archivo"),
    ("press-start", "vt323"),
    ("chakra-petch", "space-grotesk"),
    ("ultra", "special-elite"),
    ("poppins-black", "caveat"),
    ("cormorant-italic", "manrope"),
    ("rubik-mono", "silkscreen"),
    ("teko", "barlow-condensed"),
    ("oswald", "dm-sans"),
    ("lobster", "poppins"),
]


_STICKER_WORDS = {
    "heart": ("love", "heart", "crush", "date", "mum", "mom"),
    "fire": ("hot", "fire", "spicy", "crispy", "insane", "viral"),
    "chili": ("chili", "chilli", "spice", "pepper"),
    "coin": ("money", "paid", "pays", "cost", "cheap", "£", "$", "budget"),
    "cash": ("billion", "million", "rich", "salary", "box office"),
    "clock": ("minute", "hour", "5am", "late", "time", "years", "months", "day"),
    "bulb": ("idea", "think", "trick", "hack", "secret"),
    "trophy": ("win", "won", "best", "record", "champion"),
    "crown": ("king", "queen", "crown", "biggest", "greatest"),
    "rocket": ("launch", "build", "fast", "start"),
    "eyes": ("look", "watch", "nobody", "secret", "noticed"),
    "coffee": ("coffee", "morning", "tired"),
    "egg": ("egg", "breakfast"),
    "pizza": ("pizza", "cheese"),
    "popcorn": ("film", "movie", "cinema", "scene"),
    "film": ("cameo", "trailer", "director"),
    "phone": ("text", "phone", "message", "call"),
    "mic": ("said", "sing", "song", "voice"),
}


def _sticker_for(text: str) -> str | None:
    low = text.lower()
    for name, words in _STICKER_WORDS.items():
        if any(w in low for w in words):
            return name
    return None


def _show_subject(
    design: dict[str, Any], subject: str, visuals: list[str] | None, *, force: bool = False
) -> None:
    """Keep the opening legible across short scenes, transitions and camera moves."""
    if not subject or not design["scenes"]:
        return
    first = design["scenes"][0]
    if staged(first) and any(
        la["kind"] in ("object", "animal")
        or (la["kind"] == "text" and la.get("delay", 0) == 0)
        or (la["kind"] == "character" and la.get("prop", "none") != "none")
        for la in first["layers"]
    ):
        # The scene itself shows it: a label or a sticker pasted on top only gets in the way.
        return
    words = set(re.findall(r"\w+", subject.casefold()))
    for layer in first["layers"]:
        if (
            not force
            and words
            and layer["kind"] == "text"
            and layer.get("delay", 0) == 0
            and layer.get("effect", "none") == "none"
            and layer.get("until", first["seconds"]) >= 1
            and words <= set(re.findall(r"\w+", layer["text"].casefold()))
        ):
            return
    direction = design["direction"]
    # A sentence-long subject was squeezed into an unreadable strip: show its first clause.
    label = " ".join(subject.split())
    if len(label) > 40:
        label = re.split(r"[:;,(]", label)[0].strip() or label
    # A label is a name ("crispy roast potatoes"), never a shot description: reel 41 printed
    # "founder peeling a good idea off a sticky-note wall" over its opening, which read as
    # the script's own notes. Longer subjects rely on the drawing (and the sticker below).
    if len(label.split()) <= 4:
        direction["subjectLabel"] = label
    for phrase in [subject, *(visuals or [])]:
        tokens = re.findall(r"\w+", phrase.casefold())
        for sticker in STICKERS:
            if (
                sticker in tokens
                or sticker + "s" in tokens
                or (sticker == "potato" and "potatoes" in tokens)
            ):
                direction["subjectSticker"] = sticker
                return

    icon = fallback(subject, visuals, direction.get("subject_path"))
    if icon:
        direction["subjectSticker"] = icon


def procedural_design(
    scenes: list[dict[str, Any]],
    *,
    kind: str,
    seed: dict[str, str],
    reel_id: str,
    subject: str = "",
    subject_visuals: list[str] | None = None,
) -> dict[str, Any]:
    rng = random.Random(int(hashlib.sha256(f"design|{reel_id}".encode()).hexdigest(), 16))
    if seed.get("theme"):
        t = colour.theme_palette(seed["theme"])
        pal = [t[0], t[1], t[3], t[2]]  # background, mid, accent, light/ink
    else:
        pal = _SEED_PALETTES.get(seed["palette"]) or next(iter(_SEED_PALETTES.values()))
    display, body = rng.choice(_FONT_PAIRS)
    accent, light, dark = pal[2], pal[3], pal[0]
    motion = seed["motion"]
    effect_pool = {
        "snappy": ["slam", "word-pop", "pop", "stamp", "word-slam"],
        "floaty": ["blur-in", "word-blur", "rise", "fade"],
        "glitchy": ["glitch", "scramble", "flicker", "skew-in"],
        "elastic": ["bounce", "elastic", "wave", "letter-cascade"],
        "typewriter": ["typewriter", "line-stagger", "wipe-right"],
        "cinematic": ["wipe-up", "blur-in", "line-stagger", "fade"],
        "stop-motion": ["stamp", "word-pop", "drop"],
        "editorial": ["line-stagger", "wipe-right", "rise", "split-lines"],
    }
    key = next((k for k in effect_pool if motion.lower().startswith(k)), "snappy")
    effects = effect_pool[key]
    idle = {
        "stop-motion": "jitter",
        "floaty": "float",
        "glitchy": "flicker",
        "elastic": "wiggle",
    }.get(key, rng.choice(["none", "breathe", "float"]))
    if kind == "animation":
        palette = list(colour.theme_palette(seed["theme"])) if seed.get("theme") else pal
        board = storyboard.improvise(
            scenes,
            lead=_lead(reel_id, palette),
            palette=palette,
            place_for=lambda beats: _place_for(beats, reel_id),
            subject=subject,
        )
        board["direction"] = {
            "name": f"{seed['movement'].split(':')[0]} / {seed['palette']}",
            "why": "staged from the script's own directions",
            "palette": palette,
            "texture": "none",
            "furniture": "none",
        }
        return storyboard.compile_board(board, reel_id=reel_id, script=scenes, subject=subject)
    transitions = rng.sample(TRANSITIONS[1:], 4)
    out_scenes = []
    for i, s in enumerate(scenes):
        lines = [ln for ln in s["lines"] if ln.strip()]
        layout = rng.choice(["top", "left", "giant", "card", "lower", "framed", "split-words"])
        bg: dict[str, Any]
        if kind == "real" or (layout == "framed" and s.get("has_media")):
            bg = {"kind": "media", "media": s["media"], "move": rng.choice(MOVES[1:]), "dim": 0.15}
        else:
            bg = rng.choice(
                [
                    {
                        "kind": "media",
                        "media": s["media"],
                        "filter": rng.choice(["duotone", "bw", "faded", "none"]),
                        "duo": [dark, accent],
                        "move": "push",
                        "dim": 0.25,
                    },
                    {"kind": "gradient", "style": rng.choice(GRADIENTS), "colors": pal[:3]},
                    {
                        "kind": "pattern",
                        "pattern": rng.choice(PATTERNS),
                        "colors": [pal[0], pal[1], pal[2]],
                    },
                    {"kind": "world", "world": rng.choice(ABSTRACT), "colors": pal},
                ]
            )
        layers: list[dict[str, Any]] = []
        if layout == "framed" and bg["kind"] != "media":
            layers.append(
                {
                    "kind": "media",
                    "media": s["media"],
                    "x": 160,
                    "y": 760,
                    "w": 760,
                    "h": 640,
                    "frame": rng.choice(FRAMES[1:]),
                    "rotate": rng.uniform(-5, 5),
                    "effect": "pop",
                    "move": "push",
                }
            )
        on_busy = bg["kind"] in ("media", "world", "split")
        for li, line in enumerate(lines):
            first = i == 0 and li == 0
            words = line.split()
            size = 150 if len(words) <= 4 else 112 if len(words) <= 8 else 84
            if layout == "giant" and li == 0:
                size = 190 if len(words) <= 3 else 140
            x, w, align = 90, 840, "center"
            y = 330 + li * 300
            if layout == "left":
                align, x, w = "left", 90, 760
            elif layout == "lower":
                y = 1050 - (len(lines) - 1 - li) * 200
            plate = "none"
            if on_busy:
                plate = rng.choice(["box", "highlight", "none", "tape", "glass"])
            layer = {
                "kind": "text",
                "text": line,
                "x": x,
                "y": y,
                "w": w,
                "max_h": 520,
                # Loud display faces only carry short lines; long ones get the reading face.
                "font": display if li == 0 and (len(words) <= 6 or display not in _LOUD) else body,
                "size": size if li == 0 else size * 0.7,
                "color": dark if plate in ("box", "tape") else light,
                "plate": plate,
                "plate_color": light if plate in ("box", "tape") else accent,
                "shadow": "soft"
                if on_busy and plate == "none"
                else rng.choice(["none", "hard", "lift"]),
                "shadow_color": dark,
                "stroke": dark if on_busy and plate == "none" else None,
                "stroke_width": 6 if on_busy and plate == "none" else None,
                "align": align,
                "case": rng.choice(["as_written", "upper", "lower"]),
                "rotate": rng.choice([0, 0, -3, 2]) if layout != "left" else 0,
                "emphasis": [max(words, key=len)] if words else [],
                "emphasis_color": accent,
                "emphasis_style": rng.choice(["colour", "highlight", "underline", "font"]),
                "emphasis_font": rng.choice(
                    ["playfair-italic", "permanent-marker", "fraunces-italic"]
                ),
                "effect": "settle" if first else rng.choice(effects),
                "delay": 0 if first else round(0.15 + li * 0.5, 2),
                "duration": 0.6,
                "idle": idle,
            }
            layers.append({k: v for k, v in layer.items() if v is not None})
        if rng.random() < 0.5 and lines:
            layers.append(
                {
                    "kind": "shape",
                    "shape": rng.choice(
                        ["underline-scribble", "arrow", "sparkle", "star", "circle-scribble"]
                    ),
                    "x": rng.choice([120, 600]),
                    "y": 260 + len(lines) * 300,
                    "w": 300,
                    "h": 120,
                    "color": accent,
                    "draw": True,
                    "delay": 0.5,
                    "duration": 0.7,
                }
            )
        sticker = _sticker_for(" ".join(lines))
        if sticker and kind != "real" and rng.random() < 0.6:
            layers.insert(
                0,
                {
                    "kind": "sticker",
                    "sticker": sticker,
                    "x": rng.choice([200, 880]),
                    "y": rng.choice([300, 1450]),
                    "size": rng.choice([200, 240, 280]),
                    "rotate": rng.uniform(-14, 14),
                    "loop": rng.choice(["bob", "wiggle", "float", "pulse"]),
                    "delay": round(0.3 + rng.random() * 0.6, 2),
                },
            )
        atmo = []
        if rng.random() < 0.35:
            atmo.append(
                {
                    "kind": rng.choice(
                        [
                            "dust",
                            "sparks",
                            "rain",
                            "snow",
                            "fireflies",
                            "light-leak",
                            "bokeh",
                            "confetti",
                        ]
                    ),
                    "intensity": 0.6,
                }
            )
        out_scenes.append(
            {
                "beat": i,
                "background": bg,
                "atmosphere": atmo,
                "layers": layers,
                "transition": "cut" if i == 0 else transitions[i % len(transitions)],
                "camera": rng.choice(["none", "push", "drift", "pull"]),
            }
        )
    design = {
        "direction": {
            "name": f"{seed['movement'].split(':')[0]} / {seed['palette']}",
            "why": "procedural design from the reel's creative seed",
            "palette": pal,
            "texture": rng.choice(["none", "grain", "none", "halftone", "dust"]),
            "furniture": rng.choice(["none", "none", "progress-bar", "corner-marks", "border"]),
        },
        "scenes": out_scenes,
    }

    _show_subject(design, subject, subject_visuals)
    return design


# ---- police ----------------------------------------------------------------------------

_HEX = re.compile(r"^#[0-9a-fA-F]{3,8}$|^rgba?\([\d\s.,%]+\)$|^[a-z]{3,20}$")


def _colour(value: Any, fallback: str | None = None) -> str | None:
    if isinstance(value, str) and _HEX.match(value.strip()):
        return value.strip()
    return fallback


def _num(value: Any, lo: float, hi: float, fallback: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return fallback
    if math.isnan(v):
        return fallback
    return min(max(v, lo), hi)


def _pick(value: Any, allowed: list[str] | set[str], fallback: str) -> str:
    return value if isinstance(value, str) and value in allowed else fallback


_SVG_BAD = re.compile(
    r"<\s*(script|foreignObject|iframe|object|embed|image|use|a|link|meta)\b[^>]*>(.*?<\s*/\s*\1\s*>)?",
    re.IGNORECASE | re.DOTALL,
)


#: Characters of one drawing. Anything longer is dropped, so a sheet's drawings must fit (sheet._CHARS).
MOST_SVG = 130_000


def sanitize_svg(markup: str) -> str | None:
    """Keep drawing and CSS animation; drop scripts, events, links and external fetches."""

    m = re.search(r"<svg\b.*</svg\s*>", markup or "", re.IGNORECASE | re.DOTALL)
    if not m or len(m.group(0)) > MOST_SVG:
        return None
    s = m.group(0)
    s = _SVG_BAD.sub("", s)
    s = re.sub(r"\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", s, flags=re.IGNORECASE)
    s = re.sub(
        r"(href|xlink:href)\s*=\s*(\"(?!#)[^\"]*\"|'(?!#)[^']*')", "", s, flags=re.IGNORECASE
    )
    s = re.sub(r"url\(\s*['\"]?(?!#)[^)]*\)", "none", s, flags=re.IGNORECASE)
    s = re.sub(r"@import[^;]*;", "", s, flags=re.IGNORECASE)
    s = re.sub(r"javascript:", "", s, flags=re.IGNORECASE)
    if not re.search(r"viewBox", s[:400], re.IGNORECASE):
        s = re.sub(r"<svg\b", '<svg viewBox="0 0 1080 1920"', s, count=1, flags=re.IGNORECASE)
    s = re.sub(r"<svg\b", '<svg width="100%" height="100%" ', s, count=1, flags=re.IGNORECASE)
    return s


def _words(text: str) -> list[str]:
    text = text.lower().replace("\u2019", "'")
    text = re.sub(r"(?<=\d),(?=\d)", "", text)  # 5,343 reads as 5343, like a counter shows it
    text = re.sub(r"(\d)([a-z])", r"\1 \2", text)  # 200c / 200°c read the same
    return [w for w in re.sub(r"[^\w\s']", " ", text).split() if w]


_FILLER = {"the", "a", "an", "in", "on", "of", "to", "and", "it", "is", "at", "for", "so"}
_MUST = {
    "no",
    "not",
    "never",
    "don't",
    "dont",
    "can't",
    "cant",
    "won't",
    "wont",
    "isn't",
    "wasn't",
    "weren't",
    "didn't",
    "doesn't",
    "nobody",
    "nothing",
    "none",
    "without",
}


def _line_shown(line: list[str], shown: set[str]) -> bool:
    """A line is on screen when its negations and numbers all are, and nearly all its other
    words. Designs may reorder ("F" badge beside the name) or drop filler; they may not
    drop a "never" or change a number."""

    if any(w not in shown for w in line if w in _MUST or w.isdigit()):
        return False
    content = [w for w in line if w not in _FILLER]
    return not content or sum(w in shown for w in content) / len(content) >= 0.75


def police_design(
    design: dict[str, Any],
    scenes: list[dict[str, Any]],
    *,
    media_count: int,
    kind: str = "text",
    subject: str = "",
    subject_visuals: list[str] | None = None,
    force_subject: bool = False,
    looks: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Repair a design so it always renders and always shows the script. Returns notes."""

    notes: list[str] = []
    if design.get("kit"):
        return kits.police(design, scenes), notes
    if design.get("neon"):
        return neon.police(design, scenes), notes
    explained = kind == "animation" and bool(design.get("explain"))
    if kind == "animation" and not explained:
        design = draw_the_stills(design, scenes, notes, subject=subject)
        colours = [c for c in (design.get("direction") or {}).get("palette") or [] if _colour(c)]
        # A plan filled in box by box (form.py) says everything itself. Adding what single words of
        # the script seem to ask for put a mug beside "cup the garlic".
        whole = bool(design.get("exact"))
        if not whole:
            staging.stage(design["scenes"], scenes, colours or colour.theme_palette("newsprint"), notes)  # fmt: skip
        if not whole and subject and design["scenes"] and scenes:
            staging.show_subject(design["scenes"][0], subject, scenes[0], notes)
    direction = dict(design.get("direction") or {})
    palette = [c for c in (_colour(c) for c in direction.get("palette") or []) if c][:6]
    if kind == "animation":
        palette = [c for c in palette if colour.lum(c) is not None]
    if kind == "animation" and palette:
        palette += colour.theme_palette("newsprint")[len(palette) :]
    elif tuple(palette) not in colour.THEMES.values():
        # Every reel follows one of the colour systems (roles: bg, surface, ink, accent...).
        palette = colour.theme_palette(colour.pick_theme(str(direction.get("name") or "")))
    style = None
    if kind == "animation" and looks is not None:
        asked = direction.get("style")
        style = styles.settle(
            asked if isinstance(asked, dict) else None,
            home_look=looks.get("home"),
            chosen=looks.get("chosen"),
            key=str(direction.get("name") or ""),
            recent=looks.get("recent"),
        )
        if design.get("explain") and not looks.get("chosen"):
            # A picture that explains something is known by its colours: leaves green, embers red.
            style["colours"] = "natural"
        style["palette"] = list(palette)
    direction = {
        "subject_path": direction.get("subject_path"),
        "name": str(direction.get("name") or "untitled")[:80],
        "why": str(direction.get("why") or "")[:240],
        "palette": palette,
        "texture": _pick(direction.get("texture"), TEXTURES, "none"),
        "furniture": _pick(direction.get("furniture"), FURNITURE, "none"),
    }
    if explained:
        if style:
            direction["style"] = style
        direction.pop("subject_path", None)
        return explain.police(design, scenes, direction), notes
    by_beat: dict[int, dict[str, Any]] = {}
    for sc in design.get("scenes") or []:
        try:
            b = int(sc.get("beat", len(by_beat)))
        except (TypeError, ValueError):
            b = len(by_beat)
        if 0 <= b < len(scenes) and b not in by_beat:
            by_beat[b] = sc
    out_scenes = []
    earlier: list[str] = []
    for i, spec in enumerate(scenes):
        spec = {**spec, "earlier": list(earlier), "exact": bool(design.get("exact"))}
        earlier += list(spec["lines"])
        sc = by_beat.get(i)
        if sc is None and out_scenes:
            # Carry on in the reel's own look: the last scene's place, with this beat's lines
            # in its type (characters stay too, so the cast doesn't vanish).
            notes.append(f"scene {i} missing: continued the previous scene's look")
            prev = by_beat.get(i - 1) or {}
            keep = [la for la in prev.get("layers") or [] if la.get("kind") == "character"]
            sc = {
                "beat": i,
                "background": prev.get("background"),
                "layers": keep,
                "atmosphere": prev.get("atmosphere") or [],
                "transition": "fade",
            }
            by_beat[i] = sc
        if sc is None:
            notes.append(f"scene {i} missing: drew a plain one")
            sc = procedural_design(
                [spec], kind="text", seed=creative_seed(f"fill{i}"), reel_id=f"fill{i}"
            )["scenes"][0]
        out_scenes.append(_police_scene(sc, spec, i, palette, media_count, notes))
        shots = [q["at"] for q in out_scenes[-1].get("shots") or [] if q["at"] > 0]
        out_scenes[-1]["cuts"] = shots or _rhythm(sc.get("cuts"), out_scenes[-1])
    _cast_continuity(out_scenes)
    _frame_zero(out_scenes)
    _open_strong(out_scenes)
    _loop_end(out_scenes)
    if style:
        direction["style"] = style
        for scene in out_scenes:
            for la in scene["layers"]:
                if la["kind"] == "character":
                    la["line_color"] = style["ink"]
    out = {"direction": direction, "scenes": out_scenes}
    colour.harmonise(out, palette, notes, _LOUD, free=kind == "animation")
    if kind == "animation":
        make_it_move(out_scenes, notes)
    _show_subject(out, subject, subject_visuals, force=force_subject)
    direction.pop("subject_path", None)
    if direction.get("subjectLabel"):
        notes.append("Added the subject to the opening")
    return out, notes


# Words that put an animation reel in one of the drawn places.
_PLACE_WORDS = {
    "kitchen": (
        "potato",
        "potatoes",
        "apple",
        "roast",
        "cook",
        "pasta",
        "pan",
        "fridge",
        "recipe",
        "sauce",
        "bake",
        "egg",
        "dinner",
        "kitchen",
        "oven",
        "food",
        "noodle",
        "rice",
        "toast",
        "butter",
    ),
    "bedroom": ("bed", "sleep", "night", "2am", "3am", "alarm", "pillow", "lamp", "dark"),
    "office": (
        "desk",
        "laptop",
        "boss",
        "meeting",
        "email",
        "founder",
        "startup",
        "work",
        "office",
        "order",
        "client",
        "typing",
        "budget",
    ),
    "cafe": ("coffee", "cafe", "latte", "date", "barista", "brunch"),
    "stage": ("stage", "crowd", "sing", "show", "mic", "audience", "concert"),
    "park": ("park", "dog", "walk", "tree", "picnic"),
    "street": ("street", "city", "bus", "shop", "road", "car"),
    "classroom": ("school", "teacher", "class", "exam", "homework", "lesson"),
    "gym": ("gym", "workout", "lift", "run", "rep", "protein"),
    "beach": ("beach", "sea", "sun", "holiday", "swim", "waves"),
}
# Places that suit a story which names none.
ANYWHERE = ["street", "living-room", "cafe", "park", "kitchen", "office", "rooftop", "studio"]
_CARD_FURNITURE = {"list", "counter", "chart", "card", "tier", "scoreboard"}
_PICTURE_BACKGROUNDS = {"media", "split", "grid"}


def _place_for(scenes: list[dict[str, Any]], key: str) -> str:
    text = " ".join(
        " ".join([*s.get("lines", []), str(s.get("said") or ""), str(s.get("picture") or "")])
        for s in scenes
    ).lower()
    named = staging.named_place(text)
    if named:
        return named
    words = set(re.findall(r"[a-z0-9]+", text))
    best = max(_PLACE_WORDS, key=lambda p: sum(w in words for w in _PLACE_WORDS[p]))
    if any(w in words for w in _PLACE_WORDS[best]):
        return best
    return ANYWHERE[int(hashlib.sha256(key.encode()).hexdigest(), 16) % len(ANYWHERE)]


def _lead(key: str, palette: list[str]) -> dict[str, Any]:
    rng = random.Random(int(hashlib.sha256(("lead" + key).encode()).hexdigest(), 16))
    return {
        "kind": "character",
        "x": 220,
        "y": staging.FEET - 800,
        "w": 420,
        "h": 820,
        "facing": "right",
        "hair": rng.choice(CHAR_HAIR),
        "skin": rng.choice(SKIN_TONES),
        "hair_color": rng.choice(["#2b1d14", "#111111", "#8d5524", "#e0b04a"]),
        "top_color": (palette[3] if len(palette) > 3 else "#4a6cff"),
        "accessory": rng.choice(["none", "none", "glasses", "earrings", "headphones", "scarf"]),
        "outfit": rng.choice(
            ["tee", "hoodie", "sweater", "shirt", "jacket", "stripes", "overalls"]
        ),
        "build": rng.choice(CHAR_BUILDS),
    }


def _acting(spec: dict[str, Any], index: int, total: int) -> list[dict[str, Any]]:
    """What the lead does in a beat: speaks the narration, then reacts to the turn."""

    seconds = float(spec.get("seconds") or 3.0)
    words = " ".join([*spec.get("lines", []), str(spec.get("said") or "")]).lower()
    if "?" in words or "why" in words or "how" in words:
        then, face = "think", "neutral"
    elif any(w in words for w in ("no ", "broke", "fell", "tipped", "dry", "black", "lost")):
        then, face = "shock", "surprised"
    elif index == total - 1:
        then, face = "clap" if "!" in words else "nod", "happy"
    else:
        then, face = ("point", "shrug", "nod", "laugh")[index % 4], "happy"
    first = "talk" if spec.get("said") else ("wave" if index == 0 else "idle")
    return [
        {"at": 0, "action": first, "expression": "neutral" if first == "talk" else "happy"},
        {"at": round(seconds * 0.55, 2), "action": then, "expression": face},
    ]


def draw_the_stills(
    design: dict[str, Any], scenes: list[dict[str, Any]], notes: list[str], *, subject: str = ""
) -> dict[str, Any]:
    """An animation reel is drawn, and something in every scene acts.

    A scene the designer already animated (a character, an animal, its own drawing) keeps its
    composition. Pictures are taken out, and a scene left with nothing acting becomes a drawn
    place with the reel's lead character in it. This was removed once (PR 108) and animation
    reels went straight back to still pictures with moving words (REEL_0039).
    """

    design = json.loads(json.dumps(design))
    raw = [sc for sc in design.get("scenes") or [] if isinstance(sc, dict)]
    direction = design.get("direction") or {}
    key = str(direction.get("name") or "") + json.dumps([s.get("lines") for s in scenes])
    palette = [c for c in (_colour(c) for c in direction.get("palette") or []) if c]
    lead = next(
        (
            dict(la)
            for sc in raw
            for la in sc.get("layers") or []
            if isinstance(la, dict) and la.get("kind") == "character"
        ),
        None,
    ) or _lead(key, palette)
    for timed in ("actions", "action", "voice", "delay", "until", "exit"):
        lead.pop(timed, None)
    place = next(
        (
            sc["background"]["world"]
            for sc in raw
            if isinstance(sc.get("background"), dict)
            and sc["background"].get("kind") == "world"
            and sc["background"].get("world") in PLACES
        ),
        None,
    ) or _place_for([*scenes, {"lines": [subject]}], key)
    changed = 0
    for i, sc in enumerate(raw):
        try:
            b = int(sc.get("beat", i))
        except (TypeError, ValueError):
            b = i
        spec = scenes[b] if 0 <= b < len(scenes) else {"seconds": 3.0, "lines": []}
        everything = [la for la in sc.get("layers") or [] if isinstance(la, dict)]
        layers = [la for la in everything if la.get("kind") != "media"]
        bg = sc.get("background") if isinstance(sc.get("background"), dict) else {}
        pictured = len(layers) < len(everything) or bg.get("kind") in _PICTURE_BACKGROUNDS
        acts = any(_acts(la) for la in layers)
        keep = bg.get("kind") == "world" or (acts and bg.get("kind") not in _PICTURE_BACKGROUNDS)
        if not keep or not bg.get("kind"):
            colours = {"colors": bg["colors"]} if bg.get("colors") else {}
            sc["background"] = {"kind": "world", "world": place, **colours}
        if not acts:
            # The lead takes the lower half: infographic furniture (lists, counters,
            # charts) makes way, and the words stay up top.
            layers = [la for la in layers if la.get("kind") not in _CARD_FURNITURE]
            layers.append({**lead, "actions": _acting(spec, b, len(scenes))})
        if pictured or not acts:
            changed += 1
        sc["layers"] = layers
    design["scenes"] = raw
    if changed:
        notes.append(f"animation: {changed} still scenes redrawn in the {place}")
    return design


def _acts(layer: dict[str, Any]) -> bool:
    return layer.get("kind") in ("character", "animal", "svg", "object", "explain", "neon")


def still_scenes(design: dict[str, Any]) -> list[int]:
    """Scenes of a finished design that show a picture or have nothing drawn acting in them."""

    return [
        i
        for i, scene in enumerate(design["scenes"])
        if scene["background"]["kind"] in _PICTURE_BACKGROUNDS
        or any(la["kind"] == "media" for la in scene["layers"])
        or not any(_acts(la) for la in scene["layers"])
    ]


def staged(scene: dict[str, Any]) -> bool:
    """A scene that happens somewhere: the renderer blocks and films it (toon/Stage.tsx)."""

    bg = scene.get("background") or {}
    return (bg.get("kind") == "world" and bg.get("world") in PLACES) or any(
        la.get("kind") in ("character", "object", "animal", "explain") for la in scene.get("layers") or []
    )


def make_it_move(scenes: list[dict[str, Any]], notes: list[str]) -> None:
    """Animate the surviving artwork after layout repairs, without replacing it."""
    # These renderers apply continuous layer motion. A camera move alone
    # does nothing to a solid background, and an SVG may be entirely static.
    movable = {"shape", "svg", "media", "note", "counter", "card", "chart", "wordwall", "text"}
    for index, scene in enumerate(scenes):
        if scene["background"]["kind"] == "world" or staged(scene):
            continue
        layers = [
            layer
            for layer in scene["layers"]
            if not layer.get("delay")
            and (layer.get("until") or scene["seconds"]) >= scene["seconds"]
        ]
        if any(layer["kind"] in ("character", "animal") for layer in layers):
            continue
        targets = [layer for layer in layers if layer["kind"] in movable]
        if any(
            layer.get("idle") not in (None, "none") or "@keyframes" in layer.get("markup", "")
            for layer in targets
        ):
            continue
        if targets:
            # Prefer the illustration to the words. Keep the motion bounded
            # even for a single long scene.
            target = min(
                targets,
                key=lambda layer: (
                    layer["kind"] not in {"svg", "shape", "media"},
                    layer["kind"] == "text",
                ),
            )
            target["idle"] = "float"
        elif not scene["atmosphere"]:
            scene["atmosphere"].append({"kind": "sparks", "intensity": 0.5})
        else:
            continue
        notes.append(f"animation: added continuous motion to scene {index}")


# The edit rhythm (research 2026-12-20): on a reel something visibly changes every 1-2
# seconds. A scene that would sit still longer gets editor's cuts: hard punch-ins and back
# out on the same picture, the jump cut every short-form editor uses.
MAX_STILL = 2.2  # the longest stretch with nothing new on screen
_CUT_EDGE = 0.6  # no cut in the first or last moments of a scene


def _changes(scene: dict[str, Any]) -> list[float]:
    """Moments in a scene where something new appears or moves."""

    out = [0.0]
    for la in scene["layers"]:
        if float(la.get("delay") or 0) > 0.25:
            out.append(float(la["delay"]))
        for act in la.get("actions") or []:
            if float(act.get("at") or 0) > 0.25:
                out.append(float(act["at"]))
        for m in la.get("messages") or []:
            if float(m.get("at") or 0) > 0.25:
                out.append(float(m["at"]))
        if la.get("kind") == "list" and la.get("items"):
            step = float(la.get("stagger") or 0.5)
            out += [float(la.get("delay") or 0) + k * step for k in range(len(la["items"]))]
    return sorted(out)


def _rhythm(asked: Any, scene: dict[str, Any]) -> list[float]:
    """The scene's edit points: the designer's (kept sane) plus any needed so nothing sits
    still longer than MAX_STILL."""

    seconds = float(scene["seconds"])
    cuts = sorted(
        {
            round(float(c), 2)
            for c in (asked if isinstance(asked, list) else [])[:8]
            if isinstance(c, int | float) and _CUT_EDGE <= float(c) <= seconds - _CUT_EDGE
        }
    )
    spaced: list[float] = []
    for c in cuts:
        if not spaced or c - spaced[-1] >= 0.9:
            spaced.append(c)
    marks = sorted({*_changes(scene), *spaced, seconds})
    for a, b in itertools.pairwise(list(marks)):
        gap = b - a
        if gap <= MAX_STILL:
            continue
        n = math.ceil(gap / MAX_STILL) - 1
        for k in range(1, n + 1):
            at = round(a + gap * k / (n + 1), 2)
            if _CUT_EDGE <= at <= seconds - _CUT_EDGE * 0.5:
                spaced.append(at)
    return sorted(set(spaced))


def _frame_zero(scenes: list[dict[str, Any]]) -> None:
    """The first frame is the thumbnail and the scroll-stopper: scene 0's pictures (people,
    animals, objects, cards) are already there on frame 1, not still arriving."""

    if not scenes:
        return
    for la in scenes[0]["layers"]:
        pictured = la["kind"] in (
            "character",
            "animal",
            "object",
            "sticker",
            "svg",
            "shape",
            "media",
        )
        if pictured and float(la.get("delay") or 0) < 0.6:
            la["delay"] = 0
            if la.get("effect") not in VISIBLE_AT_ZERO:
                la["effect"] = "none"
    scenes[0]["transition"] = "cut"


# Moves that need the whole body in the picture, so the first shot may stay further back.
WHOLE_BODY = {"walk", "walk-sad", "march", "sneak", "run", "chase", "jump", "hop", "pounce", "dance", "cheer", "celebrate", "trip", "fall", "collapse", "throw", "push", "pull", "give", "handshake", "high-five", "hug", "bow", "hide", "kneel", "float", "fly", "swim", "roll", "sit", "lie", "flop", "sleep", "stretch", "meditate", "fetch"}  # fmt: skip
OPENING_HOLD = 1.6  # the longest the first picture holds while someone is doing something in it
OPENING_STILL = 1.2  # and when nothing in it is


def _open_strong(scenes: list[dict[str, Any]]) -> None:
    """The first seconds of a staged reel: already doing it, close enough to read at a glance,
    and on to the next picture before a thumb moves. What happens is still the designer's.

    Real reels opened on a small figure standing about, or an object nobody touched, for up to
    2.5 seconds (2026-12-24), although the designer is asked for the opposite."""

    if not scenes or not staged(scenes[0]):
        return
    scene = scenes[0]
    scene["opening"] = True  # the renderer's own shots open the same way (toon/shots.ts)
    seconds = float(scene["seconds"])
    cast = [la for la in scene["layers"] if la["kind"] in ("character", "animal")]
    for la in cast:
        acts = sorted(la.get("actions") or [], key=lambda a: a["at"])
        # Standing about first, then doing something: start with the doing. A reaction waits
        # for the words that cause it.
        if (
            len(acts) > 1
            and acts[0]["action"] == "idle"
            and acts[1]["at"] <= OPENING_STILL
            and (acts[1].get("target") or acts[1]["action"] in WHOLE_BODY)
        ):
            la["actions"] = [{**acts[1], "at": 0}, *acts[2:]]
    shots = scene.get("shots")
    if not shots:
        return
    first = shots[0]
    early = {a["action"] for la in cast for a in la.get("actions") or [] if float(a["at"]) < 1.0}
    # Two people fill the width already; a wall of notes is the picture.
    crowd = len(cast) > 1 or any(
        la["kind"] == "object" and (la.get("many") or 1) > 1 for la in scene["layers"]
    )
    ids = {str(la.get("id") or "lead") for la in cast}
    touched = {a.get("target") for la in cast for a in la.get("actions") or []}
    # Words on a screen or a sign nobody touches would be cut off by a closer shot.
    crowd = crowd or any(
        la["kind"] == "object" and la.get("says") and la.get("id") not in touched
        for la in scene["layers"]
    )
    if first["size"] == "wide" and (cast or first.get("on") != "place"):
        first["size"] = "full"
    if (
        first["size"] == "full"
        and cast
        and not crowd
        and not early & WHOLE_BODY
        and first.get("on") in {*ids, "both", "all", None}
    ):
        first["size"] = "medium"
    if len(shots) > 1 and (shots[1]["size"], shots[1].get("on")) == (
        first["size"],
        first.get("on"),
    ):
        shots[1]["size"] = "close" if first["size"] == "medium" else "medium"
    busy = early - {"idle"} or any(
        float(m["at"]) + float(m.get("seconds") or 0.6) > 0.8 and float(m["at"]) < 1.0
        for la in scene["layers"]
        for m in la.get("moves") or []
    )
    hold = OPENING_HOLD if busy else OPENING_STILL
    # Two guards turned to dust while the camera was already on somebody's face.
    hold = max([hold, *(float(m["at"]) + 0.9 for la in scene["layers"] for m in [*(la.get("moves") or []), *(la.get("fx") or [])] if m.get("do") in ("crumble", "explode"))])  # fmt: skip
    then = shots[1]["at"] if len(shots) > 1 else seconds
    if then <= hold + 0.2 or seconds < hold + 0.6:
        return
    after = shots[2]["at"] if len(shots) > 2 else seconds
    # A cut planned for something that happens then stays with it.
    meant = any(
        abs(float(x["at"]) - then) < 0.45
        for la in scene["layers"]
        for x in [*(la.get("actions") or []), *(la.get("moves") or [])]
    )
    if len(shots) > 1 and not meant and after - hold <= 2.7:
        shots[1]["at"] = hold
    else:
        at = hold if then - hold >= 0.9 else round(then / 2, 2)
        sizes = {"wide": "full", "full": "medium", "medium": "close"}
        size = sizes.get(first["size"], "full")
        if len(shots) > 1 and (shots[1]["size"], shots[1].get("on")) == (size, first.get("on")):
            size = "full" if size == "close" else "close"  # not the same picture twice running
        look = {**first, "at": at, "size": size, "move": "push"}
        if len(cast) > 1 and first.get("on") in ("both", "all"):
            doing = [la for la in cast if (la.get("actions") or [{}])[0].get("action") != "idle"]
            look["on"] = str((doing or cast)[0].get("id") or "lead")
            look["size"] = "close"
        shots.insert(1, look)
    scene["cuts"] = [q["at"] for q in shots if q["at"] > 0]


def _loop_end(scenes: list[dict[str, Any]]) -> None:
    """The reel loops: nothing fades or leaves at the very end of the last scene, so the
    restart reads as the reel carrying on rather than a new start after an ending."""

    if not scenes:
        return
    last = scenes[-1]
    end = float(last["seconds"])
    for la in last["layers"]:
        until = float(la.get("until") or end)
        if not la.get("exit") or until < end - 0.8:
            continue
        # A layer making way for one that arrives after it (a line replaced by the next)
        # keeps its exit: only what would leave an empty frame at the loop stays on.
        replaced = any(
            other is not la and float(other.get("delay") or 0) >= until - 0.3
            for other in last["layers"]
        )
        if not replaced:
            la.pop("exit", None)
            la.pop("until", None)


def _cast_continuity(scenes: list[dict[str, Any]]) -> None:
    """A character who was already on screen in the last scene doesn't re-enter on a cut:
    same person (hair, top, skin) carries straight on, so the cast feels continuous."""

    def who(la: dict[str, Any]) -> tuple[Any, ...]:
        return (la.get("hair"), la.get("top_color"), la.get("skin"))

    for prev, cur in itertools.pairwise(scenes):
        before = {who(la) for la in prev["layers"] if la["kind"] == "character"}
        for la in cur["layers"]:
            if la["kind"] == "character" and who(la) in before:
                if la.get("effect") in (None, "none") and float(la.get("delay") or 0) > 0:
                    continue  # gone from the last picture and coming in through a door in this one
                la["effect"] = "none"
                la["delay"] = 0


def _police_scene(
    sc: dict[str, Any],
    spec: dict[str, Any],
    index: int,
    palette: list[str],
    media_count: int,
    notes: list[str],
) -> dict[str, Any]:
    seconds = float(spec["seconds"])
    bg = dict(sc.get("background") or {})
    kind = _pick(
        bg.get("kind"),
        ["media", "gradient", "solid", "pattern", "world", "split", "grid"],
        "gradient",
    )
    bg_out: dict[str, Any] = {"kind": kind}
    colours = [c for c in (_colour(c) for c in bg.get("colors") or []) if c][:6]
    if colours:
        bg_out["colors"] = colours
    if kind in ("media", "split"):
        m = int(_num(bg.get("media", spec["media"]), 0, max(0, media_count - 1), spec["media"]))
        if media_count == 0:
            bg_out = {"kind": "gradient", "colors": palette[:3]}
        else:
            bg_out["media"] = m
            if kind == "split":
                bg_out["media2"] = int(_num(bg.get("media2", m), 0, media_count - 1, m))
                bg_out["split"] = _pick(
                    bg.get("split"), ["vertical", "horizontal", "diagonal"], "horizontal"
                )
    if kind == "grid":
        tiles = [
            int(_num(m, 0, max(0, media_count - 1), 0))
            for m in (bg.get("tiles") or [])[:4]
            if isinstance(m, int | float)
        ]
        if media_count == 0:
            bg_out = {"kind": "gradient", "colors": palette[:3]}
        else:
            bg_out["tiles"] = tiles if len(tiles) >= 2 else [spec["media"], spec["media"]]
            bg_out["gutter"] = _num(bg.get("gutter", 14), 0, 60, 14)
            bg_out["radius"] = _num(bg.get("radius", 0), 0, 60, 0)
    if kind == "world":
        world = (
            bg.get("world") if bg.get("world") in WORLDS else staging.place_name(bg.get("world"))
        )
        bg_out["world"] = world or "blobs"
        if bg_out["world"] in PLACES and bg.get("time") in staging.TIMES:
            bg_out["time"] = bg["time"]
        if bg_out["world"] == places.NAME:
            bg_out["made"] = places.police(bg.get("made"))
    if kind == "pattern":
        bg_out["pattern"] = _pick(bg.get("pattern"), PATTERNS, "dots")
    if kind == "gradient":
        bg_out["style"] = _pick(bg.get("style"), GRADIENTS, "linear")
        if bg.get("angle") is not None:
            bg_out["angle"] = _num(bg.get("angle"), -720, 720, 160)
    for key, allowed in (("filter", FILTERS), ("move", MOVES)):
        if bg.get(key):
            bg_out[key] = _pick(bg.get(key), allowed, "none")
    if bg.get("duo"):
        duo = [c for c in (_colour(c) for c in bg["duo"]) if c][:2]
        if len(duo) == 2:
            bg_out["duo"] = duo
    for key, lo, hi in (("dim", 0, 0.85), ("blur", 0, 40), ("speed", 0.1, 4)):
        if bg.get(key) is not None:
            bg_out[key] = _num(bg.get(key), lo, hi, lo)

    atmos = []
    for a in (sc.get("atmosphere") or [])[:3]:
        if isinstance(a, dict) and a.get("kind") in ATMOSPHERES:
            item = {"kind": a["kind"], "intensity": _num(a.get("intensity", 0.6), 0.05, 1, 0.6)}
            if _colour(a.get("color")):
                item["color"] = _colour(a.get("color"))
            atmos.append(item)

    layers = []
    for raw in (sc.get("layers") or [])[:24]:
        if not isinstance(raw, dict):
            continue
        layer = _police_layer(raw, seconds, palette, media_count)
        if layer is not None:
            layers.append(layer)
    if bg_out.get("world") in PLACES and bg.get("front") in staging.FRONTS[1:]:
        line = staging.front_line(layers)
        if line:
            bg_out.update(front=bg["front"], front_y=line[0], front_x=line[1])
    # Stickers decorate: they sit under the words, never over them.
    layers.sort(key=lambda la: la["kind"] != "sticker")

    here = staged({"background": bg_out, "layers": layers})
    if here:
        _known_targets(layers, bg_out)
    _keep_script(layers, spec, index, palette, bg_out, notes, spoken=here)
    if here:
        _on_the_glass(layers, seconds)
    else:
        _no_collisions(layers, seconds)
    if index == 0:
        _hook_visible(layers, spec["lines"][0] if spec["lines"] else "")
    busy = not here and bg_out["kind"] in ("media", "split", "world", "pattern")
    for layer in layers:
        if layer["kind"] == "text" and layer.get("plate") in ("speech", "thought", "shout"):
            layer["shadow"] = "none"
            layer.pop("stroke", None)
            layer.pop("stroke_width", None)
            layer.pop("gradient", None)
        elif layer["kind"] == "text" and busy:
            _readable(layer, palette)
    if not here:
        _contrast(layers, bg_out, palette)
    _scrim(layers, bg_out, bg.get("scrim"))
    out = {
        "seconds": round(seconds, 3),
        "background": bg_out,
        "atmosphere": atmos,
        "layers": layers,
        "transition": _pick(sc.get("transition"), TRANSITIONS, "cut") if index else "cut",
        "camera": _pick(sc.get("camera"), CAMERAS, "none"),
    }
    if here:
        shots = _police_shots(sc.get("shots"), layers, seconds, spec.get("talk") or [], spec.get("quiet") or [])
        if shots:
            out["shots"] = shots
    if out["camera"] in FIGURE_CAMERAS and not any(
        lay.get("kind") in ("character", "animal") for lay in layers
    ):
        out["camera"] = "push"  # nobody to frame
    if sc.get("footage"):
        out["footage"] = True
    if _colour(sc.get("tint")):
        out["tint"] = _colour(sc.get("tint"))
    return out


# Whoever is watching the reel: a person can talk, point or wave straight at them.
VIEWER = {"camera", "viewer", "the-viewer", "audience", "us", "you", "lens"}


#: What people pick, and what it is picked from.
_GROWS_ON = {
    "tomato": ("tomato-plant",),
    "chilli": ("chilli-plant",),
    "pepper": ("pepper-plant",),
    "strawberry": ("strawberry-plant",),
    "apple": ("apple-tree",),
    "orange": ("orange-tree",),
    "lemon": ("lemon-tree",),
    "flower": ("rose-bush",),
}


def _known_targets(layers: list[dict[str, Any]], bg: dict[str, Any]) -> None:
    """Every hand reaches for something that is there: a thing an act names and the scene
    lacks is put in; one that can't be drawn is forgotten."""

    ids = {str(la["id"]) for la in layers if la.get("id")}
    kinds = {staging.thing_name(la.get("thing")) for la in layers if la["kind"] == "object"}
    held = {staging.thing_name(la.get("prop")) for la in layers if la["kind"] in ("character", "animal")}  # fmt: skip
    for who in [la for la in layers if la["kind"] in ("character", "animal")]:
        for act in who["actions"]:
            target = act.get("target")
            if not target or target in ids or target in ("other", "lead"):
                continue
            if target in VIEWER:
                act["target"] = "camera"
                continue
            name = staging.thing_name(target)
            pet = next((la for la in layers if la["kind"] == "animal" and staging.creature_name(target) == la["species"]), None)  # fmt: skip
            alive = next((la for la in layers if la.get("being") and name and staging.thing_name(la["being"]) == name), None)  # fmt: skip
            if pet:
                act["target"] = pet.setdefault("id", pet["species"])
            elif alive and alive is not who:
                act["target"] = alive.setdefault("id", name)
            elif name and name in kinds | held:
                act["target"] = next(
                    (la["id"] for la in layers if la["kind"] == "object" and staging.thing_name(la["thing"]) == name),
                    name,
                )  # fmt: skip
            elif name and bg.get("world") in PLACES:
                x = 760.0 if float(who["x"]) < 420 else 320.0
                before = [id(la) for la in layers]
                grows = next((la for la in layers if la["kind"] == "object" and staging.thing_name(la.get("thing")) in _GROWS_ON.get(name, ())), None)  # fmt: skip
                if grows:
                    # The tomato they pick is on the plant, not on a table that comes from nowhere.
                    tree = str(staging.thing_name(grows["thing"])).endswith("tree")
                    layers.append({"kind": "object", "thing": name, "id": name, "x": float(grows["x"]) + (0 if tree else 24), "y": 1110.0 if tree else 1240.0, "place": "air", "size": 0.62})  # fmt: skip
                else:
                    staging.add_thing(layers, name, x, table=not staging.outside(bg))
                for k, la in enumerate(layers):
                    if id(la) not in before:
                        layers[k] = _police_layer(la, 60.0, ["#ffffff"] * 6, 0) or la
                kinds.add(name)
                act["target"] = name
            else:
                act.pop("target")


#: Listening, or as good as: no reason for the camera to leave whoever is speaking.
_JUST_THERE = {"idle", "talk", "sit", "peer", "nod", "shake-head", "point", "hold-out", "crossed-arms", "hands-on-hips", "think", "shrug", "give"}  # fmt: skip


def _police_shots(
    raw: Any,
    layers: list[dict[str, Any]],
    seconds: float,
    said: Sequence[dict[str, Any]] = (),
    quiet: Sequence[tuple[float, float]] = (),
) -> list[dict[str, Any]] | None:
    """The director's shots, kept sane: real subjects, no stutter, no long hold. Too few to
    carry the scene and the renderer cuts it instead (toon/shots.ts)."""

    ids = {str(la["id"]) for la in layers if la.get("id")}
    people = [str(la.get("id") or "lead") for la in layers if la["kind"] in ("character", "animal")]
    kinds = {
        staging.thing_name(la.get("thing")): str(la["id"])
        for la in layers
        if la["kind"] == "object"
    }
    turns = [
        (float(t["at"]), float(t["until"]), str(la.get("id") or "lead"))
        for t in said
        if t.get("who") and (la := talk.layer_of(t["who"], layers, [x["who"] for x in said]))
    ]

    def speaker(at: float) -> str | None:
        return next((who for a, b, who in turns if a - 0.2 <= at <= b + 0.1), None)

    def busy(at: float, but: str | None) -> str | None:
        """Somebody else who is doing something worth seeing while the line is said."""
        for la in layers:
            if la["kind"] != "character" or str(la.get("id")) == but:
                continue
            now = [a for a in la.get("actions") or [] if float(a["at"]) <= at]
            if now and (to := now[-1].get("to")) is not None and not 0 < float(to) < W:
                continue  # on the way out: a close-up of where they were is an empty wall
            if now and now[-1]["action"] not in _JUST_THERE:
                return str(la.get("id"))
        return None

    out: list[dict[str, Any]] = []
    for q in sorted(
        (q for q in raw or [] if isinstance(q, dict)), key=lambda q: _num(q.get("at"), 0, 1e3, 0)
    )[:12]:
        at = round(_num(q.get("at", 0), 0, seconds, 0), 2)
        if not out:
            at = 0.0
        elif at - out[-1]["at"] < 0.6 or at > seconds - 0.45:
            continue
        shot: dict[str, Any] = {
            "at": at,
            "size": _pick(q.get("size"), storyboard.SHOT_SIZES, "medium"),
            "move": _pick(q.get("move"), storyboard.SHOT_MOVES, "drift"),
        }
        on = staging.key(q.get("on"))
        pair = [staging.key(x) for x in str(q.get("on") or "").split("+")]
        if len(pair) == 2 and all(x in ids for x in pair):
            shot["on"] = "+".join(pair)  # him and what he is doing it to
        elif on in ids or on in ("both", "all", "place"):
            shot["on"] = on
        elif staging.thing_name(on) in kinds:
            shot["on"] = kinds[staging.thing_name(on)]
        elif people:
            shot["on"] = people[0]
        if out and q.get("enter") in storyboard.SHOT_ENTERS:
            shot["enter"] = q["enter"]
        if out and (out[-1]["size"], out[-1].get("on")) == (shot["size"], shot.get("on")):
            shot["size"] = {"wide": "medium", "full": "close", "medium": "close"}.get(
                shot["size"], "medium"
            )
        out.append(shot)
    if not out:
        return None
    closer = {"wide": "medium", "full": "close", "medium": "full", "close": "full", "extreme": "medium"}  # fmt: skip
    filled: list[dict[str, Any]] = []
    for q, end in zip(out, [*(n["at"] for n in out[1:]), seconds], strict=True):
        filled.append(q)
        gap = end - q["at"]
        # A silence the script asks for is held: a cut in the middle of a stare ends it.
        held = sum(max(0.0, min(b, end) - max(a, q["at"])) for a, b in quiet)
        extra = max(0, math.ceil((gap - held) / 2.7) - 1)
        for k in range(1, extra + 1):
            last = filled[-1]
            when = q["at"] + gap * k / (extra + 1)
            when = next((a for a, b in quiet if a < when < b), when)
            if when - last["at"] < 0.6 or end - when < 0.45:
                continue
            filled.append(
                {
                    "at": round(when, 2),
                    "size": closer[last["size"]],
                    "move": "push" if k % 2 else "drift",
                    **(
                        {
                            "on": busy(when, speaker(when))
                            or speaker(when)
                            or people[0]
                        }
                        if people
                        else {"on": last["on"]}
                        if last.get("on")
                        else {}
                    ),
                }
            )
    # Close on somebody listening while the other one says the line: the camera is on the speaker.
    for q, end in zip(filled, [*(n["at"] for n in filled[1:]), seconds], strict=True):
        who = speaker((q["at"] + end) / 2)
        doing = busy((q["at"] + end) / 2, who)
        if who and q.get("on") in people and q["on"] not in (who, doing) and q["size"] != "wide":
            q["on"] = who
        # Nor on a thing for the whole of somebody's line: "yeah, alright" was said by a pile of paper.
        whole = next((w for a, b, w in turns if q["at"] - 0.2 <= a and b <= end + 0.2), None)
        if whole and q.get("on") in ids and q["on"] not in people:
            q["on"] = whole
    return filled


GLASS_TOP, GLASS_LOW = 236.0, 780.0


def _on_the_glass(layers: list[dict[str, Any]], seconds: float) -> None:
    """Words over a staged scene. The camera keeps faces and hands clear of the top of the
    frame when words are there, so words live there, one under the other, never on top."""

    figures = any(la["kind"] in ("character", "animal", "object") for la in layers)
    words = [la for la in layers if la["kind"] in BLOCKERS and la["kind"] not in ("character", "animal", "media")]  # fmt: skip
    if not figures or not words:
        _no_collisions(layers, seconds)
        return

    def span(la: dict[str, Any]) -> tuple[float, float]:
        return float(la.get("delay") or 0), float(la.get("until") or seconds)

    def tall(la: dict[str, Any]) -> float:
        b = colour.box(la)
        return (b[3] - b[1]) if b else 300.0

    words.sort(key=lambda la: float(la.get("y") or 0))
    done: list[dict[str, Any]] = []
    for la in words:
        together = [
            o for o in done if span(o)[0] < span(la)[1] - 0.05 and span(la)[0] < span(o)[1] - 0.05
        ]
        low = max((float(o["y"]) + tall(o) + 14 for o in together), default=GLASS_TOP)
        plain = la["kind"] == "text"
        y = max(low, min(float(la.get("y") or GLASS_TOP), GLASS_LOW - 260 if plain else GLASS_TOP + 60))  # fmt: skip
        la["y"] = round(y, 1)
        if plain:
            la["size"] = min(float(la["size"]), 190.0)
            room = max(110.0, GLASS_LOW - y)
            la["max_h"] = round(min(float(la.get("max_h") or room), room), 1)
        elif la["kind"] == "wordwall":
            la["max_h"] = round(min(float(la.get("max_h") or 700), 700.0), 1)
        done.append(la)


def _motion(raw: dict[str, Any], out: dict[str, Any], seconds: float, default_effect: str) -> None:
    out["effect"] = _pick(raw.get("effect"), EFFECTS, default_effect)
    out["delay"] = round(_num(raw.get("delay", 0), 0, max(0.0, seconds - 0.4), 0), 3)
    out["duration"] = round(_num(raw.get("duration", 0.5), 0.1, 2.5, 0.5), 3)
    out["idle"] = _pick(raw.get("idle"), IDLES, "none")
    if raw.get("exit") in EXITS and raw.get("until") is not None:
        out["exit"] = raw["exit"]
        out["until"] = round(_num(raw["until"], out["delay"] + 0.3, seconds, seconds), 3)


def _entrance(raw: dict[str, Any], x: float, w: float) -> float:
    """Where somebody starts: in the picture, or outside it if they are about to walk into it
    (storyboard.py, "arrive")."""

    enters = any(
        isinstance(a, dict) and 0 <= _num(a.get("to"), -999, 9999, -1) <= W
        for a in raw.get("actions") or []
    )
    if enters:
        return _num(raw.get("x"), -w - 500, W + 500, x)
    return min(max(x, -w / 2), W - w / 2)


def _police_layer(
    raw: dict[str, Any], seconds: float, palette: list[str], media_count: int
) -> dict[str, Any] | None:
    kind = raw.get("kind")
    out: dict[str, Any] = {"kind": kind}
    x = _num(raw.get("x", 90), -400, W, 90)
    y = _num(raw.get("y", 400), -400, H, 400)
    w = _num(raw.get("w", 840), 40, W + 400, 840)
    if kind == "text":
        text = " ".join(str(raw.get("text") or "").split())
        if not text:
            return None
        # Text stays inside the safe area.
        x = min(max(x, SAFE["left"]), SAFE["right"] - 120)
        w = min(w, SAFE["right"] - x)
        y = min(max(y, SAFE["top"]), SAFE["bottom"] - 80)
        out.update(text=text[:220], x=x, y=y, w=w)
        out["max_h"] = round(min(_num(raw.get("max_h", 900), 60, 1200, 900), SAFE["bottom"] - y), 1)
        out["font"] = raw.get("font") if raw.get("font") in FONT_IDS else "inter"
        out["size"] = _num(raw.get("size", 90), 26, 300, 90)
        if raw.get("weight") is not None:
            out["weight"] = int(_num(raw["weight"], 100, 1000, 700))
        if raw.get("italic"):
            out["italic"] = True
        out["color"] = _colour(raw.get("color"), palette[-1])
        grad = [c for c in (_colour(c) for c in raw.get("gradient") or []) if c][:3]
        if len(grad) >= 2:
            out["gradient"] = grad
            out["gradient_angle"] = _num(raw.get("gradient_angle", 90), -360, 360, 90)
        if _colour(raw.get("stroke")) and raw.get("stroke_width"):
            out["stroke"] = _colour(raw.get("stroke"))
            out["stroke_width"] = _num(raw.get("stroke_width"), 1, 20, 6)
        out["shadow"] = _pick(raw.get("shadow"), SHADOWS, "none")
        if _colour(raw.get("shadow_color")):
            out["shadow_color"] = _colour(raw.get("shadow_color"))
        out["plate"] = _pick(raw.get("plate"), PLATES, "none")
        if out["plate"] in ("speech", "thought", "shout"):
            out["tail"] = _pick(raw.get("tail"), ["left", "center", "right"], "left")
            # Comic bubbles are light with dark lettering, whatever the palette says.
            out["plate_color"] = _colour(raw.get("plate_color"), "#ffffff")
            out["color"] = "#111111"
        if _colour(raw.get("plate_color")):
            out["plate_color"] = _colour(raw.get("plate_color"))
        out["align"] = _pick(raw.get("align"), ["left", "center", "right"], "center")
        out["case"] = _pick(
            raw.get("case"), ["as_written", "upper", "lower", "title"], "as_written"
        )
        for key, lo, hi in (
            ("tracking", -10, 60),
            ("line_height", 0.8, 1.8),
            ("rotate", -20, 20),
            ("opacity", 0.2, 1),
        ):
            if raw.get(key) is not None:
                out[key] = _num(raw.get(key), lo, hi, 0)
        if raw.get("emphasis"):
            out["emphasis"] = [str(e)[:40] for e in raw["emphasis"]][:6]
            out["emphasis_color"] = _colour(raw.get("emphasis_color"), palette[2])
            out["emphasis_style"] = _pick(raw.get("emphasis_style"), EMPHASIS, "colour")
            if raw.get("emphasis_font") in FONT_IDS:
                out["emphasis_font"] = raw["emphasis_font"]
        _motion(raw, out, seconds, "fade")
        return out
    if kind == "shape":
        out.update(shape=_pick(raw.get("shape"), SHAPES, "underline-scribble"), x=x, y=y, w=w)
        out["h"] = _num(raw.get("h", 120), 8, H, 120)
        out["color"] = _colour(raw.get("color"), palette[2])
        for key in ("fill", "draw"):
            if raw.get(key) is not None:
                out[key] = bool(raw[key])
        out["stroke_width"] = _num(raw.get("stroke_width", 10), 1, 60, 10)
        for key, lo, hi in (("rotate", -360, 360), ("opacity", 0.05, 1)):
            if raw.get(key) is not None:
                out[key] = _num(raw[key], lo, hi, 0)
        _motion(raw, out, seconds, "pop")
        return out
    if kind == "svg":
        markup = sanitize_svg(str(raw.get("markup") or ""))
        if not markup:
            return None
        out.update(markup=markup, x=x, y=y, w=w, h=_num(raw.get("h", w), 20, H + 400, w))
        for key, lo, hi in (("rotate", -360, 360), ("opacity", 0.05, 1)):
            if raw.get(key) is not None:
                out[key] = _num(raw[key], lo, hi, 0)
        _motion(raw, out, seconds, "fade")
        return out
    if kind == "chat":
        msgs = []
        for m in (raw.get("messages") or [])[:8]:
            text = " ".join(str((m or {}).get("text") or "").split())[:160]
            if text:
                who = str((m or {}).get("from") or (m or {}).get("from_") or "them").lower()
                msg = {"from": "me" if who == "me" else "them", "text": text}
                if (m or {}).get("at") is not None:
                    # Negative = already in the thread when the scene starts.
                    msg["at"] = round(_num(m["at"], -10, seconds, 0), 3)
                msgs.append(msg)
        if not msgs:
            return None
        out.update(messages=msgs, skin=_pick(raw.get("skin"), CHAT_SKINS, "imessage"))
        out.update(
            x=min(max(x, SAFE["left"]), 300),
            y=min(max(y, SAFE["top"]), 1000),
            w=min(max(w, 600), SAFE["right"] - max(x, SAFE["left"])),
        )
        if raw.get("title"):
            out["title"] = str(raw["title"])[:40]
        _motion(raw, out, seconds, "none")
        return out
    if kind == "note":
        lines = [
            " ".join(str(s).split())[:120] for s in (raw.get("lines") or []) if str(s).strip()
        ][:10]
        if not lines:
            return None
        out.update(lines=lines, skin=_pick(raw.get("skin"), NOTE_SKINS, "apple-notes"))
        out.update(
            x=min(max(x, SAFE["left"] - 20), 300),
            y=min(max(y, SAFE["top"]), 1000),
            w=min(max(w, 560), SAFE["right"] - max(x, 60)),
        )
        if raw.get("title"):
            out["title"] = str(raw["title"])[:40]
        out["typing"] = raw.get("typing", True) is not False
        if raw.get("rotate") is not None:
            out["rotate"] = _num(raw["rotate"], -10, 10, 0)
        _motion(raw, out, seconds, "rise")
        return out
    if kind == "list":
        items = [" ".join(str(s).split())[:80] for s in (raw.get("items") or []) if str(s).strip()][
            :8
        ]
        if not items:
            return None
        out.update(items=items, skin=_pick(raw.get("skin"), LIST_SKINS, "numbered"))
        out.update(
            x=min(max(x, SAFE["left"]), 400),
            y=min(max(y, SAFE["top"]), 1100),
            w=min(max(w, 500), SAFE["right"] - max(x, SAFE["left"])),
        )
        if raw.get("title"):
            out["title"] = str(raw["title"])[:60]
        if raw.get("font") in FONT_IDS:
            out["font"] = raw["font"]
        out["color"] = _colour(raw.get("color"), palette[-1])
        out["accent"] = _colour(raw.get("accent"), palette[2])
        if raw.get("stagger") is not None:
            out["stagger"] = _num(raw["stagger"], 0.1, 3, 0.5)
        _motion(raw, out, seconds, "none")
        return out
    if kind == "animal":
        acts = []
        for a in raw.get("actions") or []:
            if not isinstance(a, dict):
                continue
            does = staging.action_name(a.get("action"), animal=True)
            if does is None:
                continue
            act = {"at": round(_num(a.get("at", 0), 0, seconds, 0), 2), "action": does}
            if a.get("expression") in CHAR_EXPRESSIONS:
                act["expression"] = a["expression"]
            if a.get("facing") in ("left", "right"):
                act["facing"] = a["facing"]
            if a.get("to") is not None:
                act["to"] = _num(a["to"], -500, W + 500, 540)
            if a.get("target"):
                act["target"] = staging.key(a["target"])[:40]
            acts.append(act)
        size = _num(raw.get("w", 380), 130, 1150, 380)
        out.update(
            species=staging.creature_name(raw.get("species"))
            or staging.creature_name(raw.get("id"))
            or "dog",
            x=_entrance(raw, x, size),
            y=min(max(y, SAFE["top"]), H - size * 0.8 - 60),
            w=size,
            facing="left" if raw.get("facing") == "left" else "right",
            actions=acts[:10] or [{"at": 0, "action": "idle"}],
        )
        if raw.get("id"):
            out["id"] = staging.key(raw["id"])[:40]
        if raw.get("place"):
            out["place"] = staging.key(raw["place"])[:60]
        if raw.get("expression") in CHAR_EXPRESSIONS:
            out["expression"] = raw["expression"]
        if staging.thing_name(raw.get("prop")):
            out["prop"] = staging.thing_name(raw["prop"])
        if fx := _happenings(raw, seconds):
            out["fx"] = fx
        if raw.get("comes"):
            out["comes"] = round(_num(raw["comes"], 0, max(seconds - 0.4, 0), 0), 2)
        for key in ("color", "accent"):
            if _colour(raw.get(key)):
                out[key] = _colour(raw.get(key))
        _motion(raw, out, seconds, "none")
        return out
    if kind == "sticker":
        if raw.get("sticker") not in STICKERS:
            return None
        size = _num(raw.get("size", 240), 80, 520, 240)
        out.update(
            sticker=raw["sticker"],
            size=size,
            x=min(max(_num(raw.get("x", 540), -200, W + 200, 540), size / 2), W - size / 2),
            y=min(max(_num(raw.get("y", 900), -200, H + 200, 900), SAFE["top"]), H - size / 2),
            style=_pick(raw.get("style"), STICKER_STYLES, "diecut"),
            loop=_pick(raw.get("loop"), STICKER_LOOPS, "bob"),
        )
        cols = [c for c in (_colour(c) for c in raw.get("colors") or []) if c][:3]
        if cols:
            out["colors"] = cols
        if raw.get("rotate") is not None:
            out["rotate"] = _num(raw["rotate"], -30, 30, 0)
        _motion(raw, out, seconds, "pop")
        return out
    if kind in ("card", "chart"):
        return _screen_layer(kind, raw, out, x, y, w, seconds, palette)
    if kind == "counter":
        to = raw.get("to_number", raw.get("to_n", raw.get("to")))
        if to is None:
            return None
        out["to"] = _num(to, -1e12, 1e12, 0)
        out["from"] = _num(
            raw.get("from_number", raw.get("from_n", raw.get("from", 0))), -1e12, 1e12, 0
        )
        for key in ("prefix", "suffix", "label"):
            if raw.get(key):
                out[key] = str(raw[key])[:40]
        out["font"] = raw.get("font") if raw.get("font") in FONT_IDS else "anton"
        out["size"] = _num(raw.get("size", 220), 40, 360, 220)
        out["color"] = _colour(raw.get("color"), palette[-1])
        out.update(
            x=min(max(x, SAFE["left"]), 600),
            y=min(max(y, SAFE["top"]), 1200),
            w=min(w, SAFE["right"] - max(x, SAFE["left"])),
        )
        _motion(raw, out, seconds, "pop")
        return out
    if kind == "wordwall":
        text = " ".join(str(raw.get("text") or "").split())
        if not text:
            return None
        out.update(
            text=text[:120],
            x=SAFE["left"],
            y=min(max(y, SAFE["top"]), 900),
            w=SAFE["right"] - SAFE["left"],
        )
        out["max_h"] = round(
            min(_num(raw.get("max_h", 1100), 200, 1200, 1100), SAFE["bottom"] - out["y"]), 1
        )
        out["font"] = raw.get("font") if raw.get("font") in FONT_IDS else "anton"
        out["case"] = "lower" if raw.get("case") == "lower" else "upper"
        cols = [c for c in (_colour(c) for c in raw.get("colors") or []) if c][:4]
        out["colors"] = cols or [palette[-1], palette[2 % len(palette)]]
        rows = [int(r) for r in raw.get("outline_rows") or [] if isinstance(r, int)][:6]
        if rows:
            out["outline_rows"] = rows
        out["interval"] = _num(raw.get("interval", 0.22), 0.08, 1.0, 0.22)
        out["style"] = _pick(raw.get("style"), WORDWALL_STYLES, "slam")
        _motion(raw, out, seconds, "none")
        return out
    if kind == "object":
        return _police_object(raw, out, seconds)
    if kind == "character":
        # People stand on the floor of the place; the camera, not their size, brings them near.
        h = _num(raw.get("h", 820), 180, 1200, 820)
        w = _num(raw.get("w", 420), 200, 700, 420)
        out.update(
            x=_entrance(raw, x, w),
            y=round(staging.FEET - 800 * h / 820, 1),
            w=w,
            h=h,
        )
        if raw.get("id"):
            out["id"] = staging.key(raw["id"])[:40]
        acts = []
        for a in (raw.get("actions") or [])[:12]:
            does = staging.action_name(a.get("action")) if isinstance(a, dict) else None
            # Something that would start as the scene ends is never seen.
            if does is None or _num(a.get("at", 0), 0, 99, 0) >= seconds:
                continue
            if raw.get("being") and does == "ride":
                does = "walk"  # a ship that sails, a car that drives: it goes by itself
            item = {"at": round(_num(a.get("at", 0), 0, seconds, 0), 3), "action": does}
            if a.get("expression") in CHAR_EXPRESSIONS:
                item["expression"] = a["expression"]
            if a.get("facing") in ("left", "right"):
                item["facing"] = a["facing"]
            if a.get("to") is not None:
                item["to"] = _num(a["to"], -500, W + 500, 540)
            if a.get("target"):
                item["target"] = staging.key(a["target"])[:40]
            if a.get("tool"):
                item["tool"] = staging.key(a["tool"])[:40]
            acts.append(item)
        if fx := _happenings(raw, seconds):
            out["fx"] = fx
        out["actions"] = acts or [{"at": 0, "action": "idle"}]
        out["expression"] = _pick(raw.get("expression"), CHAR_EXPRESSIONS, "neutral")
        out["facing"] = "left" if raw.get("facing") == "left" else "right"
        if raw.get("being"):
            _police_being(raw, out)
            _motion(raw, out, seconds, "none")
            return out
        out["hair"] = _pick(raw.get("hair"), CHAR_HAIR, "short")
        out["skin"] = _colour(raw.get("skin"), SKIN_TONES[3])
        out["hair_color"] = _colour(raw.get("hair_color"), "#2b1d14")
        out["top_color"] = _colour(raw.get("top_color"), palette[2 % len(palette)])
        out["bottom_color"] = _colour(raw.get("bottom_color"), "#263238")
        on = staging.key(raw.get("accessory"))
        out["accessory"] = _pick(_ALSO_ON.get(on, on), CHAR_ACCESSORIES, "none")
        out["prop"] = staging.thing_name(raw.get("prop")) or "none"
        wears = staging.key(raw.get("outfit"))
        out["outfit"] = _pick(_ALSO_WORN.get(wears, wears), CHAR_OUTFITS, "tee")
        out["build"] = _pick(raw.get("build"), CHAR_BUILDS, "regular")
        if raw.get("place"):
            out["place"] = staging.key(raw["place"])[:60]  # the seat or the bed they start in
        if raw.get("age") in ("kid", "old"):
            out["age"] = raw["age"]
        beard = staging.key(raw.get("beard"))
        beard = {"full": "beard", "short": "stubble", "long": "beard", "mustache": "moustache", "true": "beard"}.get(beard, beard)  # fmt: skip
        if beard in storyboard.BEARDS[1:]:
            out["beard"] = beard
        if isinstance(raw.get("aboard"), dict) and raw["aboard"].get("on"):
            on = raw["aboard"]
            out["aboard"] = {"on": staging.key(on["on"])[:40], "part": _pick(on.get("part"), ("shoulder", "head", "hand"), "shoulder")}  # fmt: skip
        if isinstance(raw.get("lashes"), bool):
            out["lashes"] = raw["lashes"]
        for name in ("accent", "shoe_color", "wrap", "glove", "gloves", "tights"):
            if _colour(raw.get(name)):
                out[name] = _colour(raw.get(name))
        _motion(raw, out, seconds, "none")
        return out
    if kind == "media":
        if media_count == 0:
            return None
        out["media"] = int(_num(raw.get("media", 0), 0, media_count - 1, 0))
        out.update(x=x, y=y, w=w, h=_num(raw.get("h", w), 40, H + 400, w))
        out["frame"] = _pick(raw.get("frame"), FRAMES, "rounded")
        out["frame_color"] = _colour(raw.get("frame_color"), "#ffffff")
        out["filter"] = _pick(raw.get("filter"), FILTERS, "none")
        if raw.get("duo"):
            duo = [c for c in (_colour(c) for c in raw["duo"]) if c][:2]
            if len(duo) == 2:
                out["duo"] = duo
        out["move"] = _pick(raw.get("move"), MOVES, "push")
        for key, lo, hi in (("rotate", -30, 30), ("opacity", 0.1, 1)):
            if raw.get(key) is not None:
                out[key] = _num(raw[key], lo, hi, 0)
        _motion(raw, out, seconds, "pop")
        return out
    return None


def _police_being(raw: dict[str, Any], out: dict[str, Any]) -> None:
    """A thing that is one of the cast: which drawing is its body, and where its face goes."""

    label = " ".join(str(raw["being"]).split())[:40]
    out["being"] = staging.thing_name(label) or label
    art = sanitize_svg(str(raw["markup"])) if raw.get("markup") else ""
    if art:
        out["being"] = label
        out["markup"] = _still_art(art)
        for side in ("mw", "mh"):
            out[side] = _num(raw.get(side, 300), 40, 1400, 300)
        spot = [_num(v, -200, 1600, 0) for v in raw.get("face_at") or []][:3]
        if len(spot) == 3 and spot[2] >= 30:
            out["face_at"] = spot
    cols = [c for c in (_colour(c) for c in raw.get("colors") or []) if c][:4]
    if cols:
        out["colors"] = cols
    if str(raw.get("says") or "").strip():
        out["says"] = " ".join(str(raw["says"]).split())[:60]
    if raw.get("size") is not None:
        out["size"] = _num(raw["size"], 0.5, 1.6, 1)
    if raw.get("place"):
        out["place"] = staging.key(raw["place"])[:60]
    _droop(raw, out)
    if raw.get("limbs") in ("all", "arms", "none"):
        out["limbs"] = raw["limbs"]
    on = staging.key(raw.get("accessory"))
    out["accessory"] = _pick(_ALSO_ON.get(on, on), CHAR_ACCESSORIES, "none")
    out["prop"] = staging.thing_name(raw.get("prop")) or "none"
    for name in ("accent", "shoe_color"):
        if _colour(raw.get(name)):
            out[name] = _colour(raw.get(name))


def _droop(raw: dict[str, Any], out: dict[str, Any]) -> None:
    """How far a plant hangs its head, and when it stands up again (scriptwise.py)."""

    if raw.get("sag"):
        out["sag"] = _num(raw["sag"], 0, 1, 0)
        if raw.get("perks") is not None:
            out["perks"] = _num(raw["perks"], 0, 60, 0)


def _still_art(art: str) -> str:
    """Things are posed by the scene; loops of their own would fight it."""

    return re.sub(
        r"<(style|animate\w*)\b.*?(</\1\s*>|/>)", "", art, flags=re.IGNORECASE | re.DOTALL
    )


_BROKEN = re.compile(r"(?:broken|smashed|shattered|cracked)-")


def _police_object(
    raw: dict[str, Any], out: dict[str, Any], seconds: float
) -> dict[str, Any] | None:
    """A drawn thing: one the library knows, or the designer's own drawing of it."""

    name = staging.thing_name(raw.get("thing"))
    if raw.get("markup"):
        art = sanitize_svg(str(raw["markup"]))
        if art:
            out["markup"] = _still_art(art)
            for side in ("w", "h"):
                out[side] = _num(raw.get(side, 200), 24, 1400, 200)
            spot = [_num(v, -200, 1600, 0) for v in raw.get("words_at") or []]
            if len(spot) == 4 and min(spot[2:]) >= 20:
                out["words_at"] = spot
            if raw.get("sits") in ("wall", "float"):
                out["sits"] = raw["sits"]
    label = " ".join(str(raw.get("thing") or name or "").split())[:40]
    if not label:
        return None
    # A thing nobody can draw is still there: a parcel with its name on it (toon/director.ts).
    out.update(
        thing=label if "markup" in out or _BROKEN.match(staging.key(label)) else name or label,
        id=staging.key(raw.get("id") or label)[:40],
        x=round(_num(raw.get("x", 760), -200, W + 200, 760), 1),
        # 0: the renderer works out the height from where it is.
        y=round(_num(raw.get("y", 0), 0, H, 0), 1),
    )
    if raw.get("place"):
        out["place"] = staging.key(raw["place"])[:60]
    if raw.get("size") is not None:
        out["size"] = _num(raw["size"], 0.3, 4, 1)
    cols = [c for c in (_colour(c) for c in raw.get("colors") or []) if c][:4]
    if cols:
        out["colors"] = cols
    many = int(_num(raw.get("many", 1), 1, 60, 1))
    if many > 1:
        out["many"] = many
    if str(raw.get("says") or "").strip():
        out["says"] = " ".join(str(raw["says"]).split())[: 900 if many > 1 else 60]
    if raw.get("on") is not None:
        out["on"] = bool(raw["on"])
    _droop(raw, out)
    moves = []
    for m in (raw.get("moves") or [])[:6]:
        if not isinstance(m, dict) or m.get("do") not in storyboard.THING_MOVES:
            continue
        # Burning since before the scene began: only what lasts may start that early.
        since = -1 if m["do"] in staging.HAPPENS else 0
        move = {"at": round(_num(m.get("at", 0), since, seconds, 0), 2), "do": m["do"]}
        for name_, lo, hi in (("x", -700, W + 700), ("y", -400, H), ("seconds", 0.1, 6)):
            if m.get(name_) is not None:
                move[name_] = _num(m[name_], lo, hi, 0)
        moves.append(move)
    if moves:
        out["moves"] = moves
    acts = []
    for a in (raw.get("acts") or [])[:8]:
        if isinstance(a, dict) and (does := staging.action_name(a.get("action"))):
            face = {"expression": a["expression"]} if a.get("expression") in CHAR_EXPRESSIONS else {}  # fmt: skip
            acts.append({"at": round(_num(a.get("at", 0), 0, seconds, 0), 2), "action": does} | face)  # fmt: skip
    if acts:
        out["acts"] = acts
    _motion(raw, out, seconds, "none")
    return out


def _happenings(raw: dict[str, Any], seconds: float) -> list[dict[str, Any]]:
    """Steam from the ears, a question mark: what happens to somebody by itself."""

    return [
        {"at": round(_num(m.get("at", 0), -1, seconds, 0), 2), "do": m["do"]}
        | ({"seconds": _num(m["seconds"], 0.1, 20, 2)} if m.get("seconds") else {})
        for m in (raw.get("fx") or [])[:6]
        if isinstance(m, dict) and m.get("do") in staging.HAPPENS
    ]


def _screen_layer(
    kind: str,
    raw: dict[str, Any],
    out: dict[str, Any],
    x: float,
    y: float,
    w: float,
    seconds: float,
    palette: list[str],
) -> dict[str, Any] | None:
    """A phone-screen card (post, search, poll...) or a chart that builds itself."""

    def clean(v: Any, n: int) -> str:
        return " ".join(str(v).split())[:n]

    values = []
    for v in raw.get("values") or []:
        if isinstance(v, int | float) and not isinstance(v, bool):
            values.append(_num(v, 0, 1e12, 0))
    if kind == "card":
        lines = [clean(v, 140) for v in raw.get("lines") or [] if str(v).strip()][:6]
        title = clean(raw.get("title") or "", 90)
        if not lines and not title:
            return None
        out.update(skin=_pick(raw.get("skin"), CARD_SKINS, "post"), lines=lines)
        if title:
            out["title"] = title
        if raw.get("label"):
            out["label"] = clean(raw["label"], 40)
        out["values"] = values[:6]
        out["theme"] = "dark" if raw.get("theme") == "dark" else "light"
        out["accent"] = _colour(raw.get("accent"), palette[2 % len(palette)])
        if raw.get("font") in FONT_IDS:
            out["font"] = raw["font"]
        if raw.get("stagger") is not None:
            out["stagger"] = _num(raw["stagger"], 0.2, 3, 0.7)
        if raw.get("rotate") is not None:
            out["rotate"] = _num(raw["rotate"], -8, 8, 0)
        out.update(
            x=min(max(x, SAFE["left"] - 20), 260),
            y=min(max(y, SAFE["top"]), 1150),
            w=min(max(w, 640), SAFE["right"] + 20 - max(x, SAFE["left"] - 20)),
        )
        _motion(raw, out, seconds, "rise")
        return out
    items = [clean(v, 30) for v in raw.get("items") or [] if str(v).strip()][:8]
    n = min(len(items), len(values))
    if n < 2:
        return None
    out.update(skin=_pick(raw.get("skin"), CHART_SKINS, "bar"), items=items[:n], values=values[:n])
    if raw.get("title"):
        out["title"] = clean(raw["title"], 70)
    for key in ("prefix", "suffix"):
        if raw.get(key):
            out[key] = str(raw[key])[:6]
    cols = [c for c in (_colour(c) for c in raw.get("colors") or []) if c][:6]
    out["colors"] = cols or [c for c in palette[1:]] or ["#ffd43b"]
    out["color"] = _colour(raw.get("color"), palette[-1])
    if raw.get("font") in FONT_IDS:
        out["font"] = raw["font"]
    if raw.get("stagger") is not None:
        out["stagger"] = _num(raw["stagger"], 0.05, 1.5, 0.25)
    out.update(
        x=min(max(x, SAFE["left"]), 260),
        y=min(max(y, SAFE["top"]), 1100),
        w=min(max(w, 640), SAFE["right"] - max(x, SAFE["left"])),
    )
    out["h"] = round(min(_num(raw.get("h", 900), 400, 1200, 900), SAFE["bottom"] - out["y"]), 1)
    _motion(raw, out, seconds, "fade")
    return out


def _layer_words(layer: dict[str, Any]) -> list[str]:
    if layer["kind"] in ("text", "wordwall"):
        return _words(layer["text"])
    if layer["kind"] == "chat":
        return [w for m in layer["messages"] for w in _words(m["text"])]
    if layer["kind"] == "note":
        return [w for line in layer["lines"] for w in _words(line)] + _words(layer.get("title", ""))
    if layer["kind"] == "list":
        return [w for i in layer["items"] for w in _words(i)] + _words(layer.get("title", ""))
    if layer["kind"] == "card":
        return [w for line in layer["lines"] for w in _words(line)] + _words(
            f"{layer.get('title', '')} {layer.get('label', '')}"
        )
    if layer["kind"] == "chart":
        nums = [str(int(v)) if float(v).is_integer() else str(v) for v in layer["values"]]
        return _words(" ".join([layer.get("title", ""), *layer["items"], *nums]))
    if layer["kind"] == "counter":
        number = layer.get("to")
        shown = [layer.get("prefix", ""), layer.get("suffix", ""), layer.get("label", "")]
        if isinstance(number, int | float) and float(number).is_integer():
            shown.append(str(int(number)))
        return _words(" ".join(str(x) for x in shown))
    return []


def _script_numbers(text: str) -> list[float]:
    out = []
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text):
        try:
            out.append(float(m.group().replace(",", "")))
        except ValueError:
            continue
    return out


def _number_said(value: float, said: list[float]) -> bool:
    """A chart may only plot numbers the script says (2.8 billion may be drawn as 2800)."""

    for n in said:
        for scale in (1, 1e3, 1e6, 1e9, 1e-3, 1e-6, 1e-9):
            if abs(n * scale - value) <= max(0.5, abs(value) * 0.02):
                return True
    return False


def _keep_script(
    layers: list[dict[str, Any]],
    spec: dict[str, Any],
    index: int,
    palette: list[str],
    bg: dict[str, Any],
    notes: list[str],
    *,
    spoken: bool = False,
) -> None:
    """Every word on screen comes from the script, and every script line is on screen."""

    # A chat or notes page may keep showing what earlier scenes said.
    # What the narrator says over this scene counts as script too: a fact it speaks may be
    # shown (a headline card, a chart of the numbers it says).
    source = list(spec.get("earlier") or []) + list(spec["lines"]) + [str(spec.get("said") or "")]
    script_words = set(_words(" ".join(source)))
    allowance = {"pov", "vs", "fact", "me", "them", "you", "the", "a", "and", "of", "to"}
    said = _script_numbers(" ".join(source))
    for layer in list(layers):
        if layer["kind"] == "chart" and not all(_number_said(v, said) for v in layer["values"]):
            notes.append(f"scene {index}: removed a chart with numbers the script never gives")
            layers.remove(layer)
            continue
        extra = [
            w
            for w in ([] if layer["kind"] == "object" else _layer_words(layer))
            if w not in script_words and w not in allowance and not w.isdigit()
        ]
        # The title is the one thing on the glass that is nobody's line.
        title = bool(spec.get("exact")) and index == 0 and layer["kind"] == "text"
        if len(extra) > 3 and not title:
            notes.append(f"scene {index}: removed text not in the script ({' '.join(extra[:6])})")
            layers.remove(layer)
    shown = {w for la in layers for w in _layer_words(la)}
    if spoken:
        # The captions already show what the narrator says; a second copy is clutter.
        shown |= set(_words(str(spec.get("said") or "")))
    missing = [
        line for line in spec["lines"] if (lw := _words(line)) and not _line_shown(lw, shown)
    ]
    busy = bg["kind"] not in ("gradient", "solid")
    font = next((la["font"] for la in layers if la.get("kind") == "text"), "archivo-black")
    for k, line in enumerate(missing):
        notes.append(f"scene {index}: put back a script line the design left out")
        layers.append(
            {
                "kind": "text",
                "text": line,
                "x": 90,
                # Caption strips stacked low on the frame: designs are usually top-heavy,
                # and anything above them is shrunk clear.
                "y": (
                    SAFE["top"] + 40 + 300 * k  # characters stand low: captions go up top
                    if any(la["kind"] == "character" for la in layers)
                    else SAFE["bottom"] - 300 * (len(missing) - k) - 30
                ),
                "w": 840,
                "max_h": 270,
                "font": font,
                "size": 104 if spoken else 72,
                "color": palette[0] if busy else palette[-1],
                "plate": "box" if busy and not spoken else "none",
                "plate_color": palette[-1],
                "align": "center",
                "effect": "settle" if index == 0 else "rise",
                "delay": 0 if index == 0 else round(0.2 + 0.4 * k, 2),
                "duration": 0.5,
                "idle": "none",
            }
        )


BLOCKERS = (
    "text",
    "counter",
    "chat",
    "note",
    "list",
    "media",
    "character",
    "wordwall",
    "card",
    "chart",
    "animal",
)


def _no_collisions(layers: list[dict[str, Any]], seconds: float) -> None:
    """Shrink a text block so it never runs into the next thing below it.

    Text is wrapped and shrunk in the browser to fit ``max_h``, so capping
    ``max_h`` at the gap to the next block (that is on screen at the same
    time and shares some width) keeps lines from piling onto each other.
    """

    def span(layer: dict[str, Any]) -> tuple[float, float]:
        start = float(layer.get("delay", 0))
        return start, float(layer.get("until", seconds))

    for a in layers:
        if a["kind"] != "text":
            continue
        a_start, a_end = span(a)
        ax0, ax1 = a["x"], a["x"] + a["w"]
        for b in layers:
            if b is a or b["kind"] not in BLOCKERS or "y" not in b:
                continue
            if b["kind"] == "media" and b.get("w", 0) >= W * 0.9 and b.get("h", 0) >= H * 0.6:
                continue  # a full-bleed picture is a backdrop, not a block
            if b["y"] <= a["y"] + 40:
                continue
            b_start, b_end = span(b)
            if b_start >= a_end or a_start >= b_end:
                continue
            if min(ax1, b["x"] + b.get("w", 0)) - max(ax0, b["x"]) < 40:
                continue
            gap = b["y"] - a["y"] - 30
            a["max_h"] = round(max(60.0, min(a["max_h"], gap)), 1)


def _hook_visible(layers: list[dict[str, Any]], hook: str) -> None:
    """Every layer that carries part of the hook is on screen from frame 1."""

    hook_words = set(_words(hook))
    carriers = [
        la
        for la in layers
        if la["kind"] in ("text", "chat", "note", "list", "wordwall", "card", "chart")
        and hook_words & set(_layer_words(la))
    ]
    if not carriers:
        carriers = [la for la in layers if la["kind"] == "text"][:1]
    for layer in carriers:
        layer["delay"] = 0
        layer.pop("until", None)
        layer.pop("exit", None)
        if layer["kind"] == "text":
            if layer.get("effect") not in VISIBLE_AT_ZERO:
                layer["effect"] = "settle"
        elif layer["kind"] == "chat":
            for m in layer["messages"]:
                if hook_words & set(_words(m["text"])):
                    m["at"] = min(float(m.get("at", 0) or 0), 0.0)
        elif layer.get("effect") not in VISIBLE_AT_ZERO:
            layer["effect"] = "none"


PLACES = staging.PLACES  # everywhere people can act
# Worlds drawn in lines and specks: text crossing them stays readable whatever its colour.
_THIN_WORLDS = {
    "stars",
    "synthwave",
    "tunnel",
    "bokeh",
    "road",
    "rain-window",
    "aurora",
    "space",
    "geometric",
}


def _lum(colour: str | None) -> float | None:
    if not colour or not colour.startswith("#") or len(colour) not in (4, 7, 9):
        return None
    h = colour[1:]
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return None

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _ratio(a: float, b: float) -> float:
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def _scrim(layers: list[dict[str, Any]], bg: dict[str, Any], asked: Any) -> None:
    """Over footage, plain captions get a soft dark fade behind their part of the frame."""

    if bg["kind"] not in ("media", "split", "grid"):
        return
    if asked in ("none", "top", "bottom", "both"):
        bg["scrim"] = asked
        return
    plain = [
        la
        for la in layers
        if la["kind"] in ("text", "wordwall", "counter")
        and la.get("plate", "none") in ("none", "underline", "highlight")
    ]
    if not plain:
        return
    top = any(la["y"] < 800 for la in plain)
    low = any(la["y"] >= 1000 for la in plain)
    bg["scrim"] = "both" if top and low else "top" if top else "bottom" if low else "none"


def _contrast(layers: list[dict[str, Any]], bg: dict[str, Any], palette: list[str]) -> None:
    """Plain text, lists and counters on a flat or drawn background must stand out from it."""

    colours = bg.get("colors") or []
    if bg["kind"] in ("media", "split") or not colours:
        return
    surface = colours[0]
    if bg["kind"] == "gradient" and len(colours) > 1:
        lums = [x for x in (_lum(c) for c in colours[:3]) if x is not None]
        back = sum(lums) / len(lums) if lums else None
    else:
        back = _lum(surface)
    if back is None:
        return
    by_lum = sorted((c for c in palette if _lum(c) is not None), key=lambda c: _lum(c) or 0)
    dark = by_lum[0] if by_lum and (_lum(by_lum[0]) or 0) < 0.2 else "#111111"
    light = by_lum[-1] if by_lum and (_lum(by_lum[-1]) or 0) > 0.6 else "#ffffff"
    if bg["kind"] == "world" and bg.get("world") not in _THIN_WORLDS | set(PLACES):
        _world_clash(layers, colours, back, [dark, light, *palette])
    for la in layers:
        plain_text = la["kind"] == "text" and la.get("plate", "none") in ("none", "underline")
        if not (plain_text or la["kind"] in ("list", "counter")):
            continue
        if la.get("stroke_width") or la.get("gradient"):
            continue
        own = _lum(la.get("color"))
        if own is not None and _ratio(own, back) >= 2.6:
            continue
        la["color"] = (
            dark if _ratio(_lum(dark) or 0, back) >= _ratio(_lum(light) or 1, back) else light
        )


def _world_clash(
    layers: list[dict[str, Any]], colours: list[str], back: float, choices: list[str]
) -> None:
    """A drawn world's big shapes (skylines, suns, waves) use its other colours: text in the
    same colour vanishes into them, so recolour it and give it an edge."""

    shapes = [x for x in (_lum(c) for c in colours[1:4]) if x is not None]
    if not shapes:
        return

    def worst(c: str | None) -> float:
        own = _lum(c)
        if own is None:
            return 0.0
        return min(_ratio(own, back), *(_ratio(own, x) for x in shapes))

    def on_back(c: str | None) -> float:
        own = _lum(c)
        return 0.0 if own is None else _ratio(own, back)

    def edge(c: str) -> str:
        return "#000000" if (_lum(c) or 1) > 0.4 else "#ffffff"

    pool = [c for c in dict.fromkeys(choices) if _lum(c) is not None] or ["#ffffff"]
    best = max(pool, key=lambda c: (worst(c) >= 1.15, on_back(c)))

    def fix(c: str | None) -> tuple[str, bool]:
        """The colour to use and whether it needs an edge to part it from the shapes."""
        w = worst(c)
        if c and w >= 1.5:
            return c, False
        if c and w >= 1.15 and on_back(c) >= 3:
            return c, True
        return best, True

    for la in layers:
        if la["kind"] == "wordwall":
            done = [fix(c) for c in la.get("colors") or []]
            if any(need for _, need in done):
                la["colors"] = list(dict.fromkeys(c for c, _ in done))
                la["shadow"] = edge(la["colors"][0])
            continue
        plain = la["kind"] == "text" and la.get("plate", "none") in ("none", "underline")
        if not plain or la.get("gradient"):
            continue
        colour, need = fix(la.get("color"))
        if not need:
            continue
        la["color"] = colour
        la["stroke"] = edge(colour)
        la["stroke_width"] = max(float(la.get("stroke_width") or 0), la.get("size", 80) * 0.045)


def _readable(layer: dict[str, Any], palette: list[str]) -> None:
    """Text over pictures or moving worlds always gets something behind or around it."""

    if layer.get("plate", "none") != "none":
        return
    if layer.get("stroke_width") or layer.get("shadow") in (
        "hard",
        "long",
        "outline",
        "neon",
        "glow",
        "soft",
        "lift",
    ):
        if layer.get("shadow") in ("glow", "neon") and not layer.get("stroke_width"):
            layer["stroke"] = "#000000"
            layer["stroke_width"] = max(3.0, layer["size"] * 0.04)
        return
    layer["shadow"] = "soft"
    # The edge is the opposite of the letters: dark ink gets a light edge, light ink a dark one.
    layer["stroke"] = "#ffffff" if (_lum(layer.get("color")) or 1) < 0.35 else "#000000"
    layer["stroke_width"] = max(3.0, layer["size"] * 0.05)


def to_props(
    design: dict[str, Any], *, media: list[dict[str, Any]], fps: int = 30, handle: str = ""
) -> dict[str, Any]:
    total = sum(max(1, round(s["seconds"] * fps)) for s in design["scenes"])
    direction = dict(design["direction"])
    direction.pop("why", None)
    if handle:
        direction["handle"] = handle
    return {
        "fps": fps,
        "width": W,
        "height": H,
        "durationInFrames": total,
        "assetBase": "",
        "media": media,
        "direction": direction,
        "scenes": design["scenes"],
    }
