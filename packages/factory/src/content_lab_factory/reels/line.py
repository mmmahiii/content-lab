"""The assembly line: template -> plan -> parts (reuse, change or make) -> render -> checks -> package.

Every reel leaves a full record (recipe.json): the plan and where it came from, every part
with the decision taken and the change applied, the parts passed over and why, costs, models
and quality checks.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import threading
import traceback
import wave
import zipfile
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextvars import copy_context
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps

from content_lab_factory import scrollers
from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.assets.maker import AssetMaker
from content_lab_factory.assets.resolve import AssetResolver, Resolution, Slot
from content_lab_factory.config import FactoryConfig
from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.eyes import EyesStore
from content_lab_factory.pilot.pages import MIX, page_niche
from content_lab_factory.providers import connection, gemini
from content_lab_factory.providers import voice as voice_provider
from content_lab_factory.providers.film import Filmer, build_filmer
from content_lab_factory.providers.images import ImageBusy, ImageProviderError
from content_lab_factory.providers.llm import ClaudeWriter, NoConnection, WriterUnavailable, reread
from content_lab_factory.reels import (
    builder,
    canvas,
    copied,
    delivery,
    ensemble,
    explain,
    faith,
    film,
    footage,
    frame_check,
    good_enough,
    history,
    intent,
    looks,
    modelled,
    neon,
    opening,
    patterns,
    pop_sounds,
    pops,
    propmaker,
    qa,
    quality,
    revoice,
    sheet,
    storyline,
    styles,
    talk,
    telling,
)
from content_lab_factory.reels import captions as spoken_captions
from content_lab_factory.reels import design as art
from content_lab_factory.reels import sound as director
from content_lab_factory.reels.clips import ClipSource, search_words, stock_query
from content_lab_factory.reels.framing import frame_cuts, heuristic_box
from content_lab_factory.reels.planner import (
    Finding,
    PlanContext,
    PlannedBeat,
    ReelPlan,
    ToldPlan,
    check_facts,
    fact_findings,
    plan_reel,
    police,
    settle_opening,
)
from content_lab_factory.reels.report import StepTimer
from content_lab_factory.reels.spec import BeatSpec, TemplateSpec
from content_lab_factory.reels.templates import TemplateStore
from content_lab_factory.render import blender
from content_lab_factory.render.audio import fit_track, remux
from content_lab_factory.render.captions import Caption, CaptionTrack
from content_lab_factory.render.compose import Layer, compose, open_rgb
from content_lab_factory.render.designed import (
    DesignedRenderError,
    draw_frames,
    first_frame_jpeg,
    render_designed,
    scenes_using_media,
    stage_cues,
    stage_shots,
)
from content_lab_factory.render.designed import available as render_available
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
from content_lab_factory.render.plates import PlateCache
from content_lab_factory.render.prewarm import BundleWarmup
from content_lab_factory.render.text import TextStyle, render_text_layer
from content_lab_factory.render.text_reel import render_text_reel
from content_lab_factory.sounds import SoundShelf
from content_lab_factory.spend import SpendBlocked

# Doing one of these, the voice we hear is theirs (toon/acting.ts).
SAYING = {"talk", "shout", "whisper"}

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
SHARED_FOR_BUDGET = "a picture of its own would go over the limit for one reel"
BATCH_WORKERS = 2
STARTER_SET = 3


class ReelError(RuntimeError):
    pass


class NotUnderstood(ReelError):
    """Both designs were shown to somebody new and neither made sense: not worth drawing in full."""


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

    def shared(self, how: str, why: str = "") -> BeatVisual:
        """The same picture again for a later beat: nothing new is resolved or paid for."""

        return BeatVisual(
            image=self.image,
            route=self.route,
            used=[],
            decisions=[
                {
                    "decision": "reuse",
                    "reason": why
                    or (
                        "back to the first picture"
                        if how == "first"
                        else "same picture as the previous beat"
                    ),
                    "asset_id": self.source_asset,
                }
            ],
            transform=dict(self.transform),
            boxes=self.boxes,
            source_asset=self.source_asset,
            clip=self.clip,
            visual_source=self.visual_source,
        )


@dataclass
class PictureBudget:
    left: int
    beats_left: int


@dataclass
class PictureOrder:
    resolution: Resolution
    style: str
    references: list[str] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)


def only_the_pictures_failed(db: Database, reel: dict[str, Any], paid: bool = False) -> bool:
    """Its script is paid for and fine: the drawings weren't understood, or were never planned. Drawn again once
    already, that no longer counts, unless somebody paid for one more go (``paid``)."""

    if not reel["plan"]:
        return False
    if ((reel.get("recipe") or {}).get("design") or {}).get("designer") == "built-in":
        return reel["status"] in ("needs_look", "failed")  # nobody could be asked: REEL_0080
    kinds = {e["kind"] for e in db.events_for(reel["id"])}
    if reel["status"] == "needs_look":
        if (((reel.get("recipe") or {}).get("design") or {}).get("opening_check") or {}).get("words_clear") is False:
            return False  # another picture can't cure a first line that says nothing
        return "pictures_poor" in kinds and (paid or "drawn_again" not in kinds)
    if reel["status"] != "failed":
        return False
    if "voice_lost" in kinds:
        return True  # stopped before any picture was planned
    if telling.films(db.get_setting(f"reel_brief:{reel['id']}")) and "plan_rejected" not in kinds:
        return paid or "drawn_again" not in kinds  # its clips were the trouble: REEL_0103, 7p of script and voice
    return "not_understood" in kinds and "drawn_again" not in kinds


def only_the_voice_failed(db: Database, reel: dict[str, Any]) -> bool:
    """Its script, and often its drawings, are paid for: the narrator could not record (REEL_0091)."""

    if not reel["plan"]:
        return False
    kinds = {e["kind"] for e in db.events_for(reel["id"])}
    if reel["status"] == "failed":
        return "voice_lost" in kinds
    # Asked again, the narrator often manages after all: only a reel that came out silent counts.
    silent = ((reel.get("recipe") or {}).get("narration") or {}).get("on") is False
    return reel["status"] == "needs_look" and silent and "narration_failed" in kinds


def only_the_facts_failed(db: Database, reel: dict[str, Any]) -> bool:
    """An Islam page's script that stopped at one line the Quran or hadith doesn't back (REEL_0099). The
    rest is paid for and checked. Once: stopped there twice, the next redo writes a new one."""

    if reel["status"] != "failed" or not reel["plan"]:
        return False
    if not faith.applies(db.one("SELECT * FROM pages WHERE id = ?", (reel["page_id"],))):
        return False
    stops = {f["check"] for f in (reel.get("qa") or {}).get("findings", []) if f["severity"] == "blocker"}
    return stops == {"facts"} and not db.get_setting(f"script_from:{reel['id']}")


#: What a reel in the queue says when it will carry on by itself with what it has paid for.
WAITING = (gemini.RETRY_MESSAGE, connection.MESSAGE)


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
        # Per reel being made: the sound design, so a designed render can re-score it.
        self._sound_state: dict[str, dict[str, Any]] = {}
        # Per reel being made: each beat's narration ({"path", "seconds", ...} or None).
        self._voices: dict[str, list[dict[str, Any] | None]] = {}
        self._reading = threading.Lock()
        self._voice_failed: dict[str, str] = {}
        self._quick: set[str] = set()  # reels whose narrator hardly pauses
        self._voice_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="voice")
        self._line_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="voice-line")
        self.db = db
        self.bank = bank
        self.resolver = resolver
        self.maker = maker
        self.writer = writer
        self.templates = templates
        self.filmer: Filmer | None = None  # built from the config's key when first needed
        self.shelf = SoundShelf(bank, resolver, ffmpeg=config.ffmpeg_bin)
        self._pool = ThreadPoolExecutor(max_workers=BATCH_WORKERS, thread_name_prefix="reel-line")
        self._planning = threading.Lock()
        self._drain = threading.Lock()
        self._browser = threading.Lock()
        self._checking = threading.Lock()
        self._plates = PlateCache()
        self._bundle = BundleWarmup()
        self._lock = threading.Lock()
        self._busy_tries: dict[str, int] = {}

    # ---- queue ---------------------------------------------------------------------------
    def queue(
        self,
        *,
        template_id: str | None,
        page_id: str | None = None,
        count: int = 1,
        for_date: str | None = None,
        run: bool = True,
        brief: dict[str, Any] | None = None,
    ) -> list[str]:
        """Queue up to 50 reels. Brief-led animations have no template ID."""

        if template_id is not None and template_id != MIX:
            row = self.templates.require(template_id)
            if row["status"] != "active":
                raise ReelError("Choose an active text template.")
            if row["spec"].get("cards"):
                # Pin the saved version so later edits don't alter a running batch.
                brief = {**(brief or {}), "card_template": row}
        ids = []
        angles = [str(a) for a in (brief or {}).get("angles") or [] if str(a).strip()]
        batch = [self.db.next_id("REEL") for _ in range(max(1, min(count, 50)))]
        for n, reel_id in enumerate(batch):
            if len(batch) > 1:
                self.db.set_setting(f"batch:{reel_id}", batch)
            one = {k: v for k, v in (brief or {}).items() if k != "angles"}
            if brief and angles:
                one["angle"] = angles[n % len(angles)]
            chosen = self._next_in_mix(page_id, seed=reel_id) if template_id == MIX else template_id
            self.add(
                template_id=chosen, page_id=page_id, brief=one, for_date=for_date, reel_id=reel_id
            )
            ids.append(reel_id)
            if run:
                self.start(reel_id)
        return ids

    def add(
        self,
        *,
        template_id: str | None,
        page_id: str | None,
        brief: dict[str, Any] | None,
        for_date: str | None = None,
        reel_id: str | None = None,
    ) -> str:
        """Put one reel in the queue without starting it."""

        reel_id = reel_id or self.db.next_id("REEL")
        if brief:
            self.db.set_setting(f"reel_brief:{reel_id}", brief)
        stamp = now_iso()
        self.db.execute(
            "INSERT INTO reels(id, page_id, template_id, status, for_date, created_at, updated_at)"
            " VALUES (?, ?, ?, 'queued', ?, ?, ?)",
            (reel_id, page_id, template_id, for_date or self.today(), stamp, stamp),
        )
        self.db.log_event(reel_id, "queued", {"template_id": template_id, "page_id": page_id})
        return reel_id

    def start(self, reel_id: str) -> None:
        self._pool.submit(self._run_safely, reel_id)

    def page_niche(self, page_id: str | None) -> str | None:
        """The page's kind (see :func:`pilot.pages.page_niche`)."""

        return page_niche(self.db, page_id)

    def mix_templates(self, page_id: str | None) -> list[str]:
        """Active templates that fit the page's kind (cooking, couples...): its own kind first,
        else templates made for any kind of page."""

        rows = [t for t in self.templates.text_templates(status="active") if not t["spec"].get("cards")]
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
        # Leave the assembly workers free for the rest of the batch.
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
        if row and row["status"] == "queued" and row["error"] in WAITING:
            self._run_safely(reel_id)

    def _run_safely(self, reel_id: str) -> None:
        token = gemini.retry_notice.set(lambda message: self._set(reel_id, error=message))
        requeued = False
        try:
            self.make(reel_id)
        except (ImageBusy, NoConnection) as exc:
            requeued = True
            why = connection.MESSAGE if isinstance(exc, NoConnection) else gemini.RETRY_MESSAGE
            self._set(reel_id, status="queued", error=why, cost_gbp=self._spent(reel_id))
            self.db.log_event(reel_id, "queued", {"reason": why})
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
        # One sentinel can overtake a slow job on another worker. Rendezvous
        # on every worker before returning to the caller.
        with self._drain:
            barrier = threading.Barrier(BATCH_WORKERS)
            jobs = [self._pool.submit(barrier.wait) for _ in range(BATCH_WORKERS)]
            for job in jobs:
                job.result()

    # ---- one reel ------------------------------------------------------------------------
    def _paid_script(self, reel_id: str) -> ReelPlan | None:
        """The script a reel this one redoes had paid for and the app couldn't read, if it can now.

        REEL_0061 stopped with two good scripts saved: redoing it shouldn't buy a third."""

        seen, at = {reel_id}, reel_id
        while (old := self.db.get_setting(f"redo_of:{at}")) and old not in seen:
            seen.add(old)
            row = self.get(old)
            if row is None or row["status"] != "failed" or row["plan"]:
                return None  # it had a script, and a redo of that is a fresh one
            for event in self.db.events_for(old):
                detail = event["detail"] or {}
                if event["kind"] != "unreadable_answer" or detail.get("purpose") != "plan_reel":
                    continue
                reply = str(detail.get("reply") or "")
                told = reread(ToldPlan, reply)
                if plan := told.whole() if told else reread(ReelPlan, reply):
                    self.db.log_event(reel_id, "script_reused", {"from": old})
                    return plan
            at = old
        return None

    def _script_to_check_again(self, reel_id: str) -> dict[str, Any] | None:
        old = self.db.get_setting(f"redo_of:{reel_id}")
        row = self.get(old) if old else None
        if row is None or not only_the_facts_failed(self.db, row):
            return None
        # What it cost so far counts towards this reel's limit too (spend.py).
        self.db.set_setting(f"script_from:{reel_id}", row["id"])
        self.db.log_event(reel_id, "script_reused", {"from": row["id"]})
        plan = dict(row["plan"])
        return plan | {"facts": None, "captions": faith.uncredited(plan["captions"])}

    def _script_to_draw_again(self, reel_id: str) -> dict[str, Any] | None:
        """The finished script and voices of the reel this one redoes, when only its pictures failed.

        REEL_0063 had 7p of script and voices that nothing was wrong with. Drawn twice and still not
        understood, the script is the problem, and the next redo writes a new one."""

        old = self.db.get_setting(f"redo_of:{reel_id}")
        row = self.get(old) if old else None
        if row is None:
            return None
        same = bool(self.db.get_setting(f"same_clips:{reel_id}"))
        voice = only_the_voice_failed(self.db, row)
        if not same and not voice and not only_the_pictures_failed(self.db, row, self.db.get_setting(f"more_for:{reel_id}") is not None):
            return None
        takes = self.config.files_dir / "voice-takes"
        if (takes / row["id"]).is_dir():
            shutil.copytree(takes / row["id"], takes / reel_id, dirs_exist_ok=True)
        # Who speaks in which voice is drawn by lot from the reel's number: the same lot again.
        lot = self.db.get_setting(f"voices_of:{row['id']}") or row["id"]
        self.db.set_setting(f"voices_of:{reel_id}", lot)
        if telling.films(self.db.get_setting(f"reel_brief:{reel_id}")):
            self.db.set_setting(f"script_from:{reel_id}", row["id"])  # one limit for both goes (spend.py)
        # Being drawn again counts, so that it happens once; being read out again is not that.
        self.db.log_event(reel_id, "cut_again" if same else "voiced_again" if voice else "drawn_again", {"from": row["id"]})
        plan = json.loads(json.dumps(row["plan"]))
        if same:
            return plan
        looks = [e["detail"].get("looks") or [] for e in self.db.events_for(row["id"]) if e["kind"] == "opening_read"]
        if any(len(found) > 1 for found in looks):
            opening.unrepeated(plan)  # its opening was written again; only that line is recorded anew
        return plan

    def _drawings_kept(self, reel_id: str) -> dict[str, Any] | None:
        """The planned drawings of the reel this one reads out again. They follow the words, not the
        clock, so they fit the new recording."""

        while any(e["kind"] == "voiced_again" for e in self.db.events_for(reel_id)):
            reel_id = str(self.db.get_setting(f"redo_of:{reel_id}"))
            path = self.config.files_dir / "reels" / reel_id / "storyboard.json"
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # it never got as far as drawings: perhaps the one before it did
        return None

    def make(self, reel_id: str) -> dict[str, Any]:
        timer = StepTimer(self.db, reel_id)
        reel = self.require(reel_id)
        brief = self.db.get_setting(f"reel_brief:{reel_id}") or {}
        template_row = None
        template = None
        if reel["template_id"] is not None:
            template_row = brief.get("card_template") or self.templates.require(reel["template_id"])
            template = TemplateSpec.model_validate(template_row["spec"])
        elif brief.get("kind") != "animation":
            raise ReelError("Missing text template")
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

        if telling.films(brief) and not self._clips().stock_sources():
            raise ReelError("Real clips needs the free Pixabay key. Add it in Settings, then redo this reel.")
        self._set(reel_id, status="planning", error=None)
        if template and template.cards and template.cards.style == "cards":
            return self._make_cards(reel, template_row, template, page)
        if self.db.get_setting("designed_reels") is not False:
            self._bundle.start()
        # Reserve the script's hook before the next planner reads recent hooks.
        with self._planning, patterns.capture(self.db) as selected:
            from content_lab_factory.studio.formats import template_kind as _kind_of_row

            if template is None:
                # Animation reels come from a brief alone: an open canvas with no saved format.
                template = canvas.open_canvas(canvas.blank_animation())
            elif (brief.get("kind") or _kind_of_row(self.db, template_row)) == "animation":
                # Animation has no template: the writer decides the whole structure.
                template = canvas.open_canvas(template)
            ctx = self._context(template, page, reel_id)
            ctx.learned = [item["guide"] for item in patterns.get_patterns(page, "all", 4)]
            retrying = reel["error"] in WAITING and reel["plan"]
            again = self._script_to_draw_again(reel_id) if template.freeform and not retrying else None  # fmt: skip
            recheck = self._script_to_check_again(reel_id) if template.freeform and not retrying and not again else None  # fmt: skip
            if again or recheck:
                # It passed these when it was written; now it would be too close to its own first go
                # (REEL_0094, stopped as a copy of the silent reel it was finishing).
                ctx.previous, ctx.recent_hooks = {}, []
            if retrying or again or recheck:
                # A picture retry should not buy a second script.
                saved = again or recheck or dict(reel["plan"])
                source = saved.pop("source")
                plan = ReelPlan.model_validate(saved)
            else:
                try:
                    draft = self._paid_script(reel_id) if template.freeform else None
                    plan, source = timer.run(
                        "Script and review", plan_reel, template, ctx,
                        writer=self.writer, subject=reel_id, draft=draft,
                    )
                except NoConnection:
                    raise  # back in the queue until there is internet
                except (WriterUnavailable, SpendBlocked) as exc:
                    reason = str(exc)
                    blocker = Finding("script", "blocker", reason)
                    self._set(
                        reel_id, status="failed", error=reason,
                        qa={"findings": [blocker.as_dict()]}, cost_gbp=self._spent(reel_id),
                    )
                    self.db.log_event(reel_id, "failed", {"error": reason})
                    return self.require(reel_id)
                if template_row is None and source == "claude":
                    source = "brief"  # written from the brief alone, no saved format
            if template.freeform and not retrying and not again and source != "built-in":
                # Whoever wrote it knows the page. Somebody who doesn't has to be able to place it.
                plan, looks_at = timer.run(
                    "Opening", settle_opening, plan, template, ctx, writer=self.writer, subject=reel_id
                )
                if looks_at:
                    self.db.log_event(reel_id, "opening_read", {"looks": looks_at})
            canvas_template = template
            template = canvas.fit(canvas_template, plan)
            plan, findings = police(plan, template, ctx)
            if template.cards is not None:
                # A still-pictures template: its fixed words stay word for word.
                plan = builder.keep_fixed(template.cards, plan)
            passed = not any(f.severity == "blocker" for f in findings)
            if passed and not retrying and not again and source != "built-in":
                own = [s.text for s in template.cards.scenes if s.fixed] if template.cards else []
                plan = timer.run(
                    "Facts", check_facts, plan, canvas_template, ctx,
                    writer=self.writer, subject=reel_id, fixed=frozenset(own),
                )
                # A corrected line can be longer or shorter, and scenes are timed to their words.
                template = canvas.fit(canvas_template, plan)
            findings += fact_findings(plan)
            if not retrying:
                reel["recipe"] = {"patterns": selected.matches(page, plan.model_dump())}
            self._set(reel_id, plan=plan.model_dump() | {"source": source}, recipe=reel["recipe"])
        if any(f.severity == "blocker" for f in findings):
            self._set(
                reel_id,
                status="failed",
                qa={"findings": [f.as_dict() for f in findings]},
                error=next(f.message for f in findings if f.severity == "blocker"),
                cost_gbp=self._spent(reel_id),
            )
            self.db.log_event(
                reel_id, "plan_rejected", {"findings": [f.as_dict() for f in findings]}
            )
            return self.require(reel_id)

        self._set(reel_id, status="rendering", qa={})
        folder = self.config.files_dir / "reels" / reel_id
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        from content_lab_factory.studio.formats import template_kind

        music_style = director.choose_style(template, plan.music_mood, reel_id)
        kind = ctx.brief.get("kind") or template_kind(self.db, template_row)
        # Cuts fall on the music's beat. A drawn reel has no music, and rounding its scenes up to
        # one left up to 0.7 s of nothing after a line, more or less by luck.
        beat = 0.1 if kind == "animation" else beat_seconds(music_style)
        stock = kind == "real" and bool(self._clips().stock_sources())
        _, beat_counts = self._timing(plan, template, beat)
        # Glowing words have one look, so the page's own (hushed, say) doesn't slow the voice.
        # A style copied from a reel keeps that reel's pace, and only a fast one hardly pauses.
        own = copied.voice(copied.of_reel(self.db, reel_id))["pace"]
        quick = hardly_pauses(ctx.brief, own)
        if quick:
            self._quick.add(reel_id)
        # The narrator records while the pictures are made.
        narration = self._voice_pool.submit(
            timer.run, "Narration", self._narrate, plan, page, reel_id, kind, folder, source,
            None if quick or kind != "animation" else self._known_look(ctx, page), quick,
        )
        if _still_pictures(template):
            narration.result()  # what the narrator cost decides how many pictures still fit
        if kind == "animation":
            narration.result()  # before anything that can cost: some fallbacks buy pictures
        if kind == "animation" and reel_id in self._voice_failed:
            # Its lines that did record are kept, so this only asks for the lost ones.
            narration = self._voice_pool.submit(
                timer.run,
                "Narration", self._narrate, plan, page, reel_id, kind, folder, source,
                None if quick else self._known_look(ctx, page), quick,
            )
            narration.result()
        if kind == "animation" and (lost := self._voice_failed.pop(reel_id, None)):
            # Nobody can follow a told reel without its voice: stop before its pictures are paid for.
            why = (
                f"The narrator could not record ({lost}), so it stopped before paying for its pictures. "
                "Redo it: the script and the lines already recorded are used again."
            )
            self._quick.discard(reel_id)
            self._set(
                reel_id, status="failed", error=why, cost_gbp=self._spent(reel_id),
                qa={"findings": [Finding("narration", "blocker", why).as_dict()]},
            )
            self.db.log_event(reel_id, "voice_lost", {"error": lost})
            return self.require(reel_id)
        visuals, chosen = timer.run(
            "Pictures and clips", self._pictures,
            plan, template, ctx, page, reel_id, beat_counts, beat, stock
        )
        voices = narration.result()
        self._voices[reel_id] = voices
        spoken = [v["seconds"] if v else 0.0 for v in voices]
        if any(spoken):
            # A narrated reel runs as long as its narration needs (the template's longest
            # length is for silent reading). QA then checks the length the edit really has.
            _, per = self._timing(plan, template, beat, spoken, talk.rests(plan, quick=quick))
            need = math.ceil(sum(per) * beat) + 1
            if not template.freeform and need > template.max_seconds:
                template = template.model_copy(update={"max_seconds": float(need)})
        hook_asset = self._hook_asset(plan, page, reel_id)
        with (
            tempfile.TemporaryDirectory(prefix="reel-") as tmp,
            ThreadPoolExecutor(max_workers=1, thread_name_prefix="sound") as audio,
        ):
            work = Path(tmp)
            hearing = audio.submit(timer.run, "Sound", self._hear, plan, visuals, reel_id, work)
            cuts, captions, cut_records = timer.run(
                "Editing", self._edit,
                plan,
                template,
                visuals,
                beat=beat,
                reel_id=reel_id,
                work=work,
                hearing=hearing,
            )
            heard = hearing.result()
            for visual, (words, _how) in zip(visuals, heard, strict=True):
                if visual.clip is None:
                    moving = effects_for(words) or is_animated(template)
                    visual.visual_source = "moving_still" if moving else "still"
            total = sum(c.duration for c in cuts)
            mix = audio.submit(
                timer.run, "Sound", self._soundtrack,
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
            sound: Path | None = None
            retry = "render"
            attempts = []
            original_cuts = cuts
            media_findings: list[Finding] = []
            voiceless = (
                kind == "animation"
                and not any(voices)
                and self.db.get_setting("narration") != "off"
                and voice_provider.build_voice(self.config) is not None
            )
            design_record: dict[str, Any] = {}
            vision_cache: frame_check.VisionCache = {}
            previews: list[frame_check.Preview] = []
            problems: list[Finding] = []
            frame_report: dict[str, Any] = {}
            for attempt in range(2):
                candidate = work / "redo.mp4" if attempt else video
                try:
                    track = CaptionTrack(captions)
                    if retry == "sound":
                        assert sound is not None
                        timer.run(
                            "Rendering", remux, video, sound, candidate, total, self.config.ffmpeg_bin
                        )
                    elif retry == "render":
                        # Designed first; a redo designs again from the fixed cuts and captions.
                        result = self._designed(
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
                            mix,
                            previous=design_record.get("render_key"),
                            track=track,
                            problems=problems,
                            problem_times=frame_report.get("times") or [],
                            previews=previews,
                        )
                        if result.get("unchanged"):
                            # Keep the original movie, cuts and blocking findings. A second
                            # encode of identical inputs cannot repair a failed check.
                            design_record["skipped_identical_redo"] = True
                            cuts = original_cuts
                            break
                        design_record = result
                        sound, music_record = mix.result()
                        if not design_record.get("rendered"):
                            timer.run(
                                "Rendering", render_reel,
                                cuts,
                                track,
                                candidate,
                                audio=sound,
                                subject=plan.subject,
                                overlays=template.edit.overlays,
                                grain=template.grain,
                                ffmpeg=self.config.ffmpeg_bin,
                            )
                    if attempt and retry != "checks":
                        shutil.copyfile(candidate, video)
                except Exception:
                    if not attempt:
                        raise
                    cuts = original_cuts
                    failure = Finding("redo", "blocker", "Could not render the automatic redo")
                    media_findings.append(failure)
                    attempts.append([failure.as_dict()])
                    break
                if attempt and retry == "render":
                    for record, cut in zip(
                        (c for group in cut_records for c in group), cuts, strict=True
                    ):
                        record.update(transition=cut.transition, box=list(cut.box))
                        if cut.video is None:
                            record.pop("clip_start", None)
                media_findings, media_info = timer.run(
                    "Video checks", qa.check_media,
                    video, template, ffmpeg=self.config.ffmpeg_bin, ffprobe=self.config.ffprobe_bin,
                    # Nobody speaks and nothing on screen makes a sound: silence, not a fault.
                    quiet_ok=not any(self._voices.get(reel_id) or []) and not (music_record or {}).get("sounds"),
                    dark=bool(design_record.get("neon")),
                )
                # Compare with the latest completed sibling, even when both
                # workers started before either reel had a frame signature.
                with self._checking:
                    # Every reel of white lines on black looks like the last one to a comparison of colours.
                    recent = [] if design_record.get("neon") else self._recent_frames(reel["page_id"], reel_id)
                    checks, frame_report = timer.run(
                        "Video checks", frame_check.inspect,
                        video,
                        work / f"frames-{attempt}",
                        media_info.get("video_duration") or total,
                        track,
                        plan,
                        recent,
                        self.writer,
                        reel_id,
                        self.config.ffmpeg_bin,
                        video_frames=media_info.get("video_frames"),
                        vision_cache=vision_cache,
                        seek=retry == "checks",
                        expect_label=not design_record.get("rendered"),
                        budget=self.maker.spend.reel_left_gbp(reel_id),
                        preview=previews[0] if previews else None,
                        drawn=design_record.get("words_drawn") or (),
                        calm=design_record.get("calm") or (),
                    )
                    media_findings.extend(checks)
                    problems = [f for f in media_findings if f.severity == "blocker"]
                    if not problems and frame_report.get("signature"):
                        self._set(reel_id, qa={"frames": frame_report})
                attempts.append([f.as_dict() for f in problems])
                if not problems or attempt:
                    break
                if design_record.get("film") or design_record.get("modelled") or design_record.get("footage"):
                    # Doing it again would pay for the film again, or take another hour to build
                    # it in 3D, or for choosing its clips. Mahi looks at it first.
                    break
                issues = {f.check for f in problems}
                if issues == {"frames"}:
                    retry = "checks"
                elif issues == {"sound"} and sound:
                    retry = "sound"
                elif design_record.get("preview_redesign") and issues <= set(frame_check.ISSUES) | {
                    "subject",
                    "repeat",
                }:
                    # The preview already bought a second design for this. A third drawn in
                    # full is a fresh gamble for minutes of work: hand this one over to look at.
                    break
                else:
                    cuts, captions = frame_check.redo(cuts, captions, plan, problems)
                self.db.log_event(reel_id, "auto_redo", {"problems": attempts[0], "retry": retry})
            if not (
                design_record.get("rendered")
                and first_frame_jpeg(
                    video, folder / "cover.jpg", ffmpeg=self.config.ffmpeg_bin,
                    at=design_record.get("cover_at") or 0.05,
                )
            ):
                self._cover(cuts[0], plan.cover_text, template, folder / "cover.jpg")
        for visual, records in zip(visuals, cut_records, strict=True):
            visual.cuts = records
            if visual.clip and not any("clip_start" in r for r in records):
                visual.clip = None
                visual.visual_source = "still"

        return timer.run(
            "Packaging", self._package,
            reel, template_row, template, plan, source, folder, visuals,
            music_record=music_record, hook_asset=hook_asset, design_record=design_record,
            findings=findings + media_findings, media_info=media_info,
            frames={**frame_report, "attempts": attempts}, needs_look=bool(problems),
            voiceless=voiceless,
        )

    def _make_cards(
        self, reel: dict[str, Any], row: dict[str, Any], template: TemplateSpec,
        page: dict[str, Any] | None,
    ) -> dict[str, Any]:
        deck = template.cards
        assert deck is not None
        reel_id = reel["id"]
        timer = StepTimer(self.db, reel_id)
        browser = render_available() and self.db.get_setting("designed_reels") is not False
        if browser:
            self._bundle.start()
        with self._planning, patterns.capture(self.db) as selected:
            ctx = self._context(template, page, reel_id)
            recent = self.db.all(
                "SELECT plan FROM reels WHERE template_id = ? AND id != ? AND plan != '{}'"
                " AND status NOT IN ('failed', 'killed')"
                " ORDER BY created_at DESC, id DESC LIMIT 50", (row["id"], reel_id),
            )
            # A closing call to action may be fixed. Remember the actual reveal instead.
            answer = next(
                (i for i, s in enumerate(deck.scenes) if s.kind == "reveal" and not s.fixed),
                max(i for i, s in enumerate(deck.scenes) if not s.fixed),
            )
            ctx.brief["avoid_answers"] = [
                r["plan"]["beats"][answer]["text"][:105]
                for r in recent if len(r["plan"].get("beats", [])) > answer
            ]
            plan, drawn = timer.run("Script and review", builder.compose, self.writer, deck, ctx)
            plan, drawn = timer.run(
                "Facts", builder.check_facts, self.writer, deck, ctx, plan, drawn
            )
            facts = fact_findings(plan)
            reel["recipe"] = {"patterns": selected.matches(page, plan.model_dump())}
            self._set(
                reel_id, status="rendering", plan=plan.model_dump() | {"source": "builder"},
                recipe=reel["recipe"],
            )
        if any(f.severity == "blocker" for f in facts):
            found = [f.as_dict() for f in facts]
            self._set(
                reel_id,
                status="failed",
                qa={"findings": found},
                error=next(f.message for f in facts if f.severity == "blocker"),
                cost_gbp=self._spent(reel_id),
            )
            self.db.log_event(reel_id, "plan_rejected", {"findings": found})
            return self.require(reel_id)
        folder = self.config.files_dir / "reels" / reel_id
        folder.mkdir(parents=True, exist_ok=True)
        batch = self.db.get_setting(f"batch:{reel_id}") or [reel_id]
        drawn = looks.recoloured(drawn, batch.index(reel_id), batch[0])
        video, cover = folder / "reel.mp4", folder / "cover.jpg"
        record: dict[str, Any] = {"cards": deck.model_dump(), "drawn": drawn.model_dump()}
        if browser:
            try:
                self._bundle.wait()
                # One heavy drawing job at a time, text reels included.
                with self._browser:
                    timing = timer.run(
                        "Rendering", render_text_reel, record["drawn"], folder, video,
                        ffmpeg=self.config.ffmpeg_bin,
                    )
                record.update(render_ms=timing.get("ms"), drawn_by=timing)
                # Late enough in the first scene for everything on it to have arrived.
                record["rendered"] = first_frame_jpeg(
                    video, cover, ffmpeg=self.config.ffmpeg_bin, at=drawn.scenes[0].seconds * 0.8
                )
            except DesignedRenderError as exc:
                self.db.log_event(reel_id, "designed_render_failed", {"error": str(exc)[:1200]})
        if record.get("rendered"):
            with Image.open(cover) as frame:
                visuals = [BeatVisual(frame.convert("RGB"), "card") for _ in plan.beats]
        else:
            # Without the browser only the plain cards can be drawn, as stills.
            if browser or deck.screen != "paper":
                record["fallback"] = True
            cuts = [builder.card_cut(drawn, i, beat.text) for i, beat in enumerate(plan.beats)]
            timer.run(
                "Rendering", render_reel,
                cuts, CaptionTrack([]), video, subject=plan.subject, overlays=(),
                ffmpeg=self.config.ffmpeg_bin, first_frame=cover,
            )
            visuals = [BeatVisual(c.image, "card") for c in cuts]
        # A line that needed longer to read makes this reel longer than the template.
        total = sum(s.seconds for s in drawn.scenes)
        checks, info = timer.run(
            "Video checks", qa.check_media,
            video, template.model_copy(update={"max_seconds": max(template.max_seconds, total)}),
            ffmpeg=self.config.ffmpeg_bin, ffprobe=self.config.ffprobe_bin
        )
        if not record.get("rendered"):
            checks.extend(frame_check.check_label(cover, plan.subject))
        return timer.run(
            "Packaging", self._package,
            reel, row, template, plan, "builder", folder, visuals,
            music_record={"mode": "effects" if drawn.sounds and record.get("rendered") else "none"},
            design_record=record,
            findings=facts + checks, media_info=info,
        )

    def _package(
        self,
        reel: dict[str, Any],
        template_row: dict[str, Any] | None,
        template: TemplateSpec,
        plan: ReelPlan,
        source: str,
        folder: Path,
        visuals: list[BeatVisual],
        *,
        music_record: dict[str, Any],
        design_record: dict[str, Any],
        findings: list[Finding],
        media_info: dict[str, Any],
        hook_asset: dict[str, Any] | None = None,
        frames: dict[str, Any] | None = None,
        needs_look: bool = False,
        voiceless: bool = False,
    ) -> dict[str, Any]:
        reel_id = reel["id"]
        placeholders = sorted(
            {
                u["asset_id"]
                for v in visuals
                for u in v.used
                if "placeholder" in (self.bank.require(u["asset_id"]).get("flags") or [])
            }
        )
        # A drawn reel may not show its pictures at all: only judge the ones on screen.
        shown = design_record.get("pictures", range(len(visuals)))
        weak = [
            planned.role
            for i, (planned, v) in enumerate(zip(plan.beats, visuals, strict=True))
            if i in shown
            and any("weak_match" in (d.get("flags") or []) for d in v.decisions)
        ]
        (folder / "captions.txt").write_text(_captions_text(plan, template), encoding="utf-8")
        recipe = self._recipe(
            reel, template_row, template, plan, source, visuals, hook_asset, music_record
        )
        if source == "builder":
            recipe["models"] = {"writer": self.writer.model, "images": "local typography"}
        if design_record.get("fallback"):
            needs_look = True
            findings.append(
                Finding(
                    "design",
                    "blocker",
                    "The browser renderer failed. This preview uses the classic layout "
                    "and may be missing animation. Check Chrome or Chromium and try again.",
                )
            )
        elif design_record.get("weaker"):
            needs_look = True
            findings.append(
                Finding(
                    "design",
                    "blocker",
                    "The art director could not design this reel, so it uses the simpler "
                    f"built-in design. Try again. Reason: {design_record['weaker']}",
                )
            )
        if design_record.get("unwatched"):
            needs_look = True
            findings.append(
                Finding(
                    "preview",
                    "warning",
                    "The app could not look over the pictures before drawing this reel, so nothing "
                    f"unclear was redrawn. Watch it closely. Reason: {design_record['unwatched']}",
                )
            )
        if design_record.get("still_scenes"):
            needs_look = True
            findings.append(
                Finding(
                    "animation",
                    "blocker",
                    "This was meant to be an animation, but "
                    f"{len(design_record['still_scenes'])} of its {len(plan.beats)} scenes have "
                    "nothing drawn that moves.",
                )
            )
        if source == "built-in" and not self.writer.enabled:
            findings.append(
                Finding(
                    "script",
                    "warning",
                    "Made from the built-in drafts because no AI writer key is set. "
                    "Add one in Settings for a written script and design.",
                )
            )
        unclear = intent.warning(design_record, plan.intention)
        if unclear:
            missed = (intent.last(design_record) or {}).get("lands") == 0
            needs_look = needs_look or missed
            findings.append(Finding("intention", "blocker" if missed else "warning", unclear))
        if "opening_check" not in design_record and self.writer.enabled:
            design_record["opening_check"] = self._opening_of(folder, plan, reel)
        if untold := opening.warning(design_record.get("opening_check"), plan.subject):
            needs_look = True
            findings.append(Finding("opening", "warning", untold))
        if short := good_enough.warning(design_record.pop("not_good_enough", None) or []):
            needs_look = True
            findings.append(Finding("pictures", "warning", short))
            self.db.log_event(reel_id, "pictures_poor", {"why": short})
        sharing = sum(
            any(d.get("reason") == SHARED_FOR_BUDGET for d in v.decisions) for v in visuals
        )
        if sharing:
            cap = self.maker.spend.reel_cap_of(reel_id) * 100
            findings.append(
                Finding(
                    "pictures",
                    "warning",
                    f"{sharing} of its {len(visuals)} scenes "
                    f"{'uses' if sharing == 1 else 'use'} the picture from the scene before. "
                    f"New pictures for all of them would go over the {cap:.0f}p limit for one reel.",
                )
            )
        silent = self._voice_failed.pop(reel_id, None)
        if voiceless:
            needs_look = True
        if voiceless or silent:
            why = f"The narrator could not record. {silent}" if silent else "Nobody speaks in it."
            findings.append(Finding("narration", "blocker" if voiceless else "warning", why))
        recipe["design"] = design_record
        self._sound_state.pop(reel_id, None)
        recipe["narration"] = self._narration_record(self._voices.pop(reel_id, None), plan)
        self._quick.discard(reel_id)
        (folder / "recipe.json").write_text(
            json.dumps(recipe, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        findings += qa.check_package(
            folder, plan, placeholders=placeholders, weak_matches=weak
        )
        blockers = [f for f in findings if f.severity == "blocker"]
        report = {
            "findings": [f.as_dict() for f in findings],
            "media": media_info,
            "frames": frames or {},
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
        status = "needs_look" if needs_look else "failed" if blockers else "ready"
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
    def _opening_of(self, folder: Path, plan: ReelPlan, reel: dict[str, Any]) -> dict[str, Any] | None:
        """The finished video's first second, for a kind of reel that wasn't looked at on the way."""

        page = self.db.one("SELECT * FROM pages WHERE id = ?", (reel["page_id"],)) if reel["page_id"] else None
        with tempfile.TemporaryDirectory(prefix="opening-") as tmp:
            frames = [
                out
                for n, at in enumerate((0.1, 0.9))
                if first_frame_jpeg(folder / "reel.mp4", out := Path(tmp) / f"{n}.jpg", ffmpeg=self.config.ffmpeg_bin, at=at)
            ]
            if not frames:
                return None
            return opening.of_pictures(
                self.writer, plan, page, frames, reel_id=reel["id"], budget=self.maker.spend.reel_left_gbp(reel["id"])
            )

    def _context(
        self, template: TemplateSpec | None, page: dict[str, Any] | None, reel_id: str
    ) -> PlanContext:
        cast: dict[str, dict[str, Any]] = {}
        if page and template:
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
            "SELECT id, plan FROM reels WHERE (page_id IS ? OR page_id IS ?) AND id != ?"
            " AND status NOT IN ('failed', 'killed') AND plan != '{}'"
            " ORDER BY created_at DESC LIMIT 40",
            (page["id"] if page else None, own, reel_id),
        )
        redone = self._goes_before(reel_id)
        from .outcomes import ideas
        from .variety import history

        # Whoever writes, judges or designs the reel never hears how finely it will be drawn.
        brief = {
            k: v
            for k, v in (self.db.get_setting(f"reel_brief:{reel_id}") or {}).items()
            if k != "quality"
        }
        return PlanContext(
            result_ideas=ideas(self.db, page["id"]) if page else [],
            page=page,
            cast=cast,
            known_settings=sorted(settings, key=lambda s: -settings[s]),
            recent_hooks=[
                r["plan"].get("hook", "")
                for r in recent
                if r["id"] not in redone and isinstance(r["plan"], dict) and r["plan"].get("hook")
            ],
            feed_hooks=self._feed_hooks(template, reel_id) if template else [],
            feed_openings=self._feed_openings(template, reel_id),
            feed_lessons=[*scrollers.standouts(self.db, own)[:5], *scrollers.advice(self.db, own)],
            brief=storyline.with_history(self.db, brief, reel_id),
            seed=reel_id,
            previous={k: v for k, v in history(self.db, own, reel_id).items() if k not in redone},
            # Fetched the first time, before a script is paid for: without them none is written.
            texts=faith.texts(self.config.data_dir) if faith.applies(page) else None,
        )

    def _goes_before(self, reel_id: str) -> set[str]:
        """The reels this one is made again from. It is asked for on the same topic, so being like them is
        not repeating: held against them it would be sent back, and paid for, until it was another story."""

        out: set[str] = set()
        old = self.db.get_setting(f"redo_of:{reel_id}")
        while old and old not in out:
            out.add(str(old))
            old = self.db.get_setting(f"redo_of:{old}")
        return out

    def _known_cast(
        self, ctx: PlanContext, page: dict[str, Any] | None, reel_id: str, kind: str
    ) -> dict[str, dict[str, Any]]:
        """Who this page has drawn before, for a drawn reel that may want one of them back."""

        if kind != "animation" or not page:
            return {}
        story = ctx.brief.get("storyline")
        before = (
            [r["id"] for r in storyline.reels_of(self.db, str(story.get("id")), before=reel_id)]
            if isinstance(story, dict)
            else []
        )
        return ensemble.known(self.db, page["id"], before)

    def _returning(self, ctx: PlanContext, reel_id: str) -> str:
        return storyline.drawn_before(self.db, self.config.files_dir, ctx.brief, reel_id)

    def _feed_openings(self, template: TemplateSpec | None, reel_id: str) -> list[dict[str, str]]:
        if self.eyes is None or not hasattr(self.eyes, "openings_for"):
            return []
        try:
            reel = self.get(reel_id) or {}
            scope = self._niche_scope(template, reel) if template else {}
            niche = scope.get("niche") or self.page_niche(reel.get("page_id")) or ""
            borrow = getattr(self.eyes, "borrowed", None)
            npc = scrollers.owner(self.db, reel.get("page_id"))
            others = borrow(reel_id, niche=niche, npc=npc) if borrow else []
            if template is None:
                return others
            ours = self.eyes.openings_for(reel.get("template_id") or "", **scope)
            return [*ours[: 5 - len(others)], *others]
        except Exception:  # noqa: BLE001 - the eyes only advise; never stop a reel
            return []

    def _feed_hooks(self, template: TemplateSpec, reel_id: str) -> list[str]:
        if self.eyes is None:
            return []
        reel = self.get(reel_id) or {}
        template_id = reel.get("template_id") or ""
        try:
            return self.eyes.hooks_for(template_id, **self._niche_scope(template, reel))
        except Exception:  # noqa: BLE001 - the eyes only advise; never stop a reel
            return []

    def _niche_scope(self, template: TemplateSpec, reel: dict[str, Any]) -> dict[str, Any]:
        """Learn from the page's own niche. An open canvas and the any-page templates name
        none, and used to study every page's reels: a founders page was shown recipes."""

        niche = template.niche or self.page_niche(reel.get("page_id")) or ""
        kin = set(self.mix_templates(reel.get("page_id"))) if niche else None
        return {"niche": niche, "kin": kin, "npc": scrollers.owner(self.db, reel.get("page_id"))}

    def _all_drawn(self, ctx: PlanContext, template: TemplateSpec) -> bool:
        """An animation reel the browser will draw: it never shows a picture or a clip."""

        from content_lab_factory.render import designed as designed_render
        from content_lab_factory.studio.formats import kind_of

        return telling.films(ctx.brief) or (
            str(ctx.brief.get("kind") or kind_of(template)) == "animation"
            and not _still_pictures(template)
            and self.db.get_setting("designed_reels") is not False
            and designed_render.available()
        )

    def _picture_budget(
        self, reel_id: str, beats: int, *, designed: bool = True
    ) -> PictureBudget:
        """Plan after script costs are known. Keep room for both frame inspections, and for
        the art director when one will design the reel."""
        spend = self.maker.spend
        price = self.maker.estimate_gbp(1)
        count = MAX_NEW_IMAGES_PER_REEL
        if not self.maker.is_placeholder:
            reserve = 0.0
            if self.writer.enabled:
                reserve = 2 * frame_check.PASS_LIMIT
                # Leave room for the art director when the selected model fits.
                if designed and self.db.get_setting("designed_reels") is not False:
                    left = spend.reel_left_gbp(reel_id) - reserve - price
                    _, design = art.design_cost(self.writer, left)
                    if design <= left:
                        reserve += design
            while count and not spend.would_allow(count * price + reserve, subject=reel_id):
                count -= 1
        self.db.log_event(
            reel_id,
            "picture_budget",
            {"pictures": count, "beats": beats, "max_gbp": round(count * price, 6)},
        )
        return PictureBudget(count, beats)

    def _pictures(
        self,
        plan: ReelPlan,
        template: TemplateSpec,
        ctx: PlanContext,
        page: dict[str, Any] | None,
        reel_id: str,
        counts: list[int],
        beat: float,
        stock: bool,
    ) -> tuple[list[BeatVisual], list[str]]:
        # Resolve in script order so compatibility, avoid lists and shared shots
        # keep their meaning. Only independent purchases run concurrently.
        needed = [
            i
            for i, spec in enumerate(template.beats)
            if stock or i == 0 or spec.shot.picture == "new"
        ]
        if self._all_drawn(ctx, template):
            # The art director draws this reel: a bought picture would never be on screen.
            return [_drawn_backdrop(reel_id, b) for b in plan.beats], []
        new_shots = sum(i == 0 or template.beats[i].shot.picture == "new" for i in needed)
        # Still pictures tell the story: a scene without its own picture stays on the one
        # before it (with a new camera move) and never borrows one of something else.
        still = _still_pictures(template)
        budget = self._picture_budget(reel_id, new_shots, designed=not still)
        buying: set[int] = set()
        if still:
            missing = [
                i
                for i in needed
                if self.resolver.resolve(
                    self._scene_slot(plan.beats[i], template, ctx, page), can_create=True
                ).decision
                == "create"
            ]
            buying = _spread(missing, budget.left)
        chosen: list[str] = []
        parts = {}
        for i in needed:
            if still:
                budget = PictureBudget(int(i in buying), 1)
            part = self._visual(
                plan.beats[i],
                template.beats[i],
                template,
                ctx,
                page,
                reel_id,
                chosen,
                budget,
                stock_seconds=counts[i] * beat if stock else 0,
                share_on_miss=i > 0 and (still or template.beats[i].shot.picture != "new"),
            )
            if part is None:  # no stock clip or picture, use the planned shared shot
                continue
            if i == 0 or template.beats[i].shot.picture == "new":
                budget.beats_left -= 1
            if isinstance(part, BeatVisual):
                chosen.extend(u["asset_id"] for u in part.used)
            parts[i] = part

        visuals: list[BeatVisual] = []
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="pictures") as pool:
            jobs = {
                i: pool.submit(copy_context().run, self._buy, part, reel_id)
                for i, part in parts.items()
                if isinstance(part, PictureOrder)
            }
            for i, (planned, spec) in enumerate(zip(plan.beats, template.beats, strict=True)):
                if i not in parts:
                    same = visuals[0] if spec.shot.picture == "first" else visuals[-1]
                    visuals.append(
                        same.shared(spec.shot.picture, SHARED_FOR_BUDGET if still else "")
                    )
                    continue
                visual = parts[i]
                if isinstance(visual, PictureOrder):
                    order = visual
                    try:
                        res = jobs[i].result()
                        visual = self._still(res, spec.shot.route, template, order.decisions)
                    except (SpendBlocked, ImageProviderError) as exc:
                        if still and visuals and not isinstance(exc, ImageBusy):
                            visuals.append(visuals[-1].shared("previous", f"{exc}"))
                            continue
                        # Retry the bank without authorizing another purchase.
                        visual = self._visual(
                            planned,
                            spec,
                            template,
                            ctx,
                            page,
                            reel_id,
                            chosen,
                            PictureBudget(0, 0),
                            retry=True,
                        )
                        assert isinstance(visual, BeatVisual)
                        if isinstance(exc, ImageBusy) and not visual.used:
                            raise
                        visual.decisions.insert(0, {"decision": "none", "reason": str(exc)})
                    chosen.extend(u["asset_id"] for u in visual.used)
                if (
                    not stock
                    and visual.clip is None
                    and visual.source_asset
                    and not _still_pictures(template)
                ):
                    self._animate(visual, planned, template, page, reel_id)
                visuals.append(visual)
        return visuals, chosen

    def _buy(self, order: PictureOrder, reel_id: str) -> Resolution:
        res = order.resolution
        slot = res.slot
        # AssetMaker atomically reserves against both caps, including calls
        # already running. References also belong to this reel's budget.
        asset = self.maker.make(
            kind=slot.kind,
            description=slot.description,
            tags=slot.tags,
            cast_ids=list(slot.cast_ids),
            reference_asset_ids=order.references,
            page_id=slot.page_id,
            style=order.style,
            status="approved",
            extra_flags=["unreviewed"],
            purpose="make_asset",
            subject=reel_id,
        )
        res.asset_id = asset["id"]
        res.reason = f"made {asset['id']} and saved it to the bank for reuse"
        return res

    def _resolve_or_make(
        self,
        slot: Slot,
        *,
        chosen: list[str],
        reel_id: str,
        budget: PictureBudget,
        style: str,
        optional: bool = False,
    ) -> Resolution:
        res = self.resolver.resolve(
            slot,
            chosen=chosen,
            can_create=budget.left > (budget.beats_left if optional else 0),
            seed=reel_id,
        )
        if res.decision != "create":
            return res
        budget.left -= 1
        try:
            return self._buy(PictureOrder(res, style), reel_id)
        except (SpendBlocked, ImageProviderError) as exc:
            fallback = self.resolver.resolve(
                slot,
                chosen=chosen,
                seed=reel_id,
            )
            if isinstance(exc, ImageBusy) and not fallback.asset_id:
                fallback.flags.append("gemini_busy")
            fallback.reason = f"could not make a new one ({exc}); {fallback.reason}"
            return fallback

    def _still(
        self, res: Resolution, route: str, template: TemplateSpec, decisions: list[dict[str, Any]]
    ) -> BeatVisual:
        assert res.asset_id
        return BeatVisual(
            open_rgb(self._path(res.asset_id)),
            route,
            [
                {
                    "asset_id": res.asset_id,
                    "role": res.slot.role,
                    "decision": res.decision,
                    "transform": res.transform,
                }
            ],
            [*decisions, res.as_dict()],
            self._transform(template, res.transform),
            source_asset=res.asset_id,
        )

    @staticmethod
    def _scene_slot(
        planned: Any,
        template: TemplateSpec,
        ctx: PlanContext,
        page: dict[str, Any] | None,
        avoid: Sequence[str] = (),
    ) -> Slot:
        """The finished picture a scene asks for."""

        shot = planned.shot
        cast_ids = [ctx.cast[r]["id"] for r in shot.cast_roles if r in ctx.cast]
        tags = {"setting": shot.setting_tags, "mood": shot.mood_tags}
        if template.faceless:
            tags["shot"] = ["faceless"]
            if getattr(shot, "dish", ""):
                tags["dish"] = [shot.dish.strip().lower()]
        cast_words = ", ".join(
            f"{r} ({ctx.cast[r]['name']})" if r in ctx.cast else r for r in shot.cast_roles
        )
        description = f"{shot.setting}. {shot.action}" + (
            f" People: {cast_words}." if cast_words else ""
        )
        return Slot(
            role="scene",
            kind="scene",
            tags=tags,
            cast_ids=cast_ids,
            description=description,
            page_id=page["id"] if page else None,
            avoid_ids=avoid,
            # A page's own cast is matched by who is in the picture, over text that tells the
            # story. Any other scene picture has to show what the script says happens.
            shows="" if cast_ids else shot.action,
        )

    def _visual(
        self,
        planned: Any,
        spec: BeatSpec,
        template: TemplateSpec,
        ctx: PlanContext,
        page: dict[str, Any] | None,
        reel_id: str,
        chosen: list[str],
        budget: PictureBudget,
        *,
        stock_seconds: float = 0,
        retry: bool = False,
        share_on_miss: bool = False,
    ) -> BeatVisual | PictureOrder | None:
        page_id = page["id"] if page else None
        shot = planned.shot
        avoid = [*chosen]
        scene_slot = self._scene_slot(planned, template, ctx, page, avoid)
        if retry and not _still_pictures(template):
            # No new picture can be made right now, so a related one is the best there is.
            scene_slot = replace(scene_slot, shows="")
        cast_ids, tags = list(scene_slot.cast_ids), dict(scene_slot.tags)
        description = scene_slot.description
        style = ", ".join(
            filter(
                None,
                [template.visual_style, ((page or {}).get("dna") or {}).get("visual_style", "")],
            )
        )
        decisions: list[dict[str, Any]] = []
        used: list[dict[str, Any]] = []
        route = spec.shot.route
        # Video first: a real clip beats any still, and a bank or stock clip costs nothing.
        # A still-pictures template never swaps a picture for video.
        if (
            not retry
            and not _still_pictures(template)
            and (stock_seconds or route == "scene_still" or template.faceless)
        ):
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
            if stock_seconds and share_on_miss:
                return None

        if route == "scene_still":
            res = self.resolver.resolve(
                scene_slot,
                chosen=chosen,
                can_create=budget.left > 0,
                seed=reel_id,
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
                buy_place = budget.left > budget.beats_left and (
                    self.maker.is_placeholder
                    or len(self.bank.list(kind="background", page_id=page_id, limit=STARTER_SET))
                    < STARTER_SET
                )
                if not cast_ids:
                    bg = Resolution(place, "none", None, reason="no cast: no place reference")
                elif buy_place:
                    bg = self._resolve_or_make(
                        place,
                        chosen=chosen,
                        reel_id=reel_id,
                        budget=budget,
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
                budget.left -= 1
                return PictureOrder(res, style, refs, decisions)
            if res.asset_id:
                return self._still(res, route, template, decisions)
            if share_on_miss and _still_pictures(template):
                return None
            decisions.append(res.as_dict())
            route = "composite" if cast_ids else "background_only"

        place = Slot(
            role="place",
            kind="background",
            tags=tags,
            description=description if template.faceless else shot.setting,
            page_id=page_id,
            avoid_ids=avoid,
        )
        if route == "background_only":
            bg = self.resolver.resolve(
                place, chosen=chosen, can_create=budget.left > 0, seed=reel_id
            )
            if bg.decision == "create":
                budget.left -= 1
                return PictureOrder(bg, style, decisions=decisions)
            if bg.asset_id:
                return self._still(bg, route, template, decisions)
        else:
            bg = self._resolve_or_make(
                place, chosen=chosen, reel_id=reel_id, budget=budget, style=style
            )
        decisions.append(bg.as_dict())
        if not bg.asset_id:
            if "gemini_busy" in bg.flags:
                raise ImageBusy(gemini.RETRY_MESSAGE)
            # Never borrow an unapproved, wrong-cast or wrong-dish picture.
            # A local backdrop works for both the browser and the classic editor.
            tint = hashlib.sha256(f"{reel_id}|{planned.role}|{shot.setting}".encode()).digest()
            light = tuple(65 + v % 56 for v in tint[:3])
            image = ImageOps.colorize(Image.linear_gradient("L"), light, (16, 18, 24))
            decisions.append(
                {
                    "decision": "draw",
                    "role": "place",
                    "flags": ["weak_match"],
                    "reason": f"No suitable picture for {planned.role} within the budget. "
                    "Drew a background locally at no cost.",
                }
            )
            return BeatVisual(
                image.resize((1080, 1920)),
                "background_only",
                decisions=decisions,
                transform=self._transform(template, {}),
            )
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
                    budget=budget,
                    style=style,
                    optional=True,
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
                    "drawn": visual.route == "background_only"
                    and not visual.source_asset
                    and not visual.clip,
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
        wanted = copied.music(copied.of_reel(self.db, reel_id))
        picked = (wanted or {}).get("asset_id")
        if (_still_pictures(template) and not picked) or (wanted and wanted["want"] == "none"):
            # Still pictures promise no music: the narrator and real scene sounds only.
            music_path, music = None, {}
        else:
            music_path, music = self._music(plan, template, page, reel_id, work, chosen, total)
        design = director.design(
            template=template,
            # A style that was picked says itself whether there is music.
            plan_mood=(wanted or {}).get("mood") or plan.music_mood,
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
            voice=self._voice_track(reel_id, spans),
        )
        record = director.describe(design, used, [how for _w, how in heard])
        result = {**music, **record, "sounds": used, "note": template.sound.note}
        # Kept so a designed render can re-score the sound to its own scenes.
        self._sound_state[reel_id] = {
            "design": design,
            "total": total,
            "story": [f"{b.shot.action}. {b.shot.setting}" for b in plan.beats],
            "music": music_path,
            "page_id": page_id,
            "niche": template.niche,
            "heard_by": [how for _w, how in heard],
            "work": work,
            "record": result,
            "spans": spans,
        }
        return out, result

    def _known_look(
        self, ctx: PlanContext, page: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        """The style known before the reel is designed (the narrator records first)."""

        return styles.get(self.db, ctx.brief.get("style")) or styles.home(self.db, page)

    # ---- narration -------------------------------------------------------------------
    def _narrate(
        self,
        plan: ReelPlan,
        page: dict[str, Any] | None,
        reel_id: str,
        kind: str,
        folder: Path,
        source: str = "claude",
        look: dict[str, Any] | None = None,
        quick: bool = False,
        afresh: bool = False,
        buy: bool = True,
    ) -> list[dict[str, Any] | None]:
        """Record each beat's spoken line. Any failure leaves the reel unnarrated (captions
        still tell the story), never half-narrated. ``look``: the visual style the reel is
        heading for, which the narrator's tone follows. ``afresh``: a take whose recording
        wasn't kept is bought again. ``buy`` off: only what is kept, or it fails."""

        self._voice_failed.pop(reel_id, None)
        silent: list[dict[str, Any] | None] = [None] * len(plan.beats)
        if kind == "real" or self.db.get_setting("narration") == "off":
            return silent
        speaker = voice_provider.build_voice(self.config)
        if speaker is None:
            return silent
        # Beats with nothing to say play on sound alone, and a written script with no spoken
        # lines at all stays unnarrated on purpose. Only the built-in drafter (which writes
        # no `say`) is narrated from its screen lines.
        spoken = [b.say.strip() for b in plan.beats]
        drafted = source == "built-in" and not any(spoken)
        lines = [b.text.strip() for b in plan.beats] if drafted else spoken
        told = [[talk.Turn("", t)] if t else [] for t in lines] if drafted else [talk.of(plan, i) for i in range(len(plan.beats))]  # fmt: skip
        if not any(lines):
            return silent
        if quick:
            for turn in (t for ts in told for t in ts if t.rest):
                turn.rest = min(turn.rest or 0.0, voice_provider.QUICK_PAUSE)
        lot = self.db.get_setting(f"voices_of:{reel_id}") or reel_id
        seed = (page or {}).get("id") or lot
        narrator = self.db.get_setting(f"narrator_voice:{seed}") or voice_provider.pick_voice(seed)
        theirs = copied.voice(copied.of_reel(self.db, reel_id))
        narrator = theirs["name"] or narrator
        voice_of = talk.cast_voices(plan, narrator, seed=lot)
        sounds = {v.who.strip(): v.sounds for v in plan.voices}
        over = [" ".join(t.text for t in ts if not t.who) for ts in told]
        directions = delivery.direct(theirs["talks"] or plan.voice_style, over, look, theirs["pace"], quick=quick)
        spend = self.maker.spend

        takes = self.config.files_dir / "voice-takes" / reel_id
        # The configured models, before any beat drops one it can't use mid-reel.
        models = list(speaker.models)

        def one(i: int, n: int, turn: talk.Turn) -> dict[str, Any]:
            text = turn.text
            path = folder / f"voice-{i}-{n}.wav"
            name = voice_of.get(turn.who, narrator)
            style = (
                delivery.speak(sounds.get(turn.who, ""), turn.how, text) if turn.who else directions[i]
            )
            # A retry of this reel (pictures busy, a restart) says the same line in the same
            # voice and style: reuse the take already paid for instead of buying it again.
            key = hashlib.sha256(
                json.dumps([models, name, style, text]).encode()
            ).hexdigest()[:32]
            hurry = not turn.who or (len(text.split()) > 4 and not turn.how)

            def ready(raw: bytes) -> bytes:
                return voice_provider.tighten(raw, text, ffmpeg=self.config.ffmpeg_bin, hurry=hurry, pace=theirs["pace"], quick=quick)

            kept = _kept_take(takes, key)
            if kept is not None and (takes / f"{key}.raw").is_file():
                # Worked on again from the recording itself, so a fix to that reaches it too.
                wav = ready((takes / f"{key}.raw").read_bytes())
                path.write_bytes(wav)
                return {"path": str(path), "text": text, **kept, "seconds": voice_provider.wav_seconds(wav), "reused": True}
            if kept is not None and not afresh:
                shutil.copyfile(takes / f"{key}.wav", path)
                return {"path": str(path), "text": text, **kept, "reused": True}
            if not buy:
                raise voice_provider.VoiceError("that line's recording is gone")
            token = spend.authorize(
                provider="gemini",
                model=speaker.models[0],
                purpose="narration",
                estimate_gbp=spend.to_gbp(voice_provider.estimate_usd(text)),
                subject=reel_id,
            )
            try:
                said = speaker.speak(text, voice=name, style=style)
            except Exception:
                spend.release(token)
                raise
            spend.record(
                provider="gemini",
                model=said.model,
                purpose="narration",
                cost_usd=said.cost_usd,
                units={"seconds": round(said.seconds, 2), "input_tokens": said.input_tokens},
                subject=reel_id,
                reservation=token,
            )
            # Dead air trimmed and a slow read brought up to a brisk pace (pitch kept).
            # Somebody told how to say it ("slowly, not believing it") takes the time that takes.
            wav = ready(said.wav)
            seconds = voice_provider.wav_seconds(wav)
            path.write_bytes(wav)
            _keep_take(takes, key, wav, raw=said.wav, meta={"seconds": seconds, "model": said.model})
            return {"path": str(path), "seconds": seconds, "text": text, "model": said.model}

        try:
            jobs = [
                [self._line_pool.submit(one, i, n, t) for n, t in enumerate(ts)]
                for i, ts in enumerate(told)
            ]
            wait([j for js in jobs for j in js])  # the good ones are kept even when one is lost
            takes_of = [[j.result() for j in js] for js in jobs]
        except (voice_provider.VoiceError, SpendBlocked) as exc:
            self.db.log_event(reel_id, "narration_failed", {"error": str(exc)[:400]})
            self._voice_failed[reel_id] = str(exc)[:400]
            return silent
        voices: list[dict[str, Any] | None] = []
        for i, (ts, got) in enumerate(zip(told, takes_of, strict=True)):
            if not got:
                voices.append(None)
                continue
            path = folder / f"voice-{i}.wav"
            if len(got) == 1 and not ts[0].rest:
                shutil.copyfile(got[0]["path"], path)
                spans = [(0.0, got[0]["seconds"])]
            else:
                wav, spans = talk.join([Path(g["path"]).read_bytes() for g in got], [t.who for t in ts], [t.rest for t in ts])
                path.write_bytes(wav)
            voices.append(
                {
                    **got[0],
                    "path": str(path),
                    "text": " ".join(t.text for t in ts),
                    "seconds": spans[-1][0] + spans[-1][1],
                    "voice": narrator if not ts[0].who else voice_of[ts[0].who],
                    "direction": directions[i],
                    "turns": [
                        {"who": t.who, "text": t.text, "start": a, "seconds": s,
                         "voice": voice_of.get(t.who, narrator)}
                        for t, (a, s) in zip(ts, spans, strict=True)
                    ],
                }
            )  # fmt: skip
        return voices

    def read_aloud(self, reel_id: str) -> dict[str, Any]:
        """A finished reel's narration alone, through every step a new reel's goes through, as
        ``voice.wav`` beside its video, which stays as it is. Only lines whose recording wasn't
        kept are paid for, inside the reel's own limit."""

        reel = self.require(reel_id)
        brief = self.db.get_setting(f"reel_brief:{reel_id}") or {}
        design = (reel.get("recipe") or {}).get("design") or {}
        if not reel.get("package_dir") or design.get("kind") != "animation" or not reel.get("plan"):
            raise ReelError("Only a finished narrated reel can be read aloud again.")
        if not self._reading.acquire(blocking=False):
            raise ReelError("Another reel is being read aloud. Try again in a minute.")
        try:
            saved = dict(reel["plan"])
            source = saved.pop("source", "claude")
            plan = ReelPlan.model_validate(saved)
            page = self.db.one("SELECT * FROM pages WHERE id = ?", (reel["page_id"],)) if reel["page_id"] else None
            quick = hardly_pauses(brief, copied.voice(copied.of_reel(self.db, reel_id))["pace"])
            look = None if quick else styles.get(self.db, brief.get("style")) or styles.home(self.db, page)
            before = self._spent(reel_id)
            with tempfile.TemporaryDirectory() as tmp:
                voices = self._narrate(plan, page, reel_id, "animation", Path(tmp), source, look, quick, afresh=True)
                spent = self._spent(reel_id)
                self._set(reel_id, cost_gbp=spent)
                if lost := self._voice_failed.pop(reel_id, None):
                    raise ReelError(f"The narrator could not record: {lost}")
                if not any(voices):
                    raise ReelError("This reel has no narrator.")
                beat = 0.1
                _, per = self._timing(
                    plan, canvas.open_canvas(canvas.blank_animation()), beat,
                    [v["seconds"] if v else 0.0 for v in voices], talk.rests(plan, quick=quick),
                )
                starts = [sum(per[:i]) * beat + 0.15 for i in range(len(per))]
                out, _ = director.mix(
                    director.Design("silent"), total=sum(per) * beat, shelf=self.shelf, music=None,
                    out=Path(tmp) / "voice-alone.wav", page_id=reel["page_id"], reel_id=reel_id, ffmpeg=self.config.ffmpeg_bin,
                    voice=[(at, Path(v["path"])) for at, v in zip(starts, voices, strict=True) if v],
                )
                if out is None:
                    raise ReelError("The voice could not be put together.")
                shutil.copyfile(out, self.config.files_dir / reel["package_dir"] / "voice.wav")
        finally:
            self._reading.release()
        self.db.log_event(reel_id, "read_aloud", {"cost_gbp": round(spent - before, 4)})
        return {"seconds": round(sum(per) * beat, 1), "cost_gbp": round(spent - before, 4)}

    def new_voice(self, reel_id: str, read_in: str, *, check: bool = False) -> dict[str, Any]:
        """Put the reading kept with ``read_in`` (read_aloud) into a finished Real clips reel with the same words.
        Its picture is copied as it is and its sounds are the same ones at the same moments: free, and nobody is
        asked anything. ``check``: only say how near each word comes to where the old voice said it."""

        reel, other = self.require(reel_id), self.require(read_in)
        design, sound = (reel.get("recipe") or {}).get("design") or {}, (reel.get("recipe") or {}).get("sound") or {}
        if not self.clips_of(reel) or not reel.get("package_dir") or reel["status"] in ("approved", "posted"):
            raise ReelError("Only a finished Real clips reel that isn't approved yet can get another voice.")
        if sound.get("layers") or sound.get("music_style") or sound.get("track"):
            raise ReelError("This reel has more under its voice than can be put back.")
        saved = {k: v for k, v in reel["plan"].items() if k != "source"}
        plan = ReelPlan.model_validate(saved)
        theirs = ReelPlan.model_validate({k: v for k, v in (other.get("plan") or {}).items() if k != "source"})
        lines = [talk.heard(plan, i) or plan.beats[i].text for i in range(len(plan.beats))]
        if lines != [talk.heard(theirs, i) or theirs.beats[i].text for i in range(len(theirs.beats))]:
            raise ReelError(f"{read_in} doesn't say the same words.")
        page = self.db.one("SELECT * FROM pages WHERE id = ?", (reel["page_id"],)) if reel["page_id"] else None
        seconds = [round(sum(c["seconds"] for c in b["cuts"]), 3) for b in reel["recipe"]["beats"]]
        starts, total = [sum(seconds[:i]) for i in range(len(seconds))], sum(seconds)
        folder = self.config.files_dir / reel["package_dir"]
        ffmpeg = self.config.ffmpeg_bin
        if not self._reading.acquire(blocking=False):
            raise ReelError("Another reel is being read aloud. Try again in a minute.")
        try:
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)

                def read(rid: str) -> list[dict[str, Any]]:
                    (work / rid).mkdir(exist_ok=True)
                    got = self._narrate(plan, page, rid, "animation", work / rid, str(reel["plan"].get("source")), None, True, buy=False)
                    if (lost := self._voice_failed.pop(rid, None)) or not all(got):
                        raise ReelError(f"The recording of {rid} isn't kept any more: {lost or 'no narrator'}")
                    return [v for v in got if v]

                # What is on screen goes by the first voice, whatever has been put in since.
                first = self.db.get_setting(f"words_at:{reel_id}")
                if not first:
                    first = [self._word_times(v, line, s) for v, line, s in zip(read(reel_id), lines, seconds, strict=True)]
                timed = [[(str(w), float(at)) for w, at in line] for line in first]
                parts = []
                for v, line, then, begins, s in zip(read(read_in), lines, timed, starts, seconds, strict=True):
                    now = [at - spoken_captions.VOICE_START for _, at in self._word_times(v, line, s)]
                    if len(now) != len(then):
                        raise ReelError("The two readings don't have the same words.")
                    parts += revoice.pieces(Path(v["path"]), now, [begins + at for _, at in then])
                revoice.place(parts, total)
                off = [o for p in parts for o in p["off"]]
                words = [w for line in timed for w, _ in line]
                worst = max(range(len(off)), key=lambda n: abs(off[n]))
                result = {
                    "words": len(words), "usually_off": round(sorted(map(abs, off))[len(off) // 2], 3), "most_off": round(abs(off[worst]), 3),
                    "late": [f"{w} {o:+.2f}" for w, o in zip(words, off, strict=True) if abs(o) > 0.15],
                    "stretched": [round(p["stretch"], 3) for p in parts], "pieces": len(parts),
                }  # fmt: skip
                faithful, said = faith.applies(page), " ".join(lines)
                extras = design.get("extras") or []
                shots = footage.on_the_words(self.clips_of(reel), timed, seconds)
                moments = pop_sounds.moments(timed, seconds, extras, shots, calm=pop_sounds.grave(said, faithful))
                sounds = self._pop_sounds(reel_id, reel["page_id"], extras + moments, faithful, said)
                heard = [(x["asset_id"], x["reason"]) for x in pop_sounds.heard(sounds)]
                result["same_sounds"] = _same_sounds(heard, [(x["asset_id"], x["reason"]) for x in sound.get("sounds") or []])
                if check:
                    return result | {"sounds": heard}
                if not result["same_sounds"]:
                    raise ReelError("Its sounds can't be put back as they were, so it was left alone.")
                if result["most_off"] > MOST_OFF:
                    raise ReelError(f"The new voice doesn't fit this picture: '{words[worst]}' would be {abs(off[worst]):.1f} s off.")
                mixed, _ = director.mix(
                    director.Design("silent"), total=total, shelf=self.shelf, music=None, out=work / "sound.wav",
                    page_id=reel["page_id"], reel_id=reel_id, ffmpeg=ffmpeg, voice=revoice.cut(parts, work, ffmpeg), extras=sounds,
                )
                if mixed is None:
                    raise ReelError("The new sound could not be put together.")
                made = work / "reel.mp4"
                remux(folder / "reel.mp4", mixed, made, total, ffmpeg)
                if not (folder / "reel-first-voice.mp4").exists():
                    shutil.copyfile(folder / "reel.mp4", folder / "reel-first-voice.mp4")
                try:
                    shutil.copyfile(made, folder / "reel.new.mp4")
                    (folder / "reel.new.mp4").replace(folder / "reel.mp4")
                except OSError as exc:
                    raise ReelError("The reel is being played or sent somewhere. Close it and try again.") from exc
            self.db.set_setting(f"words_at:{reel_id}", timed)
            takes = self.config.files_dir / "voice-takes"
            shutil.copytree(takes / read_in, takes / reel_id, dirs_exist_ok=True)  # cut again, it keeps this voice
        finally:
            self._reading.release()
        recipe = reel["recipe"] | {"narration": (reel["recipe"].get("narration") or {}) | {"read_in": read_in}}
        (folder / "recipe.json").write_text(json.dumps(recipe, indent=1, ensure_ascii=False), encoding="utf-8")
        self._set(reel_id, recipe=recipe)
        self._zip(folder, reel_id)
        self.db.log_event(reel_id, "new_voice", result | {"from": read_in})
        return result

    def _spoken(self, reel_id: str) -> list[float] | None:
        voices = self._voices.get(reel_id)
        if not voices or not any(voices):
            return None
        return [v["seconds"] if v else 0.0 for v in voices]

    def _voice_track(
        self, reel_id: str, spans: list[tuple[float, float]]
    ) -> list[tuple[float, Path]] | None:
        """Where each narration line starts: just after its beat begins."""

        voices = self._voices.get(reel_id)
        if not voices or not any(voices):
            return None
        return [
            (start + 0.15, Path(v["path"]))
            for (start, _end), v in zip(spans, voices, strict=False)
            if v
        ]

    def _own_lips(self, scene: dict[str, Any], take: dict[str, Any], names: list[str], reel_id: str) -> None:
        """A reel whose people speak: each mouth moves on that person's own lines and no others."""

        layers = scene.get("layers") or []
        own: dict[int, tuple[dict[str, Any], list[tuple[float, float]]]] = {}
        for t in take["turns"]:
            layer = talk.layer_of(t["who"], layers, names) if t["who"] else None
            if layer is not None:
                own.setdefault(id(layer), (layer, []))[1].append((t["start"], t["seconds"]))
        try:
            loud = voice_provider.mouth_envelope(
                take["path"], seconds=float(scene.get("seconds") or take["seconds"])
            )
        except (OSError, EOFError, ValueError) as exc:
            self.db.log_event(reel_id, "lip_sync_failed", {"error": str(exc)[:300]})
            return
        for layer in layers:
            if layer.get("kind") not in ("character", "animal"):
                continue
            mine = own.get(id(layer), (layer, []))[1]
            layer["voice"] = talk.mouth(loud, mine)
            if mine:
                talk.act_out(layer, mine)

    def _lip_sync(self, props: dict[str, Any], reel_id: str) -> None:
        """Whoever talks in a narrated scene, person or animal, says the narrator's words:
        their mouth follows the voice frame by frame. Anybody else goes on acting while the
        voice speaks over the picture (a sleeper who mouthed the narration looked wrong)."""

        voices = self._voices.get(reel_id) or []
        names = list(dict.fromkeys(t["who"] for v in voices if v for t in v.get("turns") or [] if t["who"]))  # fmt: skip
        for scene, v in zip(props.get("scenes") or [], voices, strict=False):
            if not v:
                continue
            if names:
                self._own_lips(scene, v, names, reel_id)
                continue
            speakers = [
                la
                for la in scene.get("layers") or []
                if la.get("kind") in ("character", "animal")
                and any(a.get("action") in SAYING for a in la.get("actions") or [])
            ]
            if not speakers:
                continue
            try:
                mouth = voice_provider.mouth_envelope(
                    v["path"], seconds=float(scene.get("seconds") or v["seconds"])
                )
                for speaker in speakers:
                    speaker["voice"] = mouth
            except (OSError, EOFError, ValueError) as exc:
                self.db.log_event(reel_id, "lip_sync_failed", {"error": str(exc)[:300]})

    @staticmethod
    def _word_times(
        take: dict[str, Any] | None, said: str, seconds: float
    ) -> list[tuple[str, float]]:
        """When each word of a scene is heard, for the pictures that come in on them."""

        if take and take.get("text"):
            try:
                pauses = voice_provider.pauses(take["path"])
            except (KeyError, OSError, EOFError, ValueError, wave.Error):
                pauses = []
            return spoken_captions.spoken_words(
                str(take["text"]), float(take.get("seconds") or 0), pauses, take.get("turns") or [], take.get("path")
            )
        room = max(0.4, seconds - spoken_captions.VOICE_START - 0.3)
        return spoken_captions.spoken_words(said, room)

    def _spoken_captions(self, props: dict[str, Any], reel_id: str, plan: ReelPlan) -> None:
        """Each narrated scene shows its spoken words as they are said (reels are watched
        with the sound off, and a different sentence on screen read like a book). With no
        voice take (narration off or failed) the script's words still show, at reading pace,
        so a spoken beat with no screen line never loses its words."""

        voices = list(self._voices.get(reel_id) or [])
        palette = list((props.get("direction") or {}).get("palette") or [])
        scenes = props.get("scenes") or []
        near: float | None = None
        # The first to speak has the usual colours, anybody after them their own.
        who = dict.fromkeys(t["who"] for v in voices if v for t in v.get("turns") or [])
        inks = {name: talk.INKS[min(n, len(talk.INKS) - 1)] for n, name in enumerate(who)}
        for i, scene in enumerate(scenes):
            v = voices[i] if i < len(voices) else None
            said = talk.heard(plan, i)
            pauses: list[tuple[float, float]] = []
            if v and v.get("text"):
                text, seconds = str(v["text"]), float(v.get("seconds") or 0)
                try:
                    pauses = voice_provider.pauses(v["path"])
                except (KeyError, OSError, EOFError, ValueError, wave.Error) as exc:
                    # The words then share the take by length alone, as they used to.
                    self.db.log_event(reel_id, "pauses_failed", {"error": str(exc)[:300]})
            elif said:
                text = said
                room = float(scene.get("seconds") or 0) - spoken_captions.VOICE_START - 0.3
                seconds = max(0.4, room)
            else:
                continue
            layers = scene.setdefault("layers", [])
            layer = spoken_captions.layer_for(
                text,
                seconds,
                layers,
                palette,
                camera=str(scene.get("camera") or ""),
                near=near,
                staged=art.staged(scene),
                pauses=pauses,
                wav=(v or {}).get("path") if v and v.get("text") else None,
                turns=[
                    {**t, "ink": inks[t["who"]][0], "lit": inks[t["who"]][1]}
                    for t in (v or {}).get("turns") or []
                ],
            )
            if layer is not None:
                near = float(layer["y"])
                layers.append(layer)

    @staticmethod
    def _narration_record(
        voices: list[dict[str, Any] | None] | None, plan: ReelPlan
    ) -> dict[str, Any]:
        if not voices or not any(voices):
            return {"on": False}
        first = next(v for v in voices if v)
        return {
            "on": True,
            "voice": first.get("voice"),
            "model": first.get("model"),
            "style": plan.voice_style,
            "lines": [v["text"] if v else "" for v in voices],
            "directions": [v.get("direction", "") if v else "" for v in voices],
            "seconds": round(sum(v["seconds"] for v in voices if v), 2),
            "speakers": {t["who"]: t["voice"] for v in voices if v for t in v.get("turns") or [] if t["who"]},
        }

    def _score_sound(
        self,
        reel_id: str,
        design_doc: dict[str, Any],
        base: Path | None,
        cues: list[list[dict[str, Any]]] | None = None,
        *,
        voice_only: bool = False,
        extras: list[dict[str, Any]] | None = None,
        faith: bool = False,
        said: str = "",
    ) -> Path | None:
        """The sound re-scored to the art director's scenes; the first mix if that fails."""

        state = self._sound_state.get(reel_id)
        if not state or base is None:
            return base
        classic = state.get("classic")
        if classic and Path(classic).exists():
            # An earlier designed render replaced the first mix; put it back so a classic
            # fallback on this attempt gets its own sound, not the last design's.
            shutil.copyfile(classic, base)
        try:
            if voice_only:
                scored = replace(state["design"], layers=[])
            else:
                scored = director.score_design(
                    state["design"], design_doc, state["total"], state["story"], cues
                )
            if copied.heard_at(copied.of_reel(self.db, reel_id)) == {}:
                scored, extras = replace(scored, layers=[]), None  # its style has no effects at all, on cuts neither
            with_pops = self._pop_sounds(reel_id, state["page_id"], extras or [], faith, said)
            out, used = director.mix(
                scored,
                total=state["total"],
                shelf=self.shelf,
                music=state["music"],
                out=Path(state["work"]) / "sound-designed.wav",
                page_id=state["page_id"],
                reel_id=reel_id,
                niche=state["niche"],
                ffmpeg=self.config.ffmpeg_bin,
                voice=self._voice_track(reel_id, state.get("spans") or []),
                extras=with_pops,
            )
            used = used + pop_sounds.heard(with_pops)
        except Exception as exc:  # noqa: BLE001 - the first mix still fits the reel
            self.db.log_event(reel_id, "sound_score_failed", {"error": str(exc)[:400]})
            return base
        if out is None:
            return base
        state["scored"] = (out, scored, used)
        return out

    def _pop_sounds(self, reel_id: str, page_id: str | None, extras: list[dict[str, Any]], faith: bool, said: str) -> list[dict[str, Any]]:
        before = self.db.all("SELECT recipe FROM reels WHERE page_id = ? AND id < ? ORDER BY id DESC LIMIT 3", (page_id, reel_id))
        lately = [s["asset_id"] for r in before for s in ((r["recipe"] or {}).get("sound") or {}).get("sounds") or [] if s.get("asset_id")]
        chosen = pop_sounds.choose(extras, self.bank, reel_id=reel_id, page_id=page_id, faith=faith, said=said, lately=lately, ffmpeg=self.config.ffmpeg_bin)
        files = {s["asset_id"]: self.bank.file_path(s["asset_id"]) for s in chosen}
        return [s | {"file": files[s["asset_id"]]} for s in chosen if files[s["asset_id"]]]

    def _keep_scored_sound(self, reel_id: str, base: Path | None) -> None:
        """The designed render used the re-scored sound: make it the reel's sound."""

        state = self._sound_state.get(reel_id) or {}
        if "scored" not in state or base is None:
            return
        out, scored, used = state["scored"]
        if not state.get("classic"):
            classic = base.with_name(base.stem + "-classic" + base.suffix)
            shutil.copyfile(base, classic)
            state["classic"] = classic
        shutil.copyfile(out, base)  # a later sound-only redo muxes the same sound
        record = state["record"]
        record.update(director.describe(scored, used, state["heard_by"]))
        record["sounds"] = used
        record["scored_to_design"] = True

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

        wanted = copied.music(copied.of_reel(self.db, reel_id)) or {}
        mood = wanted.get("mood") or plan.music_mood or template.sound.mood
        own = self.bank.get(wanted["asset_id"]) if wanted.get("asset_id") else None
        if own and own["status"] == "approved":
            # The track the person put with this style.
            out = fit_track(self._path(own["id"]), total, work / "music.wav", section="start", track_length=own["attrs"].get("duration"), ffmpeg=self.config.ffmpeg_bin)  # fmt: skip
            return out, {"asset_id": own["id"], "section": "start", "decision": {"why": "the track of this style"}}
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
    def _timing(
        plan: ReelPlan,
        template: TemplateSpec,
        beat: float,
        voice: list[float] | None = None,
        holds: list[float | None] | None = None,
    ) -> tuple[list[int], list[int]]:
        """Use the same reading time and cut boundaries for stock selection and playback."""
        # 1. Durations: every cut is a whole number of beats, at least one.
        counts = [max(len(p.cuts), 1) for p in plan.beats]
        # Never shorter than the words on screen take to read: about 3 words a second on a
        # moving reel, plus a moment to land. The last beat holds a little longer so the
        # payoff sits before the loop.
        last = len(plan.beats) - 1
        floors = [
            max(
                n,
                math.ceil(
                    (
                        # A spoken beat with no screen line shows its words as captions.
                        len((p.text or talk.heard(plan, i)).split()) / 3.0
                        + (0.6 if i else 0.3)
                        + (0.7 if i == last else 0)
                    )
                    / beat
                ),
            )
            for i, (p, n) in enumerate(zip(plan.beats, counts, strict=True))
        ]
        if voice and any(voice):
            # A narrated beat lasts as long as its line takes to say, plus a short breath
            # (long gaps between lines made the narration feel slow and read-aloud). The
            # last line holds a moment longer so the point lands before the loop.
            if holds is None:
                floors = [
                    max(f, math.ceil((v + (0.15 if i < last else 0.6)) / beat)) if v else f
                    for i, (f, v) in enumerate(zip(floors, voice, strict=True))
                ]
            else:
                # People talking: the words on screen keep time with the voice, so only the voice
                # and the silence the script asks for count. (0.15 s before the first word.)
                floors = [
                    max(f if p.text.strip() else n, math.ceil((0.15 + v + (h if h is not None else 0.2 if i < last else 0.7)) / beat - 0.01))
                    if v
                    else max(f, round((h or 0) / beat))
                    for i, (p, n, f, v, h) in enumerate(
                        zip(plan.beats, counts, floors, voice, holds, strict=True)
                    )
                ]  # fmt: skip
        lo, hi = template.min_seconds / beat, template.max_seconds / beat
        if template.freeform and sum(floors) > hi:
            raise ReelError("The words or cuts need more than 90 seconds. Shorten the script.")
        if voice and any(voice):
            hi = max(hi, sum(floors))  # never cut the narrator off
        # The template's longest length wins over reading time.
        while sum(floors) > hi and any(f > n for f, n in zip(floors, counts, strict=True)):
            i = max(range(len(floors)), key=lambda k: floors[k] - counts[k])
            floors[i] -= 1
        spoken = voice if voice and any(voice) else [0.0] * len(floors)
        beats_per = [
            # A spoken beat is as long as its line: holding the picture after the words end
            # is dead air on a reel. Silent beats keep the length the writer gave them.
            f if v else max(f, round(p.seconds / beat))
            for p, f, v in zip(plan.beats, floors, spoken, strict=True)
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
        hearing: Future[list[tuple[list[str], str]]],
    ) -> tuple[list[Cut], list[Caption], list[list[dict[str, Any]]]]:
        """Beats -> cuts on the music's beat grid, each framed and moved; text -> captions."""

        counts, beats_per = self._timing(
            plan, template, beat, self._spoken(reel_id), talk.rests(plan, quick=reel_id in self._quick)
        )
        # 2. Framings: one look per picture for all its cuts (remembered on the asset).
        wanted: dict[int, list[tuple[str, str]]] = {}
        for planned, visual in zip(plan.beats, visuals, strict=True):
            for c in planned.cuts:
                wanted.setdefault(id(visual.image), []).append((c.framing, c.focus))
        boxes_for: dict[int, list[tuple[float, float, float, float]]] = {}
        sources: dict[int, str] = {}

        def frame_picture(
            visual: BeatVisual,
        ) -> tuple[list[tuple[float, float, float, float]], str]:
            key = id(visual.image)
            pairs = list(dict.fromkeys(wanted.get(key, [])))
            if visual.clip is not None:
                # Video is already framed by whoever filmed it: keep the whole shot.
                return [(0.0, 0.0, 1.0, 1.0)] * len(wanted.get(key, [])), "clip"
            cache: dict[str, Any] = {}
            picture: Path | None = None
            if (
                visual.route == "background_only"
                and not visual.source_asset
                and is_animated(template)
            ):
                # The scene is still to be drawn: there is nothing in this picture to frame, and
                # asking cost a drawn reel a quarter of a penny.
                return [heuristic_box(*pair) for pair in wanted.get(key, [])], "rule of thumb"
            if visual.source_asset:
                cache = dict(self.bank.require(visual.source_asset)["attrs"].get("framing") or {})
                picture = self.bank.file_path(visual.source_asset)
            else:
                picture = work / f"frame-{key}.jpg"
                visual.image.convert("RGB").save(picture, "JPEG", quality=88)
            boxes, fresh, source = frame_cuts(
                pairs, picture=picture, cache=cache, writer=self.writer, subject=reel_id
            )
            if fresh and visual.source_asset:
                # Listening and another reel may update this asset concurrently.
                with self.db.tx():
                    latest = self.bank.require(visual.source_asset)["attrs"].get("framing") or {}
                    self.bank.update(visual.source_asset, attrs={"framing": {**latest, **fresh}})
            lookup = dict(zip(pairs, boxes, strict=True))
            return [lookup[p] for p in wanted.get(key, [])], source

        unique = {id(v.image): v for v in visuals}
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="framing") as pool:
            for key, result in zip(unique, pool.map(frame_picture, unique.values()), strict=True):
                boxes_for[key], sources[key] = result
        used_boxes: dict[int, int] = {}
        clip_pos: dict[int, float] = {}  # how far into each clip the edit has got
        # Only the motion effects need the result of listening to the pictures.
        heard = hearing.result()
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
                words = heard[bi][0]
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
        mix: Future[tuple[Path | None, dict[str, Any]]],
        *,
        previous: str | None = None,
        track: CaptionTrack | None = None,
        problems: Sequence[Finding] = (),
        problem_times: Sequence[float] = (),
        previews: list[frame_check.Preview] | None = None,
    ) -> dict[str, Any]:
        """Design this reel from scratch and render it; {} when the classic render should run.

        The art director designs every scene (layout, fonts, motion, animated worlds), code
        polices it, footage plates come from the editor and the browser renders the rest.
        Six frames are drawn and checked before the full render, so a mistake costs seconds and
        a second design, not a second full drawing. The preview the movie was made from is
        added to ``previews``. ``problems`` are what the checks found in an earlier movie.
        Any failure falls back to the classic render and is recorded, never losing the reel.
        """

        if telling.films(ctx.brief):
            return self._from_clips(plan, page, reel_id, visuals, cuts, cut_records, folder, video, mix)
        if self.db.get_setting("designed_reels") is False:
            return {"rendered": False, "why": "designed reels are switched off"}
        if _still_pictures(template):
            # Still pictures are the point: each picture with its words, never redesigned.
            return {"rendered": False, "why": "still-pictures template"}
        from content_lab_factory.render import designed as designed_render

        if not designed_render.available():
            if os.environ.get("CONTENT_LAB_DESIGNED") == "0":
                return {"rendered": False, "why": "designed reels are switched off"}
            return {"rendered": False, "fallback": True, "why": "Designed renderer unavailable"}
        # Cuts per beat, in the order _edit made them.
        cuts_by_scene: list[list[Cut]] = []
        k = 0
        for records in cut_records:
            cuts_by_scene.append(cuts[k : k + len(records)])
            k += len(records)
        scenes = []
        takes = list(self._voices.get(reel_id) or [])
        for i, (planned, records) in enumerate(zip(plan.beats, cut_records, strict=True)):
            lines = [r["text"] for r in records if r.get("text")] or (
                [planned.text] if planned.text else []
            )
            shot = planned.shot
            visual = visuals[i]
            blank = visual.route == "background_only" and not visual.source_asset and not visual.clip
            medium = "video clip" if visual.clip else "picture"
            if blank:
                medium = "plain gradient only. Draw the action yourself with layers"
            scenes.append(
                {
                    "role": planned.role,
                    "seconds": round(sum(c.duration for c in cuts_by_scene[i]), 3),
                    "lines": lines,
                    "said": talk.heard(plan, i),
                    "talk": talk.script_of(plan, i, takes[i] if i < len(takes) else None),
                    "quiet": talk.quiet(plan, i, takes[i] if i < len(takes) else None),
                    "media": i,
                    "has_media": not blank,
                    "picture": f"{medium}: {shot.action} ({shot.setting})"[:240],
                    "action": shot.action[:600],
                    "steps": [c.focus[:120] for c in planned.cuts if c.focus.strip()],
                    "setting": shot.setting[:200],
                    "who": list(shot.cast_roles),
                }
            )
        # The 3D and filmed levels are made of a stage with people and things on it.
        asked = (self.db.get_setting(f"reel_brief:{reel_id}") or {}).get("quality")
        glows = telling.glows(ctx.brief)
        copied_style = copied.of_reel(self.db, reel_id)
        explains = telling.informs(ctx.brief) and (glows or quality.known(asked) not in quality.CLIPS)
        if explains:
            for i, scene in enumerate(scenes):
                scene["timed"] = self._word_times(
                    takes[i] if i < len(takes) else None, scene["said"], scene["seconds"]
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
        looks: dict[str, Any] | None = None
        if kind == "animation" and not glows:  # lines on black are a look already
            home = styles.home(self.db, page)
            chosen = styles.get(self.db, ctx.brief.get("style"))
            known = {(home or {}).get("id"), (chosen or {}).get("id")}
            looks = {
                "home": home,
                "chosen": chosen,
                "others": [s for s in styles.saved(self.db) if s["id"] not in known],
                # How the page's last reels were drawn, newest first, so this one differs.
                "recent": [
                    drawn
                    for r in recent
                    if isinstance(r.get("recipe"), dict)
                    and (drawn := ((r["recipe"].get("design") or {}).get("style") or {}).get("drawn"))
                ][:3],
            }
        timer = StepTimer(self.db, reel_id)
        # Only the final drawing hears about this, so the same reel comes out at every level.
        level = quality.known(asked) if kind == "animation" and not glows else quality.STANDARD
        record: dict[str, Any] = {"rendered": False, "kind": kind} | ({"neon": True} if glows else {})
        seconds = [s["seconds"] for s in scenes]

        def draft(feedback: str = "", *, force_subject: bool = False) -> dict[str, Any]:
            """One design, repaired by code: everything but drawing it."""

            made: dict[str, Any] = {"record": {}}
            raw, designer, seed = timer.run(
                "Design", art.design_reel,
                writer=self.writer,
                script=plan.model_dump()
                | {
                    "ideas": ctx.ideas(),
                    "asked": str(ctx.brief.get("topic") or ""),
                    "returning": self._returning(ctx, reel_id),
                    "known_cast": {} if explains else self._known_cast(ctx, page, reel_id, kind),
                    "explains": explains and not glows,
                    "glows": glows,
                }
                | copied.drawing(copied_style)
                | ({"drawing_feedback": feedback} if feedback else {}),
                scenes=scenes,
                kind=kind,
                reel_id=reel_id,
                recent_looks=[r for r in recent_looks if r],
                page=page,
                budget=self.maker.spend.reel_left_gbp(reel_id),
                scenes_budget=self.maker.spend.scenes_left_gbp(reel_id),
                looks=looks,
                props=self._shelf(reel_id if explains else None),
                board=self._drawings_kept(reel_id) if glows and not feedback else None,
            )
            weaker = seed.pop("fallback", None)
            design, notes = timer.run(
                "Design", art.police_design,
                raw, scenes, media_count=len(scenes), kind=kind,
                subject=plan.subject, subject_visuals=plan.subject_visuals,
                force_subject=force_subject, looks=looks,
            )
            made["record"].update(
                name=design["direction"]["name"],
                why=design["direction"].get("why", ""),
                designer=designer,
                seed=seed,
                notes=notes,
            )
            if weaker:
                made["record"]["weaker"] = weaker
            made.update(
                design=design,
                asked=(raw.get("direction") or {}).get("style"),
                board=raw.get("board"),
                painted=raw.get("painted") or {},
            )
            return made

        def prepare(made: dict[str, Any], name: str) -> None:
            """The design's footage and everything the browser needs to draw it."""

            design = made["design"]
            plates = made["plates"] = folder / name
            plates.mkdir(exist_ok=True)
            # Not while the browser draws another reel: together they ran out of processor and
            # each took three to four times as long, with the laptop unusable (2026-12-22).
            with self._browser:
                media, reused = timer.run(
                    "Rendering", self._plates.render,
                    cuts_by_scene,
                    scenes_using_media(design),
                    plates,
                    ffmpeg=self.config.ffmpeg_bin,
                )
            made["record"]["plates_reused"] = reused
            props = made["props"] = art.to_props(
                design,
                media=media,
                handle=str((page or {}).get("handle") or ""),
            )
            self._lip_sync(props, reel_id)
            if not neon.is_one(design):  # there the words are the picture
                self._spoken_captions(props, reel_id, plan)
            # The same mix future serves both attempts. Compare everything the browser
            # actually sees, including the bytes behind each referenced filename.
            digest = hashlib.sha256(dumps(props).encode())
            for path in sorted(plates.glob("plate-*.mp4")):
                digest.update(path.name.encode())
                with path.open("rb") as plate:
                    digest.update(hashlib.file_digest(plate, "sha256").digest())
            made["key"] = digest.hexdigest()

        def preview(made: dict[str, Any]) -> frame_check.Preview | None:
            """Draw and check six frames, and show an animation to somebody who has never heard of
            it. None when they can't be drawn: the full render says why."""

            if track is None:
                return None
            try:
                props = made["props"]
                marks = frame_check.preview_marks(props, track, neon.calm(made["design"]))
                fps = props["fps"]
                asks = kind == "animation" and bool(plan.intention.strip())
                look_at = (
                    intent.marks(made["design"], fps, int(props["durationInFrames"]))
                    if asks and self.writer.enabled
                    else []
                )
                starts = [round(0.1 * fps), round(0.9 * fps)] if self.writer.enabled else []
                self._bundle.wait()
                with self._browser:
                    paths = timer.run(
                        "Preview", draw_frames, props, made["plates"], [*marks, *look_at, *starts],
                        made["plates"] / "look",
                    )
                if starts:
                    paths, first_second = paths[: -len(starts)], paths[-len(starts) :]
                    made["opens"] = timer.run(
                        "Preview", opening.of_pictures, self.writer, plan, page, first_second,
                        reel_id=reel_id, budget=self.maker.spend.reel_left_gbp(reel_id),
                    )
                made["times"] = [m / fps for m in marks]
                if look_at:
                    shows = explain.painted_at(made["design"], made["painted"], [m / fps for m in look_at]) if explains else {}  # fmt: skip
                    made["watched"] = timer.run(
                        "Preview", intent.check,
                        self.writer, plan, paths[len(marks) :], [m / fps for m in look_at],
                        subject=reel_id, seconds=[sc["seconds"] for sc in made["design"]["scenes"]],
                        budget=self.maker.spend.reel_left_gbp(reel_id), audience=audience, narrated=explains,
                        painted={n: "; ".join(f"{q.replace('-', ' ')}: {made['painted'][q]}" for q in names) for n, names in shows.items()},
                    )
                    self._judge_drawings(made, shows)
                return timer.run(
                    "Preview", frame_check.preview,
                    paths[: len(marks)], made["times"], track, plan, [] if glows else self._recent_frames(page_id, reel_id),
                    self.writer, reel_id, budget=self.maker.spend.reel_left_gbp(reel_id),
                    drawn=frame_check.drawn_words(made["design"]),
                )
            except (DesignedRenderError, OSError, KeyError, ValueError) as exc:
                self.db.log_event(reel_id, "preview_failed", {"error": str(exc)[:600]})
                # Said on the reel itself: three went out unwatched and nothing told anybody.
                made["record"]["unwatched"] = str(exc)[:300]
                return None

        page_id = (self.get(reel_id) or {}).get("page_id")
        # A fan page's viewers know its heroes: a stranger who had never heard of Thanos can't judge.
        row = self.db.one("SELECT dna FROM pages WHERE id = ?", (page_id,)) if page_id else None
        dna = (row or {}).get("dna") or {}
        audience = str(dna.get("audience") or dna.get("niche") or "")
        made: dict[str, Any] = {}
        try:
            made = draft(
                frame_check.feedback(problems, problem_times, seconds) if problems else "",
                force_subject=bool(previous),
            )
            prepare(made, "plates")
            if made["key"] == previous:
                shutil.rmtree(made["plates"], ignore_errors=True)
                return {"unchanged": True}
            seen = preview(made)
            first = made.get("watched")
            if first:
                made["record"]["intention_check"] = first
            lost = intent.lost(
                first,
                # A near miss drawn by the image model stays: what a second plan adds would have to
                # be typed out by the text model, once the sheet's money is spent.
                cheap=(sheet.MARK not in json.dumps(made["design"]) or self._painter(reel_id).affordable())
                and (
                    made["record"]["seed"].get("model") == art.CHEAP_DESIGNER
                    or art.strong_again(self.writer, self.maker.spend.reel_left_gbp(reel_id))
                ),
            )
            astray = opening.misdrawn(made.get("opens"))
            if seen is not None and (seen.problems or lost or astray):
                wrong = [f.as_dict() for f in seen.problems]
                self.db.log_event(
                    reel_id, "preview_redesign",
                    {"problems": wrong, "not_understood": lost, "opening": made.get("opens") if astray else None},
                )
                again = None
                try:
                    if self.maker.spend.reel_left_gbp(reel_id) >= 0.01:
                        said = [intent.feedback(plan.intention, first)] if lost and first else []
                        if astray:
                            said.append("The first scene's picture. " + opening.feedback(made["opens"]))
                        if seen.problems:
                            said.append(frame_check.feedback(seen.problems, made["times"], seconds))
                        again = draft(
                            "\n\n".join(said),
                            force_subject=bool(previous)
                            or any(f.check == "subject" for f in seen.problems),
                        )
                        prepare(again, "plates-2")
                except Exception as exc:  # noqa: BLE001 - the first design is still there
                    self.db.log_event(reel_id, "redesign_failed", {"error": str(exc)[:600]})
                    again = None
                kept = "first design"
                # A fallback design is weaker than a real one with a flaw.
                if again is not None and (
                    not again["record"].get("weaker") or made["record"].get("weaker")
                ):
                    second = preview(again)
                    understood = again.get("watched")
                    if first:
                        again["record"]["intention_check"] = first
                        again["record"]["intention_redesign"] = understood or {"lands": None}
                    if second is None or (
                        len(second.problems) + intent.doubt(understood) + opening.doubt(again.get("opens"))
                        <= len(seen.problems) + intent.doubt(first) + opening.doubt(made.get("opens"))
                    ):
                        made, seen, kept = again, second, "second design"
                    elif first:
                        made["record"]["intention_redesign"] = (
                            f"kept the first design; the second scored {(understood or {}).get('lands')}"
                        )
                # Either way the one redesign is spent.
                made["record"]["preview_redesign"] = {"problems": wrong, "kept": kept}
            if made.get("misdrawn"):
                made, seen = self._repainted(made, seen, reel_id, timer, prepare, preview)
            stop = intent.verdict(made["record"], plan.intention, again=any(e["kind"] == "drawn_again" for e in self.db.events_for(reel_id)), narrated=explains)  # fmt: skip
            if stop:
                self._keep_stopped(folder, made, reel_id, stop)
                raise NotUnderstood(stop)
            if made.get("opens"):
                made["record"]["opening_check"] = made["opens"]
            if explains:
                made["record"]["not_good_enough"] = good_enough.faults(made["design"], made["record"])
            if previews is not None:
                previews[:] = [seen] if seen else []
            design, props, plates, key = made["design"], made["props"], made["plates"], made["key"]
            record.update(made["record"])
            if looks is not None:
                record["style"] = self._keep_style(
                    design["direction"]["style"], made["asked"], looks, page, record["designer"]
                )
            if kind == "animation" and page and record["designer"] != "built-in" and not glows:
                ensemble.remember(self.db, page["id"], reel_id, design)
            if made.get("board"):
                # What the designer wrote, before code read it: without it nobody can tell whose
                # mistake a wrong picture was (REEL_0045, REEL_0058).
                (folder / "storyboard.json").write_text(
                    json.dumps(made["board"], indent=1, ensure_ascii=False), encoding="utf-8"
                )
            (folder / "design.json").write_text(
                json.dumps(design, indent=1, ensure_ascii=False), encoding="utf-8"
            )
            base_sound, _ = mix.result()
            hits = copied.heard_at(copied_style)
            cues = neon.cues(design, hits) if neon.is_one(design) else stage_cues(props, folder) if kind == "animation" and hits != {} else []  # fmt: skip
            sound = self._score_sound(reel_id, design, base_sound, cues)
            # One heavy drawing job at a time. Other reels can plan, fetch, mix
            # and check their finished movies meanwhile.
            self._bundle.wait()
            filmed, at = None, level
            if level in quality.CLIPS:
                if level == quality.FILMED:
                    filmed = self._film(props, scenes, plates, reel_id, timer, record)
                else:
                    filmed = self._model(props, plates, level, reel_id, timer, record)
                # The film's look is closest to 3D: scenes of words alone, and all of a reel
                # that couldn't be filmed or modelled, are drawn that way.
                at = "3d"
            with self._browser:
                timing, drawn_at = self._draw(
                    props | (filmed or {}), plates, video, sound, at, reel_id, timer
                )
            if level != quality.STANDARD:
                record["quality"] = level
                as_asked = drawn_at == at if level not in quality.CLIPS else filmed is not None
                if not as_asked:
                    record.update(quality_failed=True, drawn_at=drawn_at)
                for kept_preview in previews or []:
                    # A film is a new picture, so what was read off the drawing is read again.
                    kept_preview.finer = drawn_at == at and filmed is None
            for used in ("plates", "plates-2"):
                shutil.rmtree(folder / used, ignore_errors=True)
            self._keep_scored_sound(reel_id, base_sound)
            record.update(
                **({"cover_at": neon.cover_at(design), "calm": neon.calm(design)} if neon.is_one(design) else {}),
                rendered=True,
                words_drawn=frame_check.drawn_words(design),
                render_ms=timing.get("ms"),
                drawn_by=timing,
                render_key=key,
                pictures=sorted(scenes_using_media(design)),
                still_scenes=art.still_scenes(design) if kind == "animation" else [],
            )
        except (DesignedRenderError, OSError, ValueError, KeyError, TypeError) as exc:
            record.update(made.get("record") or {})
            record.update(
                rendered=False, fallback=True, why=f"fell back to the classic render: {exc}"[:600]
            )
            self.db.log_event(reel_id, "design_failed", {"error": str(exc)[:600]})
        return record

    def _from_clips(
        self,
        plan: ReelPlan,
        page: dict[str, Any] | None,
        reel_id: str,
        visuals: list[BeatVisual],
        cuts: list[Cut],
        cut_records: list[list[dict[str, Any]]],
        folder: Path,
        video: Path,
        mix: Future[tuple[Path | None, dict[str, Any]]],
    ) -> dict[str, Any]:
        """The narrator over real clips (footage.py): found, cut to the voice, with every word on screen."""

        timer = StepTimer(self.db, reel_id)
        seconds, k = [], 0
        for records in cut_records:
            seconds.append(round(sum(c.duration for c in cuts[k : k + len(records)]), 3))
            k += len(records)
        takes = list(self._voices.get(reel_id) or [])
        lines = [talk.heard(plan, i) or plan.beats[i].text for i in range(len(plan.beats))]
        timed = [
            self._word_times(takes[i] if i < len(takes) else None, line, seconds[i])
            for i, line in enumerate(lines)
        ]
        page_id = page["id"] if page else None
        before = self._goes_before(reel_id)  # what fitted there may be used again
        used = self.bank.recent_reels_on_page(page_id, footage.RECENT_REELS + len(before))
        recent = self.bank.uses_in_reels([r for r in used if r not in before][: footage.RECENT_REELS])
        avoid = set()
        for asset_id in recent:
            made = (self.bank.get(asset_id) or {}).get("provenance") or {}
            if made.get("provider") and made.get("id"):
                avoid.add(f"{made['provider']}:{made['id']}")
        library = self._clips()
        ffmpeg = self.config.ffmpeg_bin
        if self.db.get_setting(f"same_clips:{reel_id}"):
            return self._cut_again(reel_id, plan, page, lines, timed, seconds, visuals, folder, video, mix, library, timer)
        with tempfile.TemporaryDirectory(prefix="clips-") as tmp:
            work = Path(tmp)
            editor = footage.Editor(
                writer=self.writer, search=library.find, reel_id=reel_id, work=work, ffmpeg=ffmpeg,
                left=lambda: self.maker.spend.reel_left_gbp(reel_id), avoid=avoid, faith=faith.applies(page),
                stranger=lambda frames: opening.of_pictures(
                    self.writer, plan, page, frames, reel_id=reel_id, budget=self.maker.spend.reel_left_gbp(reel_id)
                ),
            )
            try:
                shots = timer.run("Choosing clips", editor.choose, lines, timed, seconds, opening.about(page, plan), [b.shot.action for b in plan.beats])
            except (WriterUnavailable, SpendBlocked) as exc:
                raise ReelError(f"The clips could not be chosen: {exc}") from exc
            sources = timer.run("Downloading clips", footage.fetch_full, shots, work)
            footage.out_of_the_dark(shots, sources, ffmpeg)
            share = footage.shown(shots)
            missing = [s["says"] for s in shots if not s.get("clip")]
            if share < footage.STOP_UNDER:
                self._keep_clips(folder, reel_id, shots, [])
                raise NotUnderstood(
                    f"The free clips could only show {share:.0%} of what is said, so it was stopped instead of "
                    f"using wrong ones. Nothing fits: {'; '.join(missing[:3])}. Try Informative for this topic."
                )
            footage.fill_gaps(shots)
            refused: list[str] = []
            try:
                refused = timer.run("Checking clips", editor.check, shots, sources)
            except NoConnection:
                raise
            except (WriterUnavailable, SpendBlocked) as exc:
                if editor.faith:
                    raise ReelError(f"The clips could not be checked against this page's rules, so it was stopped: {exc}") from exc
            share = footage.shown(shots)
            bare = [s["says"] for s in shots if not s.get("clip")]
            if bare or share < footage.STOP_UNDER:
                self._keep_clips(folder, reel_id, shots, refused)
                raise NotUnderstood(
                    ("Too many of the free clips break this page's rules" if editor.faith else "Too few of the free clips show what is said")
                    + f", so it was stopped instead of using them: {'; '.join((bare or refused)[:3])}. Try Informative for this topic."
                )
            missing = [s["says"] for s in shots if s.get("carries") is not None or s.get("loose")]
            total = sum(seconds)
            base, _ = mix.result()
            extras = pops.choose(timed, seconds, shots, lines=lines, facts=_checked(plan), faith=faith.applies(page))
            sound = self._score_sound(reel_id, {}, base, voice_only=True, extras=extras + pop_sounds.moments(timed, seconds, extras, shots, calm=pop_sounds.grave(" ".join(lines), faith.applies(page))), faith=faith.applies(page), said=" ".join(lines))
            timer.run(
                "Rendering", footage.build,
                shots, sources, footage.caption_chunks(timed, seconds), sound, total, work, video, ffmpeg, extras,
            )
            self._keep_scored_sound(reel_id, base)
            self._file_clips(shots, sources, visuals, page_id, work, library)
        record: dict[str, Any] = {
            "rendered": True, "kind": "animation", "footage": True, "pictures": [], "still_scenes": [],
            "name": "Real clips", "designer": "real clips", "shown": round(share, 2), "cover_at": 0.4, "extras": extras,
            "shots": [
                {"at": round(s["at"], 2), "seconds": round(s["seconds"], 2), "says": s["says"], "see": s["seen"],
                 "searches": s["searches"], "clip": s["clip"]["url"], "from": round(s["from"], 2), "across": round(s["across"], 2)}
                | ({"carries_on": True} if s.get("carries") is not None else {}) | ({"loose": True} if s.get("loose") else {})
                for s in shots
            ],
        }
        if refused:
            record["refused"] = refused
        if editor.opening:
            record["opening"] = editor.opening
            # A clip taken out again by the page's rules is judged on the finished video instead.
            if editor.opening.get("read") and shots[0]["clip"]["url"] == editor.opening.get("clip"):
                record["opening_check"] = editor.opening["read"]
        if share < footage.LOOK_UNDER:
            record["not_good_enough"] = [
                "No free clip fits these words, so another one of the reel or its subject is shown: " + "; ".join(missing[:4])
            ]
        (folder / "design.json").write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
        return record

    def clips_of(self, reel: dict[str, Any] | None) -> list[dict[str, Any]]:
        """The shots of a finished reel over real clips, as they are on its record."""

        design = ((reel or {}).get("recipe") or {}).get("design") or {}
        return design.get("shots") or [] if design.get("footage") and design.get("rendered") else []

    def _cut_again(self, reel_id: str, plan: Any, page: dict[str, Any] | None, lines: list[str], timed: Any, seconds: list[float],
                   visuals: list[BeatVisual], folder: Path, video: Path, mix: Future[tuple[Path | None, dict[str, Any]]], library: ClipSource, timer: StepTimer) -> dict[str, Any]:  # fmt: skip
        """The same clips in the same order, on the words as they are really heard. Nobody is asked anything."""

        first = self.require(str(self.db.get_setting(f"redo_of:{reel_id}")))
        design, was = first["recipe"]["design"], self.clips_of(first)
        shots = footage.on_the_words(was, timed, seconds)
        known = library.found_before({s["clip"] for s in was}, list(dict.fromkeys(q for s in was for q in s["searches"])))
        for s, old in zip(shots, was, strict=True):
            if old["clip"] not in known:
                raise ReelError(f"A clip of {first['id']} can't be found any more: {old['clip']}")
            clip = known[old["clip"]]
            s["clip"] = clip | {"key": f"{clip['source']}:{clip['id']}"}
            s["from"] = max(0.0, min(old["from"], clip["duration"] - s["seconds"] - 0.1))
        with tempfile.TemporaryDirectory(prefix="clips-") as tmp:
            work = Path(tmp)
            sources = timer.run("Downloading clips", footage.fetch_full, shots, work)
            if any(not s["clip"] for s in shots):
                raise ReelError("A clip could not be downloaded again. Try once more in a minute.")
            footage.out_of_the_dark(shots, sources, self.config.ffmpeg_bin, drop=False)
            base, _ = mix.result()
            extras = pops.choose(timed, seconds, shots, lines=lines, facts=_checked(plan), faith=faith.applies(page))
            sound = self._score_sound(reel_id, {}, base, voice_only=True, extras=extras + pop_sounds.moments(timed, seconds, extras, shots, calm=pop_sounds.grave(" ".join(lines), faith.applies(page))), faith=faith.applies(page), said=" ".join(lines))
            timer.run("Rendering", footage.build, shots, sources, footage.caption_chunks(timed, seconds), sound, sum(seconds), work, video, self.config.ffmpeg_bin, extras)  # fmt: skip
            self._keep_scored_sound(reel_id, base)
            self._file_clips(shots, sources, visuals, page["id"] if page else None, work, library)
        moved = ("at", "seconds", "from")
        record = design | {"cut_again": first["id"], "extras": extras, "shots": [old | {k: round(s[k], 2) for k in moved} for old, s in zip(was, shots, strict=True)]}
        (folder / "design.json").write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
        return record

    def _keep_clips(self, folder: Path, reel_id: str, shots: list[dict[str, Any]], refused: list[str]) -> None:
        """Which clips a stopped reel had and why they were refused, so anybody can see whether that was right."""

        kept = [
            {"says": s["says"], "see": s["seen"], "searches": s["searches"], "clip": (s.get("clip") or {}).get("url"),
             "nobody": bool(s.get("nobody")), "carries": s.get("carries")}
            for s in shots
        ]  # fmt: skip
        self.db.log_event(reel_id, "clips_stopped", {"refused": refused, "shots": kept})
        (folder / "design.json").write_text(
            json.dumps({"rendered": False, "refused": refused, "shots": kept}, indent=1, ensure_ascii=False), encoding="utf-8"
        )

    def _file_clips(
        self,
        shots: list[dict[str, Any]],
        sources: dict[str, Path],
        visuals: list[BeatVisual],
        page_id: str | None,
        work: Path,
        library: ClipSource,
    ) -> None:
        """Each clip in the bank with where it came from, so its licence is on record and the page's next
        reels leave it alone."""

        filed: set[str] = set()
        for s in shots:
            key = s["clip"]["key"]
            if key in filed:
                continue
            filed.add(key)
            asset = library.keep(s["clip"], sources[key], work, at=s["from"], seconds=s["seconds"], shows=s["seen"])
            visuals[s["line"]].used.append(
                {"asset_id": asset["id"], "role": "clip", "decision": "create", "transform": {}}
            )

    def _painter(self, reel_id: str) -> sheet.SheetPainter:
        folder = self.config.files_dir / "reels" / reel_id
        return sheet.SheetPainter(self.maker.provider, self.maker.spend, reel_id, folder=folder)

    def _shelf(self, reel_id: str | None) -> propmaker.Shelf:
        """The drawings kept so far, and for a narrated reel the painter of new ones."""

        painter = self._painter(reel_id) if reel_id else None
        return propmaker.Shelf(self.db, painter if painter and painter.enabled else None)

    def _judge_drawings(self, made: dict[str, Any], shows: dict[int, list[str]]) -> None:
        """What the first-time viewer didn't recognise, and what is good enough to use again."""

        watched = made.get("watched") or {}
        if "misdrawn" not in watched:
            return
        saw = (watched.get("stranger") or {}).get("pictures") or []
        known = {q for n, names in shows.items() if n not in watched["misdrawn"] for q in names}
        made["misdrawn"] = {
            q: (saw[n - 1] if n <= len(saw) else "something else")
            for n in watched["misdrawn"]
            for q in shows[n]
            if q not in known
        }
        shelf = propmaker.Shelf(self.db)
        for q in [*known, *made["misdrawn"]]:
            shelf.judged(propmaker._shelf_name(q, made["painted"]), q in known)

    def _repainted(
        self,
        made: dict[str, Any],
        seen: Any,
        reel_id: str,
        timer: StepTimer,
        prepare: Any,
        preview: Any,
    ) -> tuple[dict[str, Any], Any]:
        """The same design with the things nobody recognised drawn by the stronger model, looked at
        once more. Never fails a reel: as it was is still a reel."""

        writer = getattr(self.writer, "active", self.writer)
        if not str(getattr(writer, "model", "")).startswith("claude-"):
            return made, seen
        try:
            again = made | {"design": copy.deepcopy(made["design"])}
            style = (again["design"].get("direction") or {}).get("style") or {}
            done = timer.run(
                "Design", explain.repaint,
                again["design"], made["painted"], made["misdrawn"],
                shelf=self._shelf(reel_id), writer=writer, model=art.BOARD_DESIGNER,
                budget=self.maker.spend.reel_left_gbp(reel_id), reel_id=reel_id,
                look=str(style.get("look") or ""), cheap=art.CHEAP_DESIGNER,
            )
            if not done:
                return made, seen
            made["record"]["repainted"] = done
            again.pop("misdrawn", None)
            prepare(again, "plates-3")
            fresh = preview(again)
            if again.get("watched"):
                if intent.doubt(again["watched"]) > intent.doubt(made.get("watched")):
                    made["record"].pop("repainted")
                    return made, seen
                made["record"]["repaint_check"] = again["watched"]
            return again, fresh or seen
        except Exception as exc:  # noqa: BLE001 - the reel as it was drawn is still there
            self.db.log_event(reel_id, "repaint_failed", {"error": str(exc)[:600]})
            return made, seen

    def _keep_stopped(self, folder: Path, made: dict[str, Any], reel_id: str, why: str) -> None:
        """What a reel looked like when it was stopped, so anybody can see whether that was right."""

        for name in ("board", "design"):
            if made.get(name):
                (folder / f"{'storyboard' if name == 'board' else name}.json").write_text(
                    json.dumps(made[name], indent=1, ensure_ascii=False), encoding="utf-8"
                )
        shots = folder / "stopped"
        shutil.rmtree(shots, ignore_errors=True)
        if (made["plates"] / "look").is_dir():
            shutil.copytree(made["plates"] / "look", shots)
        for used in ("plates", "plates-2"):
            shutil.rmtree(folder / used, ignore_errors=True)
        self.db.log_event(reel_id, "not_understood", {"why": why, "design": made["record"]})

    def _film(
        self,
        props: dict[str, Any],
        scenes: list[dict[str, Any]],
        plates: Path,
        reel_id: str,
        timer: StepTimer,
        record: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Have the finished design filmed; None when it can't be, and the reel is drawn."""

        def draw(shown: dict[str, Any], frames: list[int], out: Path) -> list[Path]:
            with self._browser:
                return draw_frames(shown, plates, frames, out, size=(720, 1280))

        studio = film.Studio(
            self.filmer or build_filmer(self.config),
            self.maker.provider,
            self.maker.spend,
            ffmpeg=self.config.ffmpeg_bin,
        )
        try:
            shots = stage_shots(props, plates)
            if not shots:
                raise film.FilmError("the scenes' camera moves could not be worked out")
            made = timer.run(
                "Filming", studio.film, props, scenes, shots, plates, reel_id, draw
            )
        except (film.FilmError, SpendBlocked, DesignedRenderError) as exc:
            self.db.log_event(reel_id, "film_failed", {"error": str(exc)[:600]})
            record["film_failed"] = str(exc)[:300]
            return None
        record["film"] = made["record"]
        return {"filmed": made["filmed"]}

    def _model(
        self,
        props: dict[str, Any],
        plates: Path,
        level: str,
        reel_id: str,
        timer: StepTimer,
        record: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Have the finished design built in 3D; None when it can't be, and the reel is drawn."""

        try:
            # As heavy as the browser, and this computer has memory for one of them.
            with self._browser:
                made = timer.run(
                    "Drawing in 3D", modelled.build, props, plates, level=level,
                    tools=blender.home(self.config.data_dir), ffmpeg=self.config.ffmpeg_bin,
                )  # fmt: skip
        except modelled.ModelledError as exc:
            self.db.log_event(reel_id, "modelled_failed", {"error": str(exc)[:600]})
            record["modelled_failed"] = str(exc)[:300]
            return None
        record["modelled"] = made["record"]
        return {"filmed": made["filmed"]}

    def _draw(
        self,
        props: dict[str, Any],
        plates: Path,
        video: Path,
        sound: Path | None,
        level: str,
        reel_id: str,
        timer: StepTimer,
    ) -> tuple[dict[str, Any], str]:
        """Draw the finished design as a movie, and say at which quality it was drawn: a
        computer that can't draw a finer one still gets the reel, at the standard level."""

        for at in dict.fromkeys((level, quality.STANDARD)):
            finer = {} if at == quality.STANDARD else {"quality": at}
            try:
                timing = timer.run(
                    "Rendering", render_designed,
                    props | finer, plates, video, audio=sound, ffmpeg=self.config.ffmpeg_bin
                )
                return timing, at
            except DesignedRenderError as exc:
                if at == quality.STANDARD:
                    raise
                self.db.log_event(reel_id, "quality_failed", {"level": at, "error": str(exc)[:600]})
        raise AssertionError("the standard level is always tried")

    def _goes_before(self, reel_id: str) -> set[str]:
        """The reels this one replaces, all the way back."""

        before, at = set(), reel_id
        while (at := str(self.db.get_setting(f"redo_of:{at}") or "")) and at not in before:
            before.add(at)
        return before

    def _recent_frames(self, page_id: str | None, reel_id: str) -> list[list[int]]:
        """What the page's last four finished reels looked like, for spotting a repeat. A redo may look like the
        reel it takes the place of."""

        before = self._goes_before(reel_id)
        rows = self.db.all(
                "SELECT id, qa FROM reels WHERE page_id IS ? AND id != ? "
                "AND (status IN ('ready','posted','approved') OR "
                "(status='rendering' AND json_extract(qa, '$.frames.signature') IS NOT NULL)) "
                "ORDER BY created_at DESC LIMIT ?",
                (page_id, reel_id, 4 + len(before)),
        )
        return [(row["qa"] or {}).get("frames", {}).get("signature", []) for row in rows if row["id"] not in before][:4]

    def _keep_style(
        self,
        style: dict[str, Any],
        asked: dict[str, Any] | None,
        looks: dict[str, Any],
        page: dict[str, Any] | None,
        designer: str,
    ) -> dict[str, Any]:
        """Which look this reel used, saving it when the designer made a new one."""

        out = {"name": style["name"], "look": style["look"], "from": "page"}
        out["drawn"] = {k: style[k] for k in styles.CHOICES}
        if looks["chosen"]:
            return out | {"from": "chosen", "id": looks["chosen"]["id"]}
        if designer == "built-in" or not asked:
            return out if looks["home"] else out | {"from": "built-in"}
        if looks["home"] is None and page:
            return out | {"id": styles.set_home(self.db, page["id"], style)["id"]}
        if asked.get("leaves_home"):
            kept = styles.save(self.db, style, page_id=(page or {}).get("id"))
            return out | {"from": "new", "id": kept["id"]}
        return out | {"id": (looks["home"] or {}).get("id")}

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
        template_row: dict[str, Any] | None,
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
            } if template_row else None,
            "plan_source": source,
            "patterns": (reel.get("recipe") or {}).get("patterns", []),
            "models": {
                "writer": self.writer.model if source in ("claude", "brief") else "built-in drafts",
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
            "app_updated": history.APP_UPDATED,
        }

    def _zip(self, folder: Path, reel_id: str) -> None:
        with zipfile.ZipFile(
            folder / f"{reel_id}.zip", "w", compression=zipfile.ZIP_DEFLATED
        ) as zf:
            for name in qa.PACKAGE_FILES:
                if (folder / name).exists():
                    # Recompressing H.264 takes time and saves almost nothing.
                    method = zipfile.ZIP_STORED if name == "reel.mp4" else zipfile.ZIP_DEFLATED
                    zf.write(folder / name, f"{reel_id}/{name}", compress_type=method)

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
        from content_lab_factory import publish

        with self.db.tx():
            if publish.busy(self.db, reel_id):
                raise ReelError("This reel is being sent. Check Instagram first.")
            previous = self.require(reel_id)
            if previous["status"] == "posted":
                raise ReelError("This reel is already posted.")
            self.db.execute("DELETE FROM auto_candidates WHERE reel_id=?", (reel_id,))
            self.db.execute(
                "UPDATE reels SET status=?, updated_at=? WHERE id=?", (status, now_iso(), reel_id)
            )
            self.db.log_event(reel_id, status, {"note": note} if note else {})
            if status == "approved" and previous["status"] != "approved":
                publish.approved(self, previous)
        return self.require(reel_id)


def _drawn_backdrop(reel_id: str, planned: PlannedBeat) -> BeatVisual:
    """A plain local backdrop for a scene the art director draws (only a fallback shows it)."""

    seed = hashlib.sha256(f"{reel_id}|{planned.role}|{planned.shot.setting}".encode()).digest()
    light = tuple(65 + v % 56 for v in seed[:3])
    image = ImageOps.colorize(Image.linear_gradient("L"), light, (16, 18, 24))
    return BeatVisual(
        image.resize((1080, 1920)),
        "background_only",
        decisions=[{"decision": "draw", "role": "place", "reason": "Animated: drawn, not bought"}],
    )


def _spread(scenes: list[int], count: int) -> set[int]:
    """Which scenes get a new picture when only ``count`` fit: the first, then evenly on."""

    if count >= len(scenes):
        return set(scenes)
    return {scenes[n * len(scenes) // count] for n in range(count)}


def hardly_pauses(brief: dict[str, Any], own: float | None) -> bool:
    """One narrator who goes straight on. ``own``: the words a second of the reel its style came from.

    A cartoon copied from a fast reel is no different from glowing words: REEL_0096 was silent for 11 of
    its 44 seconds beside an original that never stops, each scene waiting for its words to be read."""

    return own >= 3 and telling.informs(brief) if own else telling.glows(brief) or telling.films(brief)


def _still_pictures(template: TemplateSpec) -> bool:
    """A still-pictures template (built in the template builder): pictures, never video."""

    return template.cards is not None and template.cards.style == "pictures"


TAKE_DAYS = 3  # how long a paid narration take is kept for retries of its reel


#: How far from where the old voice said it a word may be, in seconds, in a reel that gets a new voice.
MOST_OFF = 0.4


def _same_sounds(now: list[tuple[str, str]], was: list[tuple[str, str]]) -> bool:
    """The same sounds on the same things, at the same moments (they are written down to a tenth of a second)."""

    def told(x: tuple[str, str]) -> tuple[str, str, float]:
        at = re.search(r" at (-?[\d.]+) s: (.*)$", x[1])
        return (x[0], at[2], float(at[1])) if at else (*x, 0.0)

    pairs = list(zip(map(told, now), map(told, was), strict=False))
    return len(now) == len(was) and all(a[:2] == b[:2] and abs(a[2] - b[2]) < 0.16 for a, b in pairs)


def _kept_take(folder: Path, key: str) -> dict[str, Any] | None:
    try:
        meta = json.loads((folder / f"{key}.json").read_text(encoding="utf-8"))
        if (folder / f"{key}.wav").is_file():
            return {"seconds": float(meta["seconds"]), "model": str(meta["model"])}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _keep_take(folder: Path, key: str, wav: bytes, meta: dict[str, Any], *, raw: bytes | None = None) -> None:
    """Keep a paid take for a few days (never needed for the reel to work), and ``raw``, as it was recorded."""

    try:
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / f".{key}.{threading.get_ident()}"
        tmp.write_bytes(wav)
        tmp.replace(folder / f"{key}.wav")
        if raw:
            tmp.write_bytes(raw)
            tmp.replace(folder / f"{key}.raw")
        (folder / f"{key}.json").write_text(json.dumps(meta), encoding="utf-8")
        cutoff = datetime.now(UTC).timestamp() - TAKE_DAYS * 86400
        for old in folder.parent.iterdir():
            if old.is_dir() and old.stat().st_mtime < cutoff:
                shutil.rmtree(old, ignore_errors=True)
    except OSError:
        pass


def _checked(plan: ReelPlan) -> list[dict[str, Any]]:
    """What the script states and where the check found it."""

    return [f.model_dump() for f in plan.facts.facts] if plan.facts else []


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
