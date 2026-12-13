"""The factory's local HTTP service (the web app talks to it through /api/factory/*).

Run from the repo root: ``uvicorn content_lab_factory.server:app --port 8000``

It also serves Quick Reel under ``/quick-reel`` when that package is installed, so one
command runs everything.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from content_lab_factory.assets.bank import AssetError
from content_lab_factory.assets.kinds import KINDS, TAG_GROUPS
from content_lab_factory.assets.maker import MAKEABLE
from content_lab_factory.assets.resolve import Slot
from content_lab_factory.factory import Factory
from content_lab_factory.providers.images import ImageProviderError
from content_lab_factory.spend import SpendBlocked

app = FastAPI(title="Content Lab factory")


@lru_cache(maxsize=1)
def factory() -> Factory:
    return Factory.build()


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{what} not found")


def _blocked(exc: SpendBlocked) -> HTTPException:
    return HTTPException(status_code=402, detail={"message": str(exc), "reason": exc.reason})


# ---- overview & settings ---------------------------------------------------------------


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/overview")
def overview() -> dict[str, Any]:
    f = factory()
    counts = f.bank.counts()
    return {
        "spend": f.spend.status().as_dict(),
        "spend_by_purpose": f.spend.by_purpose(),
        "capabilities": f.capabilities(),
        "assets": {
            "total": sum(sum(v.values()) for v in counts.values()),
            "approved": sum(v.get("approved", 0) for v in counts.values()),
            "waiting_for_review": sum(v.get("draft", 0) for v in counts.values()),
            "by_kind": counts,
        },
        "recent_activity": f.db.all(
            "SELECT at, subject, kind, detail FROM events ORDER BY id DESC LIMIT 15"
        ),
    }


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monthly_cap_gbp: float | None = Field(default=None, ge=0, le=100_000)
    paused: bool | None = None


@app.put("/settings")
def update_settings(body: SettingsIn) -> dict[str, Any]:
    f = factory()
    if body.monthly_cap_gbp is not None:
        f.spend.set_cap(body.monthly_cap_gbp)
    if body.paused is not None:
        f.spend.set_paused(body.paused)
    return f.spend.status().as_dict()


@app.get("/spend")
def spend(month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$")) -> dict[str, Any]:
    f = factory()
    return {
        "status": f.spend.status(month).as_dict(),
        "by_purpose": f.spend.by_purpose(month),
        "ledger": f.spend.ledger(month),
    }


# ---- asset bank ------------------------------------------------------------------------


@app.get("/asset-kinds")
def asset_kinds() -> dict[str, Any]:
    return {
        "kinds": [
            {
                "name": k.name,
                "label": k.label,
                "family": k.family,
                "media": k.media,
                "description": k.description,
                "makeable": k.name in MAKEABLE,
                "transforms": list(k.transforms),
                "cooldown_reels": k.cooldown_reels,
                "needs_alpha": k.needs_alpha,
            }
            for k in KINDS.values()
        ],
        "tag_groups": list(TAG_GROUPS),
    }


def _public(asset: dict[str, Any]) -> dict[str, Any]:
    has_file = asset["attrs"].get("width") is not None or asset["attrs"].get("duration")
    return {**asset, "has_file": bool(has_file)}


@app.get("/assets")
def list_assets(
    kind: str | None = None,
    status: str | None = None,
    tag: str | None = None,
    q: str | None = Query(default=None, max_length=120),
    page_id: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict[str, Any]:
    f = factory()
    rows = f.bank.list(kind=kind, status=status, tag=tag, query=q, page_id=page_id, limit=limit)
    uses = f.bank.use_counts()
    return {"assets": [{**_public(r), "uses": uses.get(r["id"], 0)} for r in rows]}


def _parse_tags(raw: str | None) -> Any:
    if not raw:
        return {}
    raw = raw.strip()
    if raw.startswith(("{", "[")):
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=422, detail="tags must be JSON or a comma list"
            ) from exc
    return [t for t in raw.split(",") if t.strip()]


@app.post("/assets", status_code=201)
async def upload_asset(
    kind: str = Form(...),
    title: str = Form(""),
    tags: str | None = Form(None),
    text: str | None = Form(None),
    spec: str | None = Form(None),
    page_id: str | None = Form(None),
    rights_source: str = Form("uploaded"),
    rights_licence: str = Form(""),
    rights_expires: str = Form(""),
    rights_notes: str = Form(""),
    file: Annotated[UploadFile | None, File()] = None,
) -> dict[str, Any]:
    f = factory()
    if kind not in KINDS:
        raise HTTPException(status_code=422, detail=f"unknown kind {kind!r}")
    rights = {
        k: v
        for k, v in {
            "source": rights_source,
            "licence": rights_licence,
            "expires": rights_expires,
            "notes": rights_notes,
        }.items()
        if v
    }
    parsed_spec = None
    if spec:
        try:
            parsed_spec = json.loads(spec)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail="spec must be JSON") from exc
    with tempfile.TemporaryDirectory() as tmp:
        path: Path | None = None
        if file is not None and file.filename:
            suffix = Path(file.filename).suffix.lower()[:8]
            path = Path(tmp) / f"upload{suffix}"
            with path.open("wb") as out:
                shutil.copyfileobj(file.file, out)
        try:
            asset = await run_in_threadpool(
                f.bank.create,
                kind=kind,
                title=title
                or (Path(file.filename).stem if file and file.filename else "")
                or " ".join((text or "").split())[:60],
                file=path,
                text=text,
                spec=parsed_spec,
                tags=_parse_tags(tags),
                page_id=page_id or None,
                rights=rights,
                provenance={"provider": "upload", "filename": file.filename if file else None},
                status="approved",
            )
        except AssetError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _public(asset)


@app.get("/assets/{asset_id}")
def get_asset(asset_id: str) -> dict[str, Any]:
    f = factory()
    asset = f.bank.get(asset_id)
    if asset is None:
        raise _not_found("asset")
    return {**_public(asset), "history": f.bank.history(asset_id)}


class AssetPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=200)
    status: str | None = None
    tags: dict[str, list[str]] | None = None
    flags: list[str] | None = None
    cast_ids: list[str] | None = None
    rights: dict[str, Any] | None = None
    text: str | None = Field(default=None, max_length=2200)


@app.patch("/assets/{asset_id}")
def patch_asset(asset_id: str, body: AssetPatch) -> dict[str, Any]:
    f = factory()
    if f.bank.get(asset_id) is None:
        raise _not_found("asset")
    fields = body.model_dump(exclude_none=True)
    text = fields.pop("text", None)
    if text is not None:
        fields["attrs"] = {"text": text}
    try:
        return _public(f.bank.update(asset_id, **fields))
    except AssetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/assets/{asset_id}/versions", status_code=201)
async def new_version(
    asset_id: str, file: Annotated[UploadFile, File()], note: str = Form("")
) -> dict[str, Any]:
    f = factory()
    if f.bank.get(asset_id) is None:
        raise _not_found("asset")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"upload{Path(file.filename or '').suffix.lower()[:8]}"
        with path.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        return _public(await run_in_threadpool(f.bank.add_version, asset_id, path, note=note))


@app.get("/assets/{asset_id}/file")
def asset_file(asset_id: str, version: int | None = None) -> FileResponse:
    path = factory().bank.file_path(asset_id, version)
    if path is None:
        raise _not_found("file")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


@app.get("/assets/{asset_id}/thumb")
def asset_thumb(asset_id: str) -> FileResponse:
    path = factory().bank.thumb_path(asset_id)
    if path is None:
        raise _not_found("preview")
    return FileResponse(
        path, media_type="image/webp", headers={"Cache-Control": "private, max-age=3600"}
    )


class CompatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    other_id: str
    score: float = Field(ge=-1, le=1)
    reason: str = Field(default="", max_length=200)


@app.post("/assets/{asset_id}/compatibility")
def set_compat(asset_id: str, body: CompatIn) -> dict[str, Any]:
    f = factory()
    try:
        f.bank.set_compatibility(asset_id, body.other_id, body.score, body.reason)
    except KeyError as exc:
        raise _not_found("asset") from exc
    except AssetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"compatibility": f.bank.compatibility_for(asset_id)}


class GenerateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    description: str = Field(min_length=3, max_length=800)
    title: str | None = Field(default=None, max_length=200)
    tags: dict[str, list[str]] = Field(default_factory=dict)
    cast_ids: list[str] = Field(default_factory=list, max_length=6)
    reference_asset_ids: list[str] = Field(default_factory=list, max_length=8)
    page_id: str | None = None
    style: str = Field(default="", max_length=300)


@app.post("/assets/generate", status_code=201)
async def generate_asset(body: GenerateIn) -> dict[str, Any]:
    f = factory()
    if body.kind not in MAKEABLE:
        raise HTTPException(status_code=422, detail=f"{body.kind} assets can't be generated")
    try:
        asset = await run_in_threadpool(
            f.maker.make,
            kind=body.kind,
            description=body.description,
            title=body.title,
            tags=body.tags,
            cast_ids=body.cast_ids,
            reference_asset_ids=body.reference_asset_ids,
            page_id=body.page_id,
            style=body.style,
            status="draft",
        )
    except SpendBlocked as exc:
        raise _blocked(exc) from exc
    except ImageProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return _public(asset)


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    role: str = "preview"
    tags: dict[str, list[str]] = Field(default_factory=dict)
    cast_ids: list[str] = Field(default_factory=list)
    page_id: str | None = None
    can_create: bool = True


@app.post("/assets/resolve")
def resolve_preview(body: ResolveIn) -> dict[str, Any]:
    """What the factory would do for this part right now (no money spent)."""

    f = factory()
    if body.kind not in KINDS:
        raise HTTPException(status_code=422, detail=f"unknown kind {body.kind!r}")
    resolution = f.resolver.resolve(
        Slot(
            role=body.role,
            kind=body.kind,
            tags=body.tags,
            cast_ids=body.cast_ids,
            page_id=body.page_id,
        ),
        can_create=body.can_create,
    )
    return resolution.as_dict()


# ---- Quick Reel (kept as its own tool) -------------------------------------------------


def _mount_quick_reel() -> None:
    try:
        from content_lab_quick_reel.server import app as quick_reel_app
    except Exception:  # noqa: BLE001 - Quick Reel's packages are optional for the factory
        return
    app.mount("/quick-reel", quick_reel_app)


_mount_quick_reel()
