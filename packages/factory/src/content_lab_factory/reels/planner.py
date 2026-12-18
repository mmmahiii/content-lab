"""Planning one reel from a template: hook, beats, shots, captions. Then code polices it.

Claude writes the plan when a key is set; otherwise a built-in drafter fills the template
from its hints and the hook bank. Either way :func:`police` checks and repairs the plan with
fixed rules before anything is rendered or paid for.
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.db import dumps
from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.reels.spec import TemplateSpec
from content_lab_factory.sounds import WORDS as _SOUND_WORDS
from content_lab_factory.spend import SpendBlocked

SOUND_WORDS = list(_SOUND_WORDS)


class PlannedShot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    setting: str = Field(description="The place, concretely (e.g. 'hotel suite, morning light')")
    setting_tags: list[str] = Field(description="2-4 short tags for the place, e.g. 'hotel suite'")
    dish: str = Field(
        default="",
        max_length=40,
        description="Food pages only: the dish or ingredient in the picture, 1-3 lowercase"
        " words, the same every time it's the same food (e.g. 'jollof rice'). Else empty",
    )
    cast_roles: list[str] = Field(description="Which template cast roles are in the shot")
    action: str = Field(description="What is happening, one sentence, filmable as a still")
    mood_tags: list[str] = Field(description="1-3 mood words")
    sounds: list[str] = Field(
        default_factory=list,
        description="0-3 things you'd HEAR in this shot, from: "
        + ", ".join(SOUND_WORDS)
        + " ([] for a still or quiet shot)",
    )
    camera: str = Field(description="One camera move from the beat's allowed list")


class PlannedCut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    framing: Literal["wide", "medium", "close", "detail"] = Field(
        description="wide: whole scene; medium: people waist-up; close: a face; detail: hands/object"
    )
    focus: str = Field(description="What this framing centres on, e.g. 'his hands on the mug'")
    text: str = Field(
        default="",
        description="On-screen text that appears on this cut ('' keeps the previous text up)",
    )
    kicker: str = Field(default="", description="Small label, only if the template uses them")
    who: str = Field(default="", description="Chat look only: 'her' or 'him' (who sent it)")


class PlannedBeat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    seconds: float
    text: str = Field(description="On-screen text for this beat ('' when the beat has none)")
    shot: PlannedShot
    cuts: list[PlannedCut] = Field(
        default_factory=list,
        description="The beat's cuts in order (as many as the template's cuts for the beat)",
    )


class ReelPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    story: str = Field(
        default="",
        description=(
            "Write this FIRST: the whole mini-story in 2-3 plain sentences: the situation, the "
            "turn, and why the ending pays off the hook."
        ),
    )
    concept: str = Field(description="The reel's idea in one sentence")
    hook: str = Field(description="The hook line shown first")
    beats: list[PlannedBeat]
    captions: list[str] = Field(description="Post caption variants, without hashtags")
    hashtags: list[str]
    pinned_comment: str
    alt_text: str = Field(description="Accessible description of what the reel shows")
    cover_text: str = Field(description="the cover text: usually the hook itself, at most 8 words")
    music_mood: str = Field(
        description="The music's mood in 1-3 words, or 'no music' when the shots' own sounds "
        "(sizzling, chopping) should carry the reel"
    )
    posting_note: str = Field(description="When/how to post it, one sentence")


@dataclass
class Finding:
    check: str
    severity: Literal["blocker", "warning"]
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"check": self.check, "severity": self.severity, "message": self.message}


@dataclass
class PlanContext:
    page: dict[str, Any] | None = None
    cast: dict[str, dict[str, Any]] = field(default_factory=dict)  # role -> character row
    known_settings: list[str] = field(default_factory=list)
    recent_hooks: list[str] = field(default_factory=list)
    bank_hooks: list[str] = field(default_factory=list)
    # Real hooks that are working in the feed right now (from the eyes): shapes, not words.
    feed_hooks: list[str] = field(default_factory=list)
    # A batch brief: {"topic": str, "themes": [str], "kind": "text"|"animation"|"real"}.
    brief: dict[str, Any] = field(default_factory=dict)
    seed: str = ""


SYSTEM = """You write and storyboard short vertical reels for a content factory. Code then \
edits them from a few reusable stills: each picture is cut into several framings (wide, \
medium, close, detail) with camera moves, so ONE picture can carry several cuts.

What makes a reel good, in order:
1. One coherent mini-story. A single situation, told in order, where every line follows from \
the one before. A stranger must understand it on one watch, with the sound off.
2. A hook that opens a specific question, and an ending that answers THAT question. Before \
writing lines, decide the payoff, then write the hook that sets it up.
3. Concrete, visual detail: objects, places, times, exact words people said. Never vague \
feelings-words ('the little things', 'quiet love', 'care', 'noticing') in place of a detail.
4. It must read like a real reel from the feed, typed on a phone by a 24-year-old, NOT \
like a book. Write the way people actually caption reels:
   - lowercase, short, punchy. fragments are fine. no full stops at the end of lines.
   - everyday words and real speech patterns: "pov:", "the way he...", "not him...", \
"me: / him:", "he really said", "i'm obsessed", "be so for real", "11/10", "ok but".
   - funny or warm, a little self-aware. specific nouns (tesco, oat milk, the 79 bus).
   - NEVER literary or poetic: no "quietly", "softly", "tender", "whisper", "somehow", \
"in that moment", "I realised", "my heart", "the little things", no metaphors, no \
semicolons or em dashes, no 'secrets' that don't make sense.
   - good: "pov: he still asks if i've eaten every day at 1pm" / "him: what's wrong \
me: nothing him: *already ordering wingstop*"
   - bad: "he leaves the light on for me, and somehow that says everything"
5. Text and pictures agree: each line is about what is on screen, or what just happened there. \
Keep the number of different places small (the template says which beats share a picture).

Rules you always follow:
- Everyone shown is a fictional adult character; never a real or famous person.
- No fake engagement bait, impersonation, deception or hate. Promotion only if the page says so, \
and then disclosed.
- On-screen text is short and natural; no hashtags or emojis in it (they cannot render).
- Never use filler like "in today's video", "let's dive in", "smash that like".
- Never reuse or lightly reword a recent hook.
- Prefer places that already exist in the asset bank, so nothing is paid for twice."""


def plan_prompt(template: TemplateSpec, ctx: PlanContext) -> str:
    cast = {
        role: {
            "id": row["id"],
            "name": row["name"],
            **{
                k: v
                for k, v in (row.get("profile") or {}).items()
                if k
                in ("archetype", "look", "fashion_signature", "tone", "phrases", "role_on_page")
            },
        }
        for role, row in ctx.cast.items()
    }
    parts = [
        f"Template:\n{dumps(template.model_dump())}",
        f"Page DNA:\n{dumps((ctx.page or {}).get('dna') or {})}" if ctx.page else "Page: none yet",
        f"Recurring cast by role:\n{dumps(cast)}" if cast else "Cast: describe roles generically",
        "Places already in the asset bank (reuse these when they fit): "
        + (", ".join(ctx.known_settings[:40]) or "none yet"),
        "Recent hooks on this page (do not repeat or paraphrase): "
        + (" | ".join(ctx.recent_hooks[:30]) or "none"),
        *(
            [
                "Hooks doing well in the feed right now (study their shape: the length, the"
                " opening words, the kind of question they open. NEVER copy or lightly reword"
                " them; write new words for this page): " + " | ".join(ctx.feed_hooks[:5])
            ]
            if ctx.feed_hooks
            else []
        ),
        *(_brief_lines(ctx.brief) if ctx.brief else []),
        _beat_guide(template),
        (
            f"Write one reel with exactly {len(template.beats)} beats, in the template's order,"
            f" with the template's text roles. Total length"
            f" {template.min_seconds:g}-{template.max_seconds:g}s."
            f" {template.caption.variants} caption variants,"
            f" {template.caption.hashtags_min}-{template.caption.hashtags_max} hashtags."
            " Fill `story` first. For each beat, give exactly the number of cuts listed above;"
            " put the beat's line on its first cut and leave later cuts' text empty unless the"
            " beat really needs a second line. `text` on the beat = the beat's lines joined."
            " Beats that share a picture keep the same setting and people, so write their"
            " lines about that same moment."
        ),
    ]
    return "\n\n".join(parts)


def _beat_guide(template: TemplateSpec) -> str:
    lines = []
    if template.story:
        lines.append("Story shape:\n" + "\n".join(f"- {step}" for step in template.story))
    if template.example:
        lines.append(
            "Example of the level of detail wanted (do NOT copy it, write a new story):\n"
            + template.example
        )
    rows = []
    for i, b in enumerate(template.beats, start=1):
        picture = {
            "new": "its own picture",
            "previous": "same picture as the previous beat",
            "first": "back to the first picture",
        }[b.shot.picture]
        rows.append(
            f"{i}. {b.role}: {b.seconds:g}s, {b.cuts} cut(s), text={b.text}, {picture};"
            f" {b.text_hint}"
        )
    lines.append("Beats:\n" + "\n".join(rows))
    look = template.text.look
    if look == "chat":
        lines.append(
            "Text look: chat bubbles. Every cut with text is one message; set `who` to 'her'"
            " or 'him'. Lowercase, like real texts."
        )
    elif look == "note":
        lines.append("Text look: a notes-app card she is typing; the hook is the note's title.")
    if template.text.kicker:
        lines.append(
            "Kickers: give each beat's first cut a short label (a time like '9:12 am', a number"
            " like '01', or 'then'/'now'), consistent across the reel."
        )
    return "\n\n".join(lines)


def _brief_lines(brief: dict[str, Any]) -> list[str]:
    """The batch brief, as the planner's most important instruction after the template."""

    out = []
    if brief.get("topic"):
        out.append(
            f"THIS REEL'S TOPIC (the person asked for it, it wins over everything except the"
            f" template's shape): {brief['topic']}. Each reel in the batch takes a different"
            " angle on it, so make this one specific and unlike the obvious take."
        )
    themes = [str(t) for t in brief.get("themes") or [] if str(t).strip()]
    if themes:
        out.append(
            "Recurring elements that must appear in every reel of this batch (work them in"
            " naturally, in the story or the shots): " + "; ".join(themes[:12])
        )
    if brief.get("angle"):
        out.append(f"Angle for this reel: {brief['angle']}")
    return out


def plan_reel(
    template: TemplateSpec,
    ctx: PlanContext,
    *,
    writer: ClaudeWriter | None,
    subject: str | None = None,
) -> tuple[ReelPlan, str]:
    if writer is not None and writer.enabled:
        try:
            plan = writer.structured(
                purpose="plan_reel",
                system=SYSTEM,
                prompt=plan_prompt(template, ctx),
                output=ReelPlan,
                subject=subject,
                # A reel plan is short, but the model may think first: leave room so the
                # answer is never cut off (only the tokens used are paid for).
                max_tokens=8000,
                effort="low",
                estimate_input_tokens=3500,
            )
            return plan, "claude"
        except WriterUnavailable:
            pass
        except SpendBlocked as exc:
            if exc.reason != "reel_cap":
                raise
    return draft_plan(template, ctx), "built-in"


# ---- built-in drafter ------------------------------------------------------------------

_SECRET_HOOKS = [
    "He doesn't know I saw what he wrote in his notes app",
    "Nobody knows why he always orders for me",
    "He thinks I didn't notice what he did last Friday",
    "The thing he does when he thinks I'm asleep",
    "I found out why he always walks on the road side",
    "He still doesn't know I kept the first receipt",
]
_BUILD_LINES = [
    "every list was things I'd mentioned once",
    "he remembers the small things before I say them",
    "he booked the table I talked about in March",
    "turns out he's been planning it for weeks",
]
_PAYOFF_LINES = [
    "so this year, I'm planning his",
    "keep the one who listens",
    "some love is quiet like that",
    "and that's why it's him",
]
_SETTINGS = [
    ("luxury apartment, soft morning light", ["luxury apartment"]),
    ("hotel suite with tall windows", ["hotel suite"]),
    ("quiet candlelit restaurant", ["restaurant"]),
    ("back seat of a black car at night", ["car interior"]),
    ("stone balcony at golden hour", ["balcony"]),
]

# Food pages: one dish per reel, told in the page's casual voice.
_DISHES = [
    (
        "chorizo gnocchi",
        "3 ingredients. 12 mins. tastes like a £14 date night",
        [
            "chorizo into a cold pan till the oil goes orange",
            "gnocchi in, don't touch it for 4 mins",
        ],
        "spinach on top and done. you're welcome",
    ),
    (
        "egg fried rice",
        "turning the sad stuff left in my fridge into dinner",
        ["cold rice, 2 eggs, half an onion", "hot pan, rice in first, eggs pushed to the side"],
        "6 mins later: egg fried rice that slaps",
    ),
    (
        "tomato pasta",
        "the £2 pasta i make when i can't be bothered",
        ["tin of tomatoes, garlic, a lot of butter", "cook it down while the pasta boils"],
        "pasta water in at the end. that's the secret",
    ),
    (
        "chicken traybake",
        "tuesday traybake (do not tell the flatmates)",
        [
            "4 chicken thighs, paprika, whatever veg is dying",
            "200 for 35 mins, don't open the door",
        ],
        "honey on top at the end. they always ask",
    ),
]


def draft_plan(template: TemplateSpec, ctx: PlanContext) -> ReelPlan:
    rng = random.Random(
        int(hashlib.sha256(f"{ctx.seed}|{template.reel_type}".encode()).hexdigest(), 16)
    )
    recent = {_norm(h) for h in ctx.recent_hooks}
    if template.niche == "cooking" and not (
        ctx.brief and (ctx.brief.get("topic") or ctx.brief.get("angle"))
    ):
        return _draft_cooking(template, ctx, rng, recent)
    if ctx.brief and template.niche != "couples":
        # A batch brief (topic, themes, angle) wins over the stock dish list, so a batch
        # about tacos stays about tacos even without a writer key.
        # Pages outside couples (comics, visionary, generic text) draft from the brief,
        # never from couples lines. The studio module ships with the UI rebuild.
        try:
            from content_lab_factory.studio.drafts import draft_from_brief
        except ImportError:
            draft_from_brief = None
        if draft_from_brief is not None:
            return draft_from_brief(template, ctx, ctx.brief)
    hook_pool = [
        h for h in [*ctx.bank_hooks, *_SECRET_HOOKS] if _norm(h) not in recent
    ] or _SECRET_HOOKS
    hook = rng.choice(hook_pool)
    known = [(s, [s]) for s in ctx.known_settings] or _SETTINGS
    beats: list[PlannedBeat] = []
    for beat in template.beats:
        setting, tags = rng.choice(known)
        if beat.shot.setting_hint and not ctx.known_settings:
            setting = f"{beat.shot.setting_hint}, {setting}"
        if beat.text == "hook":
            text = hook
        elif beat.text == "line":
            text = rng.choice(_BUILD_LINES)
        elif beat.text in ("reveal", "cta"):
            text = rng.choice(_PAYOFF_LINES)
        else:
            text = ""
        beats.append(
            PlannedBeat(
                role=beat.role,
                seconds=beat.seconds,
                text=text,
                cuts=default_cuts(beat.cuts, text, beat.shot.action_hint),
                shot=PlannedShot(
                    setting=setting,
                    setting_tags=tags,
                    cast_roles=list(beat.shot.cast_roles),
                    action=beat.shot.action_hint or "a quiet candid moment",
                    mood_tags=["soft", "warm"],
                    camera=rng.choice(beat.shot.cameras),
                ),
            )
        )
    tag_pool = [
        "#couplegoals",
        "#softlife",
        "#relationshipgoals",
        "#couples",
        "#quietluxury",
        "#lovestory",
    ]
    if template.niche == "cooking":
        tag_pool = ["#easyrecipes", "#dinnerideas", "#homecooking", "#cheapmeals", "#foodtok"]
    rng.shuffle(tag_pool)
    page_tags = list(((ctx.page or {}).get("dna") or {}).get("hashtags") or [])
    tag_pool = list(dict.fromkeys([*page_tags, *tag_pool]))
    cta = template.caption.cta or "save this"
    return ReelPlan(
        concept=f"{template.reel_type}: {hook}",
        hook=hook,
        beats=beats,
        captions=[
            f"{hook.rstrip('.…')}… {cta} 🤍",
            *(
                [f"Saving this for tonight. {cta}.", f"Easier than it looks. {cta}."]
                if template.niche == "cooking"
                else [
                    f"The small things are the big things. {cta}.",
                    f"Quiet love hits different. {cta}.",
                ]
            ),
        ][: template.caption.variants],
        hashtags=tag_pool[: template.caption.hashtags_max],
        pinned_comment="Which part got you? 👀",
        alt_text=(
            "Hands cooking a simple dish in a home kitchen, with on-screen text."
            if template.niche == "cooking"
            else "A couple in a softly lit, elegant setting, with on-screen text telling a small story."
        ),
        cover_text=_cover_words(hook),
        music_mood=template.sound.mood,
        posting_note="Post in the evening when your audience is most active.",
    )


def _draft_cooking(
    template: TemplateSpec, ctx: PlanContext, rng: random.Random, recent: set[str]
) -> ReelPlan:
    fresh = [d for d in _DISHES if _norm(d[1]) not in recent] or _DISHES
    dish, hook, lines, payoff = rng.choice(fresh)
    beats: list[PlannedBeat] = []
    n_line = 0
    for beat in template.beats:
        if beat.text == "hook":
            text = hook
        elif beat.text == "line":
            text = lines[n_line % len(lines)]
            n_line += 1
        elif beat.text in ("reveal", "cta"):
            text = payoff
        else:
            text = ""
        where = beat.shot.setting_hint or "home kitchen counter"
        focus = beat.shot.action_hint or f"hands with the {dish}"
        beats.append(
            PlannedBeat(
                role=beat.role,
                seconds=beat.seconds,
                text=text,
                cuts=default_cuts(beat.cuts, text, focus),
                shot=PlannedShot(
                    setting=f"{where}, home kitchen, warm window light",
                    setting_tags=["home kitchen"],
                    dish=dish,
                    cast_roles=[],
                    action=f"{focus}: {dish}",
                    mood_tags=["warm", "cosy"],
                    camera=rng.choice(beat.shot.cameras),
                ),
            )
        )
    page_tags = list(((ctx.page or {}).get("dna") or {}).get("hashtags") or [])
    tags = ["#easyrecipes", "#dinnerideas", "#homecooking", "#cheapmeals", "#foodtok"]
    rng.shuffle(tags)
    cta = template.caption.cta or "save this for later"
    return ReelPlan(
        concept=f"{template.reel_type}: {dish}",
        hook=hook,
        beats=beats,
        captions=[
            f"{hook} 🍳 {cta}",
            f"saving this for tonight. {cta}",
            f"easier than it looks. {cta}",
        ][: template.caption.variants],
        hashtags=list(dict.fromkeys([*page_tags, *tags]))[: template.caption.hashtags_max],
        pinned_comment="what would you add? 👀",
        alt_text=f"Hands making {dish} in a home kitchen, with on-screen text.",
        cover_text=_cover_words(hook),
        music_mood=template.sound.mood,
        posting_note="Post around dinner time, 5-7pm.",
    )


_FRAMINGS: list[Literal["wide", "medium", "close", "detail"]] = [
    "wide",
    "close",
    "medium",
    "detail",
]


def default_cuts(count: int, text: str, focus: str) -> list[PlannedCut]:
    return [
        PlannedCut(
            framing=_FRAMINGS[i % len(_FRAMINGS)],
            focus=focus or "the people",
            text=text if i == 0 else "",
        )
        for i in range(max(count, 1))
    ]


# ---- code polices ----------------------------------------------------------------------

FILLER = (
    "in today's video",
    "let's dive in",
    "smash that",
    "don't forget to like",
    "hey guys",
    "without further ado",
    "make sure to subscribe",
    "link in bio",
)
_EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿]")


def _norm(text: str) -> str:
    text = re.sub(r"['’]", "", text.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())


def similarity(a: str, b: str) -> float:
    wa, wb = set(_norm(a).split()), set(_norm(b).split())
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def police(
    plan: ReelPlan, template: TemplateSpec, ctx: PlanContext
) -> tuple[ReelPlan, list[Finding]]:
    """Check and repair a plan with fixed rules. Blockers stop the reel before any spend."""

    findings: list[Finding] = []
    data = plan.model_dump()
    data["hook"] = _clean(data["hook"])
    beats = data["beats"]
    # Beats: exactly the template's, in order.
    if len(beats) != len(template.beats):
        findings.append(
            Finding(
                "structure",
                "warning",
                f"plan had {len(beats)} beats; template has {len(template.beats)}",
            )
        )
        while len(beats) < len(template.beats):
            beats.append(dict(beats[-1]))
        beats = beats[: len(template.beats)]
    cast_roles = {c.role for c in template.cast}
    for beat, spec in zip(beats, template.beats, strict=True):
        beat["role"] = spec.role
        if spec.text == "none":
            beat["text"] = ""
        if spec.text == "hook":
            beat["text"] = data["hook"]
        shot = beat["shot"]
        if shot["camera"] not in spec.shot.cameras:
            shot["camera"] = spec.shot.cameras[0]
        # A template with no cast has no people: stray roles would add "People: hero." to
        # picture descriptions.
        shot["cast_roles"] = [r for r in shot["cast_roles"] if r in cast_roles]
        if spec.shot.route == "background_only":
            shot["cast_roles"] = []
        beat["text"] = _clean(beat["text"])
        beat["seconds"] = min(max(float(beat["seconds"]), 0.8), 15.0)
        _police_cuts(beat, spec)
    # Food reels: every shot names its dish, so pictures are matched on the food, not just
    # the kitchen and mood. A shot left blank takes the reel's main dish.
    if template.niche == "cooking" or template.faceless:
        dishes = [str(b["shot"].get("dish") or "").strip() for b in beats]
        named = [d for d in dishes if d]
        if named:
            main = max(set(named), key=named.count)
            for b, dish in zip(beats, dishes, strict=True):
                if not dish:
                    b["shot"]["dish"] = main
    # Length: scale into the template's bounds.
    total = sum(b["seconds"] for b in beats)
    target = min(max(total, template.min_seconds), template.max_seconds)
    if abs(target - total) > 0.01:
        factor = target / total
        for b in beats:
            b["seconds"] = round(b["seconds"] * factor, 2)
        findings.append(Finding("length", "warning", f"stretched {total:.1f}s to {target:.1f}s"))
    data["beats"] = beats
    # Words.
    hook_words = len(data["hook"].split())
    if hook_words == 0:
        findings.append(Finding("hook", "blocker", "the hook is empty"))
    elif hook_words > template.text.max_words_hook + 4:
        findings.append(
            Finding(
                "hook",
                "blocker",
                f"hook has {hook_words} words (max {template.text.max_words_hook})",
            )
        )
    elif hook_words > template.text.max_words_hook:
        findings.append(Finding("hook", "warning", f"hook is long ({hook_words} words)"))
    for b in beats:
        for c in b["cuts"]:
            n = len(c["text"].split())
            if b["role"] != beats[0]["role"] and n > template.text.max_words_line + 6:
                findings.append(Finding("text", "blocker", f"{b['role']} text has {n} words"))
    banned = [w.lower() for w in template.avoid]
    page_banned = ((ctx.page or {}).get("dna") or {}).get("off_limits") or []
    banned += [str(w).lower() for w in page_banned]
    all_text = " ".join(
        [
            data["hook"],
            *(b["text"] for b in beats),
            *(c["text"] for b in beats for c in b["cuts"]),
            *data["captions"],
            data["pinned_comment"],
        ]
    ).lower()
    for word in banned:
        if word and re.search(rf"\b{re.escape(word)}\b", all_text):
            findings.append(
                Finding("off_limits", "blocker", f"uses an off-limits word or topic: “{word}”")
            )
    bookish = sorted({w for w in LITERARY if re.search(rf"\b{re.escape(w)}\b", all_text)})
    if bookish:
        findings.append(
            Finding("voice", "warning", "reads like a book, not a reel: " + ", ".join(bookish))
        )
    for phrase in FILLER:
        if phrase in all_text:
            findings.append(Finding("filler", "blocker", f"filler phrase: “{phrase}”"))
    # Repetition against recent hooks.
    for old in ctx.recent_hooks:
        if similarity(old, data["hook"]) >= 0.6:
            findings.append(Finding("repetition", "blocker", f"hook repeats a recent one: “{old}”"))
    # Feed hooks are examples of a shape; copying one is never allowed.
    for seen in ctx.feed_hooks:
        if similarity(seen, data["hook"]) >= 0.6:
            findings.append(
                Finding("copying", "blocker", f"hook copies one from the feed: “{seen}”")
            )
            break
    # Captions & hashtags.
    caps = [c.strip()[:2200] for c in data["captions"] if c.strip()]
    if not caps:
        findings.append(Finding("caption", "blocker", "no caption"))
    data["captions"] = caps[: template.caption.variants]
    tags: list[str] = []
    for tag in data["hashtags"]:
        clean = "#" + re.sub(r"[^\w]", "", tag.lstrip("#"))
        if len(clean) > 1 and clean.lower() not in {t.lower() for t in tags}:
            tags.append(clean)
    if len(tags) > template.caption.hashtags_max:
        tags = tags[: template.caption.hashtags_max]
    if len(tags) < template.caption.hashtags_min:
        findings.append(Finding("hashtags", "warning", f"only {len(tags)} hashtags"))
    data["hashtags"] = tags
    if not data["alt_text"].strip():
        data["alt_text"] = "; ".join(b["shot"]["action"] for b in beats)[:400]
    if not data["cover_text"].strip():
        data["cover_text"] = _cover_words(data["hook"])
    return ReelPlan.model_validate(data), findings


LITERARY = (
    "quietly",
    "softly",
    "tender",
    "whisper",
    "somehow",
    "in that moment",
    "i realised",
    "i realized",
    "my heart",
    "the little things",
    "every single",
    "ethereal",
    "gentle",
    "cherish",
    "unspoken",
)


def _clean(text: str) -> str:
    text = " ".join(_EMOJI.sub("", text).replace("#", "").split())
    # How people type captions: no em dashes or semicolons, no full stop at the end.
    text = re.sub(r"\s*[—–]\s*", ", ", text).replace(";", ",")
    if text.endswith(".") and not text.endswith(".."):
        text = text[:-1]
    return text


def _police_cuts(beat: dict[str, Any], spec: Any) -> None:
    """Exactly the template's number of cuts; the beat's text and its cuts' text agree."""

    cuts = [dict(c) for c in beat.get("cuts") or []]
    if not cuts:
        cuts = [
            c.model_dump() for c in default_cuts(spec.cuts, beat["text"], beat["shot"]["action"])
        ]
    while len(cuts) < spec.cuts:
        extra = dict(cuts[-1])
        extra.update(text="", kicker="", framing=_FRAMINGS[len(cuts) % len(_FRAMINGS)])
        cuts.append(extra)
    cuts = cuts[: spec.cuts]
    for c in cuts:
        c["text"] = _clean(c.get("text", ""))
        c["kicker"] = _clean(c.get("kicker", ""))[:24]
        c["who"] = str(c.get("who") or "").strip().lower()[:12]
        c["focus"] = str(c.get("focus") or beat["shot"]["action"])[:200]
    if spec.text == "none":
        for c in cuts:
            c["text"] = ""
    elif spec.text == "hook":
        # The hook beat opens on the hook, word for word.
        if not cuts[0]["text"] or _norm(cuts[0]["text"]) != _norm(beat["text"]):
            rest = [c["text"] for c in cuts[1:] if c["text"]]
            cuts[0]["text"] = beat["text"]
            if rest and any(_norm(r) in _norm(beat["text"]) for r in rest):
                for c in cuts[1:]:
                    c["text"] = ""
    elif not any(c["text"] for c in cuts) and beat["text"]:
        cuts[0]["text"] = beat["text"]
    lines = [c["text"] for c in cuts if c["text"]]
    if spec.text != "hook" and lines:
        beat["text"] = " ".join(lines)
    beat["cuts"] = cuts


def _cover_words(hook: str, limit: int = 8) -> str:
    """The hook itself makes the best cover; trim long ones on a word boundary."""
    words = hook.split()
    return hook if len(words) <= limit else " ".join(words[:limit]) + "…"
