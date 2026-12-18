"""The assembly line: template -> plan -> parts (reuse, change or make) -> render -> checks -> package.

Every reel leaves a full record (recipe.json): the plan and where it came from, every part
with the decision taken and the change applied, the parts passed over and why, costs, models
and quality checks.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
import threading
import traceback
import zipfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image

from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.assets.maker import AssetMaker
from content_lab_factory.assets.resolve import AssetResolver, Resolution, Slot
from content_lab_factory.config import FactoryConfig
from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.eyes import EyesStore
from content_lab_factory.pilot.pages import MIX, page_niche
from content_lab_factory.providers import gemini
from content_lab_factory.providers.images import ImageBusy, ImageProviderError
from content_lab_factory.providers.llm import ClaudeWriter
from content_lab_factory.reels import design as art
from content_lab_factory.reels import frame_check, qa
from content_lab_factory.reels import sound as director
from content_lab_factory.reels.clips import ClipSource, search_words, stock_query
from content_lab_factory.reels.framing import frame_cuts
from content_lab_factory.reels.planner import Finding, PlanContext, ReelPlan, plan_reel, police
from content_lab_factory.reels.spec import BeatSpec, TemplateSpec
from content_lab_factory.reels.templates import TemplateStore
from content_lab_factory.render.audio import fit_track
from content_lab_factory.render.captions import Caption, CaptionTrack
from content_lab_factory.render.compose import Layer, compose, open_rgb
from content_lab_factory.render.designed import (
    DesignedRenderError,
    first_frame_jpeg,
    render_designed,
    render_plates,
    scenes_using_media,
)
from content_lab_factory.render.edit import Cut, prepare, render_cut_frame, render_reel
from content_lab_factory.render.motion import (
    animation_effects,
    effects_for,
    first_frame,
    is_animated,
    motion_energy,
    peaks,
)
from content_lab_factory.render.music import beat_seconds
from content_lab_factory.render.text import TextStyle, render_text_layer
from content_lab_factory.sounds import SoundShelf
from content_lab_factory.spend import SpendBlocked

REEL_STATUSES = (
    "queued",
    "planning",
    "rendering",
    "ready",
    "failed",
    "needs_look",
    "approved",
    "killed",
    "posted",
)
MAX_NEW_IMAGES_PER_REEL = 6
# A page's first few places and scenes are a one-time setup cost (the "starter set"),
# not charged to the reel that happens to need them first. After that, every new
# picture must fit inside the reel's own per-reel limit, or the reel reuses or stops.
STARTER_SET = 3
# When a new one can't be made (limit reached, service down), any approved one of these is
# taken, flagged as a weak match, rather than losing the reel.
ANY_MATCH_KINDS = ("background", "scene")


class ReelError(RuntimeError):
    pass


@dataclass
class BeatVisual:
    image: Image.Image
    route: str
    used: list[dict[str, Any]] = field(default_factory=list)  # asset_id, role, decision, transform
    decisions: list[dict[str, Any]] = field(default_factory=list)
    transform: dict[str, Any] = field(default_factory=dict)
    boxes: dict[str, Any] = field(default_factory=dict)
    source_asset: str | None = None  # the single picture asset, when there is one
    cuts: list[dict[str, Any]] = field(default_factory=list)
    clip: Path | None = None  # a real video clip for this beat (image is one of its frames)
    visual_source: str = "still"  # clip | ai_video | moving_still | still

    def shared(self, how: str) -> BeatVisual:
        """The same picture again for a later beat: nothing new is resolved or paid for."""

        return BeatVisual(
            image=self.image,
            route=self.route,
            used=[],
            decisions=[
                {
                    "decision": "reuse",
                    "reason": "same picture as the previous beat"
                    if how == "previous"
                    else "back to the first picture",
                    "asset_id": self.source_asset,
                }
            ],
            transform=dict(self.transform),
            boxes=self.boxes,
            source_asset=self.source_asset,
            clip=self.clip,
            visual_source=self.visual_source,
        )


class ReelLine:
    def __init__(
        self,
        *,
        config: FactoryConfig,
        db: Database,
        bank: AssetBank,
        resolver: AssetResolver,
        maker: AssetMaker,
        writer: ClaudeWriter,
        templates: TemplateStore,
        eyes: EyesStore | None = None,
    ) -> None:
        self.config = config
        self.eyes = eyes
        # Starter-set pictures bought on behalf of each reel (they count toward its job limit).
        self._starter_spend: dict[str, float] = {}
        self.db = db
        self.bank = bank
        self.resolver = resolver
        self.maker = maker
        self.writer = writer
        self.templates = templates
        self.shelf = SoundShelf(bank, resolver, ffmpeg=config.ffmpeg_bin)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reel-line")
        self._lock = threading.Lock()
        self._busy_tries: dict[str, int] = {}

    # ---- queue ---------------------------------------------------------------------------
    def queue(
        self,
        *,
        template_id: str,
        page_id: str | None = None,
        count: int = 1,
        for_date: str | None = None,
        run: bool = True,
        brief: dict[str, Any] | None = None,
    ) -> list[str]:
        """Queue ``count`` reels (at most 50). ``brief`` steers a batch: ``topic`` (str),
        ``themes`` (recurring elements, list of str), ``kind`` ("text" | "animation" |
        "real", informational for now) and optional ``angles`` (one per reel, cycled)."""

        if template_id != MIX:
            self.templates.require(template_id)
        ids = []
        angles = [str(a) for a in (brief or {}).get("angles") or [] if str(a).strip()]
        for n in range(max(1, min(count, 50))):
            reel_id = self.db.next_id("REEL")
            if brief:
                one = {k: v for k, v in brief.items() if k != "angles"}
                if angles:
                    one["angle"] = angles[n % len(angles)]
                self.db.set_setting(f"reel_brief:{reel_id}", one)
            chosen = self._next_in_mix(page_id, seed=reel_id) if template_id == MIX else template_id
            stamp = now_iso()
            self.db.execute(
                "INSERT INTO reels(id, page_id, template_id, status, for_date, created_at, updated_at)"
                " VALUES (?, ?, ?, 'queued', ?, ?, ?)",
                (reel_id, page_id, chosen, for_date or self.today(), stamp, stamp),
            )
            self.db.log_event(reel_id, "queued", {"template_id": chosen, "page_id": page_id})
            ids.append(reel_id)
            if run:
                self._pool.submit(self._run_safely, reel_id)
        return ids

    def page_niche(self, page_id: str | None) -> str | None:
        """The page's kind (see :func:`pilot.pages.page_niche`)."""

        return page_niche(self.db, page_id)

    def mix_templates(self, page_id: str | None) -> list[str]:
        """Active templates that fit the page's kind (cooking, couples...): its own kind first,
        else templates made for any kind of page."""

        rows = self.templates.list(status="active")
        niche = self.page_niche(page_id)
        if niche:
            own = [t for t in rows if (t["spec"] or {}).get("niche") == niche]
            rows = own or [t for t in rows if not (t["spec"] or {}).get("niche")]
        return sorted(t["id"] for t in rows)

    def _next_in_mix(self, page_id: str | None, seed: str = "") -> str:
        """Lean towards templates the eyes have evidence for (about 70% of picks); otherwise
        round-robin through every active template, so a batch still shows the whole range."""

        active = self.mix_templates(page_id)
        if not active:
            raise ReelError("there are no active templates for this kind of page")
        if self.eyes is not None:
            picked = self.eyes.pick_template(active, seed=seed)
            if picked is not None:
                self.db.log_event("network", "mix_pick", {"template_id": picked, "why": "evidence"})
                return picked
        key = f"mix_last:{page_id or 'none'}"
        last = self.db.get_setting(key)
        later = [t for t in active if last is None or t > last]
        chosen = later[0] if later else active[0]
        self.db.set_setting(key, chosen)
        return chosen

    def today(self) -> str:
        return datetime.now(UTC).astimezone(ZoneInfo(self.config.timezone)).date().isoformat()

    def resume_interrupted(self, *, run: bool = True) -> list[str]:
        """Reels left half-made when the app stopped go back in the queue (on start-up)."""

        rows = self.db.all(
            "SELECT id FROM reels WHERE status IN ('queued', 'planning', 'rendering')"
            " ORDER BY created_at, id"
        )
        ids = [r["id"] for r in rows]
        for reel_id in ids:
            self._set(reel_id, status="queued")
            self.db.log_event(reel_id, "resumed")
            if run:
                self._pool.submit(self._run_safely, reel_id)
        return ids

    # Minutes to wait before each new try of a reel Gemini was too busy for. The last
    # wait repeats, so a long outage costs a free try every 15 minutes, not every minute.
    BUSY_REQUEUE_MIN = (1, 2, 5, 10, 15)

    def _retry_later(self, reel_id: str) -> None:
        # Leave the single assembly worker free for the rest of the batch.
        # On restart resume_interrupted picks up the persisted queued row.
        tries = self._busy_tries.get(reel_id, 0)
        self._busy_tries[reel_id] = tries + 1
        minutes = self.BUSY_REQUEUE_MIN[min(tries, len(self.BUSY_REQUEUE_MIN) - 1)]
        timer = threading.Timer(
            minutes * 60, self._pool.submit, args=(self._retry_if_waiting, reel_id)
        )
        timer.daemon = True
        timer.start()

    def _retry_if_waiting(self, reel_id: str) -> None:
        row = self.get(reel_id)
        if row and row["status"] == "queued" and row["error"] == gemini.RETRY_MESSAGE:
            self._run_safely(reel_id)

    def _run_safely(self, reel_id: str) -> None:
        token = gemini.retry_notice.set(lambda message: self._set(reel_id, error=message))
        requeued = False
        try:
            self.make(reel_id)
        except ImageBusy:
            requeued = True
            self._set(
                reel_id, status="queued", error=gemini.RETRY_MESSAGE, cost_gbp=self._spent(reel_id)
            )
            self.db.log_event(reel_id, "queued", {"reason": gemini.RETRY_MESSAGE})
            self._retry_later(reel_id)
        except SpendBlocked as exc:
            self._set(reel_id, status="failed", error=str(exc), cost_gbp=self._spent(reel_id))
            self.db.log_event(reel_id, "failed", {"error": str(exc), "reason": exc.reason})
        except ReelError as exc:
            self._set(reel_id, status="failed", error=str(exc), cost_gbp=self._spent(reel_id))
            self.db.log_event(reel_id, "failed", {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - recorded on the reel, never lost
            self._set(
                reel_id,
                status="failed",
                error=f"{type(exc).__name__}: {exc}",
                cost_gbp=self._spent(reel_id),
            )
            self.db.log_event(
                reel_id, "failed", {"error": str(exc), "trace": traceback.format_exc()[-1500:]}
            )
        finally:
            gemini.retry_notice.reset(token)
            if not requeued:
                self._busy_tries.pop(reel_id, None)

    def wait_idle(self) -> None:
        self._pool.submit(lambda: None).result()

    # ---- one reel ------------------------------------------------------------------------
    def make(self, reel_id: str) -> dict[str, Any]:
        reel = self.require(reel_id)
        template_row = self.templates.require(reel["template_id"])
        template = TemplateSpec.model_validate(template_row["spec"])
        page = (
            self.db.one("SELECT * FROM pages WHERE id = ?", (reel["page_id"],))
            if reel["page_id"]
            else None
        )
        if page and page["status"] == "paused":
            raise ReelError(f"{page['handle']} is paused")
        # The old couples test page made its reels in its real page's world (couple, pictures).
        world = self.db.get_setting(f"dev_world:{page['id']}") if page else None
        if world:
            page = self.db.one("SELECT * FROM pages WHERE id = ?", (world,)) or page

        self._set(reel_id, status="planning", error=None)
        ctx = self._context(template, page, reel_id)
        if reel["error"] == gemini.RETRY_MESSAGE and reel["plan"]:
            # A picture retry should not buy a second script.
            saved = dict(reel["plan"])
            source = saved.pop("source")
            plan = ReelPlan.model_validate(saved)
        else:
            plan, source = plan_reel(template, ctx, writer=self.writer, subject=reel_id)
        plan, findings = police(plan, template, ctx)
        self._set(reel_id, plan=plan.model_dump() | {"source": source})
        if any(f.severity == "blocker" for f in findings):
            self._set(
                reel_id,
                status="failed",
                qa={"findings": [f.as_dict() for f in findings]},
                error="the plan broke a rule (see checks)",
                cost_gbp=self._spent(reel_id),
            )
            self.db.log_event(
                reel_id, "plan_rejected", {"findings": [f.as_dict() for f in findings]}
            )
            return self.require(reel_id)

        self._set(reel_id, status="rendering")
        folder = self.config.files_dir / "reels" / reel_id
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        new_images = [0]
        visuals: list[BeatVisual] = []
        chosen: list[str] = []
        from content_lab_factory.studio.formats import template_kind

        music_style = director.choose_style(template, plan.music_mood, reel_id)
        beat = beat_seconds(music_style)
        kind = ctx.brief.get("kind") or template_kind(self.db, template_row)
        stock = kind == "real" and bool(self._clips().stock_sources())
        _, beat_counts = self._timing(plan, template, beat)
        for planned, spec, count in zip(plan.beats, template.beats, beat_counts, strict=True):
            if not stock and spec.shot.picture != "new" and visuals:
                same = visuals[-1] if spec.shot.picture == "previous" else visuals[0]
                visuals.append(same.shared(spec.shot.picture))
                continue
            visual = self._visual(
                planned,
                spec,
                template,
                ctx,
                page,
                reel_id,
                chosen,
                new_images,
                stock_seconds=count * beat if stock else 0,
            )
            if not stock and visual.clip is None and visual.source_asset:
                self._animate(visual, planned, template, page, reel_id)
            visuals.append(visual)
            chosen += [u["asset_id"] for u in visual.used]

        hook_asset = self._hook_asset(plan, page, reel_id)
        with tempfile.TemporaryDirectory(prefix="reel-") as tmp:
            work = Path(tmp)
            heard = self._hear(plan, visuals, reel_id, work)
            for visual, (words, _how) in zip(visuals, heard, strict=True):
                if visual.clip is None:
                    moving = effects_for(words) or is_animated(template)
                    visual.visual_source = "moving_still" if moving else "still"
            cuts, captions, cut_records = self._edit(
                plan,
                template,
                visuals,
                beat=beat,
                reel_id=reel_id,
                work=work,
                heard=[w for w, _h in heard],
            )
            total = sum(c.duration for c in cuts)
            sound, music_record = self._soundtrack(
                plan,
                template,
                page,
                reel_id,
                work,
                chosen,
                total=total,
                style=music_style,
                beat=beat,
                visuals=visuals,
                cuts=cuts,
                captions=captions,
                cut_records=cut_records,
                heard=heard,
            )
            video = folder / "reel.mp4"
            recent = [
                (row["qa"] or {}).get("frames", {}).get("signature", [])
                for row in self.db.all(
                    "SELECT qa FROM reels WHERE page_id IS ? AND id != ? "
                    "AND status IN ('ready','posted','approved') ORDER BY created_at DESC LIMIT 4",
                    (reel["page_id"], reel_id),
                )
            ]
            attempts = []
            original_cuts = cuts
            media_findings: list[Finding] = []
            for attempt in range(2):
                candidate = work / "redo.mp4" if attempt else video
                try:
                    track = CaptionTrack(captions)
                    # Designed first; a redo designs again from the fixed cuts and captions.
                    design_record = self._designed(
                        plan,
                        template,
                        page,
                        reel_id,
                        ctx,
                        visuals,
                        cuts,
                        cut_records,
                        folder,
                        candidate,
                        sound,
                    )
                    if not design_record.get("rendered"):
                        render_reel(
                            cuts,
                            track,
                            candidate,
                            audio=sound,
                            overlays=template.edit.overlays,
                            grain=template.grain,
                            ffmpeg=self.config.ffmpeg_bin,
                        )
                    if attempt:
                        shutil.copyfile(candidate, video)
                except Exception:
                    if not attempt:
                        raise
                    cuts = original_cuts
                    failure = Finding("redo", "blocker", "Could not render the automatic redo")
                    media_findings.append(failure)
                    attempts.append([failure.as_dict()])
                    break
                if attempt:
                    for record, cut in zip(
                        (c for group in cut_records for c in group), cuts, strict=True
                    ):
                        record.update(transition=cut.transition, box=list(cut.box))
                        if cut.video is None:
                            record.pop("clip_start", None)
                media_findings, media_info = qa.check_media(
                    video, template, ffmpeg=self.config.ffmpeg_bin, ffprobe=self.config.ffprobe_bin
                )
                checks, frame_report = frame_check.inspect(
                    video,
                    work / f"frames-{attempt}",
                    total,
                    track,
                    plan,
                    recent,
                    self.writer,
                    reel_id,
                    self.config.ffmpeg_bin,
                    budget=self.maker.spend.reel_left_gbp(reel_id)
                    - self._starter_spend.get(reel_id, 0),
                )
                media_findings.extend(checks)
                problems = [f for f in media_findings if f.severity == "blocker"]
                attempts.append([f.as_dict() for f in problems])
                if not problems or attempt:
                    break
                cuts, captions = frame_check.redo(cuts, captions, plan, problems)
                self.db.log_event(reel_id, "auto_redo", {"problems": attempts[0]})
            if not (
                design_record.get("rendered")
                and first_frame_jpeg(video, folder / "cover.jpg", ffmpeg=self.config.ffmpeg_bin)
            ):
                self._cover(cuts[0], plan.cover_text, template, folder / "cover.jpg")
        for visual, records in zip(visuals, cut_records, strict=True):
            visual.cuts = records
            if visual.clip and not any("clip_start" in r for r in records):
                visual.clip = None
                visual.visual_source = "still"

        placeholders = sorted(
            {
                u["asset_id"]
                for v in visuals
                for u in v.used
                if "placeholder" in (self.bank.require(u["asset_id"]).get("flags") or [])
            }
        )
        weak = [
            planned.role
            for planned, v in zip(plan.beats, visuals, strict=True)
            if any("weak_match" in (d.get("flags") or []) for d in v.decisions)
        ]
        (folder / "captions.txt").write_text(_captions_text(plan, template), encoding="utf-8")
        recipe = self._recipe(
            reel, template_row, template, plan, source, visuals, hook_asset, music_record
        )
        recipe["design"] = design_record
        (folder / "recipe.json").write_text(
            json.dumps(recipe, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        findings += media_findings + qa.check_package(
            folder, plan, placeholders=placeholders, weak_matches=weak
        )
        blockers = [f for f in findings if f.severity == "blocker"]
        report = {
            "findings": [f.as_dict() for f in findings],
            "media": media_info,
            "frames": {**frame_report, "attempts": attempts},
            "postable": not blockers and not placeholders,
        }
        recipe["qa"] = report
        recipe["cost_gbp"] = round(self._cost(reel_id), 4)
        (folder / "recipe.json").write_text(
            json.dumps(recipe, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        self._zip(folder, reel_id)

        for visual, planned in zip(visuals, plan.beats, strict=True):
            for use in visual.used:
                self.bank.record_usage(
                    asset_id=use["asset_id"],
                    reel_id=reel_id,
                    page_id=reel["page_id"],
                    role=f"{planned.role} {use['role']}",
                    decision=use["decision"],
                    transform=use.get("transform"),
                )
        if hook_asset:
            self.bank.record_usage(
                asset_id=hook_asset["asset_id"],
                reel_id=reel_id,
                page_id=reel["page_id"],
                role="hook",
                decision=hook_asset["decision"],
            )
        for used in music_record.get("sounds", []):
            if used.get("asset_id"):
                self.bank.record_usage(
                    asset_id=used["asset_id"],
                    reel_id=reel_id,
                    page_id=reel["page_id"],
                    role=f"sound: {used['word']}",
                    decision="create" if used.get("decision") == "create" else "reuse",
                )
        if music_record.get("asset_id"):
            self.bank.record_usage(
                asset_id=music_record["asset_id"],
                reel_id=reel_id,
                page_id=reel["page_id"],
                role="music",
                decision="reuse",
                transform={"trim": music_record.get("section")},
            )
        status = "needs_look" if problems else "failed" if blockers else "ready"
        self._set(
            reel_id,
            status=status,
            recipe={k: v for k, v in recipe.items() if k != "qa"},
            qa=report,
            package_dir=str(folder.relative_to(self.config.files_dir)),
            cost_gbp=recipe["cost_gbp"],
            error="; ".join(f.message for f in blockers) or None,
        )
        self.db.log_event(
            reel_id,
            "made",
            {"status": status, "cost_gbp": recipe["cost_gbp"]},
        )
        return self.require(reel_id)

    # ---- parts -------------------------------------------------------------------------
    def _context(
        self, template: TemplateSpec, page: dict[str, Any] | None, reel_id: str
    ) -> PlanContext:
        cast: dict[str, dict[str, Any]] = {}
        if page:
            for row in self.db.all(
                "SELECT * FROM characters WHERE page_id = ? AND status = 'approved'", (page["id"],)
            ):
                role = str((row.get("profile") or {}).get("role_in_template") or "").lower()
                for cast_role in template.cast:
                    if (
                        cast_role.role.lower() in (role, row["name"].lower())
                        and cast_role.role not in cast
                    ):
                        cast[cast_role.role] = row
        settings: dict[str, int] = {}
        for kind in ("scene", "background"):
            for asset in self.bank.list(
                kind=kind, status="approved", page_id=page["id"] if page else None
            ):
                for value in asset["tags"].get("setting", []):
                    settings[value] = settings.get(value, 0) + 1
        own = (self.get(reel_id) or {}).get("page_id")
        # A queued retry already has a script. Keep its hook reserved.
        recent = self.db.all(
            "SELECT plan FROM reels WHERE (page_id IS ? OR page_id IS ?) AND id != ?"
            " AND plan != '{}' ORDER BY created_at DESC LIMIT 40",
            (page["id"] if page else None, own, reel_id),
        )
        bank_hooks = [
            a["attrs"].get("text", "")
            for a in self.bank.list(
                kind="hook", status="approved", page_id=page["id"] if page else None
            )
        ]
        return PlanContext(
            page=page,
            cast=cast,
            known_settings=sorted(settings, key=lambda s: -settings[s]),
            recent_hooks=[
                r["plan"].get("hook", "")
                for r in recent
                if isinstance(r["plan"], dict) and r["plan"].get("hook")
            ],
            bank_hooks=[h for h in bank_hooks if h],
            feed_hooks=self._feed_hooks(template, reel_id),
            brief=dict(self.db.get_setting(f"reel_brief:{reel_id}") or {}),
            seed=reel_id,
        )

    def _feed_hooks(self, template: TemplateSpec, reel_id: str) -> list[str]:
        if self.eyes is None:
            return []
        reel = self.get(reel_id) or {}
        template_id = reel.get("template_id") or ""
        try:
            return self.eyes.hooks_for(
                template_id,
                niche=template.niche,
                kin=set(self.mix_templates(reel.get("page_id"))) if template.niche else None,
            )
        except Exception:  # noqa: BLE001 - the eyes only advise; never stop a reel
            return []

    def _can_create(self, new_images: list[int], reel_id: str, slot: Slot | None = None) -> bool:
        if new_images[0] >= MAX_NEW_IMAGES_PER_REEL:
            return False
        if self.maker.is_placeholder:
            return True
        return self._paid_by(reel_id, slot) is not None

    def _starter(self, slot: Slot | None) -> bool:
        if slot is None or slot.kind not in ("background", "scene"):
            return False
        have = self.bank.list(kind=slot.kind, page_id=slot.page_id, limit=STARTER_SET)
        return len(have) < STARTER_SET

    def _paid_by(self, reel_id: str, slot: Slot | None) -> str | None:
        """Who pays for a new picture: the reel, the page's one-time starter set, or
        nobody (it can't be made)."""

        spend = self.maker.spend
        estimate = self.maker.estimate_gbp(1)
        if spend.would_allow(estimate, subject=reel_id):
            return reel_id
        # The starter set may pay for a picture the reel can't, but the job as a whole still
        # stays inside the per-reel limit (the reel's own spend + starters bought for it).
        starters = self._starter_spend.get(reel_id, 0.0)
        within_job = spend.spent_on(reel_id) + starters + estimate <= spend.reel_cap_gbp + 1e-9
        if self._starter(slot) and within_job and spend.would_allow(estimate):
            return f"SETUP:{(slot.page_id if slot else None) or 'shared'}"
        return None

    def _why_no_new_pictures(self, reel_id: str) -> str:
        spend = self.maker.spend
        if spend.paused:
            return "everything is paused, so no new pictures can be made"
        if self.maker.is_placeholder:
            return ""
        estimate = self.maker.estimate_gbp(1)
        if not spend.would_allow(estimate):
            return "the monthly cap is reached, so no new pictures can be made"
        if not spend.would_allow(estimate, subject=reel_id):
            limit = spend.reel_cap_gbp * 100
            return (
                f"a new picture would take this reel over its {limit:.0f}p limit and nothing in"
                " the bank fits, so it stopped rather than overspend"
            )
        return ""

    def _resolve_or_make(
        self,
        slot: Slot,
        *,
        chosen: list[str],
        reel_id: str,
        new_images: list[int],
        style: str,
        references: list[str] | None = None,
    ) -> Resolution:
        res = self.resolver.resolve(
            slot,
            chosen=chosen,
            can_create=self._can_create(new_images, reel_id, slot),
            seed=reel_id,
            any_match=slot.kind in ANY_MATCH_KINDS,
        )
        if res.decision != "create":
            return res
        payer = reel_id if self.maker.is_placeholder else self._paid_by(reel_id, slot)
        try:
            asset = self.maker.make(
                kind=slot.kind,
                description=slot.description,
                tags=slot.tags,
                cast_ids=list(slot.cast_ids),
                reference_asset_ids=references or [],
                page_id=slot.page_id,
                style=style,
                status="approved",
                extra_flags=["unreviewed"],
                purpose="make_asset",
                subject=payer or reel_id,
            )
        except (SpendBlocked, ImageProviderError) as exc:
            fallback = self.resolver.resolve(
                slot,
                chosen=chosen,
                can_create=False,
                seed=reel_id,
                any_match=slot.kind in ANY_MATCH_KINDS,
            )
            if isinstance(exc, ImageBusy) and not fallback.asset_id:
                fallback.flags.append("gemini_busy")
            fallback.reason = f"could not make a new one ({exc}); {fallback.reason}"
            return fallback
        new_images[0] += 1
        if payer and payer.startswith("SETUP:"):
            self._starter_spend[reel_id] = self._starter_spend.get(
                reel_id, 0.0
            ) + self.maker.estimate_gbp(1)
        res.asset_id = asset["id"]
        res.reason = f"made {asset['id']} and saved it to the bank for reuse" + (
            " (part of the page's one-time starter set, not charged to this reel)"
            if payer and payer.startswith("SETUP:")
            else ""
        )
        return res

    def _visual(
        self,
        planned: Any,
        spec: BeatSpec,
        template: TemplateSpec,
        ctx: PlanContext,
        page: dict[str, Any] | None,
        reel_id: str,
        chosen: list[str],
        new_images: list[int],
        *,
        stock_seconds: float = 0,
    ) -> BeatVisual:
        page_id = page["id"] if page else None
        shot = planned.shot
        cast_ids = [ctx.cast[r]["id"] for r in shot.cast_roles if r in ctx.cast]
        tags = {"setting": shot.setting_tags, "mood": shot.mood_tags}
        if template.faceless:
            tags["shot"] = ["faceless"]
            if getattr(shot, "dish", ""):
                tags["dish"] = [shot.dish.strip().lower()]
        style = ", ".join(
            filter(
                None,
                [template.visual_style, ((page or {}).get("dna") or {}).get("visual_style", "")],
            )
        )
        cast_words = ", ".join(
            f"{r} ({ctx.cast[r]['name']})" if r in ctx.cast else r for r in shot.cast_roles
        )
        description = f"{shot.setting}. {shot.action}" + (
            f" People: {cast_words}." if cast_words else ""
        )
        decisions: list[dict[str, Any]] = []
        used: list[dict[str, Any]] = []
        route = spec.shot.route
        avoid = [*chosen]
        # Video first: a real clip beats any still, and a bank or stock clip costs nothing.
        if stock_seconds or route == "scene_still" or template.faceless:
            clip = self._clip_visual(
                planned,
                template,
                tags,
                description,
                page_id,
                reel_id,
                avoid,
                stock_seconds=stock_seconds,
            )
            if clip is not None:
                return clip

        scene_busy = False
        if route == "scene_still":
            scene_slot = Slot(
                role="scene",
                kind="scene",
                tags=tags,
                cast_ids=cast_ids,
                description=description,
                page_id=page_id,
                avoid_ids=avoid,
            )
            res = self.resolver.resolve(
                scene_slot,
                chosen=chosen,
                can_create=self._can_create(new_images, reel_id, scene_slot),
                seed=reel_id,
                any_match=True,
            )
            if res.decision == "create":
                # The place only guides the scene picture. Past the page's starter set a new
                # one isn't bought for that: it would eat half the reel's limit.
                place = Slot(
                    role="place",
                    kind="background",
                    tags={"setting": shot.setting_tags},
                    description=shot.setting,
                    page_id=page_id,
                    avoid_ids=avoid,
                )
                # The place is only a reference that keeps the cast's world steady. A scene
                # with nobody in it (a castless cartoon) skips it: no buy, no reference.
                buy_place = self.maker.is_placeholder or self._starter(place)
                if not cast_ids:
                    bg = Resolution(place, "none", None, reason="no cast: no place reference")
                elif buy_place:
                    bg = self._resolve_or_make(
                        place,
                        chosen=chosen,
                        reel_id=reel_id,
                        new_images=new_images,
                        style=style,
                    )
                else:
                    bg = self.resolver.resolve(place, chosen=chosen, seed=reel_id)
                if bg.asset_id and not self.maker.is_placeholder:
                    flags = self.bank.require(bg.asset_id).get("flags") or []
                    if "placeholder" in flags:  # its label would be drawn into the real picture
                        bg.asset_id = None
                refs = [bg.asset_id] if bg.asset_id else []
                if bg.asset_id:
                    decisions.append(bg.as_dict())
                res = self._resolve_or_make(
                    scene_slot,
                    chosen=chosen,
                    reel_id=reel_id,
                    new_images=new_images,
                    style=style,
                    references=refs,
                )
                if bg.asset_id and res.asset_id:
                    used.append(
                        {
                            "asset_id": bg.asset_id,
                            "role": "scene source",
                            "decision": bg.decision,
                            "transform": {},
                            "reference_only": True,
                        }
                    )
            decisions.append(res.as_dict())
            if res.asset_id:
                used.append(
                    {
                        "asset_id": res.asset_id,
                        "role": "scene",
                        "decision": res.decision,
                        "transform": res.transform,
                    }
                )
                image = open_rgb(self._path(res.asset_id))
                return BeatVisual(
                    image,
                    route,
                    [u for u in used if not u.get("reference_only")],
                    decisions,
                    self._transform(template, res.transform),
                    source_asset=res.asset_id,
                )
            scene_busy = "gemini_busy" in res.flags
            route = "composite" if cast_ids else "background_only"

        bg = self._resolve_or_make(
            Slot(
                role="place",
                kind="background",
                tags=tags,
                # A food picture is about what's happening to the food, not just the room.
                description=description if template.faceless else shot.setting,
                page_id=page_id,
                avoid_ids=avoid,
            ),
            chosen=chosen,
            reel_id=reel_id,
            new_images=new_images,
            style=style,
        )
        decisions.append(bg.as_dict())
        if not bg.asset_id:
            if scene_busy or "gemini_busy" in bg.flags:
                raise ImageBusy(gemini.RETRY_MESSAGE)
            why = self._why_no_new_pictures(reel_id) or bg.reason
            raise ReelError(f"no place available for the {planned.role} beat: {why}")
        used.append(
            {
                "asset_id": bg.asset_id,
                "role": "place",
                "decision": bg.decision,
                "transform": bg.transform,
            }
        )
        layers: list[Layer] = []
        if route == "composite":
            names = {row["id"]: row["name"] for row in ctx.cast.values()}
            xs = {1: [0.5], 2: [0.36, 0.64], 3: [0.25, 0.5, 0.75]}.get(
                len(cast_ids), [0.5] * len(cast_ids)
            )
            for cid, x in zip(cast_ids, xs, strict=False):
                ch = self._resolve_or_make(
                    Slot(
                        role=f"cast {cid}",
                        kind="character",
                        cast_ids=[cid],
                        description=f"{names.get(cid, cid)}, full body. {shot.action}",
                        page_id=page_id,
                        avoid_ids=avoid,
                    ),
                    chosen=chosen,
                    reel_id=reel_id,
                    new_images=new_images,
                    style=style,
                )
                decisions.append(ch.as_dict())
                if ch.asset_id:
                    used.append(
                        {
                            "asset_id": ch.asset_id,
                            "role": f"character {cid}",
                            "decision": ch.decision,
                            "transform": ch.transform,
                        }
                    )
                    layers.append(
                        Layer(
                            ch.asset_id,
                            self._path(ch.asset_id),
                            x=x,
                            mirror=bool(ch.transform.get("mirror")),
                            height=0.62 * float(ch.transform.get("scale") or 1.0),
                            shadow=str(ch.transform.get("shadow") or "soft"),
                        )
                    )
        composite = compose(self._path(bg.asset_id), layers)
        return BeatVisual(
            composite.image,
            route,
            used,
            decisions,
            self._transform(template, bg.transform),
            composite.record(),
            source_asset=None if layers else bg.asset_id,
        )

    def _transform(self, template: TemplateSpec, chosen: dict[str, Any]) -> dict[str, Any]:
        out = {"grade": template.grade or None, "grain": template.grain or None}
        out.update(
            {
                k: v
                for k, v in chosen.items()
                if k in ("mirror", "grade", "grain", "crop_zoom", "reframe")
            }
        )
        return {k: v for k, v in out.items() if v}

    def _path(self, asset_id: str) -> Path:
        path = self.bank.file_path(asset_id)
        if path is None:
            raise ReelError(f"{asset_id} has no file")
        return path

    def _hook_asset(
        self, plan: ReelPlan, page: dict[str, Any] | None, reel_id: str
    ) -> dict[str, Any] | None:
        text = " ".join(plan.hook.split())
        if not text:
            return None
        for asset in self.bank.list(kind="hook", page_id=page["id"] if page else None, limit=1000):
            if " ".join(str(asset["attrs"].get("text", "")).split()).lower() == text.lower():
                return {"asset_id": asset["id"], "decision": "reuse"}
        asset = self.bank.create(
            kind="hook",
            title=text[:80],
            text=text,
            page_id=page["id"] if page else None,
            tags={"niche": ((page or {}).get("dna") or {}).get("niche_tags", [])},
            provenance={
                "provider": "plan",
                "reel_id": reel_id,
                "source": plan.model_dump().get("concept"),
            },
            rights={"source": "generated", "licence": "own"},
        )
        return {"asset_id": asset["id"], "decision": "create"}

    def _clips(self) -> ClipSource:
        return ClipSource(
            bank=self.bank,
            resolver=self.resolver,
            writer=self.writer,
            spend=self.maker.spend,
            db=self.db,
            env=self.config.env,
            ffmpeg=self.config.ffmpeg_bin,
        )

    def _clip_visual(
        self,
        planned: Any,
        template: TemplateSpec,
        tags: dict[str, list[str]],
        description: str,
        page_id: str | None,
        reel_id: str,
        chosen: list[str],
        *,
        stock_seconds: float = 0,
    ) -> BeatVisual | None:
        """A real video clip for the beat, when the bank or stock footage has one."""

        shot = planned.shot
        clips = self._clips()
        slot = Slot(
            role="clip",
            kind="clip",
            tags=tags,
            description=description,
            page_id=page_id,
            avoid_ids=chosen,
        )
        if stock_seconds:
            caption = " ".join(c.text for c in planned.cuts if c.text) or planned.text
            choice = clips.from_stock(
                query=stock_query(caption, shot.action, shot.dish) or search_words(shot.setting),
                description=f"On screen: {caption}\nShot: {description}",
                tags=tags,
                page_id=page_id,
                reel_id=reel_id,
                seconds=stock_seconds,
                chosen=chosen,
            )
        else:
            choice = clips.from_bank(slot, chosen=chosen, seed=reel_id)
        if not stock_seconds and choice is None and template.faceless:
            query = search_words(getattr(shot, "dish", ""), shot.action)
            choice = clips.from_stock(
                query=query,
                description=description,
                tags={k: list(v) for k, v in tags.items()},
                page_id=page_id,
                reel_id=reel_id,
            )
        if choice is None:
            return None
        try:
            image = first_frame(choice.path, ffmpeg=self.config.ffmpeg_bin)
        except Exception:  # noqa: BLE001 - an unreadable clip: use a picture instead
            return None
        return BeatVisual(
            image,
            "clip",
            [
                {
                    "asset_id": choice.asset_id,
                    "role": "clip",
                    "decision": choice.decision.get("decision", "reuse"),
                    "transform": {},
                }
            ],
            [choice.decision],
            self._transform(template, {}),
            source_asset=choice.asset_id,
            clip=choice.path,
            visual_source=choice.source,
        )

    def _animate(
        self,
        visual: BeatVisual,
        planned: Any,
        template: TemplateSpec,
        page: dict[str, Any] | None,
        reel_id: str,
    ) -> None:
        """Turn the beat's picture into AI video, only when switched on and affordable."""

        clips = self._clips()
        if not clips.ai_video_on or not visual.source_asset:
            return
        picture = self.bank.file_path(visual.source_asset)
        if picture is None:
            return
        asset = self.bank.require(visual.source_asset)
        choice = clips.from_still(
            picture=picture,
            prompt=f"{planned.shot.action}. Natural, gentle movement, handheld phone video.",
            tags=dict(asset.get("tags") or {}),
            page_id=page["id"] if page else None,
            reel_id=reel_id,
        )
        if choice is None:
            return
        visual.clip = choice.path
        visual.visual_source = "ai_video"
        visual.decisions.append(choice.decision)
        visual.used.append(
            {"asset_id": choice.asset_id, "role": "ai video", "decision": "create", "transform": {}}
        )

    def _hear(
        self, plan: ReelPlan, visuals: list[BeatVisual], reel_id: str, work: Path
    ) -> list[tuple[list[str], str]]:
        return director.hear(
            [
                {
                    "asset_id": visual.source_asset,
                    "image": visual.image,
                    "planned": planned.shot.sounds,
                    "text": " ".join(
                        [planned.shot.action, planned.shot.dish, planned.shot.setting]
                        + [c.focus for c in planned.cuts]
                    ),
                }
                for planned, visual in zip(plan.beats, visuals, strict=True)
            ],
            writer=self.writer,
            bank=self.bank,
            reel_id=reel_id,
            work=work,
        )

    def _soundtrack(
        self,
        plan: ReelPlan,
        template: TemplateSpec,
        page: dict[str, Any] | None,
        reel_id: str,
        work: Path,
        chosen: list[str],
        *,
        total: float,
        style: str,
        beat: float,
        visuals: list[BeatVisual],
        cuts: list[Cut],
        captions: list[Caption],
        cut_records: list[list[dict[str, Any]]],
        heard: list[tuple[list[str], str]],
    ) -> tuple[Path | None, dict[str, Any]]:
        """Hear each scene, decide music or real sound, and mix (see :mod:`reels.sound`)."""

        if template.sound.mode == "none":
            return None, {"mode": "none"}
        # Where each beat sits on the timeline.
        spans: list[tuple[float, float]] = []
        starts: list[float] = []
        t = 0.0
        for records in cut_records:
            n = max(len(records), 1)
            beat_cuts = cuts[len(starts) : len(starts) + n]
            starts += [t + sum(c.duration for c in beat_cuts[:k]) for k in range(len(beat_cuts))]
            length = sum(c.duration for c in beat_cuts)
            spans.append((t, t + length))
            t += length
        beat_peaks: list[list[float]] = []
        for (b0, b1), visual, records in zip(spans, visuals, cut_records, strict=True):
            if visual.clip is None:
                beat_peaks.append([])
                continue
            start = float(records[0].get("clip_start", 0.0)) if records else 0.0
            energy = motion_energy(
                visual.clip, duration=start + (b1 - b0), ffmpeg=self.config.ffmpeg_bin
            )
            energy = energy[int(start * 30) :]
            beat_peaks.append([b0 + p for p in peaks(energy) if b0 + p < b1])
        music_path, music = self._music(plan, template, page, reel_id, work, chosen, total)
        design = director.design(
            template=template,
            plan_mood=plan.music_mood,
            heard=[words for words, _how in heard],
            beat_spans=spans,
            beat_roles=[p.role for p in plan.beats],
            cuts=cuts,
            cut_starts=starts,
            captions=captions,
            style=style,
            beat=beat,
            reel_id=reel_id,
            music_available=music_path is not None,
            beat_peaks=beat_peaks,
        )
        if design.mode not in ("music", "music_and_sounds"):
            music_path, music = None, {}
        page_id = page["id"] if page else None
        out, used = director.mix(
            design,
            total=total,
            shelf=self.shelf,
            music=music_path,
            out=work / "sound.wav",
            page_id=page_id,
            reel_id=reel_id,
            niche=template.niche,
            ffmpeg=self.config.ffmpeg_bin,
        )
        record = director.describe(design, used, [how for _w, how in heard])
        return out, {**music, **record, "sounds": used, "note": template.sound.note}

    def _music(
        self,
        plan: ReelPlan,
        template: TemplateSpec,
        page: dict[str, Any] | None,
        reel_id: str,
        work: Path,
        chosen: list[str],
        total: float,
    ) -> tuple[Path | None, dict[str, Any]]:
        """A music track from the bank when one fits, else none. Computer-made music is never
        used: it was judged not good enough (2026-12-15)."""

        mood = plan.music_mood or template.sound.mood
        res = self.resolver.resolve(
            Slot(
                role="music",
                kind="music",
                tags={"mood": mood.split()[:3]},
                page_id=page["id"] if page else None,
            ),
            chosen=chosen,
            can_create=False,
            seed=reel_id,
        )
        if not res.asset_id or "weak_match" in res.flags:
            return None, {}
        asset = self.bank.require(res.asset_id)
        path = self._path(res.asset_id)
        section = str(res.transform.get("trim") or "start")
        out = fit_track(
            path,
            total,
            work / "music.wav",
            section=section,
            track_length=asset["attrs"].get("duration"),
            ffmpeg=self.config.ffmpeg_bin,
        )
        return out, {"asset_id": res.asset_id, "section": section, "decision": res.as_dict()}

    # ---- the edit ------------------------------------------------------------------------
    @staticmethod
    def _timing(plan: ReelPlan, template: TemplateSpec, beat: float) -> tuple[list[int], list[int]]:
        """Use the same reading time and cut boundaries for stock selection and playback."""
        # 1. Durations: every cut is a whole number of beats, at least one.
        counts = [max(len(p.cuts), 1) for p in plan.beats]
        # Never shorter than the words on screen take to read (about 4 words a second).
        floors = [
            max(n, math.ceil((len(p.text.split()) / 4.0 + 0.3) / beat))
            for p, n in zip(plan.beats, counts, strict=True)
        ]
        lo, hi = template.min_seconds / beat, template.max_seconds / beat
        # The template's longest length wins over reading time.
        while sum(floors) > hi and any(f > n for f, n in zip(floors, counts, strict=True)):
            i = max(range(len(floors)), key=lambda k: floors[k] - counts[k])
            floors[i] -= 1
        beats_per = [
            max(f, round(p.seconds / beat)) for p, f in zip(plan.beats, floors, strict=True)
        ]
        total_beats = sum(beats_per)
        while total_beats < lo:
            beats_per[-1] += 1
            total_beats += 1
        while total_beats > hi and max(b - f for b, f in zip(beats_per, floors, strict=True)) > 0:
            i = max(range(len(beats_per)), key=lambda k: beats_per[k] - floors[k])
            beats_per[i] -= 1
            total_beats -= 1
        return counts, beats_per

    def _edit(
        self,
        plan: ReelPlan,
        template: TemplateSpec,
        visuals: list[BeatVisual],
        *,
        beat: float,
        reel_id: str,
        work: Path,
        heard: list[list[str]] | None = None,
    ) -> tuple[list[Cut], list[Caption], list[list[dict[str, Any]]]]:
        """Beats -> cuts on the music's beat grid, each framed and moved; text -> captions."""

        counts, beats_per = self._timing(plan, template, beat)
        # 2. Framings: one look per picture for all its cuts (remembered on the asset).
        wanted: dict[int, list[tuple[str, str]]] = {}
        for planned, visual in zip(plan.beats, visuals, strict=True):
            for c in planned.cuts:
                wanted.setdefault(id(visual.image), []).append((c.framing, c.focus))
        boxes_for: dict[int, list[tuple[float, float, float, float]]] = {}
        sources: dict[int, str] = {}
        for visual in visuals:
            key = id(visual.image)
            if key in boxes_for:
                continue
            pairs = list(dict.fromkeys(wanted.get(key, [])))
            if visual.clip is not None:
                # Video is already framed by whoever filmed it: keep the whole shot.
                boxes_for[key] = [(0.0, 0.0, 1.0, 1.0)] * len(wanted.get(key, []))
                sources[key] = "clip"
                continue
            cache: dict[str, Any] = {}
            picture: Path | None = None
            if visual.source_asset:
                cache = dict(self.bank.require(visual.source_asset)["attrs"].get("framing") or {})
                picture = self.bank.file_path(visual.source_asset)
            else:
                picture = work / f"frame-{len(boxes_for)}.jpg"
                visual.image.convert("RGB").save(picture, "JPEG", quality=88)
            boxes, fresh, source = frame_cuts(
                pairs, picture=picture, cache=cache, writer=self.writer, subject=reel_id
            )
            if fresh and visual.source_asset:
                self.bank.update(visual.source_asset, attrs={"framing": {**cache, **fresh}})
            lookup = dict(zip(pairs, boxes, strict=True))
            boxes_for[key] = [lookup[p] for p in wanted.get(key, [])]
            sources[key] = source
        used_boxes: dict[int, int] = {}
        clip_pos: dict[int, float] = {}  # how far into each clip the edit has got
        # 3. Cuts, cameras and transitions.
        cuts: list[Cut] = []
        records: list[list[dict[str, Any]]] = []
        starts: list[float] = []
        transitions = template.edit.transitions or ["cut"]
        t = 0.0
        last_camera = ""
        for bi, (planned, visual, spec) in enumerate(
            zip(plan.beats, visuals, template.beats, strict=True)
        ):
            n = counts[bi]
            share = [beats_per[bi] // n + (1 if k < beats_per[bi] % n else 0) for k in range(n)]
            beat_records = []
            cams = [
                planned.shot.camera,
                *[c for c in spec.shot.cameras if c != planned.shot.camera],
            ]
            planned_cuts = planned.cuts or []
            for ci in range(n):
                pc = planned_cuts[ci] if ci < len(planned_cuts) else None
                key = id(visual.image)
                k = used_boxes.get(key, 0)
                box = boxes_for[key][k] if k < len(boxes_for[key]) else (0.0, 0.0, 1.0, 1.0)
                used_boxes[key] = k + 1
                camera = cams[ci % len(cams)]
                if camera == last_camera and len(cams) > 1:
                    camera = cams[(ci + 1) % len(cams)]
                if (
                    pc is not None
                    and pc.framing in ("close", "detail")
                    and camera
                    in (
                        "pull_out",
                        "locked",
                    )
                ):
                    camera = "push_slow"
                last_camera = camera
                if bi == 0 and ci == 0:
                    transition = template.edit.opening
                elif ci == 0:
                    transition = transitions[(bi - 1) % len(transitions)]
                else:
                    transition = "cut"
                seconds = share[ci] * beat
                clip_start = clip_pos.get(key, 0.0)
                if visual.clip is not None:
                    camera = "push_slow" if camera != "handheld" else camera
                    clip_pos[key] = clip_start + seconds
                words = (heard or [[]] * len(visuals))[bi] if heard else []
                life: list[str] = []
                if visual.clip is None:
                    life = effects_for(words)
                    if is_animated(template):
                        life = [*animation_effects(f"{key}|{bi}"), *life]
                cuts.append(
                    Cut(
                        visual.image,
                        seconds,
                        box,
                        camera,
                        transition,
                        dict(visual.transform),
                        video=visual.clip,
                        video_start=clip_start,
                        motion=tuple(life),
                    )
                )
                starts.append(t)
                beat_records.append(
                    {
                        "seconds": round(seconds, 3),
                        "framing": pc.framing if pc else "wide",
                        "focus": pc.focus if pc else "",
                        "box": [round(v, 3) for v in box],
                        "framed_by": sources.get(key, "rule of thumb"),
                        "camera": camera,
                        "transition": transition,
                        "text": pc.text if pc else "",
                        "kicker": pc.kicker if pc else "",
                        **({"clip_start": round(clip_start, 3)} if visual.clip else {}),
                        **({"life": life} if life else {}),
                    }
                )
                t += seconds
            records.append(beat_records)
        # 4. Captions: each line stays up until the next line (or the end of a silent beat).
        total = t
        flat = [
            (bi, ci, rec)
            for bi, beat_records in enumerate(records)
            for ci, rec in enumerate(beat_records)
        ]
        texted = [i for i, (_b, _c, rec) in enumerate(flat) if rec["text"]]
        look = template.text.look
        history: list[tuple[str, str]] = []
        captions: list[Caption] = []
        for j, i in enumerate(texted):
            bi, ci, rec = flat[i]
            start = starts[i]
            end = starts[texted[j + 1]] if j + 1 < len(texted) else total
            # A beat whose template says "no text" clears the screen.
            for later in range(i + 1, len(flat)):
                if starts[later] >= end:
                    break
                if template.beats[flat[later][0]].text == "none":
                    end = starts[later]
                    break
            planned_cut = plan.beats[bi].cuts[ci] if ci < len(plan.beats[bi].cuts) else None
            who = (planned_cut.who if planned_cut else "") or ("her" if j % 2 == 0 else "him")
            last = j + 1 == len(texted)
            captions.append(
                Caption(
                    # In a text thread the bubble's side already says who: drop "mum: ".
                    text=re.sub(r"^\s*[a-z]{1,10}\s?:\s+", "", rec["text"], flags=re.IGNORECASE)
                    if look == "chat"
                    else rec["text"],
                    start=start,
                    end=end,
                    look=look,
                    # The hook is fully on screen from the very first frame (it is the
                    # thumbnail and the scroll-stopper); later lines animate in.
                    motion="none"
                    if j == 0 and look not in ("chat", "note")
                    else template.edit.caption_motion,
                    position=template.text.position,
                    size=template.text.size,
                    case=template.text.case,
                    kicker=rec["kicker"] if template.text.kicker else "",
                    history=list(history) if look in ("chat", "note") else [],
                    who=who,
                    fade_out=last or look not in ("chat", "note"),
                )
            )
            history.append((who, rec["text"]))
        return cuts, captions, records

    def _designed(
        self,
        plan: ReelPlan,
        template: TemplateSpec,
        page: dict[str, Any] | None,
        reel_id: str,
        ctx: PlanContext,
        visuals: list[BeatVisual],
        cuts: list[Cut],
        cut_records: list[list[dict[str, Any]]],
        folder: Path,
        video: Path,
        sound: Path | None,
    ) -> dict[str, Any]:
        """Design this reel from scratch and render it; {} when the classic render should run.

        The art director designs every scene (layout, fonts, motion, animated worlds), code
        polices it, footage plates come from the editor and the browser renders the rest.
        Any failure falls back to the classic render and is recorded, never losing the reel.
        """

        if self.db.get_setting("designed_reels") is False:
            return {"rendered": False, "why": "designed reels are switched off"}
        from content_lab_factory.render import designed as designed_render

        if not designed_render.available():
            return {"rendered": False, "why": "the designed renderer (Node.js) isn't installed"}
        # Cuts per beat, in the order _edit made them.
        cuts_by_scene: list[list[Cut]] = []
        k = 0
        for records in cut_records:
            cuts_by_scene.append(cuts[k : k + len(records)])
            k += len(records)
        scenes = []
        for i, (planned, records) in enumerate(zip(plan.beats, cut_records, strict=True)):
            lines = [r["text"] for r in records if r.get("text")] or (
                [planned.text] if planned.text else []
            )
            shot = planned.shot
            scenes.append(
                {
                    "role": planned.role,
                    "seconds": round(sum(c.duration for c in cuts_by_scene[i]), 3),
                    "lines": lines,
                    "media": i,
                    "has_media": True,
                    "picture": (
                        ("video clip: " if visuals[i].clip is not None else "picture: ")
                        + f"{shot.action} ({shot.setting})"
                    )[:240],
                }
            )
        try:
            from content_lab_factory.studio.formats import kind_of

            kind = str(ctx.brief.get("kind") or kind_of(template))
        except Exception:  # noqa: BLE001 - the studio package is optional here
            kind = str(ctx.brief.get("kind") or "text")
        recent = self.db.all(
            "SELECT recipe FROM reels WHERE page_id IS ? AND id != ? AND recipe IS NOT NULL"
            " ORDER BY created_at DESC LIMIT 12",
            (page["id"] if page else None, reel_id),
        )
        recent_looks = [
            str(((r.get("recipe") or {}).get("design") or {}).get("name") or "")
            for r in recent
            if isinstance(r.get("recipe"), dict)
        ]
        record: dict[str, Any] = {"rendered": False, "kind": kind}
        try:
            raw, designer, seed = art.design_reel(
                writer=self.writer,
                script=plan.model_dump(),
                scenes=scenes,
                kind=kind,
                reel_id=reel_id,
                recent_looks=[r for r in recent_looks if r],
                page=page,
            )
            design, notes = art.police_design(raw, scenes, media_count=len(scenes))
            record.update(
                name=design["direction"]["name"],
                why=design["direction"].get("why", ""),
                designer=designer,
                seed=seed,
                notes=notes,
            )
            (folder / "design.json").write_text(
                json.dumps(design, indent=1, ensure_ascii=False), encoding="utf-8"
            )
            plates = folder / "plates"
            plates.mkdir(exist_ok=True)
            media = render_plates(
                cuts_by_scene,
                scenes_using_media(design),
                plates,
                ffmpeg=self.config.ffmpeg_bin,
            )
            props = art.to_props(
                design,
                media=media,
                handle=str((page or {}).get("handle") or ""),
            )
            timing = render_designed(
                props, plates, video, audio=sound, ffmpeg=self.config.ffmpeg_bin
            )
            shutil.rmtree(plates, ignore_errors=True)
            record.update(rendered=True, render_ms=timing.get("ms"))
        except (DesignedRenderError, OSError, ValueError, KeyError, TypeError) as exc:
            record.update(rendered=False, why=f"fell back to the classic render: {exc}"[:600])
            self.db.log_event(reel_id, "design_failed", {"error": str(exc)[:600]})
        return record

    def _cover(self, first: Cut, text: str, template: TemplateSpec, out: Path) -> None:
        base = prepare(first)
        still = Cut(first.image, 1.0, first.box, "locked", "cut", first.transform)
        frame = render_cut_frame(base, still, 0.0).convert("RGBA")
        if text.strip():
            look = template.text.look
            layer, _ = render_text_layer(
                text,
                TextStyle(
                    look="boxed"
                    if look in ("note", "chat")
                    else ("sans" if look == "tiktok" else look),
                    position="center",
                    size="l",
                    case=template.text.case,
                ),
            )
            frame.alpha_composite(layer)
        frame.convert("RGB").save(out, "JPEG", quality=90)

    def _recipe(
        self,
        reel: dict[str, Any],
        template_row: dict[str, Any],
        template: TemplateSpec,
        plan: ReelPlan,
        source: str,
        visuals: list[BeatVisual],
        hook: dict[str, Any] | None,
        music: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "reel_id": reel["id"],
            "page_id": reel["page_id"],
            "template": {
                "id": template_row["id"],
                "name": template_row["name"],
                "version": template_row["version"],
                "reel_type": template.reel_type,
            },
            "plan_source": source,
            "models": {
                "writer": self.writer.model if source == "claude" else "built-in drafts",
                "images": f"{self.maker.provider.name} · {self.maker.provider.model}",
            },
            "beats": [
                {
                    "role": planned.role,
                    "seconds": planned.seconds,
                    "text": planned.text,
                    "camera": planned.shot.camera,
                    "route": visual.route,
                    "parts": visual.used,
                    "decisions": visual.decisions,
                    "transform": visual.transform,
                    "layer_boxes": visual.boxes,
                    "cuts": visual.cuts,
                    "visual_source": visual.visual_source,
                }
                for planned, visual in zip(plan.beats, visuals, strict=True)
            ],
            "visual_sources": {
                src: sum(1 for v in visuals if v.visual_source == src)
                for src in ("clip", "ai_video", "moving_still", "still")
                if any(v.visual_source == src for v in visuals)
            },
            "hook_asset": hook,
            "sound": music,
            "made_at": now_iso(),
        }

    def _zip(self, folder: Path, reel_id: str) -> None:
        with zipfile.ZipFile(
            folder / f"{reel_id}.zip", "w", compression=zipfile.ZIP_DEFLATED
        ) as zf:
            for name in qa.PACKAGE_FILES:
                if (folder / name).exists():
                    zf.write(folder / name, f"{reel_id}/{name}")

    def _cost(self, reel_id: str) -> float:
        return self.maker.spend.spent_on(reel_id)

    # ---- records -----------------------------------------------------------------------
    def _spent(self, reel_id: str) -> float:
        """What a reel has cost so far, failed attempts' calls included (never shown as £0)."""
        try:
            return round(self._cost(reel_id), 4)
        except Exception:  # noqa: BLE001 - a cost lookup must never hide the real failure
            return 0.0

    def _set(self, reel_id: str, **fields: Any) -> None:
        sets, params = [], []
        for key, value in fields.items():
            sets.append(f"{key} = ?")
            params.append(dumps(value) if isinstance(value, dict | list) else value)
        with self._lock:
            self.db.execute(
                f"UPDATE reels SET {', '.join(sets)}, updated_at = ? WHERE id = ?",
                (*params, now_iso(), reel_id),
            )

    def get(self, reel_id: str) -> dict[str, Any] | None:
        return self.db.one("SELECT * FROM reels WHERE id = ?", (reel_id,))

    def require(self, reel_id: str) -> dict[str, Any]:
        row = self.get(reel_id)
        if row is None:
            raise KeyError(reel_id)
        return row

    def list(
        self, *, status: str | None = None, page_id: str | None = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        sql, params = "SELECT * FROM reels WHERE 1=1", []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if page_id:
            sql += " AND page_id = ?"
            params.append(page_id)
        return self.db.all(sql + " ORDER BY created_at DESC, id DESC LIMIT ?", [*params, limit])

    def set_status(self, reel_id: str, status: str, note: str = "") -> dict[str, Any]:
        if status not in ("approved", "killed", "ready"):
            raise ReelError("a reel can only be approved, killed or put back to ready here")
        reel = self.require(reel_id)
        if reel["status"] in ("queued", "planning", "rendering"):
            raise ReelError("this reel is still being made")
        if reel["status"] == "posted":
            raise ReelError("this reel is already posted")
        blocked = any(
            f.get("severity") == "blocker" for f in (reel.get("qa") or {}).get("findings", [])
        ) or not reel.get("package_dir")
        if status == "approved" and (reel["status"] == "failed" or blocked):
            raise ReelError("a reel that failed its checks can't be approved")
        if status == "ready" and blocked:
            status = "needs_look" if (reel.get("qa") or {}).get("frames") else "failed"
        self._set(reel_id, status=status)
        self.db.log_event(reel_id, status, {"note": note} if note else {})
        return self.require(reel_id)


def _captions_text(plan: ReelPlan, template: TemplateSpec) -> str:
    tags = " ".join(plan.hashtags)
    lines = [f"REEL PACKAGE · {template.reel_type}", "", f"Hook: {plan.hook}", ""]
    for i, caption in enumerate(plan.captions, 1):
        lines += [f"Caption {chr(64 + i)}:", f"{caption}\n\n{tags}".strip(), ""]
    lines += [
        f"Pinned comment: {plan.pinned_comment}",
        f"Alt text: {plan.alt_text}",
        f"Cover text: {plan.cover_text}",
        f"Sound: {plan.music_mood}" + (f" ({template.sound.note})" if template.sound.note else ""),
        f"Posting: {plan.posting_note}",
    ]
    return "\n".join(lines) + "\n"


__all__ = ["REEL_STATUSES", "Finding", "ReelError", "ReelLine"]
