"""Live typographic templates. Only words need a provider. The artwork is local."""

from __future__ import annotations

import hashlib
import json

from PIL import Image, ImageDraw, ImageFilter
from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.reels import asked, clear, facts, faith, looks, opening, storyline
from content_lab_factory.reels.planner import PlanContext, PlannedBeat, PlannedShot, ReelPlan
from content_lab_factory.reels.spec import (
    BeatSpec,
    CardDeck,
    CardScene,
    EditSpec,
    ShotSpec,
    SoundSpec,
    TemplateSpec,
    TextSpec,
)
from content_lab_factory.reels.variety import describe, duplicate
from content_lab_factory.render.captions import Caption, CaptionTrack
from content_lab_factory.render.edit import Cut
from content_lab_factory.render.text import HEIGHT, WIDTH, load_font, wrap
from content_lab_factory.spend import SpendBlocked

# Slow, calm camera moves over each still picture. Ken Burns, not animation.
PICTURE_CAMERAS = ["push_slow", "drift_up", "pull_out", "pan_left", "pan_right"]


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str
    deck: CardDeck


class Copy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Comes first so the story is settled before any line is written.
    premise: str = Field(
        description="One sentence, never shown: who this is, what is going on and how the last "
        "line changes it"
    )
    subject: str = Field(min_length=1, max_length=48)
    subject_visuals: list[str] = Field(min_length=1)
    lines: list[str] = Field(min_length=1, max_length=10)
    caption: str
    comment: str


class LookCopy(Copy):
    extras: list[list[str]] = Field(
        description="One list per scene, in order: that scene's extras (empty list if none)"
    )


class QuizCopy(Copy):
    answer: str = Field(min_length=1, max_length=48, description="Short literal answer to the quiz")


def revise(writer: ClaudeWriter, deck: CardDeck, messages: list[str]) -> Revision:
    return writer.structured(
        purpose="template",
        system=(
            "You design 9:16 text reels. Return a complete editable template and a short "
            "friendly explanation in plain words. The current draft includes manual edits. Apply "
            "the last request and preserve everything else unless starting over. Give each scene "
            "1–9 seconds, 3 seconds minimum overall, 1–10 scenes. Use readable high contrast "
            "six-digit hex colours.\n\n"
            "Every text reel is drawn as one screen. When someone describes a feeling or an "
            "idea, choose the screen that suits it best instead of defaulting to paper:\n"
            f"{looks.catalogue_for_chat()}\n\n"
            "On 'paper' each scene also has a layout: poster (centred), split (left aligned over "
            "a band of colour), ticket (a torn-off ticket), quote (a huge quotation mark), "
            "spotlight (words inside a big circle); mix them. Other screens ignore layout, use "
            "poster. In texts, set each scene's side (them or me); for a group "
            "chat, label is who is speaking on each scene from them (two or more names) and title "
            "is the group's name. act is one small thing that "
            "happens to a line, used once or twice in a reel at most: in texts, rethink (typed, "
            "deleted, typed again; when I send it, extras[0] is the honest first go that gets "
            "deleted), heart or haha (the other person's reaction); in notes, strike (crossed "
            "out) or tick (ticked off a list). backdrop is what moves behind "
            "the words; motion is calm, snappy or loud; sounds adds real clicks and typing; vary "
            "gives each reel in a batch its own colours and lettering. Star "
            "*one key word or short phrase* in a line to make it stand out, in at most half of the lines.\n\n"
            "Label is permanent (up to 26 characters), only drawn on paper, magazine and group "
            "chats; leave it empty elsewhere. Text is an example "
            "of the slot, 1–105 characters, fixed only for literal wording to keep in every reel. "
            "Keep at least one variable slot. Write a specific mini-story as the example. "
            "Use direction (up to 300 characters) for repeatable style and content instructions "
            "that should work for other topics too. Name in 2–70 characters. No music or footage. "
            "There are two types. style 'cards' (the default) is the text screens above. "
            "style 'pictures' is a still-pictures reel: every scene gets its own "
            "new still picture with a slow camera move, the words on top and a narrator reading "
            "them; it is NOT animation. For pictures, set look (how every picture looks, e.g. "
            "'soft film photo, warm window light'), words (tiktok bold, serif, sans or boxed), "
            "place (upper, center or lower) and each scene's picture (what it shows, up to 200 "
            "characters); paper, ink, accent, font, layout and label are kept but unused. Only "
            "switch style when the person asks for the other type."
        ),
        prompt=json.dumps({"draft": deck.model_dump(), "requests": messages}),
        output=Revision,
        max_tokens=3000,
        effort="low",
    )


def template(deck: CardDeck) -> TemplateSpec:
    total = sum(scene.seconds for scene in deck.scenes)
    if total < 3:
        raise ValueError("Give the reel at least 3 seconds in total.")
    if all(scene.fixed for scene in deck.scenes):
        raise ValueError("Leave at least one text slot open for new writing.")
    if deck.style == "pictures":
        return picture_template(deck)
    if deck.ink.lower() == deck.paper.lower():
        raise ValueError("Choose different colours for the text and paper.")
    need = looks.screens()[deck.screen]
    for index, scene in enumerate(deck.scenes):
        if deck.screen == "paper":
            card_cut(deck, index, looks.bare(scene.text))
        if deck.screen == "versus" and len(scene.extras) == 1:
            raise ValueError(f"Scene {index + 1} needs two sides to choose between.")
        if deck.screen == "quiz" and len(scene.extras) == 1:
            raise ValueError(f"Scene {index + 1} needs at least two answers.")
    if need["extras_min"] > 1 and not any(s.extras for s in deck.scenes):
        raise ValueError(f"Add {need['extras'].lower()} to at least one scene.")
    return TemplateSpec(
        reel_type=deck.name,
        summary=deck.direction,
        cards=deck,
        beats=[
            BeatSpec(
                role=s.kind,
                seconds=s.seconds,
                text=s.kind if s.kind in {"hook", "reveal", "cta"} else "line",
                text_hint=s.text,
            )
            for s in deck.scenes
        ],
        sound=SoundSpec(mode="none"),
        min_seconds=total,
        max_seconds=total,
    )


def ready_designs() -> dict[str, TemplateSpec]:
    """The builder's gallery as saved templates, by name."""

    decks = (CardDeck.model_validate(d) for d in looks.starters())
    return {deck.name: template(deck) for deck in decks}


def _text_role(kind: str) -> str:
    return kind if kind in {"hook", "reveal", "cta"} else "line"


def picture_template(deck: CardDeck) -> TemplateSpec:
    """A still-pictures template: one new picture per scene, slow camera moves, words on
    screen and a narrator. Made by the normal reel line (script, pictures, voice, checks),
    rendered as pictures with words, never as animation."""

    total = sum(scene.seconds for scene in deck.scenes)
    beats = []
    for i, s in enumerate(deck.scenes):
        if s.fixed:
            hint = f'Show exactly this text: "{s.text}".'
        else:
            hint = f"{s.kind} line, for example: {s.text}"
        beats.append(
            BeatSpec(
                role=s.kind,
                seconds=s.seconds,
                text=_text_role(s.kind),  # type: ignore[arg-type]
                text_hint=hint[:240],
                shot=ShotSpec(
                    route="scene_still",
                    setting_hint=s.picture[:160],
                    action_hint=s.picture,
                    # One calm move per picture, varied from scene to scene.
                    cameras=[PICTURE_CAMERAS[i % len(PICTURE_CAMERAS)]],
                    picture="new",
                ),
            )
        )
    return TemplateSpec(
        reel_type=deck.name,
        summary=deck.direction,
        cards=deck,
        visual_style=(deck.look or "a beautiful still picture that fits the line")[:240],
        beats=beats,
        text=TextSpec(look=deck.words, position=deck.place, size="m"),
        # Narration carries it. No music: real scene sounds only, kept under the voice.
        sound=SoundSpec(mode="auto", mood="no music"),
        edit=EditSpec(transitions=["fade", "cut"], caption_motion="words", opening="cut"),
        min_seconds=max(3.0, min(total, 90.0)),
        max_seconds=min(90.0, max(total + 6, 6.0)),
    )


def keep_fixed(deck: CardDeck, plan: ReelPlan) -> ReelPlan:
    """Fixed words stay word for word on still-pictures reels (on screen and spoken)."""

    for scene, beat in zip(deck.scenes, plan.beats, strict=False):
        if scene.fixed:
            beat.text = scene.text
            beat.say = scene.text
            for cut in beat.cuts[:1]:
                cut.text = scene.text
            for cut in beat.cuts[1:]:
                cut.text = ""
    if plan.beats and deck.scenes[0].fixed:
        plan.hook = plan.cover_text = deck.scenes[0].text
    return plan


def page_notes(ctx: PlanContext) -> dict[str, str]:
    """Who the page talks to and how, so a cooking page's quiz sounds like that page."""

    dna = (ctx.page or {}).get("dna") or {}
    notes = {k: str(dna.get(k) or "")[:300] for k in ("niche", "audience", "voice")}
    notes["off_limits"] = ", ".join(str(w) for w in dna.get("off_limits") or [])[:600]
    return {k: v for k, v in notes.items() if v}


def write_copy(writer: ClaudeWriter, deck: CardDeck, ctx: PlanContext) -> ReelPlan:
    return compose(writer, deck, ctx)[0]


def _word_limit(scene: CardScene, screen: str) -> int:
    """How many words fit this scene: what the look can show, and what its time allows."""

    # Typed looks spend part of the scene typing. A line that needs longer gets longer.
    typed = screen in ("texts", "notes", "terminal", "search")
    spare = scene.seconds - (1.2 if typed else 0.6)
    fits = max(6 if typed else 3, round(spare * looks.WORDS_A_SECOND) + 2)
    return min(looks.screens()[screen]["words"], fits)


SYSTEM = (
    "Write one short text reel about required_topic. When the topic says what to tell, and not only what "
    "it is about, tell exactly that: its main point is the reel's point and nothing it says is left out or "
    "swapped for a safer idea; what you can't be sure of is said as something noticed. It is drawn as the screen described, so the "
    "words must read like the real thing, not like a caption about it. Follow the screen's voice "
    "and craft closely, unless direction, which is the owner's own wish, asks for something else. "
    "Plain meaning comes before the screen, the joke and everything else: someone scrolling reads "
    "each line once, fast, and knows what it says. Write the way people talk, in short everyday "
    "words. Say who or what in full and what it did. One idea a line. No riddles, no wordplay to "
    "work out, no clipped fragments that leave the point out, no phrase that sounds clever but "
    "means little. If the screen's own jargon gets in the way of the topic, drop the jargon. "
    "If the topic promises a list, a ranking or an answer, give exactly that, in order. When there "
    "are fewer scenes than the topic needs, make the first line promise only what fits; when there are more, widen what it promises a "
    "little instead of padding or making entries up. "
    "Settle premise first: one particular person, thing or moment, and the turn at the end. Then "
    "write exactly one line per scene in order, within that scene's max_words and 105 "
    "characters. Every line belongs to that one premise. The first shows the topic and alone "
    "makes a stranger want the second. No line repeats, explains or sums up another. The last "
    "line earns the wait. Someone watching once with the sound off must get it. A real object, "
    "habit or moment beats a general truth. "
    "Star *one key word or short phrase* in up to half of the lines; no other markup. "
    "A scene's act is what happens to its line: rethink means they type an honest first go, "
    "delete it and send this line instead (the extra is that first go, and the gap between "
    "the two is the point); heart and haha are how the other person reacts; strike is a "
    "line they cross out; tick is a job they tick off. "
    "When a scene asks for extras, give exactly how_many, each a complete phrase of at most 40 "
    "characters; a scene that doesn't ask gets an empty list. "
    "Follow each kind and permanent label. Copy fixed text exactly. "
    "Write for the page's own audience and never touch what is off limits. ideas are "
    "optional sparks, never wording or topics to copy. "
    "In a quiz, explicitly name the answer on the reveal card before the detail. "
    "Choose a DIFFERENT underlying event, object, fact and answer from every "
    "previous reel. Never just rephrase a previous idea. No invented facts, fake "
    "quotes, hashtags or emoji. subject is a short label that doesn't spoil a quiz. Give a post "
    "caption and a separate short pinned question without labels. Both are about what the lines "
    "really show: never promise more, contradict them or move the explanation to the comments."
)
MAX_TOKENS = 1600


def _fill(deck: CardDeck, copy: Copy) -> tuple[CardDeck, list[str], list[str]]:
    """Put the writer's words in the design. Returns the filled deck, what makes it unusable
    and what is only worth another go."""

    if len(copy.lines) != len(deck.scenes):
        return deck, [f"Give exactly {len(deck.scenes)} lines, one per scene."], []
    look = looks.screens()[deck.screen]
    extras = copy.extras if isinstance(copy, LookCopy) else []
    answer = copy.answer.strip() if isinstance(copy, QuizCopy) else ""
    drawn = deck.model_copy(deep=True)
    broken: list[str] = []
    weak: list[str] = []
    for i, (scene, line) in enumerate(zip(drawn.scenes, copy.lines, strict=True)):
        if not scene.fixed:
            starred = line.strip()
            if starred.count("*") % 2:
                starred = looks.bare(starred)
            text = looks.bare(starred)
            limit = _word_limit(deck.scenes[i], deck.screen)
            if len(text.split()) > limit + 3:
                weak.append(f"Scene {i + 1} is too long: at most {limit} words.")
            if answer and scene.kind == "reveal":
                if answer.casefold() not in text.casefold():
                    combined = f"{answer.rstrip('.')}! {text}"
                    starred = text = combined if len(combined) <= 105 else answer
                answer = ""
            if not 1 <= len(text) <= 105:
                broken.append(f"Scene {i + 1} must have 1 to 105 characters.")
                continue
            # Keep the starred version for drawing, unless there is no room for the stars.
            scene.text = starred if len(starred) <= 105 else text
            if scene.extras:
                given = extras[i] if i < len(extras) else []
                scene.extras, bad, poor = looks.fitted_extras(
                    deck.screen, text, given, len(scene.extras)
                )
                # A search still works with fewer suggestions, or none.
                if len(scene.extras) < len(deck.scenes[i].extras) and deck.screen != "search":
                    bad = bad or [f"left out: {look['extras'].lower()}"]
                broken += [f"Scene {i + 1}: {b}." for b in bad]
                weak += [f"Scene {i + 1}: {p}." for p in poor]
    said = [looks.bare(s.text).casefold() for s in drawn.scenes]
    if len(set(said)) < len(said):
        weak.append("Two scenes have the same line.")
    if deck.screen == "receipt":
        looks.add_up(drawn.scenes)
    if deck.screen == "diary" and not broken:
        weak += looks.diary_faults([s.extras[0] for s in drawn.scenes if s.extras])
    return drawn, broken, weak


def compose(
    writer: ClaudeWriter, deck: CardDeck, ctx: PlanContext
) -> tuple[ReelPlan, CardDeck]:
    """Write one reel's words. Returns the plan and the deck filled with them, ready to draw."""

    look = looks.screens()[deck.screen]
    prompt = json.dumps(
        {
            "themes": ctx.brief.get("themes", []),
            "angle": ctx.brief.get("angle", ""),
            "direction": deck.direction,
            # The sample is a visual aid. Including it verbatim can pull the writer
            # back to the example topic instead of the owner's one-line brief.
            "screen": {
                "what": look["hint"],
                "voice": look["voice"],
                "craft": look["craft"],
                "heading": deck.title,
            },
            "scenes": [
                s.model_dump(exclude={"layout"} if s.fixed else {"layout", "text", "extras"})
                | ({} if s.fixed else {"max_words": _word_limit(s, deck.screen)})
                | ({"side": s.side} if deck.screen == "texts" else {})
                | (
                    {"extras": {"what": look["extras"], "how_many": len(s.extras)}}
                    if s.extras and look["extras_max"] and not s.fixed
                    else {}
                )
                for s in deck.scenes
            ],
            "page": page_notes(ctx),
            "rules_of_this_page": [*opening.notes(ctx), *faith.notes(ctx)],
            "ideas": ctx.ideas(),
            "earlier_plans_to_differ_from": [describe(p) for p in ctx.previous.values()],
            "avoid_answers": ctx.brief.get("avoid_answers", []),
            "avoid_openings": [h[:105] for h in ctx.recent_hooks[:20]],
            "edition": ctx.seed,
            "required_topic": ctx.brief.get("topic") or deck.name,
            "ongoing_storyline": storyline.lines(ctx.brief),
        },
        ensure_ascii=False,
    )
    # Bound the only paid operation even if the owner has raised the global reel limit.
    # The words are the whole reel here, so they get the same writer as other scripts.
    model = "claude-sonnet-5-5" if writer.model == "claude-haiku-5-5" else writer.model
    quiz = not look["extras_max"] and any(s.kind == "question" for s in deck.scenes) and any(
        s.kind == "reveal" and not s.fixed for s in deck.scenes
    )
    output = QuizCopy if quiz else LookCopy if look["extras_max"] else Copy

    def ask(request: str) -> Copy:
        inputs = len(request.encode()) + 2000
        limit = min(
            0.10 - writer.spend.spent_on(ctx.seed), writer.spend.reel_left_gbp(ctx.seed)
        )
        for name in dict.fromkeys((model, writer.model)):
            cost = writer.estimate_gbp(input_tokens=inputs, output_tokens=MAX_TOKENS, model=name)
            if cost <= limit:
                break
        else:
            raise SpendBlocked("Writing this reel would exceed its budget.", reason="reel_cap")
        return writer.structured(
            purpose="template_copy",
            subject=ctx.seed,
            model=name,
            system=SYSTEM,
            prompt=request,
            output=output,
            max_tokens=MAX_TOKENS,
            estimate_input_tokens=inputs,
            effort="low",
        )

    def attempt(request: str) -> tuple[Copy, ReelPlan | None, CardDeck, list[str], list[str]]:
        copy = ask(request)
        plan, drawn, broken, weak = _planned(deck, ctx, copy)
        if plan is not None and not broken:
            found = asked.compare(writer, str(ctx.brief.get("topic") or ""), _shown(drawn), subject=ctx.seed)
            if missing := asked.left_out(found):
                weak.append(asked.complaint(missing))
            weak += clear.unclear(writer, drawn, plan, premise=copy.premise, subject=ctx.seed)
            if not deck.scenes[0].fixed:
                first = drawn.scenes[0]
                seen = opening.check(
                    writer, page=ctx.page, subject=plan.concept, point=copy.premise, reel_id=ctx.seed,
                    shown=" / ".join(t for t in (deck.title, first.label, looks.bare(first.text), *first.extras) if t),
                )  # fmt: skip
                if seen and not seen["clear"]:
                    weak.append("Scene 1 doesn't say what this is about. " + opening.feedback(seen))
        return copy, plan, drawn, broken, weak

    copy, plan, drawn, broken, weak = attempt(prompt)
    if broken or weak:
        # One more go, told exactly what was wrong. A usable first go is kept if this fails.
        again = json.dumps(
            json.loads(prompt)
            | {"last_try": copy.model_dump(), "fix_these_and_keep_what_works": broken + weak},
            ensure_ascii=False,
        )
        try:
            _, *second = attempt(again)
        except (SpendBlocked, WriterUnavailable):
            second = None
        if second and (len(second[2]), len(second[3])) <= (len(broken), len(weak)):
            plan, drawn, broken, weak = second
    if broken or plan is None:
        raise ValueError(f"The words didn't fit this design. {broken[0]}")
    return plan, drawn


def _shown(deck: CardDeck) -> list[str]:
    return list(dict.fromkeys(t.strip() for s in deck.scenes for t in (s.text, *s.extras) if t.strip()))


def _planned(
    deck: CardDeck, ctx: PlanContext, copy: Copy
) -> tuple[ReelPlan | None, CardDeck, list[str], list[str]]:
    """The reel these words make, what makes it unusable and what is only worth another go."""

    drawn, broken, weak = _fill(deck, copy)
    if broken:
        return None, drawn, broken, weak
    beats = []
    for i, scene in enumerate(drawn.scenes):
        needed = looks.reading_seconds(scene, deck.screen, first=i == 0)
        scene.seconds = round(max(scene.seconds, needed), 1)
        beats.append(
            PlannedBeat(
                role=scene.kind,
                text=looks.bare(scene.text),
                seconds=scene.seconds,
                shot=PlannedShot(
                    setting=scene.layout,
                    setting_tags=[],
                    cast_roles=[],
                    action=scene.label,
                    mood_tags=[],
                    camera="push_slow",
                ),
            )
        )
    hook = beats[0].text
    if not deck.scenes[0].fixed and hook.casefold() in {h.casefold() for h in ctx.recent_hooks}:
        broken.append("The opening repeats a recent reel. Try a different angle.")
    plan = ReelPlan(
        subject=copy.subject,
        subject_visuals=copy.subject_visuals,
        concept=ctx.brief.get("topic") or deck.name,
        hook=hook,
        cover_text=hook,
        beats=beats,
        captions=[copy.caption],
        pinned_comment=copy.comment,
        hashtags=[],
        alt_text=" ".join(b.text for b in beats),
        music_mood="none",
        posting_note="Clicks and typing only, no music." if deck.sounds else "Silent reel.",
    )

    variable = {i for i, scene in enumerate(deck.scenes) if not scene.fixed}
    reason = duplicate(plan.model_dump(), ctx.previous, variable)
    if reason:
        broken.append(reason)
    return plan, drawn, broken, weak


def check_facts(
    writer: ClaudeWriter,
    deck: CardDeck,
    ctx: PlanContext,
    plan: ReelPlan,
    drawn: CardDeck,
    *,
    fetch: facts.Fetch | None = None,
) -> tuple[ReelPlan, CardDeck]:
    """The same reel with its facts looked up, and any wrong ones put right in its design."""

    def lines_of(reel: tuple[ReelPlan, CardDeck]) -> list[facts.Line]:
        words, design = reel
        shown = [t for s in design.scenes for t in (s.text, *s.extras)]
        post = [*words.captions, words.pinned_comment]
        return [facts.Line("screen", t) for t in shown] + [facts.Line("post", t) for t in post]

    def edit(
        reel: tuple[ReelPlan, CardDeck], swaps: dict[str, str]
    ) -> tuple[ReelPlan, CardDeck] | None:
        words, design = reel

        def new(text: str) -> str:
            return swaps.get(text.strip(), text)

        copy = LookCopy(
            premise="",
            subject=words.subject,
            subject_visuals=words.subject_visuals,
            lines=[new(s.text) for s in design.scenes],
            extras=[[new(e) for e in s.extras] for s in design.scenes],
            caption=new(words.captions[0]),
            comment=new(words.pinned_comment),
        )
        again, filled, broken, _ = _planned(deck, ctx, copy)
        return None if broken or again is None else (again, filled)

    topic = str(ctx.brief.get("topic") or "")
    told = _shown(drawn)
    found = asked.compare(writer, topic, told, subject=ctx.seed)
    missing = asked.left_out(found)

    def keeps(reel: tuple[ReelPlan, CardDeck]) -> bool:
        again = asked.compare(writer, topic, _shown(reel[1]), subject=ctx.seed)
        return again is None or len(asked.left_out(again)) <= len(missing)

    (plan, drawn), result = facts.settle(
        writer,
        (plan, drawn),
        lines_of=lines_of,
        edit=edit,
        topic=str(ctx.brief.get("topic") or deck.name),
        fixed=frozenset(t for s in deck.scenes if s.fixed for t in (s.text, *s.extras)),
        subject=ctx.seed,
        fetch=fetch,
        texts=ctx.texts,
        owned=asked.telling(found, told),
        keeps=keeps,
    )
    if ctx.texts:
        plan.captions = faith.credit(plan.captions, result)
    return plan.model_copy(update={"facts": result, "left_out": missing, "read_as": found.read_as if found else ""}), drawn


def card_cut(deck: CardDeck, index: int, text: str) -> Cut:
    """A plain still card, for when the browser renderer (reel-templates/src/text) can't run."""
    scene = deck.scenes[index]
    text = looks.bare(text)
    image = Image.new("RGB", (WIDTH, HEIGHT), deck.paper)
    draw = ImageDraw.Draw(image)
    accent, ink = deck.accent, deck.ink
    number = f"{index + 1:02} / {len(deck.scenes):02}"
    small = load_font("Inter.ttf", 38)
    small.set_variation_by_name("Bold")
    if scene.layout == "ticket":
        draw.rounded_rectangle((58, 200, 1022, 1610), 50, outline=accent, width=10)
        for x in range(65, 1020, 38):
            draw.line((x, 495, x + 19, 495), fill=accent, width=6)
        draw.text((880, 365), number, font=small, fill=ink, anchor="rm")
    elif scene.layout == "split":
        draw.rectangle((0, 1490, WIDTH, HEIGHT), fill=accent)
        draw.ellipse((690, -270, 1360, 400), fill=accent)
    else:
        for r in (270, 328, 386):
            draw.ellipse((540 - r, 1860 - r, 540 + r, 1860 + r), outline=accent, width=12)
        draw.ellipse((495, 237, 585, 327), fill=accent)
    centre = scene.layout == "poster"
    x = 540 if centre else 145
    label = scene.label.upper()
    if small.getlength(label) > 720:
        label = scene.label
    available = 540 if scene.layout == "ticket" else 720
    label_font = load_font(
        "Inter.ttf", min(38, int(38 * available / max(1, small.getlength(label))))
    )
    draw.text(
        (x, 410 if centre else 365),
        label,
        font=label_font,
        fill=ink,
        anchor="mm" if centre else "lm",
    )
    filename = {
        "Playfair": "PlayfairDisplay.ttf",
        "Playfair Italic": "PlayfairDisplay-Italic.ttf",
    }.get(deck.font, "Inter.ttf")
    for size in range(148, 31, -4):
        font = load_font(filename, size)
        font.set_variation_by_name("Bold Italic" if "Italic" in deck.font else "Bold")
        lines = wrap(text, font, 716)
        if len(lines) * size * 1.25 <= 740 and all(font.getlength(s) <= 725 for s in lines):
            break
    else:
        raise ValueError("Break up the long word or shorten the line to fit the frame.")
    for i, line in enumerate(lines):
        y = 887 + (i - (len(lines) - 1) / 2) * size * 1.25
        draw.text((x, y), line, font=font, fill=ink, anchor="mm" if centre else "lm")
    for i in range(len(deck.scenes)):
        width = 720 / len(deck.scenes)
        start = 145 + width * i
        draw.rectangle((start, 1390, start + width - 12, 1402), fill=accent if i <= index else ink)
    return Cut(image=image, duration=scene.seconds, camera="locked")


def picture_frame(deck: CardDeck, index: int, text: str) -> Image.Image:
    """A stand-in for a still-pictures scene: a soft placeholder where the reel's own picture
    will go, with the words drawn exactly as the reel draws them."""

    scene = deck.scenes[index]
    digest = hashlib.sha256(f"{deck.look}|{scene.picture}|{index}".encode()).digest()
    top = tuple(40 + b % 120 for b in digest[:3])
    bottom = tuple(10 + b % 70 for b in digest[3:6])
    small = Image.new("RGB", (1, 2))
    small.putpixel((0, 0), top)
    small.putpixel((0, 1), bottom)
    image = small.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)
    glow = Image.new("L", (WIDTH // 4, HEIGHT // 4), 0)
    ImageDraw.Draw(glow).ellipse((40 + digest[6] % 80, 60, 230, 260), fill=90)
    image.paste((255, 255, 255), mask=glow.filter(ImageFilter.GaussianBlur(30)).resize(image.size))
    draw = ImageDraw.Draw(image)
    label = load_font("Inter.ttf", 34)
    label.set_variation_by_name("SemiBold")
    about = scene.picture or deck.look or "a new picture for this scene"
    lines = wrap(f"Picture: {about}", label, 820)[:4]
    y = 330 if deck.place != "upper" else 1180
    for line in lines:
        draw.text((WIDTH // 2, y), line, font=label, fill=(235, 235, 235), anchor="mm")
        y += 46
    # The reel's own caption renderer, shown once every word is in.
    track = CaptionTrack(
        [
            Caption(
                text=text,
                start=0,
                end=9,
                look=deck.words,
                motion="none",
                position=deck.place,
                size="m",
                fade_out=False,
            )
        ]
    )
    return track.draw(image.convert("RGBA"), 1.0).convert("RGB")


def preview(deck: CardDeck, index: int) -> Image.Image:
    if deck.style == "pictures":
        image = picture_frame(deck, index, deck.scenes[index].text)
    else:
        image = card_cut(deck, index, deck.scenes[index].text).image
    return image.resize((360, 640), Image.Resampling.LANCZOS)
