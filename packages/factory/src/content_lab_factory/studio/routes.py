"""HTTP routes for the NPCs, the batch builder (Create) and the Ears."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from content_lab_factory.pilot.pages import PageError
from content_lab_factory.spend import SpendBlocked
from content_lab_factory.studio.chat import NpcBrain
from content_lab_factory.studio.formats import KINDS, ensure_demo_templates, template_kind
from content_lab_factory.studio.npcs import (
    ACCESSORIES,
    EYES,
    INTERVIEW,
    KIND_COST_GBP,
    SHAPES,
    NpcError,
    NpcStore,
    next_interview_question,
    suggest_angles,
)

router = APIRouter()


_CACHE: dict[str, Any] = {}


def studio() -> tuple[NpcStore, NpcBrain]:
    """One NPC store per running factory (built on first use)."""

    from content_lab_factory import server

    f = server.factory()
    if _CACHE.get("factory") is not f:
        ensure_demo_templates(f.templates, f.db)
        store = NpcStore(db=f.db, pages=f.pages, templates=f.templates, line=f.line, spend=f.spend)
        store.ensure_demo()
        _CACHE["pair"] = (store, NpcBrain(store, f.writer, eyes=f.eyes, bank=f.bank))
        _CACHE["factory"] = f
    return _CACHE["pair"]  # type: ignore[no-any-return]


def setup_studio() -> None:
    """Called once at start-up so the demo NPCs and their pages exist straight away."""

    studio()


def _store() -> NpcStore:
    return studio()[0]


def _brain() -> NpcBrain:
    return studio()[1]


def _npc_or_404(npc_id: str) -> dict[str, Any]:
    npc = _store().get(npc_id)
    if npc is None:
        raise HTTPException(status_code=404, detail="NPC not found")
    return npc


def _summary(npc: dict[str, Any]) -> dict[str, Any]:
    store = _store()
    pages = [p for p in (store.page_card(pid) for pid in npc["page_ids"]) if p]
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
    topic: str = Field(default="", max_length=200)
    themes: list[str] = Field(default_factory=list, max_length=12)
    kind: str | None = None
    template_ids: list[str] = Field(default_factory=list, max_length=30)
    angles: list[str] = Field(default_factory=list, max_length=60)
    message_id: int | None = None


def _make(body: MakeIn, npc_id: str | None) -> dict[str, Any]:
    store = _store()
    try:
        out = store.make(
            page_id=body.page_id,
            count=body.count,
            topic=body.topic,
            themes=body.themes,
            kind=body.kind if body.kind in KINDS else None,
            template_ids=body.template_ids or None,
            angles=body.angles or None,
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


@router.get("/studio/kinds")
def kinds(page_id: str | None = None) -> dict[str, Any]:
    store = _store()
    f_templates = store.templates.list(status="active")
    niche = store.pages.niche_of(page_id) if page_id else None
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
                "look": (spec.get("text") or {}).get("look", ""),
                "beats": len(spec.get("beats") or []),
                "seconds": [spec.get("min_seconds"), spec.get("max_seconds")],
                "example": spec.get("example", ""),
            }
        )
    return {
        "kinds": [{"id": k, **v, "typical_gbp": KIND_COST_GBP[k]} for k, v in KINDS.items()],
        "templates": out,
        "page_kind": store.db.get_setting(f"page_kind:{page_id}") if page_id else None,
        "spend": store.spend.status().as_dict(),
        "reel_cap_gbp": store.spend.reel_cap_gbp,
    }


class AnglesIn(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    count: int = Field(default=12, ge=1, le=100)
    page_id: str | None = None


@router.post("/studio/angles")
def angles(body: AnglesIn) -> dict[str, Any]:
    niche = _store().pages.niche_of(body.page_id) if body.page_id else None
    return {"angles": suggest_angles(body.topic, body.count, niche), "by": "built-in"}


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
