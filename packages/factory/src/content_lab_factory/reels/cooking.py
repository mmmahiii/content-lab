"""Templates for a faceless cooking page: hands and food only, never a face.

Same idea as the couples library: each template fixes the format and the story shape and
shows one example in the voice people actually use on cooking reels; the writer fills in a
new dish every time. Pictures are re-cut across beats so a reel needs one or two new
pictures at most (a few pence), and the bank fills up with reusable food shots.
"""

from __future__ import annotations

from content_lab_factory.reels.spec import (
    BeatSpec,
    CaptionSpec,
    EditSpec,
    ShotSpec,
    SoundSpec,
    TemplateSpec,
    TextSpec,
)

NICHE = "cooking"
STYLE = (
    "faceless cooking video stills: hands and food only, never a face; warm natural window"
    " light, real home kitchen, overhead or close counter-height angles, appetising and a"
    " little messy, shallow depth of field"
)
AVOID = ["diet", "weight loss", "calories", "skinny", "guilt", "cheat meal", "clean eating"]


def _beat(
    role: str,
    seconds: float,
    text: str,
    hint: str,
    *,
    cuts: int = 2,
    picture: str = "new",
    where: str = "",
    action: str = "",
    cameras: list[str] | None = None,
) -> BeatSpec:
    return BeatSpec(
        role=role,
        seconds=seconds,
        text=text,  # type: ignore[arg-type]
        text_hint=hint,
        cuts=cuts,
        shot=ShotSpec(
            route="background_only",
            setting_hint=where,
            cast_roles=[],
            action_hint=action,
            cameras=cameras or ["push_in", "handheld", "drift_down", "pan_right"],
            picture=picture,  # type: ignore[arg-type]
        ),
    )


def _spec(**kw) -> TemplateSpec:  # type: ignore[no-untyped-def]
    kw.setdefault("niche", NICHE)
    kw.setdefault("faceless", True)
    kw.setdefault("visual_style", STYLE)
    kw.setdefault("grade", "warm")
    kw.setdefault("grain", 0.02)
    kw.setdefault("avoid", AVOID)
    return TemplateSpec(**kw)


COOKING_LIBRARY: list[tuple[str, TemplateSpec]] = [
    (
        "3-ingredient dinner",
        _spec(
            reel_type="3-ingredient dinner (steps with a price)",
            summary="A real dinner from three ingredients, in three quick steps, ending on the price.",
            hook_style="'3 ingredients. 10 minutes. tastes like a £16 starter' style promise",
            story=[
                "Hook: the dish + the 3-ingredient promise, specific and a bit cocky.",
                "Steps 1-3: exact and doable (amounts, heat, time), one per beat.",
                "Closer: price per portion or a casual brag, no 'enjoy!'.",
            ],
            example=(
                "3 ingredients. 10 mins. tastes like a £16 starter | 1. gnocchi straight in a "
                "hot pan, no boiling | 2. half a jar of pesto + a splash of the pasta water | 3. "
                "burrata torn on top | £2.40 a portion and i'm not sharing"
            ),
            beats=[
                _beat(
                    "hook",
                    2.4,
                    "hook",
                    "dish + promise",
                    where="the finished dish, close",
                    action="hands tearing burrata over the dish",
                    cameras=["push_in", "push_slow"],
                ),
                _beat(
                    "step 1",
                    2.4,
                    "line",
                    "step 1, exact",
                    where="ingredients on the counter",
                    action="hands adding the first ingredient to a hot pan",
                ),
                _beat(
                    "step 2",
                    2.4,
                    "line",
                    "step 2, exact",
                    picture="previous",
                    cameras=["handheld", "push_in"],
                ),
                _beat("step 3", 2.4, "line", "step 3, exact", picture="first"),
                _beat(
                    "closer",
                    2.4,
                    "reveal",
                    "price or brag",
                    picture="first",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", case="lower", kicker=True),
            sound=SoundSpec(mode="auto", mood="playful upbeat", style="playful"),
            caption=CaptionSpec(cta="save this for tonight"),
            edit=EditSpec(transitions=["punch", "cut", "whip"], caption_motion="pop"),
            min_seconds=10,
            max_seconds=15,
        ),
    ),
    (
        "Mum's recipe by text",
        _spec(
            reel_type="Mum sends her recipe by text (chat bubbles over the cooking)",
            summary="Asking mum for her recipe over text: vague, funny answers, and the dish still turns out perfect.",
            hook_style="the first text asking for the recipe ('mum how do u make ur jollof')",
            story=[
                "4-6 texts: her asking, mum answering vaguely ('enough', 'until it looks right').",
                "One funny exchange about measurements.",
                "Last text from mum: a twist (sweet, or a classic mum line).",
                "Pictures show the cooking happening while they text.",
            ],
            example=(
                "me: mum how much pepper in the stew | mum: enough | me: in grams | mum: i don't "
                "own grams | me: it tastes like yours!! | mum: now you can stop calling me every "
                "sunday. (still call me)"
            ),
            beats=[
                _beat(
                    "ask",
                    2.2,
                    "hook",
                    "her first text to mum",
                    cuts=1,
                    where="a pot on the hob, ingredients around",
                    action="hands stirring",
                    cameras=["push_slow", "handheld"],
                ),
                _beat(
                    "reply",
                    2.0,
                    "line",
                    "mum's vague reply",
                    cuts=1,
                    picture="previous",
                    cameras=["handheld", "push_in"],
                ),
                _beat(
                    "follow up",
                    2.2,
                    "line",
                    "her follow-up",
                    cuts=1,
                    picture="previous",
                    cameras=["push_in"],
                ),
                _beat(
                    "mum again",
                    2.0,
                    "line",
                    "mum, funnier",
                    cuts=1,
                    where="the dish nearly done, close",
                    action="hands tasting from a spoon",
                ),
                _beat(
                    "twist",
                    3.0,
                    "reveal",
                    "the last text, mum's twist",
                    cuts=2,
                    picture="previous",
                    cameras=["push_slow", "pull_out"],
                ),
            ],
            text=TextSpec(
                look="chat", position="upper", size="m", max_words_hook=16, max_words_line=18
            ),
            sound=SoundSpec(mode="auto", mood="lofi cosy", style="lofi"),
            caption=CaptionSpec(cta="send this to your mum"),
            edit=EditSpec(transitions=["cut", "whip"], caption_motion="pop", opening="cut"),
            min_seconds=10,
            max_seconds=15,
        ),
    ),
    (
        "Notes app recipe",
        _spec(
            reel_type="Recipe typed out in the notes app over the cooking",
            summary="A family or 'secret' recipe typed as a notes-app note, with a funny last line.",
            hook_style="the note title ('nan's mac and cheese (DO NOT share)')",
            story=[
                "Note title: the dish + who it's from, with a cheeky rule.",
                "Lines: ingredients and steps, short, in the way people actually write notes.",
                "Last line: the 'secret' or a funny instruction.",
            ],
            example=(
                "title: nan's mac and cheese (do not share) | - 3 cheeses. not 2. nan will know | "
                "- mustard powder, a lot | - bake till the top is crunchy and loud | - secret: "
                "she adds the crisps. always the crisps"
            ),
            beats=[
                _beat(
                    "title",
                    2.6,
                    "hook",
                    "the note title",
                    where="the finished dish fresh from the oven",
                    action="hands pulling a dish out of the oven",
                    cameras=["push_slow", "drift_down"],
                ),
                _beat(
                    "line 1",
                    2.4,
                    "line",
                    "first line",
                    where="ingredients laid out",
                    action="hands grating cheese",
                ),
                _beat("line 2", 2.4, "line", "second line", picture="previous"),
                _beat(
                    "secret",
                    3.0,
                    "reveal",
                    "the secret",
                    picture="first",
                    cameras=["push_in", "push_slow"],
                ),
            ],
            text=TextSpec(
                look="note",
                position="center",
                size="m",
                case="lower",
                max_words_hook=12,
                max_words_line=16,
            ),
            sound=SoundSpec(mode="auto", mood="dreamy cosy", style="dreamy"),
            caption=CaptionSpec(cta="save it before nan finds out"),
            edit=EditSpec(transitions=["cut", "fade"], caption_motion="type", opening="cut"),
            min_seconds=9,
            max_seconds=14,
        ),
    ),
    (
        "Broke but fancy",
        _spec(
            reel_type="POV: broke but want something fancy (cheap swap dinner)",
            summary="A relatable money moment, then a cheap dinner that looks expensive.",
            hook_style="'pov: £4 left till payday but you want something nice' style",
            story=[
                "Hook: the relatable money situation, specific (amount, day).",
                "Two beats: what she makes instead, with the cheap swaps named.",
                "Closer: what it 'feels' like vs what it cost, casual.",
            ],
            example=(
                "pov: £4.20 till payday and i want a restaurant dinner | frozen prawns, garlic, "
                "chilli, spaghetti from the back of the cupboard | lemon zest on top like i'm on "
                "masterchef | tastes like £18. cost £3.10"
            ),
            beats=[
                _beat(
                    "hook",
                    2.6,
                    "hook",
                    "the money situation",
                    where="a nearly empty fridge or cupboard",
                    action="a hand reaching for the last packet",
                    cameras=["push_in", "handheld"],
                ),
                _beat(
                    "make",
                    2.6,
                    "line",
                    "what she makes, the swaps",
                    where="a pan with garlic and chilli",
                    action="hands tossing pasta in the pan",
                ),
                _beat(
                    "finish",
                    2.4,
                    "line",
                    "the fancy finish",
                    picture="previous",
                    cameras=["push_in", "push_slow"],
                ),
                _beat(
                    "closer",
                    2.6,
                    "reveal",
                    "feels like vs cost",
                    where="the plated dish on a table",
                    action="a fork twirling pasta",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", case="lower"),
            sound=SoundSpec(mode="auto", mood="lofi chill", style="lofi"),
            caption=CaptionSpec(cta="for the week before payday"),
            edit=EditSpec(transitions=["punch", "cut", "fade"], caption_motion="words"),
            min_seconds=9,
            max_seconds=13,
        ),
    ),
    (
        "5-minute timeline",
        _spec(
            reel_type="A dinner in 5 minutes, told in timestamps",
            summary="Kicker timestamps (0:00, 1:30, 3:00, 5:00) over the steps of a very fast dinner.",
            hook_style="'dinner in 5 minutes, no microwave' style challenge",
            story=[
                "Each beat is a timestamp kicker and one short line of what happens.",
                "Lines are exact (what goes in, how hot, how long).",
                "Last timestamp lands it: done, with a casual brag.",
            ],
            example=(
                "0:00 eggs in, heat low, don't touch them | 1:30 chilli oil + spring onion | 3:00 "
                "fold, fold, fold | 5:00 on toast. better than brunch and i'm in my pyjamas"
            ),
            beats=[
                _beat(
                    "0:00",
                    2.4,
                    "hook",
                    "start + the challenge",
                    where="a pan on the hob, ingredients",
                    action="hands cracking eggs into a pan",
                ),
                _beat(
                    "middle",
                    2.4,
                    "line",
                    "midway step",
                    picture="previous",
                    cameras=["handheld", "push_in"],
                ),
                _beat("nearly", 2.4, "line", "the key move", picture="previous"),
                _beat(
                    "done",
                    2.8,
                    "reveal",
                    "done + brag",
                    where="the finished plate",
                    action="the plate being set down",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", case="lower", kicker=True),
            sound=SoundSpec(mode="auto", mood="playful upbeat", style="playful"),
            caption=CaptionSpec(cta="try it tomorrow morning"),
            edit=EditSpec(transitions=["whip", "cut", "punch"], caption_motion="pop"),
            min_seconds=9,
            max_seconds=13,
        ),
    ),
    (
        "Rating viral recipes",
        _spec(
            reel_type="Trying a viral recipe and rating it honestly",
            summary="Names the viral recipe, two honest reactions with scores, a final verdict.",
            hook_style="'trying the viral ___ so you don't have to'",
            story=[
                "Hook: the viral recipe, named plainly.",
                "Two beats: one thing that worked, one that didn't, each with a score.",
                "Verdict: final score + one fix that makes it better.",
            ],
            example=(
                "trying the viral feta pasta so you don't have to | the roasted tomatoes: 9/10 "
                "| the texture after 5 mins: 4/10, it sets like cement | verdict 7/10. add "
                "lemon and eat it fast"
            ),
            beats=[
                _beat(
                    "hook",
                    2.4,
                    "hook",
                    "the viral recipe",
                    where="the finished viral dish in its dish",
                    action="hands lifting a spoonful",
                ),
                _beat(
                    "good",
                    2.6,
                    "line",
                    "what worked + score",
                    picture="previous",
                    cameras=["push_in", "handheld"],
                ),
                _beat(
                    "bad",
                    2.6,
                    "line",
                    "what didn't + score",
                    where="a close detail of the dish",
                    action="a fork poking at it",
                ),
                _beat(
                    "verdict",
                    2.6,
                    "reveal",
                    "score + the fix",
                    picture="first",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="boxed", position="upper", size="m", case="lower"),
            sound=SoundSpec(mode="auto", mood="playful", style="playful"),
            caption=CaptionSpec(cta="which one should i try next"),
            edit=EditSpec(transitions=["punch", "cut", "flash"], caption_motion="pop"),
            min_seconds=9,
            max_seconds=13,
        ),
    ),
    (
        "Stop buying this",
        _spec(
            reel_type="Stop buying this, make it at home (swap list)",
            summary="Two or three shop-bought things and the cheaper, better home version of each.",
            hook_style="'stop buying ___. it's 3 ingredients' style",
            story=[
                "Hook: the thing to stop buying and why (price, taste).",
                "Two beats: the home version, exact and short.",
                "Closer: price comparison, casual.",
            ],
            example=(
                "stop buying garlic bread. seriously | soft butter, 4 cloves, parsley, a pinch of "
                "salt | any bread, 8 mins at 200 | 40p vs £1.80 and it's better"
            ),
            beats=[
                _beat(
                    "hook",
                    2.4,
                    "hook",
                    "the thing to stop buying",
                    where="the homemade version, golden",
                    action="hands tearing it open",
                ),
                _beat(
                    "how",
                    2.6,
                    "line",
                    "the home version",
                    where="ingredients on a board",
                    action="hands mixing in a bowl",
                ),
                _beat("bake", 2.4, "line", "cook it", picture="previous"),
                _beat(
                    "closer",
                    2.4,
                    "reveal",
                    "price comparison",
                    picture="first",
                    cameras=["push_in", "pull_out"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="l", case="lower"),
            sound=SoundSpec(mode="auto", mood="lofi", style="lofi"),
            caption=CaptionSpec(cta="what should i make next"),
            edit=EditSpec(transitions=["punch", "cut"], caption_motion="pop"),
            min_seconds=9,
            max_seconds=13,
        ),
    ),
    (
        "Before and after plate",
        _spec(
            reel_type="Raw ingredients to plated (before and after)",
            summary="Ingredients laid out, one key step, then the plated dish, with a cheeky line.",
            hook_style="'turning £5 of random fridge stuff into this' style",
            story=[
                "Hook: the starting point (what's in the fridge), specific.",
                "One beat: the key step that makes it work.",
                "Reveal: the plated dish + a casual brag or joke.",
            ],
            example=(
                "turning the sad stuff left in my fridge into dinner | half an onion, 2 eggs, cold "
                "rice, one lonely sausage | 6 mins later: egg fried rice that slaps"
            ),
            beats=[
                _beat(
                    "before",
                    2.6,
                    "hook",
                    "the starting point",
                    where="random ingredients on a counter",
                    action="hands laying them out",
                    cameras=["drift_down", "push_in"],
                ),
                _beat("list", 2.4, "line", "what's there, specific", picture="previous"),
                _beat(
                    "after",
                    3.2,
                    "reveal",
                    "the plated result + brag",
                    where="the plated dish",
                    action="a spoon going in",
                    cameras=["push_in", "pull_out"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", case="lower"),
            sound=SoundSpec(mode="auto", mood="playful", style="playful"),
            caption=CaptionSpec(cta="what's in your fridge right now"),
            edit=EditSpec(transitions=["flash", "punch"], caption_motion="pop"),
            min_seconds=8,
            max_seconds=12,
        ),
    ),
]
