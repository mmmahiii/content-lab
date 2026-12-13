"""Page DNA: one record per page that every reel for it follows.

The plan's first pilot job: read the page's existing posts (screenshots and captions the
user adds) and write the page's identity down. Claude drafts it; the user edits and
approves it before any reel is made for the page. Without a Claude key a rough draft is
built from the captions so the user can fill in the rest by hand.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable


class Persona(BaseModel):
    role: str = Field(description="short role used by templates, e.g. girlfriend, boyfriend")
    name: str = Field(description="a fictional first name for the recurring character")
    archetype: str = Field(
        description="e.g. the soft-luxury boyfriend, the quiet fashionable girlfriend (POV)"
    )
    age_band: str = ""
    look: str = Field(default="", description="build, face and hair traits; how they are framed")
    fashion_signature: str = ""
    tone: str = Field(default="", description="emotional baseline and tone of speech")
    phrases: list[str] = Field(default_factory=list, description="typical phrases or slang")
    role_on_page: str = ""


class PageDNA(BaseModel):
    niche: str = Field(description="one line: what the page is about")
    niche_tags: list[str] = Field(default_factory=list, description="3-8 lowercase tags")
    audience: str = ""
    language: str = "English (UK)"
    voice: str = Field(default="", description="how the page talks in on-screen text and captions")
    personas: list[Persona] = Field(default_factory=list)
    visual_style: str = ""
    sound_style: str = ""
    posting_rhythm: str = ""
    caption_style: str = ""
    hashtags: list[str] = Field(
        default_factory=list, description="the page's usual hashtags, with #"
    )
    off_limits: list[str] = Field(
        default_factory=list, description="words or topics the page must never use"
    )
    past_winners: str = Field(
        default="", description="what the best-performing posts have in common, if visible"
    )
    suggested_reel_type: str = Field(
        default="",
        description="the first reel format to test; keep soft-luxury couple POV unless the "
        "page's winners clearly point elsewhere, and say why",
    )
    open_questions: list[str] = Field(
        default_factory=list,
        description="things the posts don't show that the owner should confirm",
    )


SYSTEM = """You study an Instagram page from screenshots and captions its owner shares, and \
write its Page DNA: the identity every future reel must follow. Describe only what the \
material shows; where it doesn't show something, leave the field short and add an open \
question instead of guessing. Personas are recurring FICTIONAL characters for the page (never \
the real people in the screenshots, and never real or famous people): describe them so an \
image model can draw the same two people every time. Off-limits should include topics that \
would clash with the page's tone or with Instagram's rules."""


def extract(
    *,
    handle: str,
    platform: str,
    captions: Sequence[str],
    notes: Sequence[str],
    images: Sequence[Path],
    writer: ClaudeWriter | None,
    subject: str,
) -> tuple[PageDNA, str]:
    """Returns (dna, source) where source is claude|built-in."""

    if writer is not None and writer.enabled and (captions or images or notes):
        prompt = [f"Page: {handle} on {platform}."]
        if notes:
            prompt.append("Notes from the owner:\n" + "\n".join(f"- {n}" for n in notes))
        if captions:
            prompt.append(
                "Captions from recent posts:\n" + "\n---\n".join(c.strip() for c in captions[:60])
            )
        if images:
            prompt.append(f"{len(images[:20])} screenshots of the page and its posts are attached.")
        prompt.append("Write the Page DNA.")
        try:
            dna = writer.structured(
                purpose="page_dna",
                system=SYSTEM,
                prompt="\n\n".join(prompt),
                output=PageDNA,
                images=images[:20],
                subject=subject,
                max_tokens=6000,
                effort="high",
                estimate_input_tokens=3000 + 60 * sum(len(c) for c in captions) // 250,
            )
            return clean(dna), "claude"
        except WriterUnavailable:
            pass
    return rough_draft(handle=handle, captions=captions, notes=notes), "built-in"


_TAG = re.compile(r"#[\w\d_]+", re.UNICODE)
_EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿]")


def rough_draft(*, handle: str, captions: Sequence[str], notes: Sequence[str]) -> PageDNA:
    tags = Counter(t.lower() for c in captions for t in _TAG.findall(c))
    words = [len(_TAG.sub("", c).split()) for c in captions if c.strip()]
    emoji = sum(bool(_EMOJI.search(c)) for c in captions)
    avg = round(sum(words) / len(words)) if words else 0
    top = [t for t, _ in tags.most_common(8)]
    caption_style = (
        f"About {avg} words per caption"
        + (f"; emojis in {emoji} of {len(captions)}" if captions else "")
        if captions
        else ""
    )
    return clean(
        PageDNA(
            niche=" ".join(notes[:1]),
            niche_tags=[t.lstrip("#") for t in top[:6]],
            caption_style=caption_style,
            hashtags=top[:5],
            open_questions=[
                "Who is the audience (age, country, what they want from the page)?",
                "Describe the recurring couple: names, looks, style, how they are framed.",
                "Which past posts did best, and what do they have in common?",
                "Anything the page must never mention?",
            ],
        )
    )


def clean(dna: PageDNA) -> PageDNA:
    data: dict[str, Any] = dna.model_dump()
    data["niche_tags"] = sorted(
        {re.sub(r"[^a-z0-9 _-]", "", t.lower()).strip().replace(" ", "_") for t in dna.niche_tags}
        - {""}
    )[:8]
    data["hashtags"] = [
        "#" + re.sub(r"[^\w]", "", t.lstrip("#")).lower() for t in dna.hashtags if t.strip("# ")
    ][:5]
    data["off_limits"] = [w.strip() for w in dna.off_limits if w.strip()][:40]
    seen: set[str] = set()
    personas = []
    for p in dna.personas:
        role = p.role.strip().lower() or p.name.strip().lower()
        if role and role not in seen:
            seen.add(role)
            personas.append(p.model_copy(update={"role": role}))
    data["personas"] = [p.model_dump() for p in personas[:6]]
    return PageDNA.model_validate(data)
