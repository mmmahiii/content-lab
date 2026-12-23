"""Storing reel templates, and drafting one from a plain-English description."""

from __future__ import annotations

import hashlib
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


# Published specs that differ from today's library. Hash the name too so that
# moving a spec between two templates can never make it eligible for an upgrade.
_LEGACY = {
    # b3fb31d
    "bb89090f1f7a6ae7fb99d66b0011c80bb950bb4c52cabc55facd21b89cc95bb8",  # The little things
    "79affc6cca5e7ab65f89443d97d48364d5ca362b2c15610fd17b872304d60096",  # Text thread
    "67fa6b028801918458cba12501a991d4be7c181f161c252b1ce2e114594a12a3",  # Notes app confession
    "de31ad56376cadb4341edcbf8fba0339ef7db64dda730acdde33b0bc6c0c2d67",  # Slow Sunday timeline
    "2715a9e26e6428dae192881cf9a73c457e594995753ae1d6cefc02c30e370fe7",  # Then vs now
    "4885ac54c873a06583a1f26d58555ad0cb744d72811e702ce0b7266ea4629982",  # He said, I heard
    "f65ef6ad23edf0bff45d342633ce1c14b7b9743e84ddc896c6c467503cd240e8",  # Quiet secret POV
    "8fd367c327007c01c23c9e2dfda07b67ff6bc8586ef1ced5b84c2e5ffaf8dfe6",  # Green flags, rated
    "e46ab2bf29ba3b958f8e0de1b9c82e343bee4904a47c7160f94833d06de87467",  # Cheap date, rich feeling
    "d317e05d661bb327cae321c0cfc093ad7491228977af07b5108929fe949f5605",  # The moment I knew
    "0e8aeca2e8c26f7dd677eb403259cf7ca7ebb5e90d498f68f7197ca55e5eb98d",  # Unpopular opinion
    "cbb11cf8611eb4a47e8178fd34f2e197f2314ae66cbd6fdd83704c89221fa234",  # Tell me without telling me
    "b8ecfac1822a9632529fafc20d2e3d448bbd5aa6ff32a8f5144303e169b3f6e1",  # Soft-luxury couple POV
    # 6ace866
    "e4f8edc64aab5700eac397407b6b9ea5592a14c64396c3f23c72b29b4c192790",  # 3-ingredient dinner
    "8d088556d190af0fcee5ccbde4d3dd8daa87e77af77a1a59853a638004441491",  # Mum's recipe by text
    "2f4f1548929c7e762b2a3aaa0a564c347349193ba0d5865d9fb6db8475001caa",  # Notes app recipe
    "3d1495f333188c0d6657fd7c314c7e3fd5b563404ebe8ae26c6b5cec60967c9a",  # Broke but fancy
    "f36bee1886692261750ffdfa32b427f86a29e0b61e00fbbe14d0f153579ef88a",  # 5-minute timeline
    "db8f326bc419f596bb8bb615ed52fdac58cc852244af00603dece449f3c7b214",  # Rating viral recipes
    "afded7ad1dd6d52eb41cc69ee3238b575950c1b08cc097f3e641810ae15a7bc3",  # Stop buying this
    "70f3192d642d5711dfaae13b1ec6ebc1f6986217857d68052a42b195d8eb35e3",  # Before and after plate
    # 098fa58
    "1be11610078b33893e30dcd6d3b4b2ed80d3ea6f956bb5142206139eff9d9c81",  # The 5am builder (animated story)
    "bddd524055acd3477b31bc88b1fb2062a6e93d2bd418d483bbe5776e0827b69a",  # What visionaries do differently (animated list)
    "74899839f74898eeefce2f18d238e4a8dde1e601a20c125e7457118059d06612",  # Luminary quote (animated)
    "8cb5ad6ce1d9c4131854f3d9e73cabbb6d81be8ba097dfbcbef2590db14a74e3",  # Then vs now: a founder's year (animated)
    "baa8e66d8ad3fa14bbef5991bb061c214071afef5e0cf416412adeb1c90095d4",  # Animated explainer (any page)
    "0efd8ce80174e14c7132de02bdf491fe5b966e742382147c547016cc61ef3305",  # Animated mini-story (any page)
}


def _fingerprint(name: str, spec: dict[str, Any]) -> str:
    return hashlib.sha256(dumps([name, spec]).encode()).hexdigest()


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

        library = dict(LIBRARY + COOKING_LIBRARY)
        with self.db.tx():
            if self.db.scalar("SELECT COUNT(*) FROM templates") == 0:
                self.create(
                    name=STARTER_NAME,
                    spec=SOFT_LUXURY_POV_V2,
                    description=SOFT_LUXURY_POV_V2.summary,
                    status="active",
                    source="starter",
                )
            if self.db.scalar("SELECT 1 FROM templates WHERE name = ?", (STARTER_NAME,)):
                library[STARTER_NAME] = SOFT_LUXURY_POV_V2
            self.ensure_builtins(library, "library_templates_added")

    def ensure_looks(self) -> list[str]:
        """One ready design for each text look, so a batch can use them all from day one."""

        from content_lab_factory.reels.builder import ready_designs

        return self.ensure_builtins(ready_designs(), "text_looks_added")

    def text_templates(self, **filters: Any) -> list[dict[str, Any]]:
        from content_lab_factory.studio.formats import template_kind

        return [row for row in self.list(**filters) if template_kind(self.db, row) == "text"]

    def archive_non_text(self) -> None:
        """Keep historical specs and reel references intact. Safe to repeat on startup."""
        from content_lab_factory.studio.formats import template_kind

        with self.db.tx():
            for row in self.list():
                if row["status"] != "archived" and template_kind(self.db, row) != "text":
                    self.update(row["id"], status="archived")

    def ensure_builtins(self, library: dict[str, TemplateSpec], setting: str) -> list[str]:
        """Check existing copies even when their names are already marked as installed."""
        made = []
        with self.db.tx():
            installed = self.db.get_setting(setting, [])
            added = set(installed)
            names = set()
            for row in self.list():
                name = row["name"]
                names.add(name)
                if name in library:
                    self._upgrade_builtin(row, library[name])
            if STARTER_NAME in library:
                added.add("Quiet secret POV")
            for name, spec in library.items():
                if name not in added and name not in names:
                    row = self.create(
                        name=name, spec=spec, description=spec.summary, source="library"
                    )
                    made.append(row["id"])
                if name != STARTER_NAME:
                    added.add(name)
            if sorted(added) != installed:
                self.db.set_setting(setting, sorted(added))
        return made

    def _upgrade_builtin(self, row: dict[str, Any], spec: TemplateSpec) -> None:
        tid, name, stored = row["id"], row["name"], row["spec"]
        key = f"builtin_spec:{tid}"
        previous = self.db.get_setting(key)
        if not isinstance(stored, dict) or row["description"] != stored.get("summary", ""):
            return
        original_starter = False
        if previous is not None:
            if previous != _fingerprint(name, stored):
                return
        else:
            if row["version"] != 1:
                return
            created = self.db.one(
                "SELECT detail FROM events WHERE subject = ? AND kind = 'created'", (tid,)
            )
            if created and created["detail"].get("source") not in ("starter", "library"):
                return
            try:
                legacy = TemplateSpec.model_validate(stored).model_dump()
            except ValidationError:
                return
            # Early couples templates predate the niche field.
            if "niche" not in stored and spec.niche == "couples":
                legacy["niche"] = "couples"
            original_starter = name == STARTER_NAME and _same(stored, SOFT_LUXURY_POV)
            if (
                legacy != spec.model_dump()
                and _fingerprint(name, legacy) not in _LEGACY
                and not original_starter
            ):
                return

        current = spec.model_dump()
        if original_starter:
            # Preserve the original soft-luxury starter's existing v1 to v2 migration.
            self.update(tid, spec=spec, description=spec.summary)
        elif stored != current:
            # Library refreshes are not owner edits. Keep version and timestamps intact.
            self.db.execute(
                "UPDATE templates SET spec = ?, description = ? WHERE id = ?",
                (dumps(current), spec.summary, tid),
            )
        fingerprint = _fingerprint(name, current)
        if previous != fingerprint:
            self.db.set_setting(key, fingerprint)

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
        if source in ("starter", "library"):
            self.db.set_setting(f"builtin_spec:{template_id}", _fingerprint(name, spec.model_dump()))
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
