"""The assembly line: template -> plan -> parts (reuse, change or make) -> render -> checks -> package.

Every reel leaves a full record (recipe.json): the plan and where it came from, every part
with the decision taken and the change applied, the parts passed over and why, costs, models
and quality checks.
"""

from __future__ import annotations

import json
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
from content_lab_factory.providers.images import ImageProviderError
from content_lab_factory.providers.llm import ClaudeWriter
from content_lab_factory.reels import qa
from content_lab_factory.reels.planner import Finding, PlanContext, ReelPlan, plan_reel, police
from content_lab_factory.reels.spec import BeatSpec, TemplateSpec
from content_lab_factory.reels.templates import TemplateStore
from content_lab_factory.render.audio import fit_track, generated_pad
from content_lab_factory.render.compose import Layer, compose, open_rgb
from content_lab_factory.render.text import TextStyle, render_text_layer
from content_lab_factory.render.video import ShotRender, TextCue, frame_at, prepare, render_video
from content_lab_factory.spend import SpendBlocked

REEL_STATUSES = (
    "queued",
    "planning",
    "rendering",
    "ready",
    "failed",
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
    ) -> None:
        self.config = config
        self.db = db
        self.bank = bank
        self.resolver = resolver
        self.maker = maker
        self.writer = writer
        self.templates = templates
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reel-line")
        self._lock = threading.Lock()

    # ---- queue ---------------------------------------------------------------------------
    def queue(
        self,
        *,
        template_id: str,
        page_id: str | None = None,
        count: int = 1,
        for_date: str | None = None,
        run: bool = True,
    ) -> list[str]:
        self.templates.require(template_id)
        ids = []
        for _ in range(max(1, min(count, 12))):
            reel_id = self.db.next_id("REEL")
            stamp = now_iso()
            self.db.execute(
                "INSERT INTO reels(id, page_id, template_id, status, for_date, created_at, updated_at)"
                " VALUES (?, ?, ?, 'queued', ?, ?, ?)",
                (reel_id, page_id, template_id, for_date or self.today(), stamp, stamp),
            )
            self.db.log_event(reel_id, "queued", {"template_id": template_id, "page_id": page_id})
            ids.append(reel_id)
            if run:
                self._pool.submit(self._run_safely, reel_id)
        return ids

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

    def _run_safely(self, reel_id: str) -> None:
        try:
            self.make(reel_id)
        except SpendBlocked as exc:
            self._set(reel_id, status="failed", error=str(exc))
            self.db.log_event(reel_id, "failed", {"error": str(exc), "reason": exc.reason})
        except ReelError as exc:
            self._set(reel_id, status="failed", error=str(exc))
            self.db.log_event(reel_id, "failed", {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - recorded on the reel, never lost
            self._set(reel_id, status="failed", error=f"{type(exc).__name__}: {exc}")
            self.db.log_event(
                reel_id, "failed", {"error": str(exc), "trace": traceback.format_exc()[-1500:]}
            )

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

        self._set(reel_id, status="planning")
        ctx = self._context(template, page, reel_id)
        plan, source = plan_reel(template, ctx, writer=self.writer, subject=reel_id)
        plan, findings = police(plan, template, ctx)
        self._set(reel_id, plan=plan.model_dump() | {"source": source})
        if any(f.severity == "blocker" for f in findings):
            self._set(
                reel_id,
                status="failed",
                qa={"findings": [f.as_dict() for f in findings]},
                error="the plan broke a rule (see checks)",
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
        for planned, spec in zip(plan.beats, template.beats, strict=True):
            visual = self._visual(planned, spec, template, ctx, page, reel_id, chosen, new_images)
            visuals.append(visual)
            chosen += [u["asset_id"] for u in visual.used]

        hook_asset = self._hook_asset(plan, page, reel_id)
        with tempfile.TemporaryDirectory(prefix="reel-") as tmp:
            work = Path(tmp)
            sound, music_record = self._soundtrack(plan, template, page, reel_id, work, chosen)
            shots, cues, t = [], [], 0.0
            style = TextStyle(
                look=template.text.look,
                position=template.text.position,
                size=template.text.size,
                case=template.text.case,
            )
            for planned, visual in zip(plan.beats, visuals, strict=True):
                shots.append(
                    ShotRender(visual.image, planned.seconds, visual.transform, planned.shot.camera)
                )
                if planned.text:
                    layer, _box = render_text_layer(planned.text, style)
                    cues.append(TextCue(layer, t, t + planned.seconds, fade=0.18 if t else 0.0))
                t += planned.seconds
            video = folder / "reel.mp4"
            render_video(shots, cues, video, audio=sound, ffmpeg=self.config.ffmpeg_bin)
            self._cover(shots[0], plan.cover_text, template, folder / "cover.jpg")

        media_findings, media_info = qa.check_media(
            video, template, ffmpeg=self.config.ffmpeg_bin, ffprobe=self.config.ffprobe_bin
        )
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
        if music_record.get("asset_id"):
            self.bank.record_usage(
                asset_id=music_record["asset_id"],
                reel_id=reel_id,
                page_id=reel["page_id"],
                role="music",
                decision="reuse",
                transform={"trim": music_record.get("section")},
            )
        self._set(
            reel_id,
            status="failed" if blockers else "ready",
            recipe={k: v for k, v in recipe.items() if k != "qa"},
            qa=report,
            package_dir=str(folder.relative_to(self.config.files_dir)),
            cost_gbp=recipe["cost_gbp"],
            error="; ".join(f.message for f in blockers) or None,
        )
        self.db.log_event(
            reel_id,
            "made",
            {"status": "failed" if blockers else "ready", "cost_gbp": recipe["cost_gbp"]},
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
        recent = self.db.all(
            "SELECT plan FROM reels WHERE page_id IS ? AND id != ? AND status NOT IN ('queued','planning')"
            " ORDER BY created_at DESC LIMIT 40",
            (page["id"] if page else None, reel_id),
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
            seed=reel_id,
        )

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
        if self._starter(slot) and spend.would_allow(estimate):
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
            fallback.reason = f"could not make a new one ({exc}); {fallback.reason}"
            return fallback
        new_images[0] += 1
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
    ) -> BeatVisual:
        page_id = page["id"] if page else None
        shot = planned.shot
        cast_ids = [ctx.cast[r]["id"] for r in shot.cast_roles if r in ctx.cast]
        tags = {"setting": shot.setting_tags, "mood": shot.mood_tags}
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
                buy_place = self.maker.is_placeholder or self._starter(place)
                if buy_place:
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
                )
            route = "composite" if cast_ids else "background_only"

        bg = self._resolve_or_make(
            Slot(
                role="place",
                kind="background",
                tags={"setting": shot.setting_tags, "mood": shot.mood_tags},
                description=shot.setting,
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

    def _soundtrack(
        self,
        plan: ReelPlan,
        template: TemplateSpec,
        page: dict[str, Any] | None,
        reel_id: str,
        work: Path,
        chosen: list[str],
    ) -> tuple[Path | None, dict[str, Any]]:
        total = sum(b.seconds for b in plan.beats)
        if template.sound.mode == "none":
            return None, {"mode": "none"}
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
        if res.asset_id and "weak_match" not in res.flags:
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
            return out, {
                "asset_id": res.asset_id,
                "section": section,
                "decision": res.as_dict(),
                "note": template.sound.note,
            }
        out = generated_pad(mood, total, work / "pad.wav", ffmpeg=self.config.ffmpeg_bin)
        return out, {
            "generated": "pad",
            "mood": mood,
            "decision": res.as_dict(),
            "note": template.sound.note,
        }

    def _cover(self, first: ShotRender, text: str, template: TemplateSpec, out: Path) -> None:
        base = prepare(first)
        frame = frame_at(base, ShotRender(base, 1.0, first.transform, "locked"), 0.0).convert(
            "RGBA"
        )
        if text.strip():
            layer, _ = render_text_layer(
                text,
                TextStyle(
                    look=template.text.look, position="center", size="l", case=template.text.case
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
                }
                for planned, visual in zip(plan.beats, visuals, strict=True)
            ],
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
            status = "failed"  # undoing a kill puts a failed reel back as failed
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
