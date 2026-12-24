"""What a reel template says: the shape of a reel type, defined once and made in bulk.

Templates are open-ended data, not code: any reel type is a list of beats, each with its
on-screen text role and the kind of shot under it, plus text, sound and caption rules. A
new reel type is added by writing a new template, never by changing the factory.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.json_schema import SkipJsonSchema

from content_lab_factory.render.edit import CAMERAS, TRANSITIONS

ShotRoute = Literal["scene_still", "composite", "background_only"]
TextRole = Literal["hook", "line", "reveal", "cta", "none"]
PictureReuse = Literal["new", "previous", "first"]
Framing = Literal["wide", "medium", "close", "detail"]


class ShotSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: ShotRoute = Field(
        default="scene_still",
        description=(
            "scene_still: one finished still of the cast in a place; composite: a background "
            "with character cut-outs placed by code; background_only: a place with no people."
        ),
    )
    setting_hint: str = Field(default="", max_length=160, description="Kind of place for this shot")
    cast_roles: list[str] = Field(
        default_factory=list, max_length=4, description="Which cast roles appear"
    )
    action_hint: str = Field(default="", max_length=200, description="What happens / the pose")
    cameras: list[str] = Field(default_factory=lambda: ["push_in", "handheld"], max_length=9)
    picture: PictureReuse = Field(
        default="new",
        description=(
            "new: this beat has its own picture; previous: cut again from the previous beat's "
            "picture (same place, same moment, no extra cost); first: back to the first picture."
        ),
    )

    @model_validator(mode="after")
    def _cameras(self) -> ShotSpec:
        self.cameras = [c for c in self.cameras if c in CAMERAS] or ["push_in"]
        return self


class BeatSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(min_length=1, max_length=40, description="hook, build, reveal, payoff, cta…")
    seconds: float = Field(ge=0.8, le=15)
    text: TextRole = "line"
    text_hint: str = Field(
        default="", max_length=200, description="What the on-screen text does here"
    )
    shot: ShotSpec = Field(default_factory=ShotSpec)
    cuts: int = Field(
        default=1,
        ge=1,
        le=4,
        description="How many cuts (framings of the picture) this beat is edited into",
    )


class EditSpec(BaseModel):
    """How the reel is cut: rhythm, transitions, text motion and finishing touches."""

    model_config = ConfigDict(extra="forbid")
    transitions: list[str] = Field(
        default_factory=lambda: ["cut", "cut", "punch"],
        max_length=8,
        description=f"Picked from in turn for each new cut: {', '.join(TRANSITIONS)}",
    )
    caption_motion: Literal["words", "pop", "type", "fade", "none"] = "words"
    overlays: list[Literal["vignette", "light_leak"]] = Field(
        default_factory=lambda: ["vignette"], max_length=2
    )
    opening: Literal["cut", "dip", "punch"] = "punch"

    @model_validator(mode="after")
    def _known(self) -> EditSpec:
        self.transitions = [t for t in self.transitions if t in TRANSITIONS] or ["cut"]
        return self


class TextSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    look: Literal["serif", "sans", "boxed", "note", "chat", "tiktok"] = "tiktok"
    position: Literal["upper", "center", "lower"] = "center"
    size: Literal["s", "m", "l"] = "m"
    case: Literal["as_written", "lower", "upper"] = "as_written"
    max_words_hook: int = Field(default=12, ge=3, le=25)
    max_words_line: int = Field(default=16, ge=3, le=30)
    kicker: bool = Field(
        default=False, description="Small label per cut, e.g. a time ('7:42 am') or 'day 3'"
    )


class SoundSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["music", "auto", "none"] = Field(
        default="music",
        description="music: always a track; auto: the sound director decides per reel (music, "
        "or real sounds only when the scenes carry it); none: silent",
    )
    mood: str = Field(default="soft romantic", max_length=80)
    style: Literal["", "soft", "lofi", "dreamy", "playful", "cinematic"] = Field(
        default="", description="Generated music style; empty picks one from the mood"
    )
    note: str = Field(
        default="", max_length=200, description="e.g. 'swap in a trending sound when posting'"
    )


class CaptionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variants: int = Field(default=3, ge=1, le=5)
    length: Literal["one_line", "short", "medium"] = "short"
    hashtags_min: int = Field(default=3, ge=0, le=5)
    hashtags_max: int = Field(default=5, ge=0, le=5)
    cta: str = Field(default="", max_length=120, description="Closing ask: save, share, tag…")
    pinned_comment: bool = True


class CastRole(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(min_length=1, max_length=40)
    description: str = Field(default="", max_length=240)


HexColour = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


# How long one small word or phrase of a text look can be. Search suggestions wrap to two lines.
EXTRA_LENGTH = 44
SUGGESTION_LENGTH = 72


class CardScene(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    layout: Literal["poster", "split", "ticket", "quote", "spotlight"]
    kind: Literal["hook", "question", "fact", "tip", "quote", "story", "reveal", "cta"]
    label: str = Field(max_length=26)
    text: str = Field(min_length=1, max_length=105)
    fixed: bool
    seconds: float = Field(ge=1, le=9)
    # Still-pictures templates only: what this scene's picture shows (an example; each reel
    # gets its own pictures for its own topic).
    picture: str = Field(default="", max_length=200, exclude_if=lambda v: not v)
    # Text looks only: small extra words whose meaning depends on the look (a quiz's answers,
    # right one first; the two sides of a this-or-that; a price; who sent a notification).
    extras: list[Annotated[str, Field(max_length=SUGGESTION_LENGTH)]] = Field(
        default_factory=list, max_length=4, exclude_if=lambda v: not v
    )
    side: Literal["them", "me"] = Field(
        default="them",
        description="Text messages only: who sends it",
        exclude_if=lambda v: v == "them",
    )
    act: Literal["", "rethink", "heart", "haha", "strike", "tick"] = Field(
        default="",
        description="One small thing that happens to the line. texts: rethink, heart, haha. "
        "notes: strike, tick",
        exclude_if=lambda v: not v,
    )


TextScreen = Literal[
    "paper", "notes", "texts", "lockscreen", "search", "slam", "lyrics", "magazine", "marker",
    "sticky", "ranking", "receipt", "quiz", "versus", "comment", "post", "terminal", "flap",
    "diary", "reviews", "switches",
]  # fmt: skip
TextFont = Literal[
    "Inter", "Playfair", "Playfair Italic", "DM Serif", "Instrument Serif", "Fraunces", "Abril",
    "Anton", "Bebas", "Archivo Black", "Poppins Black", "Bricolage", "Space Grotesk", "Syne",
    "Unbounded", "Bangers", "Shrikhand", "Caveat", "Permanent Marker", "Special Elite", "VT323",
    "Space Mono",
]  # fmt: skip


class CardDeck(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=70)
    direction: str = Field(min_length=1, max_length=300)
    paper: HexColour
    ink: HexColour
    accent: HexColour
    font: TextFont
    scenes: list[CardScene] = Field(min_length=1, max_length=10)
    # "cards": typography on coloured paper, silent. "pictures": a new still picture for each
    # scene with gentle camera moves, words on screen and a narrator. Not animation.
    style: Literal["cards", "pictures"] = Field(default="cards", exclude_if=lambda v: v == "cards")
    # Still pictures only: how every picture looks, and how and where the words sit.
    look: str = Field(default="", max_length=200, exclude_if=lambda v: not v)
    words: Literal["tiktok", "serif", "sans", "boxed"] = Field(
        default="tiktok", exclude_if=lambda v: v == "tiktok"
    )
    place: Literal["upper", "center", "lower"] = Field(
        default="lower", exclude_if=lambda v: v == "lower"
    )
    # Text looks only: which screen the words are drawn as (see reels/looks.py).
    screen: TextScreen = Field(default="paper", exclude_if=lambda v: v == "paper")
    title: str = Field(
        default="",
        max_length=30,
        description="The screen's heading: chat name, masthead, shop or account name",
        exclude_if=lambda v: not v,
    )
    backdrop: Literal[
        "plain", "glow", "grid", "dots", "rays", "waves", "stripes", "confetti"
    ] = Field(default="plain", exclude_if=lambda v: v == "plain")
    motion: Literal["calm", "snappy", "loud"] = Field(
        default="snappy", exclude_if=lambda v: v == "snappy"
    )
    sounds: bool = Field(
        default=False,
        description="Real recorded clicks, pops and typing on the action. Never music",
        exclude_if=lambda v: not v,
    )
    vary: bool = Field(
        default=False,
        description="Give each reel in a batch its own colours",
        exclude_if=lambda v: not v,
    )

    @model_validator(mode="after")
    def extras_fit_their_look(self) -> CardDeck:
        if self.screen != "search" and any(
            len(e) > EXTRA_LENGTH for s in self.scenes for e in s.extras
        ):
            raise ValueError(f"Extras can be at most {EXTRA_LENGTH} characters in this look")
        return self


class TemplateSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Only the live builder creates these. Keep older templates and writer schemas intact.
    cards: SkipJsonSchema[CardDeck | None] = Field(default=None, exclude_if=lambda v: v is None)
    # An open canvas (animation reels): the writer decides how many scenes, what each does and
    # how long it lasts; the template only lends its look, sound and picture style.
    freeform: SkipJsonSchema[bool] = Field(default=False, exclude_if=lambda v: not v)
    reel_type: str = Field(min_length=2, max_length=120)
    summary: str = Field(default="", max_length=500)
    niche: str = Field(
        default="",
        max_length=40,
        description="Which kind of page this template is for (e.g. couples, cooking); empty = any",
    )
    faceless: bool = Field(
        default=False, description="Pictures show hands and things only, never a face"
    )
    hook_style: str = Field(default="", max_length=200)
    story: list[str] = Field(
        default_factory=list,
        max_length=8,
        description="The story shape in plain words, step by step (what each part must do)",
    )
    example: str = Field(
        default="",
        max_length=900,
        description="One finished example script, to show the level of specificity wanted",
    )
    visual_style: str = Field(default="", max_length=240)
    grade: Literal["", "warm", "golden", "cool", "muted", "film", "night"] = ""
    grain: float = Field(default=0.0, ge=0, le=0.12)
    cast: list[CastRole] = Field(default_factory=list, max_length=6)
    beats: list[BeatSpec] = Field(min_length=1, max_length=10)
    text: TextSpec = Field(default_factory=TextSpec)
    sound: SoundSpec = Field(default_factory=SoundSpec)
    caption: CaptionSpec = Field(default_factory=CaptionSpec)
    edit: EditSpec = Field(default_factory=EditSpec)
    min_seconds: float = Field(default=6, ge=3, le=90)
    max_seconds: float = Field(default=14, ge=3, le=90)
    avoid: list[str] = Field(
        default_factory=list, max_length=20, description="Words/ideas never to use"
    )

    @model_validator(mode="after")
    def _bounds(self) -> TemplateSpec:
        if self.max_seconds < self.min_seconds:
            self.min_seconds, self.max_seconds = self.max_seconds, self.min_seconds
        self.caption.hashtags_max = max(self.caption.hashtags_max, self.caption.hashtags_min)
        return self

    @property
    def target_seconds(self) -> float:
        return sum(b.seconds for b in self.beats)


SOFT_LUXURY_POV = TemplateSpec(
    reel_type="Soft-luxury couple POV, secret hook",
    summary=(
        "A quiet, aspirational couple moment told as POV text over still scenes. The first line "
        "is framed as a secret the viewer is let in on; the next lines build it; the last beat "
        "pays it off softly. Recurring couple, static luxurious places, slow camera."
    ),
    hook_style="framed as a secret or something only she knows (e.g. 'he doesn't know I…')",
    visual_style="soft luxury, muted warm tones, natural window light, quiet expensive interiors",
    grade="warm",
    grain=0.04,
    cast=[
        CastRole(role="girlfriend", description="the POV narrator; quiet, fashionable"),
        CastRole(role="boyfriend", description="soft-luxury boyfriend; calm, attentive"),
    ],
    beats=[
        BeatSpec(
            role="hook",
            seconds=3.0,
            text="hook",
            text_hint="The secret, in her voice, under 12 words",
            shot=ShotSpec(
                route="scene_still",
                setting_hint="luxury apartment or hotel",
                cast_roles=["girlfriend", "boyfriend"],
                action_hint="candid moment, one of them looking away",
                cameras=["push_in", "handheld"],
            ),
        ),
        BeatSpec(
            role="build",
            seconds=3.0,
            text="line",
            text_hint="What it means / what happened next",
            shot=ShotSpec(
                route="scene_still",
                setting_hint="same world: restaurant, car, balcony",
                cast_roles=["boyfriend"],
                action_hint="a small gesture of care",
                cameras=["pan_left", "pan_right", "handheld"],
            ),
        ),
        BeatSpec(
            role="payoff",
            seconds=3.5,
            text="reveal",
            text_hint="Soft payoff that makes people tag their partner",
            shot=ShotSpec(
                route="scene_still",
                setting_hint="intimate, warm light",
                cast_roles=["girlfriend", "boyfriend"],
                action_hint="together, close, not looking at camera",
                cameras=["pull_out", "drift_up"],
            ),
        ),
    ],
    text=TextSpec(look="serif", position="center", size="m"),
    sound=SoundSpec(
        mode="music",
        mood="soft romantic",
        note="Swap in a trending soft sound when posting if one fits.",
    ),
    caption=CaptionSpec(variants=3, length="short", hashtags_min=3, hashtags_max=5, cta="tag him"),
    min_seconds=7,
    max_seconds=13,
    avoid=["cheating", "toxic", "jealous", "red flag"],
)
