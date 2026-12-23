"""Live typographic templates. Only words need a provider. The artwork is local."""

from __future__ import annotations

import hashlib
import json

from PIL import Image, ImageDraw, ImageFilter
from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.providers.llm import ClaudeWriter
from content_lab_factory.reels import storyline
from content_lab_factory.reels.planner import PlanContext, PlannedBeat, PlannedShot, ReelPlan
from content_lab_factory.reels.spec import (
    BeatSpec,
    CardDeck,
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
    subject: str = Field(min_length=1, max_length=48)
    subject_visuals: list[str] = Field(min_length=1)
    lines: list[str] = Field(min_length=1, max_length=10)
    caption: str
    comment: str


class QuizCopy(Copy):
    answer: str = Field(min_length=1, max_length=48, description="Short literal answer to the quiz")


def revise(writer: ClaudeWriter, deck: CardDeck, messages: list[str]) -> Revision:
    return writer.structured(
        purpose="template",
        system=(
            "You design 9:16 typographic reels. Return a complete editable template and a short "
            "friendly explanation. The current draft includes manual edits. Apply the last request "
            "and preserve everything else unless starting over. Give each scene 1–9 seconds, "
            "3 seconds minimum overall, 1–10 scenes. Use readable high contrast six-digit hex "
            "colours. Poster is centred, split is left aligned with a colour band, ticket has "
            "a border and number. Label is permanent (up to 26 characters). Text is an example "
            "of the slot, 1–105 characters, fixed only for literal wording to keep in every reel. "
            "Keep at least one variable slot. Write a specific mini-story as the example. "
            "Use direction (up to 300 characters) for repeatable style and content instructions "
            "that should work for other topics too. Name in 2–70 characters. No music or footage. "
            "There are two types. style 'cards' (the default) is typography on coloured paper "
            "and is silent. style 'pictures' is a still-pictures reel: every scene gets its own "
            "new still picture with a slow camera move, the words on top and a narrator reading "
            "them; it is NOT animation. For pictures, set look (how every picture looks, e.g. "
            "'soft film photo, warm window light'), words (tiktok bold, serif, sans or boxed), "
            "place (upper, center or lower) and each scene's picture (what it shows, up to 200 "
            "characters); paper, ink, accent, font, layout and label are kept but unused. Only "
            "switch style when the person asks for the other type."
        ),
        prompt=json.dumps({"draft": deck.model_dump(), "requests": messages}),
        output=Revision,
        max_tokens=2200,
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
    for index, scene in enumerate(deck.scenes):
        card_cut(deck, index, scene.text)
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


def write_copy(writer: ClaudeWriter, deck: CardDeck, ctx: PlanContext) -> ReelPlan:
    prompt = json.dumps(
        {
            "themes": ctx.brief.get("themes", []),
            "angle": ctx.brief.get("angle", ""),
            "direction": deck.direction,
            # The sample is a visual aid. Including it verbatim can pull the writer
            # back to the example topic instead of the owner's one-line brief.
            "scenes": [
                s.model_dump(exclude={"layout"} if s.fixed else {"layout", "text"})
                for s in deck.scenes
            ],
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
    model = writer.model
    inputs = len(prompt.encode()) + 2000
    limit = min(0.10 - writer.spend.spent_on(ctx.seed), writer.spend.reel_left_gbp(ctx.seed))
    if writer.estimate_gbp(input_tokens=inputs, output_tokens=1400, model=model) > limit:
        raise SpendBlocked("Writing this reel would exceed its budget.", reason="reel_cap")
    quiz = any(s.kind == "question" for s in deck.scenes) and any(
        s.kind == "reveal" and not s.fixed for s in deck.scenes
    )
    copy = writer.structured(
        purpose="template_copy",
        subject=ctx.seed,
        model=model,
        system=(
            "Give a short subject label without spoiling a quiz. Show the topic in the first two seconds and the point by the end on mute. "
            "Write one short reel on the topic. Give exactly one line per scene in order. "
            "Follow each kind and permanent label. Copy fixed text exactly. Write fresh lines "
            "directly about required_topic, at most 105 characters each. Aim for three words per "
            "second. Start with a concrete curiosity, pay it off with a surprising detail. "
            "In a quiz, explicitly name the answer on the reveal card before the detail. "
            "Choose a DIFFERENT underlying event, object, fact and answer from every "
            "previous reel. Never just rephrase a previous idea. No invented facts, fake "
            "quotes, hashtags or emoji. Give a post caption and a separate short pinned question without labels."
        ),
        prompt=prompt,
        output=QuizCopy if quiz else Copy,
        max_tokens=1400,
        estimate_input_tokens=inputs,
        effort="low",
    )
    if len(copy.lines) != len(deck.scenes):
        raise ValueError("The writer missed a scene. Please try the reel again.")
    answer = copy.answer.strip() if isinstance(copy, QuizCopy) else ""
    beats = []
    for scene, line in zip(deck.scenes, copy.lines, strict=True):
        text = scene.text if scene.fixed else line.strip()
        if answer and scene.kind == "reveal" and not scene.fixed:
            if answer.casefold() not in text.casefold():
                combined = f"{answer.rstrip('.')}! {text}"
                text = combined if len(combined) <= 105 else answer
            answer = ""
        if not 1 <= len(text) <= 105:
            raise ValueError("The writer returned an empty or oversized line.")
        beats.append(
            PlannedBeat(
                role=scene.kind,
                text=text,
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
        raise ValueError("The writer repeated a recent opening. Try a different angle.")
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
        posting_note="Silent reel.",
    )

    variable = {i for i, scene in enumerate(deck.scenes) if not scene.fixed}
    reason = duplicate(plan.model_dump(), ctx.previous, variable)
    if reason:
        raise ValueError(reason)
    return plan


def card_cut(deck: CardDeck, index: int, text: str) -> Cut:
    """Compose at export resolution, fitting variable copy inside the safe area."""
    scene = deck.scenes[index]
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
        "Inter": "Inter.ttf",
        "Playfair": "PlayfairDisplay.ttf",
        "Playfair Italic": "PlayfairDisplay-Italic.ttf",
    }[deck.font]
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
