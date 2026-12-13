"""A small local HTTP service for the Quick Reel web app.

No accounts, orgs, pages or database: every call is stateless except the content-addressed
files (soundtracks, exported MP4s) kept on local disk under ``QUICK_REEL_DATA_DIR``
(default ``.quick-reel-data`` in the working directory).

Run: ``uvicorn content_lab_quick_reel.server:app --port 8000``
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from content_lab_creative.generation import (
    BranchGenerationRequest,
    BranchGenerationResult,
    BranchSelection,
    BranchSet,
    ChoiceMoment,
    ComposedReel,
    CreativePageContext,
    HookCandidate,
    HookGenerationRequest,
    HookGenerationResult,
    compose_reel,
    generate_branches,
    generate_hooks,
)
from content_lab_intelligence import LLMClient, build_llm_client
from content_lab_quick_reel.export import export_quick_reel
from content_lab_quick_reel.local_storage import LocalDiskStorage
from content_lab_quick_reel.media import (
    build_quick_reel_soundtrack,
    read_quick_reel_qa,
    read_soundtrack_manifest,
)
from content_lab_shared.settings import Settings

SCOPE = "local"
_ID = re.compile(r"^[0-9a-f]{8,64}$")

app = FastAPI(title="Quick Reel")


@lru_cache(maxsize=1)
def _llm() -> LLMClient | None:
    return build_llm_client()


@lru_cache(maxsize=1)
def _storage() -> LocalDiskStorage:
    return LocalDiskStorage(os.environ.get("QUICK_REEL_DATA_DIR", ".quick-reel-data"))


def _context(niche: str | None = None) -> CreativePageContext:
    return CreativePageContext.from_page(display_name="Quick Reel", niche=niche)


class HookRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str | None = Field(default=None, max_length=200)
    asset_labels: list[str] = Field(default_factory=list, max_length=60)
    count: int = Field(default=3, ge=2, le=5)
    niche: str | None = Field(default=None, max_length=120)


class BranchRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hook: HookCandidate
    topic: str | None = Field(default=None, max_length=200)
    asset_labels: list[str] = Field(default_factory=list, max_length=60)
    duration_seconds: int = Field(default=15, ge=8, le=60)
    moments: list[ChoiceMoment] = Field(default_factory=lambda: list(ChoiceMoment))
    options_per_moment: int = Field(default=3, ge=2, le=3)
    niche: str | None = Field(default=None, max_length=120)


class ComposeRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hook: HookCandidate
    branches: BranchSet
    selection: BranchSelection
    duration_seconds: int | None = Field(default=None, ge=8, le=60)


def _compose(body: ComposeRequestIn) -> ComposedReel:
    try:
        return compose_reel(
            hook=body.hook,
            branches=body.branches,
            selection=body.selection,
            duration_seconds=body.duration_seconds,
            constraints=_context().constraints,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _require_id(value: str) -> None:
    if not _ID.fullmatch(value):
        raise HTTPException(status_code=422, detail="id must be 8-64 lowercase hex characters")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/hooks", response_model=HookGenerationResult)
def hooks(body: HookRequestIn) -> HookGenerationResult:
    return generate_hooks(
        HookGenerationRequest(
            page=_context(body.niche),
            topic=body.topic,
            asset_labels=body.asset_labels,
            count=body.count,
        ),
        client=_llm(),
    )


@app.post("/branches", response_model=BranchGenerationResult)
def branches(body: BranchRequestIn) -> BranchGenerationResult:
    try:
        request = BranchGenerationRequest(
            page=_context(body.niche),
            hook=body.hook,
            topic=body.topic,
            asset_labels=body.asset_labels,
            duration_seconds=body.duration_seconds,
            moments=body.moments,
            options_per_moment=body.options_per_moment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return generate_branches(request, client=_llm())


@app.post("/compose", response_model=ComposedReel)
def compose(body: ComposeRequestIn) -> ComposedReel:
    """Turn one choice per moment into a renderable timeline. No LLM call."""
    return _compose(body)


@app.post("/soundtrack")
async def soundtrack(body: ComposeRequestIn) -> dict[str, Any]:
    """Voice + music bed for the composed reel (cached by content)."""
    manifest = await run_in_threadpool(
        build_quick_reel_soundtrack,
        _compose(body),
        scope=SCOPE,
        settings=Settings(),
        storage=_storage(),
    )
    return {
        "soundtrack_id": manifest["soundtrack_id"],
        "duration_seconds": float(manifest["duration_seconds"]),
        "has_audio": bool(manifest.get("storage_uri")),
        "voiceover": manifest.get("voiceover"),
        "music": manifest.get("music"),
        "expect_voiceover": bool(manifest.get("expect_voiceover")),
    }


@app.get("/soundtracks/{soundtrack_id}/file")
def soundtrack_file(soundtrack_id: str) -> FileResponse:
    _require_id(soundtrack_id)
    manifest = read_soundtrack_manifest(
        scope=SCOPE, soundtrack_id=soundtrack_id, settings=Settings(), storage=_storage()
    )
    if manifest is None or not manifest.get("storage_uri"):
        raise HTTPException(status_code=404, detail="Soundtrack not found")
    return FileResponse(_storage().path_for(str(manifest["storage_uri"])), media_type="audio/wav")


@app.post("/exports")
async def export(body: ComposeRequestIn) -> dict[str, Any]:
    """Build the MP4 with FFmpeg, store it and QA it. Same reel in, same export out."""
    composed = _compose(body)
    report = await run_in_threadpool(
        export_quick_reel,
        composed,
        scope=SCOPE,
        visuals=[],
        settings=Settings(),
        storage=_storage(),
    )
    report["duration_seconds"] = composed.duration_seconds
    return report


@app.get("/exports/{export_id}/file")
def export_file(export_id: str) -> FileResponse:
    _require_id(export_id)
    report = read_quick_reel_qa(
        scope=SCOPE, render_id=export_id, settings=Settings(), storage=_storage()
    )
    if report is None or not report.get("video_storage_uri"):
        raise HTTPException(status_code=404, detail="Export not found")
    return FileResponse(
        _storage().path_for(str(report["video_storage_uri"])),
        media_type="video/mp4",
        filename=f"quick-reel-{export_id[:12]}.mp4",
        content_disposition_type="inline",
    )


__all__ = ["app"]
