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
from content_lab_factory.spend import SpendBlocked


class PlannedShot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    setting: str = Field(description="The place, concretely (e.g. 'hotel suite, morning light')")
    setting_tags: list[str] = Field(description="2-4 short tags for the place, e.g. 'hotel suite'")
    cast_roles: list[str] = Field(description="Which template cast roles are in the shot")
    action: str = Field(description="What is happening, one sentence, filmable as a still")
    mood_tags: list[str] = Field(description="1-3 mood words")
    camera: str = Field(description="One camera move from the beat's allowed list")


class PlannedBeat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    seconds: float
    text: str = Field(description="On-screen text for this beat ('' when the beat has none)")
    shot: PlannedShot


class ReelPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    concept: str = Field(description="The reel's idea in one sentence")
    hook: str = Field(description="The hook line shown first")
    beats: list[PlannedBeat]
    captions: list[str] = Field(description="Post caption variants, without hashtags")
    hashtags: list[str]
    pinned_comment: str
    alt_text: str = Field(description="Accessible description of what the reel shows")
    cover_text: str = Field(description="the cover text: usually the hook itself, at most 8 words")
    music_mood: str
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
    seed: str = ""


SYSTEM = """You plan short vertical reels for a content factory. You write the words and choose \
the shots; code renders them from reusable stills with gentle camera moves and on-screen text. \
Rules you always follow:
- Everyone shown is a fictional adult character; never a real or famous person.
- No fake engagement bait, impersonation, deception or hate. Promotion only if the page says so, \
and then disclosed.
- On-screen text is short, natural and in the page's voice; no hashtags or emojis in it.
- Never use filler like "in today's video", "let's dive in", "smash that like".
- The hook must stop the scroll in the first 2-3 seconds; never reuse or lightly reword a recent hook.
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
        (
            f"Write one reel with exactly {len(template.beats)} beats, in the template's order,"
            f" with the template's text roles. Total length"
            f" {template.min_seconds:g}-{template.max_seconds:g}s."
            f" {template.caption.variants} caption variants,"
            f" {template.caption.hashtags_min}-{template.caption.hashtags_max} hashtags."
        ),
    ]
    return "\n\n".join(parts)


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
                # A reel plan is short: low effort keeps it to about 2-3p.
                max_tokens=3000,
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


def draft_plan(template: TemplateSpec, ctx: PlanContext) -> ReelPlan:
    rng = random.Random(
        int(hashlib.sha256(f"{ctx.seed}|{template.reel_type}".encode()).hexdigest(), 16)
    )
    recent = {_norm(h) for h in ctx.recent_hooks}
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
            f"The small things are the big things. {cta}.",
            f"Quiet love hits different. {cta}.",
        ][: template.caption.variants],
        hashtags=tag_pool[: template.caption.hashtags_max],
        pinned_comment="Which part got you? 👀",
        alt_text="A couple in a softly lit, elegant setting, with on-screen text telling a small story.",
        cover_text=_cover_words(hook),
        music_mood=template.sound.mood,
        posting_note="Post in the evening when your audience is most active.",
    )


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
        if cast_roles:
            shot["cast_roles"] = [r for r in shot["cast_roles"] if r in cast_roles]
        if spec.shot.route == "background_only":
            shot["cast_roles"] = []
        beat["text"] = _EMOJI.sub("", beat["text"]).replace("#", "").strip()
        beat["seconds"] = min(max(float(beat["seconds"]), 0.8), 15.0)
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
        n = len(b["text"].split())
        if n > template.text.max_words_line + 6:
            findings.append(Finding("text", "blocker", f"{b['role']} text has {n} words"))
    banned = [w.lower() for w in template.avoid]
    page_banned = ((ctx.page or {}).get("dna") or {}).get("off_limits") or []
    banned += [str(w).lower() for w in page_banned]
    all_text = " ".join(
        [data["hook"], *(b["text"] for b in beats), *data["captions"], data["pinned_comment"]]
    ).lower()
    for word in banned:
        if word and re.search(rf"\b{re.escape(word)}\b", all_text):
            findings.append(
                Finding("off_limits", "blocker", f"uses an off-limits word or topic: “{word}”")
            )
    for phrase in FILLER:
        if phrase in all_text:
            findings.append(Finding("filler", "blocker", f"filler phrase: “{phrase}”"))
    # Repetition against recent hooks.
    for old in ctx.recent_hooks:
        if similarity(old, data["hook"]) >= 0.6:
            findings.append(Finding("repetition", "blocker", f"hook repeats a recent one: “{old}”"))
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


def _cover_words(hook: str, limit: int = 8) -> str:
    """The hook itself makes the best cover; trim long ones on a word boundary."""
    words = hook.split()
    return hook if len(words) <= limit else " ".join(words[:limit]) + "…"
