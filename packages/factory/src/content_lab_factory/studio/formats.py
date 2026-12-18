"""The three kinds of creation, and the templates added for the NPC demo pages.

Every template belongs to one creation kind, shown apart in the builder:

* ``text``: text formats (notes app, chat, rankings, quizzes...). The words carry the reel;
  pictures are a re-used backdrop, so these are the cheapest reels to make in bulk.
* ``animation``: illustrated or cartoon-style reels. Experimental: today they are made from
  cartoon-style pictures with camera moves, not true character animation.
* ``real``: real-life-looking video (cooking hands, places, people). The reel line turns
  these into moving video where it can (stock clips, AI video within the per-reel limit,
  moving stills as the free fallback).

A template's kind is read from its spec (its look and style words) unless set by hand.
"""

from __future__ import annotations

from typing import Any

from content_lab_factory.db import Database
from content_lab_factory.reels.spec import (
    BeatSpec,
    CaptionSpec,
    EditSpec,
    ShotSpec,
    SoundSpec,
    TemplateSpec,
    TextSpec,
)
from content_lab_factory.reels.templates import TemplateStore

KINDS: dict[str, dict[str, str]] = {
    "text": {
        "label": "Text formats",
        "short": "Words carry it: notes app, chats, rankings, quizzes, facts.",
        "cost": "Cheapest: about 1p a reel once a few backdrops are in the bank.",
        "status": "built",
    },
    "animation": {
        "label": "Animation",
        "short": "Illustrated, cartoon-style reels with a recurring look.",
        "cost": "A few pence a reel; pictures are drawn once and re-used.",
        "status": "experimental",
    },
    "real": {
        "label": "Real-life video",
        "short": "Looks filmed: hands cooking, places, objects, moving footage.",
        "cost": "Up to the 10p per-reel limit; footage is re-used across reels.",
        "status": "experimental",
    },
}

_TEXT_LOOKS = {"note", "chat", "boxed"}
_TEXT_WORDS = (
    "notes app",
    "notes-app",
    "text message",
    "chat",
    "ranking",
    "rated",
    "quiz",
    "myth",
    "fact",
    "opinion",
    "tier list",
    "would you rather",
    "this or that",
    "rules",
    "list",
    "texts",
    "note",
)
_ANIMATION_WORDS = (
    "animation",
    "animated",
    "cartoon",
    "illustrated",
    "illustration",
    "anime",
    "2d",
    "cel-shaded",
    "motion graphics",
    "claymation",
)


def kind_of(spec: dict[str, Any] | TemplateSpec, override: str | None = None) -> str:
    if override in KINDS:
        return str(override)
    data = spec.model_dump() if isinstance(spec, TemplateSpec) else dict(spec or {})
    style = f"{data.get('visual_style', '')} {data.get('reel_type', '')}".lower()
    if any(w in style for w in _ANIMATION_WORDS):
        return "animation"
    look = (data.get("text") or {}).get("look", "")
    reel_type = str(data.get("reel_type", "")).lower()
    if look in _TEXT_LOOKS or any(w in reel_type for w in _TEXT_WORDS):
        return "text"
    return "real"


def template_kind(db: Database, row: dict[str, Any]) -> str:
    return kind_of(row.get("spec") or {}, db.get_setting(f"template_kind:{row['id']}"))


# ---- templates for the demo pages ---------------------------------------------------------


# Cartoon scenes have a figure doing something. A background-only picture is an empty place,
# so the figure and the action were lost (Nova's lamp-builder came out as an empty room).
# A scene picture carries the setting AND the action.
CARTOON_ROUTE = "scene_still"


def _beat(
    role: str,
    seconds: float,
    text: str,
    hint: str,
    *,
    where: str = "",
    action: str = "",
    picture: str = "new",
    cuts: int = 1,
    cameras: list[str] | None = None,
    route: str = "background_only",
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
            action_hint=action,
            cameras=cameras or ["push_slow", "drift_up"],
            picture=picture,  # type: ignore[arg-type]
        ),
    )


def _text_formats(
    niche: str, backdrop: str, voice_note: str, avoid: list[str]
) -> list[tuple[str, TemplateSpec]]:
    """A spread of cheap text formats for one kind of page. One backdrop picture per reel,
    re-cut for every beat, so a reel needs at most one new picture."""

    def spec(**kw: Any) -> TemplateSpec:
        kw.setdefault("niche", niche)
        kw.setdefault("faceless", True)
        kw.setdefault("visual_style", backdrop)
        kw.setdefault("grade", "muted")
        kw.setdefault("grain", 0.03)
        kw.setdefault("avoid", avoid)
        kw.setdefault("sound", SoundSpec(mode="auto", mood="tense cinematic", style=""))
        kw.setdefault("min_seconds", 8)
        kw.setdefault("max_seconds", 16)
        return TemplateSpec(**kw)

    same = "previous"
    return [
        (
            f"Ranked worst to best ({niche or 'any page'})",
            spec(
                reel_type="Ranking list, worst to best (text over one backdrop)",
                summary="Ranks 4 things from worst to best; the last one is the surprise.",
                hook_style="'ranking every ___ from worst to best' with one bold opinion",
                story=[
                    "Hook: what is being ranked, said with attitude.",
                    "#4 to #2: one line each, a concrete reason, not adjectives.",
                    "#1: the surprise pick and why, short enough to read in 2s.",
                ],
                example=f"ranking the {voice_note} | 4. the one everyone overrates | 3. solid but forgettable | 2. the fan favourite | 1. the one nobody talks about (and why)",
                beats=[
                    _beat("hook", 2.4, "hook", "what is ranked", where="moody backdrop"),
                    _beat("#4", 2.0, "line", "#4 + reason", picture=same),
                    _beat("#3", 2.0, "line", "#3 + reason", picture=same),
                    _beat("#2", 2.0, "line", "#2 + reason", picture=same),
                    _beat("#1", 2.6, "reveal", "#1 + why", picture=same, cameras=["push_in"]),
                ],
                text=TextSpec(look="boxed", position="center", size="m", case="lower", kicker=True),
                edit=EditSpec(transitions=["punch", "cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="drop your #1 below"),
            ),
        ),
        (
            f"Myth vs fact ({niche or 'any page'})",
            spec(
                reel_type="Myth vs fact (two text cards over a backdrop)",
                summary="Busts one popular myth with a checkable fact.",
                hook_style="'you've been lied to about ___' or 'myth: ___'",
                story=[
                    "Hook: the myth as people say it.",
                    "The fact: exact and checkable (names, numbers, issue or year).",
                    "Why people believe the myth, one line.",
                    "Closer: a question to argue about in the comments.",
                ],
                example="myth: he was always meant to be the hero | fact: the first draft had him as the villain | it changed after test readers hated it | would it have worked?",
                beats=[
                    _beat("myth", 2.6, "hook", "the myth", where="dark textured backdrop"),
                    _beat(
                        "fact", 2.8, "reveal", "the fact, exact", picture=same, cameras=["push_in"]
                    ),
                    _beat("why", 2.4, "line", "why people believe it", picture=same),
                    _beat("closer", 2.2, "cta", "question", picture=same, cameras=["pull_out"]),
                ],
                text=TextSpec(look="boxed", position="upper", size="m", case="lower"),
                edit=EditSpec(transitions=["flash", "cut"], caption_motion="fade"),
                caption=CaptionSpec(cta="tell me one myth you believed"),
            ),
        ),
        (
            f"Only real fans get 3/3 ({niche or 'any page'})",
            spec(
                reel_type="Quiz: three questions, answers revealed after a pause",
                summary="Three quick questions with a beat to guess before each answer.",
                hook_style="'only real fans get 3/3' or 'if you get the last one you're one of us'",
                story=[
                    "Hook: the challenge.",
                    "Q1 then its answer, Q2 then its answer, Q3 (hardest) then its answer.",
                    "Closer: ask for their score.",
                ],
                example="only real fans get 3/3 | q1: what was his first codename? | a: ___ | q3: which issue? | comment your score",
                beats=[
                    _beat("hook", 2.0, "hook", "the challenge", where="backdrop"),
                    _beat("q1", 2.2, "line", "question 1", picture=same),
                    _beat("a1", 1.6, "reveal", "answer 1", picture=same),
                    _beat("q2", 2.2, "line", "question 2", picture=same),
                    _beat("a2", 1.6, "reveal", "answer 2", picture=same),
                    _beat("q3", 2.4, "line", "hardest question", picture=same),
                    _beat("a3", 1.8, "reveal", "answer 3", picture=same, cameras=["push_in"]),
                ],
                text=TextSpec(look="boxed", position="center", size="m", case="lower", kicker=True),
                edit=EditSpec(transitions=["punch", "flash"], caption_motion="pop"),
                caption=CaptionSpec(cta="comment your score /3"),
                max_seconds=18,
            ),
        ),
        (
            f"Notes app hot takes ({niche or 'any page'})",
            spec(
                reel_type="Notes-app list of hot takes, typed out",
                summary="A notes-app list of 4 opinions typed out over a backdrop.",
                hook_style="the note's title is the hook ('takes i'll defend to the death')",
                story=[
                    "Title: the hook.",
                    "Four takes, one per line, specific and arguable.",
                    "Last line: the spiciest.",
                ],
                example="takes i'll defend forever | the sequel was better | the villain was right | the cartoon did it first | the ending was rushed (sorry)",
                beats=[
                    _beat("title", 2.2, "hook", "note title", where="backdrop"),
                    _beat("take 1", 2.2, "line", "take 1", picture=same),
                    _beat("take 2", 2.2, "line", "take 2", picture=same),
                    _beat("take 3", 2.2, "line", "take 3", picture=same),
                    _beat("take 4", 2.4, "reveal", "spiciest take", picture=same),
                ],
                text=TextSpec(
                    look="note", position="center", size="m", case="lower", max_words_line=18
                ),
                edit=EditSpec(transitions=["cut"], caption_motion="type", overlays=[]),
                caption=CaptionSpec(cta="which one made you mad"),
            ),
        ),
        (
            f"Did you know (serif facts, {niche or 'any page'})",
            spec(
                reel_type="Did you know: one surprising fact in an elegant serif",
                summary="One surprising, checkable fact told in three calm lines, serif type.",
                hook_style="'did you know' or 'nobody talks about the fact that'",
                story=[
                    "Hook: the surprising claim.",
                    "The detail that proves it (exact).",
                    "Why it matters, one line.",
                ],
                example="did you know | the costume was meant to be yellow | it changed two weeks before filming",
                beats=[
                    _beat(
                        "hook",
                        2.8,
                        "hook",
                        "surprising claim",
                        where="backdrop",
                        cameras=["push_slow"],
                    ),
                    _beat("detail", 3.0, "line", "the exact detail", picture=same),
                    _beat(
                        "why", 2.8, "reveal", "why it matters", picture=same, cameras=["pull_out"]
                    ),
                ],
                text=TextSpec(look="serif", position="upper", size="m", case="lower"),
                edit=EditSpec(transitions=["fade"], caption_motion="fade", opening="dip"),
                caption=CaptionSpec(cta="follow for one a day"),
            ),
        ),
        (
            f"Explaining it to my mum (chat, {niche or 'any page'})",
            spec(
                reel_type="Text chat: explaining the topic to mum",
                summary="A funny chat where mum gets it hilariously wrong, then right.",
                hook_style="the first text from mum is a confused question",
                story=[
                    "Mum asks a confused question.",
                    "You explain, she misunderstands.",
                    "Payoff: she gets it, in her own words.",
                ],
                example="mum: is he the one with the hammer | me: no that's a different guy | mum: the angry green one? | me: mum | mum: ok the rich one with the suit, got it",
                beats=[
                    _beat("open", 2.4, "hook", "mum's first text", where="backdrop"),
                    _beat("explain", 2.6, "line", "you explain", picture=same),
                    _beat("wrong", 2.6, "line", "she gets it wrong", picture=same),
                    _beat("payoff", 2.6, "reveal", "she gets it", picture=same),
                ],
                text=TextSpec(
                    look="chat", position="upper", size="m", max_words_hook=16, max_words_line=18
                ),
                edit=EditSpec(transitions=["cut"], caption_motion="pop", overlays=[]),
                caption=CaptionSpec(cta="send this to your mum"),
            ),
        ),
    ]


def _more_text_formats(
    niche: str, backdrop: str, voice_note: str, avoid: list[str]
) -> list[tuple[str, TemplateSpec]]:
    """More cheap text formats: same one-backdrop recipe, different shapes and type, so a
    big batch on one topic doesn't look like the same video 50 times."""

    def spec(**kw: Any) -> TemplateSpec:
        kw.setdefault("niche", niche)
        kw.setdefault("faceless", True)
        kw.setdefault("visual_style", backdrop)
        kw.setdefault("grade", "muted")
        kw.setdefault("grain", 0.03)
        kw.setdefault("avoid", avoid)
        kw.setdefault("sound", SoundSpec(mode="auto", mood="tense cinematic", style=""))
        kw.setdefault("min_seconds", 7)
        kw.setdefault("max_seconds", 16)
        return TemplateSpec(**kw)

    same = "previous"
    tag = niche or "any page"
    items: list[tuple[str, dict[str, Any]]] = [
        (
            "This or that",
            dict(
                reel_type="This or that: four quick either-or picks",
                summary="Four either-or choices, a beat each; viewers pick in the comments.",
                hook_style="'this or that, ___ edition' with the hardest pick last",
                story=[
                    "Hook: the edition.",
                    "Four pairs, one per beat, the hardest last.",
                    "Closer: ask for their picks.",
                ],
                example="this or that: villain edition | joker or thanos | origin or redemption | comics or films | hero wins or villain wins",
                beats=[
                    _beat("hook", 2.0, "hook", "the edition", where="split backdrop"),
                    _beat("pick1", 1.8, "line", "A or B", picture=same),
                    _beat("pick2", 1.8, "line", "A or B", picture=same),
                    _beat("pick3", 1.8, "line", "A or B", picture=same),
                    _beat(
                        "pick4",
                        2.2,
                        "reveal",
                        "the hardest A or B",
                        picture=same,
                        cameras=["push_in"],
                    ),
                ],
                text=TextSpec(
                    look="tiktok", position="center", size="l", case="lower", max_words_line=8
                ),
                edit=EditSpec(transitions=["punch", "cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="comment your 4 picks"),
            ),
        ),
        (
            "Red flags, green flags",
            dict(
                reel_type="Red flags vs green flags (two quick lists)",
                summary="Two red flags then two green flags about the topic; the last green flag is the twist.",
                hook_style="'red flags in ___' said like a warning",
                story=[
                    "Hook: the topic.",
                    "Two red flags, concrete.",
                    "Two green flags, the last one surprising.",
                ],
                example="red flags in a comic fan | 🚩 only watched the films | 🚩 says 'it's just for kids' | 🟢 owns one weird issue | 🟢 likes the villain more",
                beats=[
                    _beat(
                        "hook",
                        2.2,
                        "hook",
                        "red flags in ___",
                        where="dark backdrop with a red glow",
                    ),
                    _beat("red1", 2.0, "line", "🚩 red flag", picture=same),
                    _beat("red2", 2.0, "line", "🚩 red flag", picture=same),
                    _beat("green1", 2.0, "line", "🟢 green flag", picture=same),
                    _beat(
                        "green2",
                        2.4,
                        "reveal",
                        "🟢 the surprising green flag",
                        picture=same,
                        cameras=["push_in"],
                    ),
                ],
                text=TextSpec(look="boxed", position="center", size="m", case="lower"),
                edit=EditSpec(transitions=["flash", "cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="which one are you"),
            ),
        ),
        (
            "Starter pack",
            dict(
                reel_type="Starter pack: five items that sum someone up",
                summary="A starter pack for a type of person in the niche, one item per beat.",
                hook_style="'the ___ starter pack'",
                story=[
                    "Hook: who the starter pack is for.",
                    "Four items, each a specific in-joke.",
                    "Last item: the one everyone recognises.",
                ],
                example="the 'i only read the comics' starter pack | a long box | strong opinions on the 90s | 'actually in the comics…' | one signed issue | no friends who care",
                beats=[
                    _beat("hook", 2.0, "hook", "the ___ starter pack", where="flat lay backdrop"),
                    _beat("item1", 1.6, "line", "item", picture=same),
                    _beat("item2", 1.6, "line", "item", picture=same),
                    _beat("item3", 1.6, "line", "item", picture=same),
                    _beat(
                        "item4",
                        2.2,
                        "reveal",
                        "the item everyone recognises",
                        picture=same,
                        cameras=["push_in"],
                    ),
                ],
                text=TextSpec(
                    look="sans", position="upper", size="m", case="lower", max_words_line=9
                ),
                edit=EditSpec(transitions=["cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="tag the one this is"),
            ),
        ),
        (
            "Plot twist",
            dict(
                reel_type="Plot twist: a calm setup, then the twist",
                summary="Three calm lines that set up an expectation, then one line that flips it.",
                hook_style="a normal-sounding statement that is secretly a setup",
                story=[
                    "Hook: the setup.",
                    "Two lines building the expectation.",
                    "The twist: one short line.",
                ],
                example="he trained for years | he saved the city | everyone called him a hero | he was the villain the whole time",
                beats=[
                    _beat("setup", 2.4, "hook", "the setup", where="calm, wide backdrop"),
                    _beat("build1", 2.0, "line", "building the expectation", picture=same),
                    _beat("build2", 2.0, "line", "building the expectation", picture=same),
                    _beat(
                        "twist",
                        2.6,
                        "reveal",
                        "the twist, short",
                        picture="new",
                        cameras=["push_in"],
                    ),
                ],
                text=TextSpec(
                    look="serif", position="center", size="l", case="lower", max_words_line=10
                ),
                edit=EditSpec(transitions=["cut", "flash"], caption_motion="fade"),
                caption=CaptionSpec(cta="did you see it coming"),
            ),
        ),
        (
            "Tier list",
            dict(
                reel_type="Tier list: S, A, B, F in four beats",
                summary="Puts things in the niche into S, A, B and F tiers, one tier per beat.",
                hook_style="'___ tier list, no arguing'",
                story=[
                    "Hook: what is being tiered.",
                    "F tier first, then B, A, S last.",
                    "S tier is the bold pick.",
                ],
                example="villain tier list | F: the ones who monologue | B: the sad backstory ones | A: the ones who are right | S: the one who won",
                beats=[
                    _beat("hook", 2.0, "hook", "what is tiered", where="clean backdrop"),
                    _beat("F", 1.8, "line", "F tier: …", picture=same),
                    _beat("B", 1.8, "line", "B tier: …", picture=same),
                    _beat("A", 1.8, "line", "A tier: …", picture=same),
                    _beat(
                        "S",
                        2.4,
                        "reveal",
                        "S tier: the bold pick",
                        picture=same,
                        cameras=["push_in"],
                    ),
                ],
                text=TextSpec(look="boxed", position="center", size="m", case="upper", kicker=True),
                edit=EditSpec(transitions=["punch"], caption_motion="pop"),
                caption=CaptionSpec(cta="fix my tier list"),
            ),
        ),
        (
            "Things that just make sense",
            dict(
                reel_type="Things that just make sense (calm list, satisfying)",
                summary="Four small truths fans nod along to, in a calm serif.",
                hook_style="'things that just make sense if you love ___'",
                story=[
                    "Hook: the audience.",
                    "Four short, specific truths.",
                    "Last one is the most relatable.",
                ],
                example="things that just make sense if you read comics | the villain had a point | the artist matters more than the writer | the first issue is never the best | you'll buy it again anyway",
                beats=[
                    _beat(
                        "hook",
                        2.4,
                        "hook",
                        "things that just make sense",
                        where="soft, calm backdrop",
                    ),
                    _beat("t1", 2.0, "line", "a small truth", picture=same),
                    _beat("t2", 2.0, "line", "a small truth", picture=same),
                    _beat("t3", 2.0, "line", "a small truth", picture=same),
                    _beat("t4", 2.4, "reveal", "the most relatable truth", picture=same),
                ],
                text=TextSpec(look="serif", position="center", size="m", case="lower"),
                edit=EditSpec(transitions=["cut"], caption_motion="fade"),
                sound=SoundSpec(mode="auto", mood="calm", style=""),
                caption=CaptionSpec(cta="add one"),
            ),
        ),
        (
            "Unpopular opinions",
            dict(
                reel_type="Unpopular opinions (three takes, getting spicier)",
                summary="Three unpopular opinions about the topic, each spicier than the last.",
                hook_style="'unpopular opinions about ___ (the last one will annoy you)'",
                story=[
                    "Hook: the topic and a warning.",
                    "Take 1 mild, take 2 bolder, take 3 the spiciest.",
                ],
                example="unpopular opinions about comics | the films fixed some stories | most crossovers are boring | the villain should win sometimes",
                beats=[
                    _beat(
                        "hook", 2.4, "hook", "unpopular opinions about ___", where="moody backdrop"
                    ),
                    _beat("take1", 2.4, "line", "mild take", picture=same),
                    _beat("take2", 2.4, "line", "bolder take", picture=same),
                    _beat(
                        "take3",
                        2.8,
                        "reveal",
                        "the spiciest take",
                        picture=same,
                        cameras=["push_in"],
                    ),
                ],
                text=TextSpec(
                    look="note", position="upper", size="m", case="lower", max_words_line=18
                ),
                edit=EditSpec(transitions=["cut"], caption_motion="pop", overlays=[]),
                caption=CaptionSpec(cta="which one is wrong"),
            ),
        ),
        (
            "Timeline in 4 dates",
            dict(
                reel_type="A timeline in four dates (kicker shows the year)",
                summary="Tells the story of something in the niche through four dates.",
                hook_style="'the whole history of ___ in 15 seconds'",
                story=[
                    "Hook: what the timeline is about.",
                    "Four dates, one moment each.",
                    "The last date is now, or a twist.",
                ],
                example="the history of the joker in 15 seconds | 1940: first appears | 1988: the killing joke | 2008: the film | today: everyone's favourite villain",
                beats=[
                    _beat(
                        "hook", 2.0, "hook", "the whole history of ___", where="textured backdrop"
                    ),
                    _beat("d1", 2.0, "line", "date: moment", picture=same),
                    _beat("d2", 2.0, "line", "date: moment", picture=same),
                    _beat("d3", 2.0, "line", "date: moment", picture=same),
                    _beat("d4", 2.4, "reveal", "the last date", picture=same, cameras=["pull_out"]),
                ],
                text=TextSpec(look="sans", position="lower", size="m", case="lower", kicker=True),
                edit=EditSpec(transitions=["cut"], caption_motion="fade"),
                caption=CaptionSpec(cta="what date did i miss"),
            ),
        ),
    ]
    return [(f"{name} ({tag})", spec(**kw)) for name, kw in items]


COMICS_BACKDROP = (
    "moody comic-book style backdrop with no characters, no logos and no text: halftone dots,"
    " ink textures, a rain-soaked city skyline at night or a dramatic sky, strong colour"
)
COMICS_AVOID = [
    "official logos",
    "real actors",
    "leaks",
    "made-up facts",
    "insults",
]
VISIONARY_STYLE = (
    "2D illustrated animation still, simple cartoon character with a round head and dot eyes,"
    " thick dark outlines, flat cel-shaded colour, one warm light source in a dim room,"
    " cinematic composition, calm and aspirational"
)


def visionary_templates() -> list[tuple[str, TemplateSpec]]:
    def spec(**kw: Any) -> TemplateSpec:
        kw.setdefault("niche", "visionary")
        kw.setdefault("faceless", False)
        kw.setdefault("visual_style", VISIONARY_STYLE)
        kw.setdefault("grade", "film")
        kw.setdefault("grain", 0.03)
        kw.setdefault(
            "avoid", ["get rich quick", "hustle harder", "grindset", "real people", "guru"]
        )
        kw.setdefault("sound", SoundSpec(mode="auto", mood="calm cinematic", style=""))
        kw.setdefault("text", TextSpec(look="tiktok", position="lower", size="l", case="lower"))
        kw.setdefault("min_seconds", 9)
        kw.setdefault("max_seconds", 16)
        return TemplateSpec(**kw)

    return [
        (
            "The 5am builder (animated story)",
            spec(
                reel_type="Animated mini-story: a builder's quiet morning before the world wakes",
                summary="A cartoon founder's ritual in four scenes, ending on one line worth saving.",
                hook_style="'the part of building nobody films' or a time stamp + a feeling",
                story=[
                    "Hook: a specific quiet moment.",
                    "Two scenes of the unglamorous work.",
                    "Payoff: one sentence of perspective.",
                ],
                example="5:02am. nobody claps for this part | same desk. same coffee. 400 days | the idea everyone laughed at is paying rent now | build anyway",
                beats=[
                    _beat(
                        "hook",
                        2.6,
                        "hook",
                        "quiet moment",
                        where="dim bedroom-office, desk lamp, window still dark",
                        action="cartoon figure sitting up in bed, eyes half-closed",
                        route=CARTOON_ROUTE,
                        cameras=["push_slow"],
                    ),
                    _beat(
                        "work",
                        2.6,
                        "line",
                        "the unglamorous work",
                        where="small desk with a laptop and a mug",
                        action="cartoon figure typing, steam from the mug",
                        route=CARTOON_ROUTE,
                        cameras=["drift_up", "push_in"],
                    ),
                    _beat(
                        "doubt", 2.6, "line", "the doubt", picture="previous", cameras=["pan_left"]
                    ),
                    _beat(
                        "payoff",
                        3.0,
                        "reveal",
                        "the line worth saving",
                        where="rooftop at sunrise, city below",
                        action="cartoon figure looking out, back to camera",
                        route=CARTOON_ROUTE,
                        cameras=["pull_out"],
                    ),
                ],
                edit=EditSpec(
                    transitions=["fade", "cut"],
                    caption_motion="words",
                    overlays=["vignette"],
                    opening="dip",
                ),
                caption=CaptionSpec(cta="save this for the hard days"),
            ),
        ),
        (
            "What visionaries do differently (animated list)",
            spec(
                reel_type="Animated list: three habits of people who see further",
                summary="Three concrete habits, each a cartoon scene, no guru talk.",
                hook_style="'3 things visionaries do that look weird at first'",
                story=[
                    "Hook: the promise.",
                    "Three habits, concrete and doable.",
                    "Closer: which one you'll try.",
                ],
                example="3 things visionaries do that look weird at first | they write the headline before the product | they say no to good ideas | they walk without their phone | which one are you stealing",
                beats=[
                    _beat(
                        "hook",
                        2.4,
                        "hook",
                        "promise",
                        where="dim study with a single hanging bulb",
                        action="cartoon figure sitting on a stool, thinking",
                        route=CARTOON_ROUTE,
                        cameras=["push_slow"],
                    ),
                    _beat(
                        "habit 1",
                        2.4,
                        "line",
                        "habit 1",
                        where="desk covered in sticky notes",
                        action="cartoon figure pinning a note",
                        route=CARTOON_ROUTE,
                        cameras=["push_in"],
                    ),
                    _beat(
                        "habit 2", 2.4, "line", "habit 2", picture="previous", cameras=["pan_right"]
                    ),
                    _beat(
                        "habit 3",
                        2.4,
                        "line",
                        "habit 3",
                        where="park path at golden hour",
                        action="cartoon figure walking, hands in pockets",
                        route=CARTOON_ROUTE,
                        cameras=["drift_up"],
                    ),
                    _beat("closer", 2.2, "cta", "which one", picture="first", cameras=["pull_out"]),
                ],
                edit=EditSpec(transitions=["cut", "whip"], caption_motion="words"),
                caption=CaptionSpec(cta="share with someone building something"),
            ),
        ),
        (
            "Luminary quote (animated)",
            spec(
                reel_type="Animated quote card: one original line over a slow illustrated scene",
                summary="One original, quotable line revealed in two parts over a calm cartoon scene.",
                hook_style="the first half of the line, which makes you wait for the second",
                story=[
                    "First half of the line: sets up a contrast.",
                    "Second half: the turn.",
                    "Sign-off: tiny and humble.",
                ],
                example="you don't need a bigger room | you need to stop furnishing it with other people's opinions | - from someone still learning",
                beats=[
                    _beat(
                        "first half",
                        3.2,
                        "hook",
                        "first half",
                        where="window seat at night, rain outside",
                        action="cartoon figure holding a mug, looking out",
                        route=CARTOON_ROUTE,
                        cameras=["push_slow"],
                    ),
                    _beat(
                        "second half",
                        3.4,
                        "reveal",
                        "the turn",
                        picture="previous",
                        cameras=["push_in"],
                    ),
                    _beat(
                        "sign-off",
                        2.4,
                        "line",
                        "humble sign-off",
                        picture="previous",
                        cameras=["pull_out"],
                    ),
                ],
                text=TextSpec(look="serif", position="center", size="m", case="lower"),
                edit=EditSpec(transitions=["fade"], caption_motion="fade", opening="dip"),
                caption=CaptionSpec(cta="send this to a dreamer"),
            ),
        ),
        (
            "Then vs now: a founder's year (animated)",
            spec(
                reel_type="Animated then vs now: the same cartoon founder a year apart",
                summary="Two scenes, same place, a year apart: what changed and what didn't.",
                hook_style="'me 12 months ago vs now' with one specific object",
                story=[
                    "Then: the struggle, one object.",
                    "Now: the same object, changed.",
                    "What didn't change, one line.",
                ],
                example="12 months ago: 3 followers and a broken chair | now: same chair, 40k people reading | still fixing the chair",
                beats=[
                    _beat(
                        "then",
                        3.0,
                        "hook",
                        "then",
                        where="cramped room, broken chair, one lamp",
                        action="cartoon figure hunched over a laptop",
                        route=CARTOON_ROUTE,
                        cameras=["push_slow"],
                    ),
                    _beat(
                        "now",
                        3.0,
                        "line",
                        "now",
                        where="same room tidier, plants, warm light",
                        action="cartoon figure smiling at the screen",
                        route=CARTOON_ROUTE,
                        cameras=["push_in"],
                    ),
                    _beat(
                        "same",
                        2.6,
                        "reveal",
                        "what stayed",
                        picture="previous",
                        cameras=["pull_out"],
                    ),
                ],
                edit=EditSpec(transitions=["whip", "cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="where are you on this"),
            ),
        ),
    ]


GENERIC_CARTOON = (
    "2D illustrated animation still, simple cartoon characters with round heads and dot eyes,"
    " thick dark outlines, flat colour, one warm light source, cinematic, fits the topic"
)
GENERIC_REAL = (
    "real-life looking vertical video frame, natural light, close-ups of hands and objects,"
    " no faces, shallow depth of field, fits the topic"
)


def any_page_templates() -> list[tuple[str, TemplateSpec]]:
    """Animation and real-life formats any page can use, so one NPC can make every kind of
    reel about the same topic."""

    def spec(**kw: Any) -> TemplateSpec:
        kw.setdefault("niche", "")
        kw.setdefault("faceless", True)
        kw.setdefault("grain", 0.02)
        kw.setdefault("avoid", ["made-up facts", "real people"])
        kw.setdefault("sound", SoundSpec(mode="auto", mood="warm upbeat", style=""))
        kw.setdefault("min_seconds", 8)
        kw.setdefault("max_seconds", 15)
        return TemplateSpec(**kw)

    return [
        (
            "Animated explainer (any page)",
            spec(
                reel_type="Animated explainer: a cartoon character shows one surprising thing about the topic",
                summary="A simple cartoon character explains one surprising thing in four scenes.",
                hook_style="'nobody tells you this about ___' or a surprising number",
                story=[
                    "Hook: the surprising claim.",
                    "Two scenes that show why.",
                    "Payoff: what to do with it.",
                ],
                example="nobody tells you this about cast iron | it's basically non-stick once seasoned | that's why your eggs keep sticking | heat it first, then oil",
                visual_style=GENERIC_CARTOON,
                grade="film",
                beats=[
                    _beat(
                        "hook",
                        2.6,
                        "hook",
                        "surprising claim",
                        where="simple cartoon room, one lamp",
                        action="cartoon character looking surprised",
                        route=CARTOON_ROUTE,
                        cameras=["push_slow"],
                    ),
                    _beat(
                        "why 1",
                        2.4,
                        "line",
                        "first reason",
                        where="cartoon close-up of the object",
                        action="the object glows slightly",
                        cameras=["push_in"],
                    ),
                    _beat(
                        "why 2",
                        2.4,
                        "line",
                        "second reason",
                        picture="previous",
                        cameras=["pan_right"],
                    ),
                    _beat(
                        "payoff", 2.6, "reveal", "what to do", picture="first", cameras=["pull_out"]
                    ),
                ],
                text=TextSpec(look="tiktok", position="lower", size="l", case="lower"),
                edit=EditSpec(transitions=["cut", "whip"], caption_motion="words"),
                caption=CaptionSpec(cta="follow for more like this"),
            ),
        ),
        (
            "Animated mini-story (any page)",
            spec(
                reel_type="Animated mini-story: a cartoon character lives a tiny moment about the topic",
                summary="A three-scene cartoon story with a twist ending about the topic.",
                hook_style="a relatable situation, said in first person",
                story=["Setup: a relatable moment.", "The turn.", "The twist or punchline."],
                example="me at 11pm promising i'll cook tomorrow | tomorrow me opening the fridge | ordering the same takeaway again",
                visual_style=GENERIC_CARTOON,
                grade="warm",
                beats=[
                    _beat(
                        "setup",
                        3.0,
                        "hook",
                        "relatable moment",
                        where="cartoon bedroom at night",
                        action="cartoon character in bed with a phone",
                        route=CARTOON_ROUTE,
                        cameras=["push_slow"],
                    ),
                    _beat(
                        "turn",
                        3.0,
                        "line",
                        "the turn",
                        where="cartoon kitchen",
                        action="cartoon character staring into the fridge",
                        route=CARTOON_ROUTE,
                        cameras=["push_in"],
                    ),
                    _beat(
                        "twist",
                        3.0,
                        "reveal",
                        "punchline",
                        picture="previous",
                        cameras=["pull_out"],
                    ),
                ],
                text=TextSpec(look="tiktok", position="lower", size="l", case="lower"),
                edit=EditSpec(transitions=["cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="tag someone who does this"),
            ),
        ),
        (
            "Real-life steps (any page)",
            spec(
                reel_type="Real-life steps: hands show how to do it in three moving shots",
                summary="Real-looking footage of hands doing three steps, ending on the result.",
                hook_style="the result first, then 'here's how'",
                story=[
                    "Hook: the result.",
                    "Steps 1-3, exact.",
                    "Closer: the result again with a brag.",
                ],
                example="this took 4 minutes | 1. ___ | 2. ___ | 3. ___ | and it looks like this",
                visual_style=GENERIC_REAL,
                grade="warm",
                beats=[
                    _beat(
                        "hook",
                        2.4,
                        "hook",
                        "the result",
                        where="the finished result, close",
                        action="hands presenting the result",
                        cameras=["push_in"],
                    ),
                    _beat(
                        "step 1",
                        2.2,
                        "line",
                        "step 1",
                        where="work surface",
                        action="hands doing the first step",
                        cameras=["handheld"],
                    ),
                    _beat("step 2", 2.2, "line", "step 2", picture="previous", cameras=["push_in"]),
                    _beat(
                        "step 3", 2.2, "line", "step 3", picture="previous", cameras=["handheld"]
                    ),
                    _beat("closer", 2.2, "reveal", "brag", picture="first", cameras=["pull_out"]),
                ],
                text=TextSpec(
                    look="tiktok", position="center", size="m", case="lower", kicker=True
                ),
                edit=EditSpec(transitions=["punch", "cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="save this for later"),
            ),
        ),
        (
            "Real-life before and after (any page)",
            spec(
                reel_type="Real-life before and after, filmed-looking, one change in the middle",
                summary="Before, the one change, after: three real-looking shots.",
                hook_style="'before vs after one small change'",
                story=["Before: the problem, specific.", "The one change.", "After: the result."],
                example="before: soggy, sad, beige | the change: a screaming hot pan | after: crispy edges everywhere",
                visual_style=GENERIC_REAL,
                grade="warm",
                beats=[
                    _beat(
                        "before",
                        2.8,
                        "hook",
                        "before",
                        where="the problem, close",
                        action="hands showing the problem",
                        cameras=["push_slow"],
                    ),
                    _beat(
                        "change",
                        2.8,
                        "line",
                        "the change",
                        where="work surface",
                        action="hands making the change",
                        cameras=["handheld"],
                    ),
                    _beat(
                        "after",
                        3.0,
                        "reveal",
                        "after",
                        where="the result, close",
                        action="hands showing the result",
                        cameras=["push_in"],
                    ),
                ],
                text=TextSpec(look="boxed", position="upper", size="m", case="lower"),
                edit=EditSpec(transitions=["whip", "cut"], caption_motion="pop"),
                caption=CaptionSpec(cta="try it and tell me"),
            ),
        ),
    ]


def demo_templates() -> list[tuple[str, TemplateSpec]]:
    return [
        *_text_formats(
            "comics",
            COMICS_BACKDROP,
            "best villain origin stories",
            COMICS_AVOID,
        ),
        *_text_formats(
            "",
            "simple, clean, slightly moody backdrop that suits the topic, no people, no text,"
            " soft gradient light, lots of empty space for words",
            "things everyone gets wrong about this topic",
            ["made-up facts", "insults"],
        ),
        *_more_text_formats("comics", COMICS_BACKDROP, "best villain origin stories", COMICS_AVOID),
        *_more_text_formats(
            "",
            "simple, clean, slightly moody backdrop that suits the topic, no people, no text,"
            " soft gradient light, lots of empty space for words",
            "things everyone gets wrong about this topic",
            ["made-up facts", "insults"],
        ),
        *visionary_templates(),
        *any_page_templates(),
    ]


def demo_kind(name: str) -> str:
    """The kind each studio template was written as (more reliable than guessing)."""

    low = name.lower()
    if low.startswith("real-life"):
        return "real"
    if "animated" in low or "(animated" in low:
        return "animation"
    return "text"


def ensure_demo_templates(templates: TemplateStore, db: Database) -> list[str]:
    """Add the NPC demo pages' templates once each (matched by name)."""

    library = dict(demo_templates())
    made = templates.ensure_builtins(library, "studio_templates_added")
    by_name = {row["name"]: row["id"] for row in templates.list()}
    for name in library:
        tid = by_name.get(name)
        if tid and not db.get_setting(f"template_kind:{tid}"):
            db.set_setting(f"template_kind:{tid}", demo_kind(name))
    return made
