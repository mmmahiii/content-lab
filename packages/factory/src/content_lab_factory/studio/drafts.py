"""Offline scripts. Choose a complete story, never independent random lines."""

from __future__ import annotations

import random
from dataclasses import dataclass

from content_lab_factory.reels import writing
from content_lab_factory.reels.planner import (
    PlanContext,
    PlannedBeat,
    PlannedShot,
    ReelPlan,
    default_cuts,
    similarity,
)
from content_lab_factory.reels.spec import TemplateSpec


@dataclass(frozen=True)
class Draft:
    prop: str
    hook: str
    middle: tuple[str, ...]
    ending: str
    caption: str
    setting: str
    reference: str = ""


_COUPLES = (
    Draft(
        "two mugs",
        "why he keeps making two coffees",
        ("my shift ends at six", "his starts at seven", "we get ten minutes together"),
        "six fifteen is our coffee date",
        "two mugs before the morning bus",
        "kitchen table",
    ),
    Draft(
        "a spare umbrella",
        "he bought a second umbrella",
        ("mine broke last week", "i walk home from the station", "it started raining again"),
        "he was waiting at my stop with both",
        "two umbrellas at the bus stop",
        "rainy bus stop",
    ),
    Draft(
        "two cinema tickets",
        "he kept our first cinema tickets",
        ("we missed the opening scene", "we got stuck in traffic", "i still ask how it starts"),
        "tonight we're watching it from the start",
        "same film, this time on the sofa",
        "living room sofa",
    ),
    Draft(
        "two halves of a sandwich",
        "he cut our sandwich the wrong way",
        ("i always want the crispy end", "he knows that", "i checked both halves"),
        "he saved us both some crust",
        "equal rights to the crispy bit",
        "cafe table",
    ),
    Draft(
        "a marked paperback",
        "why give me a book i already own?",
        ("i'd already read it twice", "this copy had a folded corner", "i turned to that page"),
        "he'd marked the bit i always quote",
        "keeping the folded corner",
        "reading nook",
    ),
    Draft(
        "two mugs",
        "he put my tea in the wrong mug",
        ("mine has a chipped rim", "he turned it round", "the chip's right by the handle"),
        "he took the chipped one himself",
        "we finally swapped mugs",
        "kitchen table",
    ),
    Draft(
        "a spare umbrella",
        "i only brought one umbrella",
        ("he got the same idea", "we met at the bus stop", "the rain stopped"),
        "two umbrellas and a sunny walk home",
        "both of us checked the forecast",
        "rainy bus stop",
    ),
    Draft(
        "two cinema tickets",
        "our first date cost us two cinema tickets",
        ("we started talking outside", "we missed the trailers", "then the whole film"),
        "we never made it past the lobby",
        "two unused tickets on our sofa",
        "living room sofa",
    ),
    Draft(
        "two halves of a sandwich",
        "we both said we weren't hungry",
        ("he ordered one sandwich anyway", "we cut it in half", "both halves went in a minute"),
        "now we're ordering a second one",
        "one sandwich was never enough",
        "cafe table",
    ),
    Draft(
        "a marked paperback",
        "he borrowed my book for a week",
        ("i'd saved my place on page ten", "he got to the end", "i checked my bookmark"),
        "he'd put it back on page ten",
        "a reader who respects the bookmark",
        "reading nook",
    ),
)

_TACOS = Draft(
    "crispy bean tacos",
    "crispy tacos without a fryer?",
    (
        "mash those beans with a fork",
        "cheese on top, then fold",
        "straight into a dry pan",
    ),
    "golden outside. look at that cheese pull",
    "for one, mash 100g cooked beans. fill 2 small tortillas with the beans and 30g grated cheese. fold and dry fry on medium for about 2 min per side until hot and golden",
    "kitchen counter",
)
_FOOD = (
    _TACOS,
    Draft(
        "tomato toast",
        "soggy tomato toast? try this",
        ("dice your tomato", "let the juice drain through a sieve", "toast till golden"),
        "tomatoes on last. still crunchy",
        "for one, dice 1 tomato and drain for 5 min. toast 2 slices of bread on medium for about 2 min until golden. top with tomato and 1 tsp olive oil just before eating",
        "kitchen counter",
    ),
)
_DESK = Draft(
    "a short pencil and two sketches",
    "i drew this mug a year apart",
    ("the first one leaned left", "i kept drawing the same mug", "the pencil's half the size now"),
    "this year's mug finally stands up",
    "one mug, a year of sketching and half a pencil",
    "drawing desk",
)
_MARVEL = Draft(
    "halftone skyline",
    "spider-man's first comic wasn't spider-man?",
    (
        "look at the cover from august 1962",
        "the series was called amazing fantasy",
        "look for the spider-man cover",
    ),
    "there he is. amazing fantasy issue 15",
    "before the amazing spider-man came amazing fantasy issue 15",
    "comic backdrop",
    "Spider-Man debut, Amazing Fantasy #15 (1962)",
)
_DC = Draft(
    "halftone skyline",
    "batman started in someone else's comic?",
    (
        "look for the may 1939 cover",
        "the series was detective comics",
        "the cover shows him swinging above a city",
    ),
    "there he is. detective comics issue 27",
    "batman's first appearance is in detective comics issue 27",
    "comic backdrop",
    "Batman debut, Detective Comics #27 (1939)",
)


def draft_from_brief(template: TemplateSpec, ctx: PlanContext) -> ReelPlan:
    rng = random.Random(f"{ctx.seed}|{template.reel_type}")
    niche = writing.niche(template, ctx)
    topic = str(ctx.brief.get("topic") or "").strip().lower()
    dna = (ctx.page or {}).get("dna") or {}
    page = str((ctx.page or {}).get("handle") or dna.get("niche") or "").lower()
    if niche == "cooking":
        options, tags = _FOOD, ["#easyrecipes", "#homecooking", "#food"]
    elif niche == "comics":
        options = (_DC,) if "dc" in page else (_MARVEL,)
        tags = ["#comics", "#lore", "#superheroes"]
    elif niche == "visionary":
        options, tags = (_DESK,), ["#sketching", "#animation", "#drawing"]
    else:
        options, tags = _COUPLES, ["#couplegoals", "#couples", "#lovestory"]

    matches = [d for d in options if not topic or topic in d.hook or topic in d.prop]
    fresh = [d for d in matches if all(similarity(d.hook, h) < 0.6 for h in ctx.recent_hooks)]
    familiar = [d for d in fresh if d.setting in ctx.known_settings]
    draft = rng.choice(familiar or fresh or matches or options)
    # Unsupported briefs are for review only. Never pay for a random off-topic story.
    problem = ""
    if not matches or ctx.brief.get("themes"):
        problem = "The offline scripts do not cover this brief."
    lines = [b for b in template.beats if b.text != "none"]
    steps = draft.middle
    if niche == "cooking" and len(lines) < 5:
        # Each post caption still carries the full method.
        steps = (
            (
                "mashed beans and cheese inside",
                "fold and fry in a dry pan",
            )
            if draft is _TACOS
            else ("drain the diced tomato", "toast the bread until golden")
        )
        if len(lines) == 3:
            steps = ("fry the folded tacos without oil",) if draft is _TACOS else (steps[0],)
    middle = iter(steps)
    beats = []
    for spec in template.beats:
        if spec.text == "none":
            text = ""
        elif spec.text == "hook":
            text = draft.hook
        elif spec is lines[-1]:
            text = draft.ending
        else:
            text = next(middle, "")
        action = f"{draft.prop} on the {draft.setting}" if niche == "cooking" else draft.prop
        beats.append(
            PlannedBeat(
                role=spec.role,
                seconds=spec.seconds,
                text=text,
                cuts=default_cuts(spec.cuts, text, action),
                shot=PlannedShot(
                    setting=draft.setting,
                    setting_tags=[draft.setting],
                    cast_roles=list(spec.shot.cast_roles),
                    action=action,
                    dish=draft.prop if niche == "cooking" else "",
                    mood_tags=["warm"],
                    camera=rng.choice(spec.shot.cameras),
                ),
            )
        )
    story = ". ".join(b.text for b in beats if b.text)
    if len(lines) > len(steps) + 2:
        problem = "This format needs more lines than the offline script provides."
    review = writing.ScriptReview(
        makes_sense=2 if matches else 0,
        hook_clear=2 if lines and lines[0].text == "hook" else 0,
        beats_follow=2
        if all(b.text or spec.text == "none" for b, spec in zip(beats, template.beats, strict=True))
        else 0,
        payoff=2 if draft.ending in story else 0,
        voice=2
        if all(len(b.text.split()) <= template.text.max_words_line + 6 for b in beats)
        else 0,
        problem=problem,
        unsure_facts=[],
    )
    return ReelPlan(
        subject=draft.prop,
        subject_visuals=[draft.prop],
        story=story,
        intention=f"it shows {draft.prop}: {draft.ending}"[:240],
        reaction=f"saved or sent to a friend who wants this: {draft.ending}"[:200],
        first_frame=f"{draft.hook}, over {beats[0].shot.action}"[:200] if beats else draft.hook,
        concept=draft.caption,
        hook=draft.hook,
        beats=beats,
        payoff=draft.ending,
        logic=[b.text or "hold the picture" for b in beats],
        fact_checks=[draft.reference] if draft.reference else [],
        review=review,
        captions=[
            draft.caption,
            f"{draft.hook}. {draft.caption}",
            f"{draft.caption}. {draft.ending}",
        ][: template.caption.variants],
        hashtags=list(dict.fromkeys([*(dna.get("hashtags") or []), *tags]))[
            : template.caption.hashtags_max
        ],
        pinned_comment=draft.ending,
        alt_text=f"{draft.prop} at the {draft.setting}. {draft.caption}",
        cover_text=" ".join(draft.hook.split()[:8]),
        music_mood=template.sound.mood,
        posting_note="Offline draft. Check the script against the planned pictures.",
    )
