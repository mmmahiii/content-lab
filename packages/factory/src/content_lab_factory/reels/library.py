"""The starter template library: a dozen reel formats for a couples / soft-life page.

Each template fixes the FORMAT (structure, rhythm, picture budget, text look, motion and
music) and the STORY SHAPE (what each part must do), but leaves the actual story to the
writer: specific enough that every reel is coherent, open enough that no two are alike.
Every template shows one finished example so the writer sees the level of detail wanted.
"""

from __future__ import annotations

from content_lab_factory.reels.spec import (
    BeatSpec,
    CaptionSpec,
    CastRole,
    EditSpec,
    ShotSpec,
    SoundSpec,
    TemplateSpec,
    TextSpec,
)

COUPLE = [
    CastRole(role="girlfriend", description="the narrator; warm, quietly funny, fashionable"),
    CastRole(role="boyfriend", description="calm, attentive, a little dry"),
]
BOTH = ["girlfriend", "boyfriend"]
HIM = ["boyfriend"]
HER = ["girlfriend"]
AVOID = ["cheating", "toxic", "jealous", "red flag", "ex", "breakup", "ick"]


def _beat(
    role: str,
    seconds: float,
    text: str,
    hint: str,
    *,
    cuts: int = 2,
    picture: str = "new",
    route: str = "scene_still",
    cast: list[str] | None = None,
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
            route=route,  # type: ignore[arg-type]
            setting_hint=where,
            cast_roles=list(cast if cast is not None else BOTH),
            action_hint=action,
            cameras=cameras or ["push_in", "handheld", "pan_left", "pan_right"],
            picture=picture,  # type: ignore[arg-type]
        ),
    )


LIBRARY: list[tuple[str, TemplateSpec]] = [
    (
        "The little things",
        TemplateSpec(
            reel_type="The little things he does (list of three)",
            summary="Three tiny, specific habits of his, one per beat, then a one-line payoff.",
            hook_style="'pov: he thinks i don't notice' or '3 things he does that i'll never tell him i clocked'",
            story=[
                "Hook: promise a short list of small things he does without being asked.",
                "Thing 1, 2, 3: each one concrete and visible in the picture (an object, a gesture).",
                "Each thing is smaller and more specific than the last; no abstract words like 'care'.",
                "Closer: one short, casual line (funny or warm), like a caption, not a moral.",
            ],
            example=(
                "hook: 3 things he does that he thinks i don't clock | 1. turns my seat heater "
                "on before i get in | 2. puts the shower on so it's warm for me | 3. says 'i'm "
                "full' then saves me the last bite | closer: anyway i'm marrying him"
            ),
            visual_style="soft luxury, warm lamp light, candid, shallow depth of field",
            grade="warm",
            grain=0.035,
            cast=COUPLE,
            beats=[
                _beat(
                    "hook",
                    2.4,
                    "hook",
                    "The promise, under 10 words",
                    cuts=2,
                    where="home, evening",
                    action="the two of them, candid, she glances at him",
                ),
                _beat(
                    "thing 1",
                    2.4,
                    "line",
                    "First thing, 4-8 words",
                    cuts=2,
                    cast=HIM,
                    where="a real place in their day",
                    action="him doing thing 1",
                ),
                _beat(
                    "thing 2",
                    2.4,
                    "line",
                    "Second thing, 4-8 words",
                    cuts=2,
                    picture="previous",
                    cast=HIM,
                    action="a different framing of the same moment",
                ),
                _beat(
                    "thing 3",
                    2.4,
                    "line",
                    "Third thing, 4-8 words",
                    cuts=2,
                    cast=HIM,
                    where="another place in the same day",
                    action="him doing thing 3",
                ),
                _beat(
                    "payoff",
                    3.0,
                    "reveal",
                    "The reframe, under 14 words",
                    cuts=2,
                    picture="first",
                    action="together, close",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", kicker=True, case="lower"),
            sound=SoundSpec(mood="soft romantic", style="soft"),
            caption=CaptionSpec(cta="send this to him"),
            edit=EditSpec(transitions=["cut", "punch", "cut", "fade"], overlays=["vignette"]),
            min_seconds=10,
            max_seconds=17,
            avoid=AVOID,
        ),
    ),
    (
        "Text thread",
        TemplateSpec(
            reel_type="Text message story (chat bubbles over a quiet scene)",
            summary="A short text exchange between them that turns sweet or funny in the last message.",
            hook_style="the first message is a small, oddly specific question or complaint",
            story=[
                "4-6 messages, alternating, like real texts: lowercase, short, no essays.",
                "First message sets up a tiny tension (a question, a small annoyance, a tease).",
                "Middle messages escalate or misdirect.",
                "Last message flips it: the sweet or funny reveal that explains everything.",
                "Pictures show where she is while texting; they never contradict the texts.",
            ],
            example=(
                "her: why is there a second toothbrush in my bag | him: no idea | her: it's "
                "blue. you're the only person i know with a blue toothbrush | him: weird | him: "
                "guess you'll have to keep me around then"
            ),
            visual_style="cosy, real, phone-in-hand moments, warm practical light",
            grade="film",
            grain=0.025,
            cast=COUPLE,
            beats=[
                _beat(
                    "message 1",
                    2.2,
                    "hook",
                    "her first message",
                    cuts=1,
                    cast=HER,
                    where="where she is while texting",
                    action="her looking at her phone",
                    cameras=["push_slow", "handheld"],
                ),
                _beat(
                    "message 2",
                    2.0,
                    "line",
                    "his reply",
                    cuts=1,
                    picture="previous",
                    cast=HER,
                    cameras=["handheld", "push_in"],
                ),
                _beat(
                    "message 3",
                    2.2,
                    "line",
                    "her follow-up",
                    cuts=1,
                    picture="previous",
                    cast=HER,
                    cameras=["push_in", "pan_left"],
                ),
                _beat(
                    "message 4",
                    2.0,
                    "line",
                    "his deadpan reply",
                    cuts=1,
                    cast=HIM,
                    where="where he is",
                    action="him on his phone, trying not to smile",
                    cameras=["handheld"],
                ),
                _beat(
                    "reveal",
                    3.2,
                    "reveal",
                    "the flip, his last message",
                    cuts=2,
                    picture="previous",
                    cast=HIM,
                    cameras=["push_in", "push_slow"],
                ),
            ],
            text=TextSpec(
                look="chat", position="upper", size="m", max_words_hook=16, max_words_line=18
            ),
            sound=SoundSpec(mood="lofi chill", style="lofi"),
            caption=CaptionSpec(cta="send this to the one who'd do this"),
            edit=EditSpec(
                transitions=["cut", "cut", "whip"],
                caption_motion="pop",
                overlays=["vignette"],
                opening="cut",
            ),
            min_seconds=10,
            max_seconds=15,
            avoid=AVOID,
        ),
    ),
    (
        "Notes app confession",
        TemplateSpec(
            reel_type="Notes-app list, typed out over a slow scene",
            summary="She types a private notes-app list about him; the last line lands the feeling.",
            hook_style="the note's title is the hook, typed casually ('things he did this week that he thinks i missed')",
            story=[
                "Note title (the hook) is specific and a little confessional.",
                "3 short bullet-like lines, each a concrete observed moment from one week.",
                "Final line is the private conclusion she'd never say out loud.",
            ],
            example=(
                "title: things he did this week that he thinks i missed | - ate the burnt toast "
                "so i got the good one | - learned how to say hi to my nan in twi | - left his "
                "hoodie on my chair 'by accident' | last line: anyway he's stuck with me"
            ),
            visual_style="soft morning light, quiet interiors, unposed",
            grade="muted",
            grain=0.03,
            cast=COUPLE,
            beats=[
                _beat(
                    "title",
                    2.6,
                    "hook",
                    "the note title",
                    cuts=2,
                    cast=HER,
                    where="home, morning",
                    action="her alone, writing on her phone",
                    cameras=["push_slow", "drift_up"],
                ),
                _beat(
                    "line 1",
                    2.4,
                    "line",
                    "first observed moment",
                    cuts=2,
                    cast=HIM,
                    where="same home",
                    action="him in the middle of something ordinary",
                ),
                _beat(
                    "line 2",
                    2.4,
                    "line",
                    "second observed moment",
                    cuts=2,
                    picture="previous",
                    cast=HIM,
                ),
                _beat(
                    "conclusion",
                    3.4,
                    "reveal",
                    "the private conclusion",
                    cuts=2,
                    picture="first",
                    cast=HER,
                    cameras=["push_slow", "pull_out"],
                ),
            ],
            text=TextSpec(
                look="note", position="center", size="m", max_words_hook=14, max_words_line=18
            ),
            sound=SoundSpec(mood="dreamy morning", style="dreamy"),
            caption=CaptionSpec(cta="save for the days you forget"),
            edit=EditSpec(
                transitions=["fade", "cut"],
                caption_motion="type",
                overlays=["vignette"],
                opening="dip",
            ),
            min_seconds=9,
            max_seconds=14,
            avoid=AVOID,
        ),
    ),
    (
        "Slow Sunday timeline",
        TemplateSpec(
            reel_type="A slow day together, told in timestamps",
            summary="One ordinary day in four time-stamped moments; small, cosy, ending on a feeling.",
            hook_style="'a Sunday with him' style framing, or a specific promise about the day",
            story=[
                "Each beat is a time of day (kicker like '9:12 am') and one short line of what happens.",
                "Moments follow one day in order; each line is specific (a food, a song, a joke).",
                "Last moment is quieter and lands the feeling of the day in one line.",
            ],
            example=(
                "9:12am: he made pancakes and called them 'abstract' | 1:40pm: we argued about "
                "which bench is ours (it's mine) | 6:05pm: reading 1 star reviews of our fav "
                "place out loud | 11:48pm: literally did nothing today. best day this month"
            ),
            visual_style="warm, lived-in, soft natural light turning to lamp light",
            grade="golden",
            grain=0.025,
            cast=COUPLE,
            beats=[
                _beat(
                    "morning",
                    2.6,
                    "hook",
                    "first moment + the hook",
                    cuts=2,
                    where="home, morning",
                    action="breakfast or coffee, candid",
                ),
                _beat(
                    "afternoon",
                    2.4,
                    "line",
                    "afternoon moment",
                    cuts=2,
                    where="outside or a café, daytime",
                    action="walking or sitting together",
                ),
                _beat(
                    "evening",
                    2.4,
                    "line",
                    "evening moment",
                    cuts=2,
                    where="home or car, evening",
                    action="a small shared moment",
                ),
                _beat(
                    "night",
                    3.2,
                    "reveal",
                    "the quiet landing line",
                    cuts=2,
                    picture="previous",
                    cameras=["push_slow", "pull_out"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", kicker=True, case="lower"),
            sound=SoundSpec(mood="lofi cosy", style="lofi"),
            caption=CaptionSpec(cta="who are you spending Sunday with"),
            edit=EditSpec(transitions=["whip", "cut", "fade"], overlays=["vignette"]),
            min_seconds=9,
            max_seconds=14,
            avoid=AVOID,
        ),
    ),
    (
        "Then vs now",
        TemplateSpec(
            reel_type="Then vs now (first months vs years in)",
            summary="Funny contrast between how he acted early on and now, ending on a sweet twist.",
            hook_style="'him on our first date vs him 3 years later' type setup",
            story=[
                "Then: one specific, slightly try-hard thing he did early on.",
                "Now: the lazy, comfortable version of the same thing (funny).",
                "Twist: one thing that has NOT changed at all, the sweet payoff.",
            ],
            example=(
                "hook: him on date 1 vs him 3 years in | then: ironed his shirt, opened every "
                "door | now: opens the door with his foot while eating my chips | still: walks "
                "on the road side. no exceptions"
            ),
            visual_style="clean, bright, playful, candid",
            grade="warm",
            grain=0.02,
            cast=COUPLE,
            beats=[
                _beat(
                    "hook",
                    2.2,
                    "hook",
                    "the setup",
                    cuts=1,
                    where="somewhere a little dressed up",
                    action="both of them, a bit formal",
                ),
                _beat(
                    "then",
                    2.4,
                    "line",
                    "then: the try-hard thing",
                    cuts=2,
                    picture="previous",
                    cast=HIM,
                    cameras=["push_in", "handheld"],
                ),
                _beat(
                    "now",
                    2.6,
                    "line",
                    "now: the lazy version",
                    cuts=2,
                    cast=HIM,
                    where="home, relaxed",
                    action="him slouched, comfortable, unbothered",
                ),
                _beat(
                    "still",
                    3.0,
                    "reveal",
                    "the thing that never changed",
                    cuts=2,
                    where="outside together",
                    action="him doing the sweet thing",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="boxed", position="upper", size="m", kicker=True, case="lower"),
            sound=SoundSpec(mood="playful upbeat", style="playful"),
            caption=CaptionSpec(cta="tag your 'now' version"),
            edit=EditSpec(
                transitions=["punch", "whip", "cut"], caption_motion="pop", overlays=["vignette"]
            ),
            min_seconds=9,
            max_seconds=13,
            avoid=AVOID,
        ),
    ),
    (
        "He said, I heard",
        TemplateSpec(
            reel_type="Tiny misunderstanding with a sweet payoff",
            summary="A quote from him she misreads, the panic, then what he actually meant.",
            hook_style="a short quote from him that sounds alarming out of context",
            story=[
                "Hook: his exact words in quotes, slightly alarming out of context.",
                "What she assumed (relatable overthinking, one line).",
                "What he actually meant: the specific, sweet reason.",
            ],
            example=(
                "him: 'we need to talk about your flat' | me: already crying in the uber | he'd "
                "measured my room for the bookshelf i mentioned ONCE in april"
            ),
            visual_style="natural, cinematic, real apartment, warm practical lights",
            grade="film",
            grain=0.035,
            cast=COUPLE,
            beats=[
                _beat(
                    "quote",
                    2.6,
                    "hook",
                    "his words, in quotes",
                    cuts=2,
                    cast=HIM,
                    where="home",
                    action="him saying something casually",
                    cameras=["push_in", "handheld"],
                ),
                _beat(
                    "assumed",
                    2.6,
                    "line",
                    "what she assumed",
                    cuts=2,
                    cast=HER,
                    where="same home",
                    action="her reaction, wide-eyed, overthinking",
                ),
                _beat(
                    "meant",
                    3.4,
                    "reveal",
                    "what he actually meant",
                    cuts=2,
                    picture="first",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="boxed", position="upper", size="m", case="lower"),
            sound=SoundSpec(mood="playful", style="playful"),
            caption=CaptionSpec(cta="send to an overthinker"),
            edit=EditSpec(transitions=["punch", "cut", "flash"], caption_motion="words"),
            min_seconds=8,
            max_seconds=12,
            avoid=AVOID,
        ),
    ),
    (
        "Quiet secret POV",
        TemplateSpec(
            reel_type="POV: a small secret she keeps (soft-luxury)",
            summary="One concrete secret about one small habit, its reason, and a soft payoff, in one place.",
            hook_style="'pov:' or 'he doesn't know...' plus one specific thing she does, said casually",
            story=[
                "One place, one moment: every line belongs to the same scene.",
                "Hook: the secret, concrete (an object or a habit), in her voice.",
                "Build: the small reason behind it, which raises a question.",
                "Payoff: the answer, warm and slightly unexpected. No 'tag the one' lines.",
            ],
            example=(
                "pov: i always let him pick the restaurant | he thinks i'm just easy going | nah "
                "he checks the menu for my order before he even suggests it. i just like watching"
            ),
            visual_style="soft luxury, muted warm tones, quiet expensive interiors",
            grade="warm",
            grain=0.025,
            cast=COUPLE,
            beats=[
                _beat(
                    "hook",
                    3.0,
                    "hook",
                    "the secret",
                    cuts=2,
                    where="one luxurious place",
                    action="candid, one of them looking away",
                ),
                _beat(
                    "build",
                    3.0,
                    "line",
                    "the reason, raising a question",
                    cuts=2,
                    picture="previous",
                    cameras=["pan_left", "pan_right", "handheld"],
                ),
                _beat(
                    "payoff",
                    3.6,
                    "reveal",
                    "the warm answer",
                    cuts=2,
                    cast=BOTH,
                    where="same place, a moment later",
                    action="together, close",
                    cameras=["pull_out", "push_slow"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", case="lower"),
            sound=SoundSpec(mood="soft romantic", style="soft"),
            caption=CaptionSpec(cta="save this"),
            edit=EditSpec(
                transitions=["fade", "cut", "punch"],
                overlays=["vignette"],
                opening="dip",
            ),
            min_seconds=8,
            max_seconds=13,
            avoid=AVOID,
        ),
    ),
    (
        "Green flags, rated",
        TemplateSpec(
            reel_type="Green flags, rated out of 10",
            summary="Three specific green flags with playful scores; the last breaks the scale.",
            hook_style="'rating my boyfriend's green flags' or similar",
            story=[
                "Each flag is one concrete behaviour with a score (e.g. '8/10').",
                "Scores rise; the second can be a funny low-stakes one.",
                "The last flag is the sweetest and breaks the scale (e.g. '11/10, unfair').",
            ],
            example=(
                "rating my boyfriend's green flags | texts 'home safe?' before i've even left: "
                "9/10 | knows my coffee order AND my backup order: 9.5/10 | called my mum before "
                "her operation without telling me: 11/10 unfair"
            ),
            visual_style="bright, clean, candid, everyday",
            grade="warm",
            grain=0.02,
            cast=COUPLE,
            beats=[
                _beat(
                    "hook", 2.0, "hook", "the setup", cuts=1, where="home", action="both, candid"
                ),
                _beat(
                    "flag 1",
                    2.6,
                    "line",
                    "flag 1 + score",
                    cuts=2,
                    cast=HIM,
                    where="everyday place",
                    action="him doing flag 1",
                ),
                _beat(
                    "flag 2", 2.6, "line", "flag 2 + score", cuts=2, picture="previous", cast=HIM
                ),
                _beat(
                    "flag 3",
                    3.2,
                    "reveal",
                    "the scale-breaking flag",
                    cuts=2,
                    picture="first",
                    cameras=["push_in", "push_slow"],
                ),
            ],
            text=TextSpec(look="boxed", position="upper", size="m", kicker=True, case="lower"),
            sound=SoundSpec(mood="playful upbeat", style="playful"),
            caption=CaptionSpec(cta="what would yours score"),
            edit=EditSpec(transitions=["punch", "cut", "flash"], caption_motion="pop"),
            min_seconds=9,
            max_seconds=13,
            avoid=AVOID,
        ),
    ),
    (
        "Cheap date, rich feeling",
        TemplateSpec(
            reel_type="Date idea that costs little but feels expensive (steps)",
            summary="A specific, doable date idea in three steps, ending with why it works. Built to be saved.",
            hook_style="a price + a feeling ('a £12 date that felt like a hotel weekend')",
            story=[
                "Hook: the price and the feeling it gave.",
                "Step 1-3: exact, doable instructions (what to buy, where, when).",
                "Payoff: the one detail that made it feel special.",
            ],
            example=(
                "a \u00a312 date that felt like a hotel weekend | 1. m&s dine in deal + candles from "
                "home bargains | 2. dressing gowns on, he knocks with 'room service' | 3. "
                "dessert on the balcony at 10pm | he asked if we can 'check in' again next week"
            ),
            visual_style="warm evening, candles, city lights, soft luxury on a budget",
            grade="golden",
            grain=0.03,
            cast=COUPLE,
            beats=[
                _beat(
                    "hook",
                    2.4,
                    "hook",
                    "price + feeling",
                    cuts=2,
                    where="home, evening",
                    action="both, about to start the date",
                ),
                _beat(
                    "step 1",
                    2.4,
                    "line",
                    "step 1, exact",
                    cuts=2,
                    route="background_only",
                    cast=[],
                    where="a table set with food and candles, no people",
                ),
                _beat("step 2", 2.4, "line", "step 2, exact", cuts=2, picture="first"),
                _beat(
                    "step 3",
                    2.4,
                    "line",
                    "step 3, exact",
                    cuts=2,
                    where="balcony or rooftop, night",
                    action="both, looking at the city",
                ),
                _beat(
                    "payoff",
                    2.8,
                    "reveal",
                    "the detail that made it",
                    cuts=1,
                    picture="previous",
                    cameras=["pull_out"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", kicker=True, case="lower"),
            sound=SoundSpec(mood="dreamy evening", style="dreamy"),
            caption=CaptionSpec(cta="save this for this weekend"),
            edit=EditSpec(transitions=["whip", "cut", "punch"], overlays=["vignette"]),
            min_seconds=10,
            max_seconds=15,
            avoid=AVOID,
        ),
    ),
    (
        "The moment I knew",
        TemplateSpec(
            reel_type="The moment I knew (short memory, told casually)",
            summary="A tiny, specific memory told in three lines, slow and cinematic, ending on the realisation.",
            hook_style="'the moment i knew' plus a funny, ordinary setting (a tesco car park, a tuesday)",
            story=[
                "Hook: when and where, surprisingly ordinary (a car park, a Tuesday).",
                "What he did: one small action, described plainly.",
                "Ending: why that made her sure, said casually (funny or warm, never poetic).",
            ],
            example=(
                "the moment i knew was in a tesco car park | i said i 'kind of' wanted the mini "
                "cookies | this man ran back in the rain. nobody's ever taken my 'kind of' "
                "seriously"
            ),
            visual_style="cinematic, night, rain or street light, emotional",
            grade="night",
            grain=0.025,
            cast=COUPLE,
            beats=[
                _beat(
                    "when",
                    3.0,
                    "hook",
                    "the ordinary when/where",
                    cuts=2,
                    where="ordinary place at night",
                    action="both, candid",
                    cameras=["push_slow", "drift_up"],
                ),
                _beat(
                    "what",
                    3.2,
                    "line",
                    "what he did",
                    cuts=2,
                    picture="previous",
                    cast=HIM,
                    cameras=["handheld", "push_in"],
                ),
                _beat(
                    "knew",
                    3.6,
                    "reveal",
                    "the realisation",
                    cuts=2,
                    cast=HER,
                    where="same place",
                    action="her face, soft, looking at him",
                    cameras=["push_slow", "pull_out"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", case="lower"),
            sound=SoundSpec(mood="cinematic emotional", style="cinematic"),
            caption=CaptionSpec(cta="tell me yours"),
            edit=EditSpec(
                transitions=["fade", "fade", "cut"],
                caption_motion="words",
                overlays=["vignette"],
                opening="dip",
            ),
            min_seconds=9,
            max_seconds=14,
            avoid=AVOID,
        ),
    ),
    (
        "Unpopular opinion",
        TemplateSpec(
            reel_type="Unpopular opinion about love (bold text, quick cuts)",
            summary="A mild, warm hot take, two reasons, a punchy closer. Built for comments.",
            hook_style="'unpopular opinion:' + a mild, defensible take",
            story=[
                "Hook: the take, mild and specific (never mean, never about other people's partners).",
                "Two reasons, each one concrete example from their life.",
                "Closer: a short line that invites disagreement kindly.",
            ],
            example=(
                "unpopular opinion: boring dates are the best dates | our 'big shop' date had "
                "more chat than any restaurant | he races me to the yellow sticker section like "
                "it's the olympics | fight me (nicely)"
            ),
            visual_style="real, bright, everyday",
            grade="warm",
            grain=0.02,
            cast=COUPLE,
            beats=[
                _beat(
                    "take",
                    2.4,
                    "hook",
                    "the take",
                    cuts=2,
                    where="everyday place",
                    action="both, mid-laugh",
                ),
                _beat("reason 1", 2.4, "line", "reason 1, concrete", cuts=2, picture="previous"),
                _beat(
                    "reason 2",
                    2.4,
                    "line",
                    "reason 2, concrete",
                    cuts=2,
                    where="another everyday place",
                    action="him being playful",
                ),
                _beat(
                    "closer",
                    2.0,
                    "reveal",
                    "kind invite to disagree",
                    cuts=1,
                    picture="first",
                    cameras=["push_in"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="l", case="lower"),
            sound=SoundSpec(mood="lofi", style="lofi"),
            caption=CaptionSpec(cta="agree or disagree?"),
            edit=EditSpec(transitions=["punch", "cut", "punch", "whip"], caption_motion="pop"),
            min_seconds=8,
            max_seconds=12,
            avoid=AVOID,
        ),
    ),
    (
        "Tell me without telling me",
        TemplateSpec(
            reel_type="Tell me you're in love without telling me",
            summary="The trend format: three visual answers, each a specific everyday proof, no explanations.",
            hook_style="'tell me you're in love without telling me' (or a fresh variant)",
            story=[
                "Hook: the trend line.",
                "Three answers, each a concrete thing you can picture in one shot.",
                "No explanations; the last answer is the funniest or most tender.",
            ],
            example=(
                "tell me you're in love without telling me | his hoodie has my hair tie on the "
                "zip | two toothbrushes one cup | i know his mum's whatsapp ringtone"
            ),
            visual_style="cosy, candid, warm",
            grade="warm",
            grain=0.03,
            cast=COUPLE,
            beats=[
                _beat(
                    "hook", 2.2, "hook", "the trend line", cuts=1, where="home", action="both, cosy"
                ),
                _beat("answer 1", 2.2, "line", "answer 1", cuts=2, picture="previous"),
                _beat(
                    "answer 2",
                    2.2,
                    "line",
                    "answer 2",
                    cuts=2,
                    where="another spot at home",
                    action="a detail of their shared life",
                ),
                _beat(
                    "answer 3",
                    2.8,
                    "reveal",
                    "the best answer",
                    cuts=2,
                    picture="previous",
                    cameras=["push_in", "pull_out"],
                ),
            ],
            text=TextSpec(look="tiktok", position="center", size="m", case="lower"),
            sound=SoundSpec(mood="lofi cosy", style="lofi"),
            caption=CaptionSpec(cta="add yours"),
            edit=EditSpec(transitions=["cut", "whip", "punch"], caption_motion="words"),
            min_seconds=8,
            max_seconds=12,
            avoid=AVOID,
        ),
    ),
    (
        "Found his notes app",
        TemplateSpec(
            reel_type="Found a note about her on his phone",
            summary="She finds his private notes-app list about her; it's specific, funny and sweet.",
            hook_style="'found a note on his phone called...' with a funny note title",
            story=[
                "Hook: she found a note on his phone, and its title (short, funny, a bit try-hard).",
                "The note's lines are HIS voice: practical, blunt, specific facts about her.",
                "One line is funny (a warning, a rule, a ranking).",
                "Last line is the sweet one he'd never say out loud.",
            ],
            example=(
                "found a note on his phone called 'her (important)' | - oat flat white, extra hot. "
                "says 'whatever' = wants the pistachio one | - DO NOT talk to her before 9am | - "
                "cold hands. always bring the big hoodie | - she's the one. act normal"
            ),
            visual_style="cosy, warm home light, candid, phone in hand",
            grade="warm",
            grain=0.025,
            cast=COUPLE,
            beats=[
                _beat(
                    "found",
                    2.6,
                    "hook",
                    "she found the note + its title",
                    cuts=2,
                    cast=HER,
                    where="home, evening",
                    action="her holding his phone, trying not to laugh",
                    cameras=["push_in", "handheld"],
                ),
                _beat(
                    "line 1",
                    2.4,
                    "line",
                    "his first line about her",
                    cuts=2,
                    picture="previous",
                    cast=HER,
                ),
                _beat(
                    "line 2",
                    2.4,
                    "line",
                    "the funny line",
                    cuts=2,
                    cast=HIM,
                    where="same home",
                    action="him, unaware, doing something ordinary",
                ),
                _beat(
                    "last line",
                    3.2,
                    "reveal",
                    "the sweet last line",
                    cuts=2,
                    picture="first",
                    cameras=["push_slow", "push_in"],
                ),
            ],
            text=TextSpec(
                look="note",
                position="center",
                size="m",
                case="lower",
                max_words_hook=14,
                max_words_line=18,
            ),
            sound=SoundSpec(mood="lofi cosy", style="lofi"),
            caption=CaptionSpec(cta="send this to him"),
            edit=EditSpec(
                transitions=["cut", "punch"],
                caption_motion="type",
                overlays=["vignette"],
                opening="cut",
            ),
            min_seconds=9,
            max_seconds=14,
            avoid=AVOID,
        ),
    ),
    (
        "First texts vs now",
        TemplateSpec(
            reel_type="Our first texts vs our texts now (chat bubbles)",
            summary="Two formal early texts, then two chaotic texts from now; the last one is sweet.",
            hook_style="the first, overly polite text from the start (e.g. 'hi, it was really nice meeting you')",
            story=[
                "Messages 1-2 (kicker '2022' or similar): polite, careful, a bit awkward.",
                "Messages 3-4 (kicker 'now'): chaotic, lowercase, no context, very couple-y.",
                "Last message: something sweet hidden inside the chaos.",
            ],
            example=(
                "2022 him: hi, it was really nice meeting you today. hope you got home ok | her: "
                "thank you! yes i did :) | now her: are u bringing food | him: already outside. got "
                "u the big chips. also i love u stop asking me to prove it"
            ),
            visual_style="cosy, real, phone-in-hand moments, warm practical light",
            grade="film",
            grain=0.025,
            cast=COUPLE,
            beats=[
                _beat(
                    "then 1",
                    2.4,
                    "hook",
                    "his first polite text",
                    cuts=1,
                    cast=HER,
                    where="home, texting",
                    action="her on her phone, smiling",
                    cameras=["push_slow", "handheld"],
                ),
                _beat(
                    "then 2", 2.0, "line", "her polite reply", cuts=1, picture="previous", cast=HER
                ),
                _beat(
                    "now 1",
                    2.0,
                    "line",
                    "her chaotic text now",
                    cuts=1,
                    cast=BOTH,
                    where="sofa or car, now",
                    action="both, comfortable, messy",
                ),
                _beat(
                    "now 2",
                    3.2,
                    "reveal",
                    "his reply with the sweet bit",
                    cuts=2,
                    picture="previous",
                    cameras=["push_in", "push_slow"],
                ),
            ],
            text=TextSpec(
                look="chat",
                position="upper",
                size="m",
                kicker=True,
                max_words_hook=16,
                max_words_line=20,
            ),
            sound=SoundSpec(mood="playful", style="playful"),
            caption=CaptionSpec(cta="show me your first texts"),
            edit=EditSpec(
                transitions=["cut", "whip", "cut"],
                caption_motion="pop",
                overlays=["vignette"],
                opening="cut",
            ),
            min_seconds=8,
            max_seconds=13,
            avoid=AVOID,
        ),
    ),
    (
        "Rules for dating me",
        TemplateSpec(
            reel_type="Notes app: my rules for dating me (he follows them)",
            summary="Her funny notes-app 'rules', each shown being followed; the last rule is sweet.",
            hook_style="'rules for dating me (he actually follows them)'",
            story=[
                "Hook: the note title.",
                "Two rules, short and funny, each one specific (food, sleep, texting).",
                "Last rule is the sweet one, or a funny twist that's secretly sweet.",
            ],
            example=(
                "rules for dating me (he actually follows them) | 1. if i say i'm not hungry, order "
                "me chips anyway | 2. warm side of the bed is mine | 3. you have to like my nan more "
                "than me. he does. it's a problem"
            ),
            visual_style="cosy, real, warm lamp light",
            grade="warm",
            grain=0.025,
            cast=COUPLE,
            beats=[
                _beat(
                    "title",
                    2.4,
                    "hook",
                    "the note title",
                    cuts=2,
                    cast=HER,
                    where="home",
                    action="her typing on her phone",
                    cameras=["push_slow", "handheld"],
                ),
                _beat(
                    "rule 1",
                    2.4,
                    "line",
                    "rule 1",
                    cuts=2,
                    cast=HIM,
                    where="same home",
                    action="him following rule 1",
                ),
                _beat("rule 2", 2.4, "line", "rule 2", cuts=2, picture="previous", cast=HIM),
                _beat(
                    "rule 3",
                    3.0,
                    "reveal",
                    "the sweet last rule",
                    cuts=2,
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
                max_words_line=18,
            ),
            sound=SoundSpec(mood="playful", style="playful"),
            caption=CaptionSpec(cta="what's rule 4"),
            edit=EditSpec(
                transitions=["punch", "cut"],
                caption_motion="type",
                overlays=["vignette"],
                opening="cut",
            ),
            min_seconds=9,
            max_seconds=14,
            avoid=AVOID,
        ),
    ),
]

# Every template above is for couples pages; tag them so a cooking page never gets one.
LIBRARY = [
    (name, spec.model_copy(update={"niche": spec.niche or "couples"})) for name, spec in LIBRARY
]

# The original starter, re-told the story-led way (same name and cast, new shape).
SOFT_LUXURY_POV_V2 = dict(LIBRARY)["Quiet secret POV"].model_copy(
    update={"reel_type": "Soft-luxury couple POV, secret hook"}
)
