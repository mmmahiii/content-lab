"""Open canvas: reels with no fixed structure.

Animation reels aren't made from a template's beat list. The writer looks at a blank reel the
way a person would and decides everything: how many scenes, what each one does, how long it
holds, whether there's a story at all. ``open_canvas`` marks a template as free (keeping only
its look, sound and picture style); ``fit`` then builds the beat list from what the writer
wrote, so the rest of the line (timing, pictures, checks) works as for any template.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from content_lab_factory.reels.spec import BeatSpec, ShotSpec, SoundSpec, TemplateSpec

if TYPE_CHECKING:
    from content_lab_factory.reels.planner import ReelPlan

MAX_SCENES = 10


def blank_animation() -> TemplateSpec:
    """The look and sound an animation reel starts from when no saved format is involved."""

    return TemplateSpec(
        reel_type="Animated story (open canvas)",
        visual_style="animated cartoon, illustrated scenes",
        beats=[BeatSpec(role="hook", seconds=3.0, text="hook", shot=ShotSpec(route="scene_still"))],
        sound=SoundSpec(mode="auto", mood="no music"),
        min_seconds=3,
        max_seconds=90,
    )


def open_canvas(template: TemplateSpec) -> TemplateSpec:
    return template.model_copy(
        update={"freeform": True, "story": [], "example": "", "hook_style": ""}, deep=True
    )


def fit(template: TemplateSpec, plan: ReelPlan) -> TemplateSpec:
    """The template this plan actually needs: one beat per scene the writer wrote."""

    if not template.freeform or not plan.beats:
        return template
    looks = template.beats
    beats = []
    for i, planned in enumerate(plan.beats[:MAX_SCENES]):
        base = looks[min(i, len(looks) - 1)]
        shot = base.shot.model_copy(update={"picture": "new"})
        beats.append(
            BeatSpec(
                role=(planned.role or f"scene {i + 1}")[:40],
                seconds=min(15.0, max(0.8, float(planned.seconds or base.seconds))),
                # The opening scene shows the hook word for word, as on any template.
                text=(
                    "none"
                    if not planned.text.strip()
                    else "hook"
                    if i == 0 and looks[0].text == "hook"
                    else "line"
                ),
                text_hint="",
                shot=shot,
                cuts=min(4, max(1, len(planned.cuts) or 1)),
            )
        )
    total = sum(b.seconds for b in beats)
    return template.model_copy(
        update={
            "beats": beats,
            "min_seconds": 3.0,
            "max_seconds": float(min(90.0, max(template.max_seconds, total + 2))),
        },
        deep=True,
    )


GUIDE = """OPEN CANVAS. There is no template and no required structure. Treat this like a talented
creator staring at a blank 9:16 reel: decide what this reel IS before anything else, then
build exactly what that idea needs. You choose the number of scenes (1 to 10), what each one
does, its role name, how long it holds (0.8-15 s), and how many cuts it has (1-4). A single
uninterrupted shot is allowed; so are twelve quick jokes, a slow mood piece, a fake
documentary, a dialogue, a letter, a poem, a rant, a list, a mystery, a how-to, a
one-image punchline, a day-in-the-life, a parody ad, a before/after, an argument with
yourself. Don't default to hook-twist-payoff: use it only if it's genuinely the best shape
for THIS idea. Surprise is good; formula is not.

What never changes: it has to MEAN something. Every line is intentional and makes sense to a
stranger seeing it once; the scenes connect; the viewer leaves with something (a laugh, a
feeling, a fact, a thought, a want). Write the reel you'd actually stop scrolling for. Total
length is yours to choose (typically 8-40 s)."""
