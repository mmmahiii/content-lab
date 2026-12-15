"""Storing reel templates, and drafting one from a plain-English description."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.reels.cooking import COOKING_LIBRARY
from content_lab_factory.reels.library import LIBRARY, SOFT_LUXURY_POV_V2
from content_lab_factory.reels.spec import (
    SOFT_LUXURY_POV,
    BeatSpec,
    ShotSpec,
    TemplateSpec,
)

TEMPLATE_STATUSES = ("active", "draft", "archived")

DRAFT_SYSTEM = """You turn a creator's plain-English description of a short-form reel type into a \
reusable reel template for a content factory. The factory builds reels from reusable stills \
(places, scene stills of recurring fictional characters, cut-outs), on-screen text, a music bed, \
and gentle camera moves; it cannot film new footage. Keep the person's intent exactly; fill gaps \
with choices that suit Instagram Reels in 2026 (hook in the first 2-3 seconds, 7-15 seconds total \
unless they say otherwise, text inside safe areas, 3-5 hashtags). All people are fictional adults."""


STARTER_NAME = "Soft-luxury couple POV"


def _same(stored: Any, spec: TemplateSpec) -> bool:
    try:
        return TemplateSpec.model_validate(stored).model_dump() == spec.model_dump()
    except ValidationError:
        return False


class TemplateError(ValueError):
    pass


class TemplateStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    def ensure_starters(self) -> None:
        """Add any library template not yet in the store (matched by name), once each.

        The first starter, the soft-luxury POV, is the library's "Quiet secret POV" under its
        original name; an old copy nobody has edited is upgraded to the story-led version.
        """

        if self.db.scalar("SELECT COUNT(*) FROM templates") == 0:
            self.create(
                name=STARTER_NAME,
                spec=SOFT_LUXURY_POV_V2,
                description=SOFT_LUXURY_POV_V2.summary,
                status="active",
                source="starter",
            )
        first = self.db.one(
            "SELECT * FROM templates WHERE name = ? AND version = 1", (STARTER_NAME,)
        )
        if first and _same(first["spec"], SOFT_LUXURY_POV):
            self.update(
                first["id"], spec=SOFT_LUXURY_POV_V2, description=SOFT_LUXURY_POV_V2.summary
            )
        if not self.db.get_setting("niche_tagged"):
            # Everything made before pages had a kind was for the couples pages.
            for row in self.list():
                spec = dict(row["spec"] or {})
                if not spec.get("niche"):
                    spec["niche"] = "couples"
                    self.db.execute(
                        "UPDATE templates SET spec = ? WHERE id = ?", (dumps(spec), row["id"])
                    )
            self.db.set_setting("niche_tagged", True)
        if not self.db.get_setting("cooking_sound_auto"):
            # Cooking reels let the sound director choose music or real kitchen sound.
            for row in self.list():
                spec = dict(row["spec"] or {})
                sound = dict(spec.get("sound") or {})
                if spec.get("niche") == "cooking" and sound.get("mode", "music") == "music":
                    spec["sound"] = {**sound, "mode": "auto"}
                    self.db.execute(
                        "UPDATE templates SET spec = ? WHERE id = ?", (dumps(spec), row["id"])
                    )
            self.db.set_setting("cooking_sound_auto", True)
        added = set(self.db.get_setting("library_templates_added", []) or [])
        names = {row["name"] for row in self.list()}
        if STARTER_NAME in names:
            added.add("Quiet secret POV")
        for name, spec in [*LIBRARY, *COOKING_LIBRARY]:
            if name in added:
                continue
            if name not in names:
                self.create(
                    name=name,
                    spec=spec,
                    description=spec.summary,
                    status="active",
                    source="library",
                )
            added.add(name)
        self.db.set_setting("library_templates_added", sorted(added))

    def create(
        self,
        *,
        name: str,
        spec: TemplateSpec | dict[str, Any],
        description: str = "",
        page_id: str | None = None,
        status: str = "active",
        source: str = "form",
    ) -> dict[str, Any]:
        spec = self._validate(spec)
        if status not in TEMPLATE_STATUSES:
            raise TemplateError(f"status must be one of {TEMPLATE_STATUSES}")
        template_id = self.db.next_id("TPL", 3)
        stamp = now_iso()
        self.db.execute(
            "INSERT INTO templates(id, name, page_id, status, description, spec, version,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (
                template_id,
                name.strip()[:120] or spec.reel_type,
                page_id,
                status,
                description.strip()[:1000],
                dumps(spec.model_dump()),
                stamp,
                stamp,
            ),
        )
        self.db.log_event(template_id, "created", {"source": source, "name": name})
        return self.require(template_id)

    def update(self, template_id: str, **fields: Any) -> dict[str, Any]:
        current = self.require(template_id)
        changes: dict[str, Any] = {}
        if fields.get("name"):
            changes["name"] = str(fields["name"]).strip()[:120]
        if fields.get("description") is not None:
            changes["description"] = str(fields["description"]).strip()[:1000]
        if fields.get("status"):
            if fields["status"] not in TEMPLATE_STATUSES:
                raise TemplateError(f"status must be one of {TEMPLATE_STATUSES}")
            changes["status"] = fields["status"]
        if fields.get("page_id") is not None:
            changes["page_id"] = fields["page_id"] or None
        version = current["version"]
        if fields.get("spec") is not None:
            changes["spec"] = dumps(self._validate(fields["spec"]).model_dump())
            version += 1
        if not changes:
            return current
        sets = ", ".join(f"{k} = ?" for k in changes)
        self.db.execute(
            f"UPDATE templates SET {sets}, version = ?, updated_at = ? WHERE id = ?",
            (*changes.values(), version, now_iso(), template_id),
        )
        self.db.log_event(
            template_id,
            "updated",
            {k: v for k, v in changes.items() if k != "spec"}
            | ({"version": version} if "spec" in changes else {}),
        )
        return self.require(template_id)

    def get(self, template_id: str) -> dict[str, Any] | None:
        return self.db.one("SELECT * FROM templates WHERE id = ?", (template_id,))

    def require(self, template_id: str) -> dict[str, Any]:
        row = self.get(template_id)
        if row is None:
            raise KeyError(template_id)
        return row

    def spec(self, template_id: str) -> TemplateSpec:
        return TemplateSpec.model_validate(self.require(template_id)["spec"])

    def list(
        self, *, status: str | None = None, page_id: str | None = None
    ) -> list[dict[str, Any]]:
        sql, params = "SELECT * FROM templates WHERE 1=1", []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if page_id:
            sql += " AND (page_id = ? OR page_id IS NULL)"
            params.append(page_id)
        return self.db.all(sql + " ORDER BY created_at DESC", params)

    @staticmethod
    def _validate(spec: TemplateSpec | dict[str, Any]) -> TemplateSpec:
        if isinstance(spec, TemplateSpec):
            return spec
        try:
            return TemplateSpec.model_validate(spec)
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first.get("loc", ()))
            raise TemplateError(f"{where}: {first.get('msg')}") from exc


def draft_from_english(
    description: str, *, writer: ClaudeWriter | None, page_dna: dict[str, Any] | None = None
) -> tuple[TemplateSpec, str]:
    """A template drafted from words. Returns (spec, source) where source is claude|built-in."""

    if writer is not None and writer.enabled:
        prompt = f"Reel type described by the creator:\n\n{description.strip()}\n"
        if page_dna:
            prompt += f"\nThe page it is for (Page DNA):\n{dumps(page_dna)}\n"
        prompt += (
            "\nWrite the template. Beats must add up to the intended length. Put the hook first."
            " Use scene_still shots when recurring characters appear in a place, composite when"
            " cut-outs over a background suit better, background_only for places without people."
        )
        try:
            spec = writer.structured(
                purpose="template",
                system=DRAFT_SYSTEM,
                prompt=prompt,
                output=TemplateSpec,
                max_tokens=6000,
                effort="medium",
                estimate_input_tokens=2500,
            )
            return spec, "claude"
        except WriterUnavailable:
            pass
    return _heuristic_template(description), "built-in"


def _heuristic_template(description: str) -> TemplateSpec:
    text = " ".join(description.split())
    lower = text.lower()
    look = (
        "boxed" if any(w in lower for w in ("big white", "bold", "captions", "boxed")) else "serif"
    )
    beats = [
        BeatSpec(
            role="hook",
            seconds=2.5,
            text="hook",
            text_hint="Stop the scroll in under 12 words",
            shot=ShotSpec(route="scene_still", action_hint="the most striking moment"),
        ),
        BeatSpec(
            role="build",
            seconds=3.0,
            text="line",
            text_hint="Develop the idea",
            shot=ShotSpec(route="scene_still", cameras=["pan_left", "pan_right"]),
        ),
        BeatSpec(
            role="payoff",
            seconds=3.5,
            text="reveal",
            text_hint="Pay off the hook",
            shot=ShotSpec(route="scene_still", cameras=["pull_out", "drift_up"]),
        ),
    ]
    return TemplateSpec(
        reel_type=text[:110] or "Custom reel",
        summary=text[:500],
        hook_style="curiosity gap",
        beats=beats,
        text=SOFT_LUXURY_POV.text.model_copy(update={"look": look}),
        min_seconds=6,
        max_seconds=15,
    )
