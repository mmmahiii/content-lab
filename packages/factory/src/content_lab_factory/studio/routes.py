"""HTTP routes for the NPCs, the batch builder (Create) and the Ears."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from content_lab_factory.pilot.pages import PageError
from content_lab_factory.providers.llm import WriterUnavailable
from content_lab_factory.reels import history, patterns, quality, styles
from content_lab_factory.reels.asked import TOPIC_CHARS
from content_lab_factory.reels.line import ReelError
from content_lab_factory.spend import SpendBlocked
from content_lab_factory.studio import islam_page
from content_lab_factory.studio.chat import NpcBrain
from content_lab_factory.studio.formats import KINDS, ensure_demo_templates, template_kind
from content_lab_factory.studio.hookdrop import SHAPES as HOOK_SHAPES
from content_lab_factory.studio.hookdrop import HookDrop, next_shapes
from content_lab_factory.studio.npcs import (
    ACCESSORIES,
    EYES,
    INTERVIEW,
    SHAPES,
    NpcError,
    NpcStore,
    next_interview_question,
    suggest_angles,
)
from content_lab_factory.studio.routine import Routine
from content_lab_factory.studio.topics import choose_topics

router = APIRouter()


_CACHE: dict[str, Any] = {}


def studio() -> tuple[NpcStore, NpcBrain]:
    """One NPC store per running factory (built on first use)."""

    from content_lab_factory import server

    f = server.factory()
    if _CACHE.get("factory") is not f:
        ensure_demo_templates(f.templates, f.db)
        f.templates.ensure_looks()
        store = NpcStore(db=f.db, pages=f.pages, templates=f.templates, line=f.line, spend=f.spend)
        store.ensure_demo()
        islam_page.ensure(store)
        _CACHE["pair"] = (store, NpcBrain(store, f.writer, eyes=f.eyes, bank=f.bank))
        _CACHE["routine"] = Routine(store, f.writer, eyes=f.eyes)
        _CACHE["factory"] = f
    return _CACHE["pair"]  # type: ignore[no-any-return]


def setup_studio() -> None:
    """Called once at start-up so the demo NPCs and their pages exist straight away."""

    studio()


def _store() -> NpcStore:
    return studio()[0]


def _brain() -> NpcBrain:
    return studio()[1]


def routine() -> Routine:
    studio()
    return _CACHE["routine"]  # type: ignore[no-any-return]


def _npc_or_404(npc_id: str) -> dict[str, Any]:
    npc = _store().get(npc_id)
    if npc is None:
        raise HTTPException(status_code=404, detail="NPC not found")
    return npc


def _watching(store: NpcStore, niches: set[str], limit: int = 2) -> list[dict[str, Any]]:
    """What an NPC is "watching": the latest reels the Eyes read in its niche."""

    import json

    rows = store.db.all(
        "SELECT id, file, reading, status FROM sightings WHERE status = 'read'"
        " ORDER BY created_at DESC LIMIT 300"
    )
    def niche_of(r: dict[str, Any]) -> str:
        reading = r["reading"] if isinstance(r["reading"], dict) else json.loads(r["reading"] or "{}")
        r["_reading"] = reading
        return str(reading.get("niche") or "").lower()

    mine = [r for r in rows if any(n and n in niche_of(r) for n in niches)]
    loose = [r for r in rows if not niche_of(r)]  # no topic known: fits anyone
    # screenshots before pasted hooks, own topic before topic-less; never another NPC's topic
    picked = sorted(mine, key=lambda r: not r.get("file"))[:limit] or loose[:limit]
    return [
        {
            "id": r["id"],
            "hook": (r.get("_reading") or {}).get("hook_text") or "",
            "has_file": bool(r.get("file")),
        }
        for r in picked
    ]


def _summary(npc: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    pages = [p for p in (store.page_card(pid) for pid in npc["page_ids"]) if p]
    reels = store.recent_reels(npc["page_ids"], limit=3)
    kinds = {}
    for r in reels:
        row = store.templates.get(r["template_id"])
        kinds[r["id"]] = template_kind(store.db, row) if row else "animation"
    last = store.messages(npc["id"], limit=1)
    brain = store.brain(npc["id"])
    return {
        **{k: npc[k] for k in ("id", "name", "title", "status", "look", "persona", "demo")},
        "pages": pages,
        "questions": len(store.questions(npc["id"], limit=9)),
        "last_message": last[-1] if last else None,
        "lessons": len(brain["lessons"]),
        "themes": brain["themes"],
        "last_learned_at": brain.get("last_learned_at"),
        "last_lesson": (brain.get("last_report") or {}).get("learned", [None])[0]
        if (brain.get("last_report") or {}).get("learned")
        else None,
        "next_shapes": [
            {"label": x["label"], "count": x["count"]}
            for x in ((brain.get("last_report") or {}).get("hook_plan") or [])
            if x.get("why") == "proven"
        ][:3],
        "making": [
            {
                "id": r["id"],
                "hook": r["hook"],
                "status": r["status"],
                "has_video": r["has_video"],
                "kind": kinds.get(r["id"], "real"),
            }
            for r in reels
        ],
        "watching": _watching(store, {str(p["niche"] or "") for p in pages}),
    }


@router.get("/npcs")
def list_npcs() -> dict[str, Any]:
    return {
        "npcs": [_summary(n) for n in _store().list()],
        "looks": {"shapes": SHAPES, "eyes": EYES, "accessories": ACCESSORIES},
    }


@router.get("/npcs/{npc_id}")
def get_npc(npc_id: str) -> dict[str, Any]:
    npc = _npc_or_404(npc_id)
    store = _store()
    return {
        **_summary(npc),
        "brain": store.brain(npc_id),
        "questions_list": store.questions(npc_id, limit=4),
        "reels": store.recent_reels(npc["page_ids"], limit=24),
        "messages": store.messages(npc_id, limit=80),
    }


class NpcPatch(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=120)
    look: dict[str, Any] | None = None
    persona: dict[str, Any] | None = None
    themes: list[str] | None = Field(default=None, max_length=12)
    never: list[str] | None = Field(default=None, max_length=12)


@router.patch("/npcs/{npc_id}")
def patch_npc(npc_id: str, body: NpcPatch) -> dict[str, Any]:
    _npc_or_404(npc_id)
    store = _store()
    store.update(npc_id, name=body.name, title=body.title, look=body.look, persona=body.persona)
    if body.themes is not None or body.never is not None:
        brain = store.brain(npc_id)
        if body.themes is not None:
            brain["themes"] = [t.strip()[:120] for t in body.themes if t.strip()]
        if body.never is not None:
            brain["never"] = [t.strip()[:120] for t in body.never if t.strip()]
        store.save_brain(npc_id, brain)
    return get_npc(npc_id)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/npcs/{npc_id}/chat")
def chat(npc_id: str, body: ChatIn) -> dict[str, Any]:
    _npc_or_404(npc_id)
    try:
        messages = _brain().chat(npc_id, body.text)
    except SpendBlocked as exc:
        raise HTTPException(status_code=402, detail={"message": str(exc), "reason": exc.reason}) from exc
    return {"messages": messages}


class AnswerIn(BaseModel):
    question_id: str = Field(min_length=1, max_length=80)
    answer: str = Field(default="", max_length=600)


@router.post("/npcs/{npc_id}/answer")
def answer(npc_id: str, body: AnswerIn) -> dict[str, Any]:
    _npc_or_404(npc_id)
    store = _store()
    store.answer(npc_id, body.question_id, body.answer)
    return {"questions": store.questions(npc_id, limit=4), "brain": store.brain(npc_id)}


@router.post("/npcs/{npc_id}/learn")
def learn(npc_id: str) -> dict[str, Any]:
    _npc_or_404(npc_id)
    return _brain().learn(npc_id)


class MakeIn(BaseModel):
    page_id: str
    count: int = Field(ge=1, le=100)
    topic: str = Field(default="", max_length=TOPIC_CHARS)
    themes: list[str] = Field(default_factory=list, max_length=12)
    kind: str | None = None
    kinds: list[str] = Field(default_factory=list, max_length=3)
    template_ids: list[str] = Field(default_factory=list, max_length=60)
    angles: list[str] = Field(default_factory=list, max_length=60)
    style: str = Field(default="", max_length=60)  # a saved visual style; empty = automatic
    quality: str = Field(default="", max_length=20)  # how finely animation is drawn
    telling: str = Field(default="", max_length=20)  # informative (the default) | neon | clips | acted
    reel_style: str = Field(default="", max_length=60)  # a style copied from an uploaded reel
    message_id: int | None = None


def _make(body: MakeIn, npc_id: str | None) -> dict[str, Any]:
    store = _store()
    try:
        out = store.make(
            page_id=body.page_id,
            count=body.count,
            topic=body.topic,
            themes=body.themes,
            kind=[k for k in body.kinds if k in KINDS] or (body.kind if body.kind in KINDS else None),
            template_ids=body.template_ids or None,
            angles=body.angles or None,
            style=body.style,
            quality=body.quality if body.quality in quality.LEVELS else "",
            telling=body.telling,
            reel_style=body.reel_style,
            npc_id=npc_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"not found: {exc}") from exc
    except (NpcError, PageError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if npc_id:
        if body.message_id:
            row = store.db.one("SELECT meta FROM npc_messages WHERE id = ? AND npc_id = ?", (body.message_id, npc_id))
            if row:
                import json

                meta = json.loads(row["meta"]) if isinstance(row["meta"], str) else (row["meta"] or {})
                if isinstance(meta.get("proposal"), dict):
                    meta["proposal"]["status"] = "made"
                    meta["proposal"]["reel_ids"] = out["reel_ids"][:100]
                    from content_lab_factory.db import dumps

                    store.db.execute("UPDATE npc_messages SET meta = ? WHERE id = ?", (dumps(meta), body.message_id))
        n = len(out["reel_ids"])
        store.say(
            npc_id,
            "npc",
            f"started {n} videos{f' about {body.topic}' if body.topic else ''}. they render one at a"
            " time so your computer stays happy; i'll put them in Reels as they finish.",
            {"reels": out["reel_ids"][:12], "batch": True},
        )
    return out


@router.post("/npcs/{npc_id}/make", status_code=202)
def npc_make(npc_id: str, body: MakeIn) -> dict[str, Any]:
    npc = _npc_or_404(npc_id)
    if body.page_id not in npc["page_ids"]:
        raise HTTPException(status_code=409, detail=f"{npc['name']} doesn't run that page")
    return _make(body, npc_id)


@router.post("/studio/batch", status_code=202)
def studio_batch(body: MakeIn) -> dict[str, Any]:
    owner = _store().owner_of(body.page_id)
    return _make(body, owner["id"] if owner else None)


@router.post("/studio/preview")
def studio_preview(body: MakeIn) -> dict[str, Any]:
    """The batch, video by video, before anything is made (free)."""

    store = _store()
    owner = store.owner_of(body.page_id)
    try:
        return store.make(
            page_id=body.page_id,
            count=body.count,
            topic=body.topic,
            themes=body.themes,
            kind=[k for k in body.kinds if k in KINDS] or (body.kind if body.kind in KINDS else None),
            template_ids=body.template_ids or None,
            angles=body.angles or None,
            style=body.style,
            reel_style=body.reel_style,
            npc_id=owner["id"] if owner else None,
            dry_run=True,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"not found: {exc}") from exc
    except (NpcError, PageError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/studio/kinds")
def kinds(page_id: str | None = None) -> dict[str, Any]:
    store = _store()
    f_templates = store.templates.text_templates(status="active")
    niche = store.pages.niche_of(page_id) if page_id else None
    recommended = {t["id"] for t in store.templates_for(page_id, None)} if page_id else set()
    out = []
    for t in f_templates:
        spec = t["spec"] or {}
        t_niche = spec.get("niche") or ""
        out.append(
            {
                "id": t["id"],
                "name": t["name"],
                "summary": t.get("description") or spec.get("summary", ""),
                "kind": template_kind(store.db, t),
                "niche": t_niche,
                "fits": (not niche) or t_niche in ("", niche),
                "recommended": t["id"] in recommended,
                "look": (spec.get("text") or {}).get("look", ""),
                "beats": len(spec.get("beats") or []),
                "seconds": [spec.get("min_seconds"), spec.get("max_seconds")],
                "example": spec.get("example", ""),
            }
        )
    return {
        "kinds": [
            {
                "id": k,
                **v,
                "typical_gbp": history.typical_cost(store.db, k),
                "minutes_each": history.minutes_each(store.db, k),
            }
            for k, v in KINDS.items()
        ],
        "templates": out,
        # What differs by how an animation is told: its price, its time, and what it can't do without.
        "tellings": {
            "clips": {
                "typical_gbp": history.typical_cost(store.db, history.CLIPS),
                "minutes_each": history.minutes_each(store.db, history.CLIPS),
                "ready": store.has_clips(),
            }
        },
        "qualities": history.levels(store.db),
        "page_kind": store.db.get_setting(f"page_kind:{page_id}") if page_id else None,
        "spend": store.spend.status().as_dict(),
        "reel_cap_gbp": store.spend.reel_cap_gbp,
        "informative_cap_gbp": store.spend.informative_cap_gbp,
    }


@contextmanager
def _plain_errors() -> Iterator[None]:
    """What went wrong, as something the screen can show."""

    try:
        yield
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"not found: {exc}") from exc
    except (NpcError, PageError, ReelError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except WriterUnavailable as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except SpendBlocked as exc:
        raise HTTPException(
            status_code=402, detail={"message": str(exc), "reason": exc.reason}
        ) from exc


class AnglesIn(BaseModel):
    topic: str = Field(min_length=1, max_length=TOPIC_CHARS)
    count: int = Field(default=12, ge=1, le=100)
    page_id: str | None = None


@router.get("/studio/styles")
def visual_styles(page_id: str | None = None) -> dict[str, Any]:
    """The page's home look and every saved look, for choosing one by hand (free)."""

    store = _store()
    page = store.pages.get(page_id) if page_id else None
    home = styles.home(store.db, page)
    return {"home": home, "styles": styles.saved(store.db)}


@router.post("/studio/angles")
def angles(body: AnglesIn) -> dict[str, Any]:
    store = _store()
    niche = store.pages.niche_of(body.page_id) if body.page_id else None
    base = suggest_angles(body.topic, body.count, niche)
    owner = store.owner_of(body.page_id) if body.page_id else None
    shares = store.brain(owner["id"]).get("hook_shares") if owner else None
    if shares:
        plan = next_shapes(shares, body.count)
        return {"angles": base, "by": "learned", "hook_plan": plan, "npc": owner["name"]}
    return {"angles": base, "by": "built-in"}


class TopicIn(BaseModel):
    page_id: str
    count: int = Field(default=1, ge=1, le=100)
    kinds: list[str] = Field(default_factory=list, max_length=3)
    themes: list[str] = Field(default_factory=list, max_length=12)
    skipped: list[str] = Field(default_factory=list, max_length=60)
    storyline_id: str = Field(default="", max_length=40)


@router.post("/studio/topic")
def choose_topic(body: TopicIn) -> dict[str, Any]:
    """Topic ideas for "Choose for me". Suggests only; never starts a video."""

    store, brain = studio()
    planner = routine()
    with _plain_errors():
        story = planner.story(body.storyline_id) if body.storyline_id else None
        return choose_topics(
            store,
            brain.writer,
            brain.eyes,
            page_id=body.page_id,
            count=body.count,
            kinds=[k for k in body.kinds if k in KINDS],
            themes=[t[:120] for t in body.themes],
            skipped=[t[:200] for t in body.skipped],
            planned=planner.planned_topics(body.page_id),
            storyline=planner.story_facts(story) if story else None,
        )


@router.get("/setup/next")
def setup_next(answered: str = "", deeper: int = 0) -> dict[str, Any]:
    done = {a for a in answered.split(",") if a}
    q = next_interview_question({a: "x" for a in done}, deeper)
    return {"question": q, "total_core": len(INTERVIEW), "answered": len(done)}


class SetupIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    handle: str = Field(min_length=1, max_length=60)
    look: dict[str, Any] = Field(default_factory=dict)
    answers: dict[str, str] = Field(default_factory=dict)
    let_ai_decide: bool = True


@router.post("/npcs", status_code=201)
def create_npc(body: SetupIn) -> dict[str, Any]:
    try:
        npc = _store().create_from_interview(
            name=body.name,
            look=body.look,
            handle=body.handle,
            answers={k: str(v)[:600] for k, v in body.answers.items()},
            let_ai_decide=body.let_ai_decide,
        )
    except (NpcError, PageError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return get_npc(npc["id"])


@router.get("/ears")
def ears() -> dict[str, Any]:
    store = _store()
    db = store.db
    sounds = db.all(
        "SELECT id, title, tags, attrs, provenance FROM assets WHERE kind = 'sound' AND status = 'approved' ORDER BY id"
    )
    words: dict[str, int] = {}
    for s in sounds:
        for t in (s.get("tags") or {}).get("sound", []) if isinstance(s.get("tags"), dict) else []:
            words[t] = words.get(t, 0) + 1
    tracks = db.all(
        "SELECT id, title, tags, rights FROM assets WHERE kind = 'music' AND status = 'approved' ORDER BY id"
    )
    recent = db.all(
        "SELECT id, page_id, recipe, plan FROM reels WHERE status NOT IN ('queued','planning','rendering','failed')"
        " ORDER BY updated_at DESC LIMIT 12"
    )
    decisions = []
    for r in recent:
        sound = (r.get("recipe") or {}).get("sound") or {}
        if not sound:
            continue
        decisions.append(
            {
                "reel_id": r["id"],
                "page_id": r["page_id"],
                "hook": (r.get("plan") or {}).get("hook"),
                "mode": sound.get("mode"),
                "why": sound.get("why"),
            }
        )
    return {
        "sounds": len(sounds),
        "sound_words": dict(sorted(words.items(), key=lambda p: -p[1])),
        "tracks": [{"id": t["id"], "title": t["title"]} for t in tracks],
        "decisions": decisions,
    }


# ---- learning at volume: hook drops ---------------------------------------------------------
class HooksIn(BaseModel):
    text: str = Field(max_length=200_000)
    niche: str = Field(default="", max_length=40)
    npc_id: str | None = None
    learn: bool = True


def _npc_niches(store: NpcStore, npc: dict[str, Any]) -> list[str]:
    return [n for n in (store.pages.niche_of(p) for p in npc["page_ids"]) if n]


def learn_watchlist(niches: set[str]) -> None:
    """Refresh the same learning reports as screenshots, with no paid model calls."""
    store = _store()
    learn_quietly(
        npc["id"]
        for npc in store.list()
        if any(n in topic for n in _npc_niches(store, npc) for topic in niches)
    )


def learn_quietly(npc_ids: Iterable[str]) -> None:
    """The free half of Learn: update an NPC's report without asking a model or posting."""

    store, brain = studio()
    local = NpcBrain(store, None, eyes=brain.eyes, bank=brain.bank)
    for npc_id in npc_ids:
        local.learn(npc_id, quiet=True)


@router.post("/eyes/hooks")
def drop_hooks(body: HooksIn) -> dict[str, Any]:
    """Paste a pile of hooks (one per line). Free: they are sorted by shape straight away,
    and the NPCs they're for learn from them at once."""

    store, brain = studio()
    from content_lab_factory import server

    niche = body.niche.strip().lower()
    if body.npc_id and not niche:
        npc = _npc_or_404(body.npc_id)
        niches = _npc_niches(store, npc)
        niche = niches[0] if niches else ""
    result = HookDrop(store.db, server.factory().writer).drop(body.text, niche=niche)
    if not result["added"]:
        result["reports"] = []
        return result
    reports = []
    if body.learn:
        for npc in store.list():
            if body.npc_id and npc["id"] != body.npc_id:
                continue
            mine = _npc_niches(store, npc)
            if niche and not body.npc_id and not any(niche in m or m in niche for m in mine):
                continue
            out = brain.learn(npc["id"])
            reports.append({"npc_id": npc["id"], "name": npc["name"], "report": out["report"]})
    result["reports"] = reports
    return result


@router.get("/studio/patterns")
def script_patterns(page_id: str | None = None) -> dict[str, Any]:
    store = _store()
    if page_id and not store.pages.get(page_id):
        raise HTTPException(404, "Page not found")
    return {"patterns": patterns.library(store.db, page_id)}


@router.get("/studio/learning")
def learning(npc_id: str | None = None) -> dict[str, Any]:
    """Hook stats plus each NPC's latest "what i learned, what changes" report."""

    store = _store()
    npcs = [_npc_or_404(npc_id)] if npc_id else store.list()
    out = []
    for npc in npcs:
        b = store.brain(npc["id"])
        out.append(
            {
                "id": npc["id"],
                "name": npc["name"],
                "look": npc["look"],
                "niches": _npc_niches(store, npc),
                "report": b.get("last_report"),
                "learn_count": b.get("learn_count", 0),
            }
        )
    drop = HookDrop(store.db)
    return {
        "npcs": out,
        "hooks": drop.digest(None),
        "cost": _learning_cost(store),
        "modes": MODES,
        "shapes": [{"id": k, "label": v["label"]} for k, v in HOOK_SHAPES.items()],
    }


def _learning_cost(store: NpcStore) -> dict[str, Any]:
    """What watching and learning cost this month, kept apart from reel spend: reading
    screenshots (Eyes), sorting hook piles, NPC chat and Learn. None of it counts toward a
    reel's 10p limit; all of it counts toward the monthly cap."""

    month = store.spend.month()
    rows = store.db.all(
        "SELECT subject, COALESCE(SUM(cost_gbp), 0) AS gbp, COUNT(*) AS calls FROM spend"
        " WHERE month = ? AND status != 'blocked' GROUP BY subject",
        (month,),
    )
    parts = {"eyes": 0.0, "hooks": 0.0, "npcs": 0.0}
    calls = 0
    for r in rows:
        subject = str(r["subject"] or "")
        if subject.startswith(("SEEN", "IG_", "FEED", "CATCHUP", "FULLTEST")):
            key = "eyes"
        elif subject == "hooks":
            key = "hooks"
        elif subject.startswith("NPC"):
            key = "npcs"
        else:
            continue
        parts[key] += float(r["gbp"] or 0)
        calls += int(r["calls"] or 0)
    total = sum(parts.values())
    return {"month": month, "total_gbp": round(total, 4), "calls": calls, **{k: round(v, 4) for k, v in parts.items()}}


MODES = [
    {"id": "exploit", "label": "Exploit", "status": "works", "what": "Up to 70% of openings use shapes you often share. Any one shape gets at most 8 of the next 20 videos."},
    {"id": "explore", "label": "Explore", "status": "works", "what": "At least 6 of every 20 openings try new or less common shapes. If one shape dominates your examples, more slots go to experiments."},
    {"id": "mutation", "label": "Mutation", "status": "not built", "what": "Take a winning video and make small changes (new hook, new ending, new colour) to find an even better version."},
    {"id": "chaos", "label": "Chaos", "status": "not built", "what": "A small slice of deliberately weird videos: odd formats and mash-ups no one is making yet, to find the next big shape."},
    {"id": "remix", "label": "Remix across NPCs", "status": "not built", "what": "NPCs swap what works: a hook shape winning on the cooking page gets tried on the Marvel page."},
]


@router.get("/studio/reels/{reel_id}/brief")
def reel_brief(reel_id: str) -> dict[str, Any]:
    """Which batch a reel came from: topic, angle (with its hook shape), themes, the NPC."""

    store = _store()
    reel = store.db.one("SELECT id, page_id FROM reels WHERE id = ?", (reel_id,))
    if reel is None:
        raise HTTPException(status_code=404, detail="reel not found")
    brief = dict(store.db.get_setting(f"reel_brief:{reel_id}") or {})
    owner = store.owner_of(reel["page_id"]) if reel["page_id"] else None
    angle = str(brief.get("angle") or "")
    shape, learned, _ = angle.partition(" hook: ")
    return {
        "brief": brief or None,
        "topic": brief.get("topic") or "",
        "themes": brief.get("themes") or [],
        "kind": brief.get("kind") or "",
        "angle": "" if learned else angle,
        "hook_shape": shape if learned else "",
        "npc": {"id": owner["id"], "name": owner["name"], "look": owner["look"]} if owner else None,
    }


# ---- routine posts and storylines -----------------------------------------------------------
class RoutineIn(BaseModel):
    mode: str | None = None
    per_day: int | None = Field(default=None, ge=1, le=6)
    kinds: list[str] | None = Field(default=None, max_length=3)


class PlanIn(BaseModel):
    replace: bool = False


class PostIn(BaseModel):
    topic: str | None = Field(default=None, max_length=TOPIC_CHARS)
    first_picture: str | None = Field(default=None, max_length=200)
    this_time: str | None = Field(default=None, max_length=300)
    why: str | None = Field(default=None, max_length=240)
    kind: str | None = Field(default=None, max_length=20)
    storyline_id: str | None = Field(default=None, max_length=40)
    template_id: str | None = Field(default=None, max_length=40)
    only_on: date | None = None


class MoveIn(BaseModel):
    step: int = Field(ge=-1, le=1)


class StorylineIn(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    premise: str | None = Field(default=None, max_length=500)
    who: str | None = Field(default=None, max_length=500)
    direction: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None, max_length=20)


def _sent(body: BaseModel, *, clearable: tuple[str, ...] = ()) -> dict[str, Any]:
    """Only the fields the screen sent; null clears a clearable one and is ignored elsewhere."""

    sent = body.model_dump(exclude_unset=True)
    return {k: v for k, v in sent.items() if v is not None or k in clearable}


@router.get("/routine/{page_id}")
def get_routine(page_id: str) -> dict[str, Any]:
    with _plain_errors():
        return routine().view(page_id)


@router.put("/routine/{page_id}")
def put_routine(page_id: str, body: RoutineIn, later: BackgroundTasks) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        r.set(page_id, mode=body.mode, per_day=body.per_day, kinds=body.kinds)
    if body.mode in ("plan", "make"):
        later.add_task(r.tick)  # start now rather than at the next check
    return r.view(page_id)


@router.post("/routine/{page_id}/plan")
def plan_routine(page_id: str, body: PlanIn) -> dict[str, Any]:
    """The user pressed Plan: one paid call, whatever the switch says."""

    r = routine()
    with _plain_errors():
        added = r.plan(page_id, replace=body.replace)
    return {**r.view(page_id), "added": added}


@router.post("/routine/{page_id}/posts", status_code=201)
def add_post(page_id: str, body: PostIn) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        r.add_post(page_id, _sent(body))
        return r.view(page_id)


@router.patch("/routine/posts/{post_id}")
def edit_post(post_id: str, body: PostIn) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        post = r.edit_post(post_id, _sent(body, clearable=("storyline_id", "only_on", "template_id")))
        return r.view(post["page_id"])


@router.delete("/routine/posts/{post_id}")
def remove_post(post_id: str) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        page_id = r.post(post_id)["page_id"]
        r.remove_post(post_id)
        return r.view(page_id)


@router.post("/routine/posts/{post_id}/move")
def move_post(post_id: str, body: MoveIn) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        r.move_post(post_id, body.step)
        return r.view(r.post(post_id)["page_id"])


@router.post("/routine/posts/{post_id}/make", status_code=202)
def make_post(post_id: str) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        reel_id = r.make_post(post_id)
        return {**r.view(r.post(post_id)["page_id"]), "reel_id": reel_id}


@router.post("/routine/posts/{post_id}/again")
def plan_post_again(post_id: str) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        r.plan_again(post_id)
        return r.view(r.post(post_id)["page_id"])


@router.post("/routine/{page_id}/storylines", status_code=201)
def add_storyline(page_id: str, body: StorylineIn) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        r.add_story(page_id, _sent(body))
        return r.view(page_id)


@router.patch("/routine/storylines/{story_id}")
def edit_storyline(story_id: str, body: StorylineIn) -> dict[str, Any]:
    r = routine()
    with _plain_errors():
        story = r.edit_story(story_id, _sent(body))
        return r.view(story["page_id"])
