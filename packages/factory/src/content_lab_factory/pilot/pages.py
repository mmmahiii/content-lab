"""Pages, their Page DNA and their recurring cast (the pilot's identity layer)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from content_lab_factory.assets.bank import AssetBank
from content_lab_factory.assets.maker import AssetMaker
from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.media import sha256_file
from content_lab_factory.pilot import dna as dna_mod
from content_lab_factory.providers.llm import ClaudeWriter

PAGE_STATUSES = ("active", "paused")
CHARACTER_STATUSES = ("draft", "approved", "retired")
PROFILE_FIELDS = (
    "archetype",
    "age_band",
    "look",
    "fashion_signature",
    "tone",
    "phrases",
    "role_on_page",
    "role_in_template",
)


TEST_HANDLE = "@faceless.kitchen"
# The development page's identity: written by hand, so it costs nothing to set up.
_FOOD_WORDS = ("cook", "recipe", "food", "kitchen", "dinner", "meal", "baking")


def page_niche(db: Database, page_id: str | None) -> str | None:
    """The page's kind: as set, else read from its Page DNA's niche line and tags only (food
    words there mean cooking; every other page so far is a couples page). Captions, past
    winners and the like are ignored: a couples page can mention a dinner date."""

    if not page_id:
        return None
    niche = db.get_setting(f"page_niche:{page_id}")
    if niche:
        return str(niche)
    row = db.one("SELECT dna FROM pages WHERE id = ?", (page_id,))
    if not row:
        return None
    dna = row["dna"] or {}
    about = " ".join(
        [str(dna.get("niche") or "")] + [str(t) for t in (dna.get("niche_tags") or [])]
    ).lower()
    return "cooking" if any(w in about for w in _FOOD_WORDS) else "couples"


KITCHEN_DNA: dict[str, Any] = {
    "niche": "Faceless home cooking: cheap, quick, real dinners, shown with hands and food only",
    "niche_tags": ["cooking", "easy recipes", "budget meals", "dinner ideas", "faceless"],
    "audience": "UK 18-34s who cook for themselves after work and on a budget",
    "language": "English (UK)",
    "voice": (
        "like a mate texting you a recipe: lowercase, short, a bit cheeky, real prices and"
        " real times, no chef words, no 'elevate' or 'delectable'"
    ),
    "personas": [],
    "visual_style": (
        "hands and food only, never a face; warm window light, real home kitchen, overhead"
        " and counter-height close-ups, a little mess"
    ),
    "sound_style": "upbeat lo-fi and playful beats, no voice",
    "posting_rhythm": "3 a day while testing (never posted)",
    "caption_style": "one casual line, the recipe in short steps, a question to comment on",
    "hashtags": ["#easyrecipes", "#dinnerideas", "#cheapmeals", "#homecooking"],
    "off_limits": ["diet talk", "weight loss", "calorie counting", "food shaming", "faces"],
    "past_winners": "",
    "suggested_reel_type": "3-ingredient dinners and notes-app recipes",
    "open_questions": [],
    "notes": "Test page for getting reel quality right. Reels made here are never posted.",
}
MIX = "mix"  # a page "template" that rotates through every active template


class PageError(ValueError):
    pass


def normalize_handle(handle: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._]", "", handle.strip().lstrip("@"))
    if not clean:
        raise PageError("enter the page's handle, like @lovedripworld")
    return "@" + clean.lower()


class PageStore:
    def __init__(
        self,
        *,
        db: Database,
        files_dir: Path,
        writer: ClaudeWriter,
        bank: AssetBank,
        maker: AssetMaker,
    ) -> None:
        self.db = db
        self.files_dir = files_dir
        self.writer = writer
        self.bank = bank
        self.maker = maker

    # ---- pages --------------------------------------------------------------------------
    def create(
        self, handle: str, platform: str = "instagram", daily_target: int = 3
    ) -> dict[str, Any]:
        handle = normalize_handle(handle)
        if self.db.one("SELECT id FROM pages WHERE handle = ?", (handle,)):
            raise PageError(f"{handle} is already set up")
        page_id = self.db.next_id("PAGE", 3)
        stamp = now_iso()
        self.db.execute(
            "INSERT INTO pages(id, handle, platform, status, daily_target, created_at, updated_at)"
            " VALUES (?, ?, ?, 'active', ?, ?, ?)",
            (page_id, handle, platform, max(1, min(daily_target, 12)), stamp, stamp),
        )
        self.db.log_event(page_id, "created", {"handle": handle})
        return self.require(page_id)

    def get(self, page_id: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM pages WHERE id = ?", (page_id,))
        if row:
            selected = self.db.get_setting(f"page_template:{page_id}", MIX)
            if selected != MIX and not self.db.scalar(
                "SELECT 1 FROM templates WHERE id = ? AND status = 'active'", (selected,)
            ):
                selected = MIX
            row["template_id"] = selected
            row["pilot_start"] = self.db.get_setting(f"pilot_start:{page_id}")
            world = self.world_of(page_id)
            source = (
                self.db.one("SELECT handle FROM pages WHERE id = ?", (world,)) if world else None
            )
            row["test_page_of"] = source["handle"] if source else None
            row["test_page"] = self.is_test_page(page_id)
            row["niche"] = self.niche_of(page_id)
        return row

    # ---- the test page ----------------------------------------------------------------------
    def world_of(self, page_id: str | None) -> str | None:
        """For a test page, the real page whose couple, pictures and Page DNA it borrows."""

        return self.db.get_setting(f"dev_world:{page_id}") if page_id else None

    def niche_of(self, page_id: str | None) -> str | None:
        return page_niche(self.db, page_id)

    def is_test_page(self, page_id: str) -> bool:
        return bool(
            self.db.get_setting(f"test_page:{page_id}")
            or self.db.get_setting(f"dev_world:{page_id}")
        )

    def ensure_test_page(self) -> dict[str, Any] | None:
        """Once: the development page, a faceless cooking page in a niche of its own.

        Reels made there are for getting quality right and are never posted. Its pictures show
        hands and food only, so it needs no recurring cast, and it makes a mix of the cooking
        templates. Pages that existed before were all couples pages; they are labelled so, and
        the old couples test page (if any) is paused.
        """

        if self.db.get_setting("kitchen_page_setup"):
            return None
        for page in self.list():
            if not self.niche_of(page["id"]):
                self.db.set_setting(f"page_niche:{page['id']}", "couples")
        old = self.db.get_setting("test_page_setup")
        if old and self.get(old) and self.require(old)["status"] != "paused":
            self.update(old, status="paused")
        handle = TEST_HANDLE
        n = 2
        while self.db.one("SELECT id FROM pages WHERE handle = ?", (handle,)):
            handle, n = f"{TEST_HANDLE}{n}", n + 1
        page = self.create(handle, "instagram", daily_target=3)
        self.db.set_setting(f"page_niche:{page['id']}", "cooking")
        self.db.set_setting(f"test_page:{page['id']}", True)
        self._write_dna(page["id"], dict(KITCHEN_DNA), "approved")
        self.update(page["id"], template_id=MIX)
        self.db.set_setting("kitchen_page_setup", page["id"])
        self.db.log_event(page["id"], "test_page_created", {"niche": "cooking"})
        return self.require(page["id"])

    def require(self, page_id: str) -> dict[str, Any]:
        row = self.get(page_id)
        if row is None:
            raise KeyError(page_id)
        return row

    def list(self) -> list[dict[str, Any]]:
        return [self.require(r["id"]) for r in self.db.all("SELECT id FROM pages ORDER BY id")]

    def update(
        self,
        page_id: str,
        *,
        status: str | None = None,
        daily_target: int | None = None,
        template_id: str | None = None,
        pilot_start: str | None = None,
    ) -> dict[str, Any]:
        page = self.require(page_id)
        if status is not None:
            if status not in PAGE_STATUSES:
                raise PageError("a page is either active or paused")
            self.db.execute(
                "UPDATE pages SET status = ?, updated_at = ? WHERE id = ?",
                (status, now_iso(), page_id),
            )
            if status != page["status"]:
                self.db.log_event(page_id, "paused" if status == "paused" else "resumed")
        if daily_target is not None:
            self.db.execute(
                "UPDATE pages SET daily_target = ?, updated_at = ? WHERE id = ?",
                (max(1, min(daily_target, 12)), now_iso(), page_id),
            )
        if template_id is not None:
            self.db.set_setting(f"page_template:{page_id}", template_id)
        if pilot_start is not None:
            self.db.set_setting(f"pilot_start:{page_id}", pilot_start or None)
        return self.require(page_id)

    # ---- what the user shares about the page ------------------------------------------------
    def add_source(
        self, page_id: str, *, kind: str, text: str | None = None, file: Path | None = None
    ) -> dict[str, Any]:
        self.require(page_id)
        if kind not in ("screenshot", "caption", "note"):
            raise PageError("add a screenshot, a caption or a note")
        stored = None
        if kind == "screenshot":
            if file is None:
                raise PageError("a screenshot needs an image file")
            folder = self.files_dir / "pages" / page_id
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"{sha256_file(file)[:16]}{file.suffix.lower() or '.png'}"
            shutil.copyfile(file, target)
            stored = str(target.relative_to(self.files_dir))
        elif not (text or "").strip():
            raise PageError("paste some text first")
        with self.db.tx() as conn:
            cur = conn.execute(
                "INSERT INTO page_sources(page_id, kind, file, text, created_at) VALUES (?,?,?,?,?)",
                (page_id, kind, stored, (text or "").strip() or None, now_iso()),
            )
            source_id = cur.lastrowid
        return self.db.one("SELECT * FROM page_sources WHERE id = ?", (source_id,)) or {}

    def add_captions(self, page_id: str, blob: str) -> int:
        """Many captions pasted at once, separated by blank lines or lines of dashes."""

        parts = [p.strip() for p in re.split(r"\n\s*(?:-{3,}|={3,})?\s*\n", blob) if p.strip()]
        for part in parts:
            self.add_source(page_id, kind="caption", text=part)
        return len(parts)

    def sources(self, page_id: str) -> list[dict[str, Any]]:
        return self.db.all(
            "SELECT * FROM page_sources WHERE page_id = ? ORDER BY id DESC", (page_id,)
        )

    def remove_source(self, page_id: str, source_id: int) -> None:
        row = self.db.one(
            "SELECT * FROM page_sources WHERE id = ? AND page_id = ?", (source_id, page_id)
        )
        if row is None:
            raise KeyError(source_id)
        self.db.execute("DELETE FROM page_sources WHERE id = ?", (source_id,))
        if row.get("file"):
            (self.files_dir / row["file"]).unlink(missing_ok=True)

    def source_path(self, page_id: str, source_id: int) -> Path | None:
        row = self.db.one(
            "SELECT file FROM page_sources WHERE id = ? AND page_id = ?", (source_id, page_id)
        )
        return self.files_dir / row["file"] if row and row.get("file") else None

    # ---- Page DNA -------------------------------------------------------------------------
    def extract_dna(self, page_id: str) -> tuple[dict[str, Any], str]:
        page = self.require(page_id)
        sources = self.sources(page_id)
        images = [self.files_dir / s["file"] for s in sources if s["kind"] == "screenshot"]
        captions = [s["text"] for s in sources if s["kind"] == "caption" and s.get("text")]
        notes = [s["text"] for s in sources if s["kind"] == "note" and s.get("text")]
        dna, source = dna_mod.extract(
            handle=page["handle"],
            platform=page["platform"],
            captions=captions,
            notes=notes,
            images=[p for p in images if p.exists()],
            writer=self.writer,
            subject=page_id,
        )
        data = dna.model_dump() | {"_source": source, "_from": len(sources)}
        self._write_dna(page_id, data, "draft")
        self.db.log_event(page_id, "dna_drafted", {"source": source, "from": len(sources)})
        return data, source

    def set_dna(self, page_id: str, dna: dict[str, Any]) -> dict[str, Any]:
        self.require(page_id)
        meta = {k: v for k, v in dna.items() if k.startswith("_")}
        clean = dna_mod.clean(
            dna_mod.PageDNA.model_validate({k: v for k, v in dna.items() if not k.startswith("_")})
        )
        self._write_dna(page_id, clean.model_dump() | meta, "draft")
        self.db.log_event(page_id, "dna_edited")
        return self.require(page_id)

    def approve_dna(self, page_id: str) -> dict[str, Any]:
        page = self.require(page_id)
        if not page["dna"] or page["dna_status"] == "none":
            raise PageError("draft the Page DNA first")
        dna = dna_mod.PageDNA.model_validate(
            {k: v for k, v in page["dna"].items() if not k.startswith("_")}
        )
        if not dna.niche.strip():
            raise PageError("say what the page is about before approving")
        self.db.execute(
            "UPDATE pages SET dna_status = 'approved', updated_at = ? WHERE id = ?",
            (now_iso(), page_id),
        )
        self.db.log_event(page_id, "dna_approved")
        return self.require(page_id)

    def _write_dna(self, page_id: str, data: dict[str, Any], status: str) -> None:
        self.db.execute(
            "UPDATE pages SET dna = ?, dna_status = ?, updated_at = ? WHERE id = ?",
            (dumps(data), status, now_iso(), page_id),
        )

    # ---- recurring cast ---------------------------------------------------------------------
    def characters(self, page_id: str | None = None) -> list[dict[str, Any]]:
        page_id = self.world_of(page_id) or page_id
        if page_id:
            return self.db.all("SELECT * FROM characters WHERE page_id = ? ORDER BY id", (page_id,))
        return self.db.all("SELECT * FROM characters ORDER BY id")

    def character(self, character_id: str) -> dict[str, Any] | None:
        return self.db.one("SELECT * FROM characters WHERE id = ?", (character_id,))

    def require_character(self, character_id: str) -> dict[str, Any]:
        row = self.character(character_id)
        if row is None:
            raise KeyError(character_id)
        return row

    def create_character(
        self, page_id: str, *, name: str, profile: dict[str, Any]
    ) -> dict[str, Any]:
        self.require(page_id)
        if not name.strip():
            raise PageError("give the character a name")
        cid = self.db.next_id("PERSON", 3)
        stamp = now_iso()
        self.db.execute(
            "INSERT INTO characters(id, page_id, name, status, profile, created_at, updated_at)"
            " VALUES (?, ?, ?, 'draft', ?, ?, ?)",
            (cid, page_id, name.strip(), dumps(_profile(profile)), stamp, stamp),
        )
        self.db.log_event(cid, "created", {"page_id": page_id})
        return self.require_character(cid)

    def cast_from_dna(self, page_id: str) -> list[dict[str, Any]]:
        """One draft character per DNA persona that doesn't have one yet."""

        page = self.require(page_id)
        existing = {
            str((c.get("profile") or {}).get("role_in_template", "")).lower()
            for c in self.characters(page_id)
            if c["status"] != "retired"
        }
        made = []
        for persona in (page.get("dna") or {}).get("personas", []):
            role = str(persona.get("role", "")).lower()
            if not role or role in existing:
                continue
            profile = {k: persona.get(k, "") for k in PROFILE_FIELDS if k != "role_in_template"}
            profile["role_in_template"] = role
            made.append(
                self.create_character(
                    page_id, name=persona.get("name") or role.title(), profile=profile
                )
            )
            existing.add(role)
        return made

    def update_character(
        self,
        character_id: str,
        *,
        name: str | None = None,
        profile: dict[str, Any] | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        row = self.require_character(character_id)
        if status is not None and status not in CHARACTER_STATUSES:
            raise PageError(f"status must be one of {CHARACTER_STATUSES}")
        if status == "approved" and not row["reference_asset_ids"]:
            raise PageError("add or make at least one reference picture before approving")
        self.db.execute(
            "UPDATE characters SET name = ?, profile = ?, status = ?, updated_at = ? WHERE id = ?",
            (
                (name or row["name"]).strip(),
                dumps(_profile({**row["profile"], **(profile or {})})),
                status or row["status"],
                now_iso(),
                character_id,
            ),
        )
        self.db.log_event(
            character_id,
            "updated",
            {"status": status} if status else {"fields": sorted(profile or {})},
        )
        return self.require_character(character_id)

    def add_reference(
        self, character_id: str, file: Path, *, title: str | None = None
    ) -> dict[str, Any]:
        row = self.require_character(character_id)
        asset = self.bank.create(
            kind="character",
            title=title or f"{row['name']} reference",
            file=file,
            page_id=row["page_id"],
            cast_ids=[character_id],
            tags={"theme": [str(row["profile"].get("role_in_template") or "person")]},
            provenance={"made_by": "upload", "use": "character reference"},
            status="approved",
        )
        self._link_reference(character_id, asset["id"])
        return asset

    def make_reference(self, character_id: str) -> dict[str, Any]:
        """A paid (or stand-in) portrait that becomes the character's look reference."""

        row = self.require_character(character_id)
        page = self.require(row["page_id"]) if row["page_id"] else None
        style = ((page or {}).get("dna") or {}).get("visual_style", "")
        asset = self.maker.make(
            kind="character",
            description=(
                f"Reference picture of {row['name']}: full body, standing, neutral pose,"
                " facing camera, even soft light."
            ),
            cast_ids=[character_id],
            page_id=row["page_id"],
            style=style,
            tags={"theme": [str(row["profile"].get("role_in_template") or "person")]},
            title=f"{row['name']} reference",
            status="draft",
            purpose="make_character",
            subject=character_id,
        )
        self._link_reference(character_id, asset["id"])
        return asset

    def remove_reference(self, character_id: str, asset_id: str) -> dict[str, Any]:
        row = self.require_character(character_id)
        refs = [r for r in row["reference_asset_ids"] if r != asset_id]
        self.db.execute(
            "UPDATE characters SET reference_asset_ids = ?, updated_at = ? WHERE id = ?",
            (dumps(refs), now_iso(), character_id),
        )
        return self.require_character(character_id)

    def _link_reference(self, character_id: str, asset_id: str) -> None:
        row = self.require_character(character_id)
        refs = [*row["reference_asset_ids"], asset_id]
        self.db.execute(
            "UPDATE characters SET reference_asset_ids = ?, updated_at = ? WHERE id = ?",
            (dumps(refs[-6:]), now_iso(), character_id),
        )
        self.db.log_event(character_id, "reference_added", {"asset_id": asset_id})


def _profile(profile: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in PROFILE_FIELDS:
        value = profile.get(key, "")
        if key == "phrases":
            if isinstance(value, str):
                value = [p.strip() for p in value.split(",") if p.strip()]
            out[key] = [str(p).strip() for p in value if str(p).strip()][:12]
        else:
            out[key] = str(value or "").strip()[:400]
    out["role_in_template"] = out["role_in_template"].lower()
    return out
