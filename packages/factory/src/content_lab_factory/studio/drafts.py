"""Built-in reel plans from a batch brief (topic, themes, angle), used only when there is no
Claude key. They follow the template's beats and say what each beat is for, using the topic
and angle, so a no-key test batch is at least about the right thing. Real scripts need Claude.
"""

from __future__ import annotations

import hashlib
import random
import re
from typing import Any

from content_lab_factory.reels.planner import (
    PlanContext,
    PlannedBeat,
    PlannedShot,
    ReelPlan,
    default_cuts,
)
from content_lab_factory.reels.spec import TemplateSpec


def draft_from_brief(template: TemplateSpec, ctx: PlanContext, brief: dict[str, Any]) -> ReelPlan:
    topic = str(brief.get("topic") or "this").strip().lower()
    angle = str(brief.get("angle") or "").strip().lower()
    # A learned shape arrives as "Secret hook: …": the label is for the writer, not the screen.
    angle = re.sub(r"^[\w /]{2,30} hook:\s*", "", angle)
    themes = [str(t) for t in brief.get("themes") or []]
    rng = random.Random(int(hashlib.sha256(f"{ctx.seed}|{angle}|{topic}".encode()).hexdigest(), 16))
    hook = angle or topic
    beats: list[PlannedBeat] = []
    for i, beat in enumerate(template.beats):
        hint = (beat.text_hint or beat.role).lower().replace("___", topic)
        if beat.text == "hook":
            text = hook
        elif beat.text == "none":
            text = ""
        elif beat.text in ("reveal", "cta") and themes and i == len(template.beats) - 1:
            text = f"{hint} ({themes[0]})"
        else:
            # No writer key: say what the beat is for, plainly, so the draft reads as a draft.
            text = re.sub(r"\s*(…|\+ ?(reason|why)|\.\.\.)\s*", " ", hint).strip(" :,")
            if i == 1 and topic not in text:
                text = f"{text} ({topic})"
        setting = beat.shot.setting_hint or (template.visual_style[:60] or "simple backdrop")
        beats.append(
            PlannedBeat(
                role=beat.role,
                seconds=beat.seconds,
                text=text,
                cuts=default_cuts(beat.cuts, text, beat.shot.action_hint or setting),
                shot=PlannedShot(
                    setting=setting,
                    setting_tags=[w for w in setting.split(",")[0].split()[:3]] or ["backdrop"],
                    cast_roles=list(beat.shot.cast_roles),
                    action=beat.shot.action_hint or "no people, just the backdrop",
                    dish=" ".join(topic.split()[:3]) if template.niche == "cooking" else "",
                    mood_tags=["cosy"] if template.niche == "cooking" else ["moody"],
                    camera=rng.choice(beat.shot.cameras),
                ),
            )
        )
    page_tags = list(((ctx.page or {}).get("dna") or {}).get("hashtags") or [])
    cta = template.caption.cta or "follow for more"
    return ReelPlan(
        story=f"Built-in draft (no Claude key): {template.reel_type} about {topic}, angle: {angle or 'none'}.",
        concept=f"{template.reel_type}: {hook}",
        hook=hook,
        beats=beats,
        captions=[f"{hook}. {cta}", f"{topic}: thoughts? {cta}", f"saving this one. {cta}"][
            : template.caption.variants
        ],
        hashtags=page_tags[: template.caption.hashtags_max],
        pinned_comment="what would you add?",
        alt_text=f"Text reel about {topic} over a simple backdrop.",
        cover_text=" ".join(hook.split()[:8]),
        music_mood=template.sound.mood,
        posting_note="Draft made without Claude: add a key in Settings for real scripts.",
    )
