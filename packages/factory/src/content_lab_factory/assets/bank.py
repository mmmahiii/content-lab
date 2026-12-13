"""The asset bank: reusable parts with permanent ids, versions, tags, rights and history."""

from __future__ import annotations

import shutil
from collections.abc import Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

from content_lab_factory.assets.kinds import KINDS, TAG_GROUPS, get_kind
from content_lab_factory.db import Database, dumps, now_iso
from content_lab_factory.media import make_thumbnail, media_type_for, mime_for, probe, sha256_file

STATUSES = ("draft", "approved", "rejected", "retired")
Tags = dict[str, list[str]]


class AssetError(ValueError):
    pass


def normalize_tags(raw: Mapping[str, Any] | Iterable[str] | None) -> Tags:
    """Tags as ``{group: [values]}``: lower-case, trimmed, de-duplicated, sorted.

    Accepts a mapping, or a list of ``"group:value"`` / plain strings (plain go to "other").
    """

    out: dict[str, set[str]] = {}
    if raw is None:
        return {}
    if isinstance(raw, Mapping):
        items: list[tuple[str, Any]] = list(raw.items())
    else:
        items = []
        for entry in raw:
            group, sep, value = str(entry).partition(":")
            items.append((group, value) if sep else ("other", group))
    for group, values in items:
        key = str(group).strip().lower() or "other"
        if isinstance(values, str):
            values = [v for v in values.split(",")]
        for value in values or []:
            clean = " ".join(str(value).strip().lower().split())
            if clean:
                out.setdefault(key, set()).add(clean[:60])
    return {k: sorted(v) for k, v in sorted(out.items()) if v}


def flat_tags(tags: Mapping[str, Iterable[str]]) -> set[str]:
    return {f"{g}:{v}" for g, values in tags.items() for v in values}


class AssetBank:
    def __init__(
        self,
        db: Database,
        files_dir: Path,
        *,
        ffmpeg_bin: str = "ffmpeg",
        ffprobe_bin: str = "ffprobe",
    ) -> None:
        self.db = db
        self.files_dir = files_dir
        self.ffmpeg_bin = ffmpeg_bin
        self.ffprobe_bin = ffprobe_bin

    # ---- paths -------------------------------------------------------------------------
    def asset_dir(self, asset_id: str) -> Path:
        return self.files_dir / "assets" / asset_id

    def file_path(self, asset_id: str, version: int | None = None) -> Path | None:
        asset = self.get(asset_id)
        if asset is None:
            return None
        v = version or asset["current_version"]
        row = self.db.one(
            "SELECT file FROM asset_versions WHERE asset_id = ? AND version = ?", (asset_id, v)
        )
        if not row or not row["file"]:
            return None
        path = self.files_dir / row["file"]
        return path if path.exists() else None

    def thumb_path(self, asset_id: str) -> Path | None:
        asset = self.get(asset_id)
        if asset is None:
            return None
        thumb = self.asset_dir(asset_id) / f"v{asset['current_version']}.thumb.webp"
        if thumb.exists():
            return thumb
        source = self.file_path(asset_id)
        if source is None:
            return None
        return make_thumbnail(source, thumb, ffmpeg_bin=self.ffmpeg_bin)

    # ---- create / update ---------------------------------------------------------------
    def create(
        self,
        *,
        kind: str,
        title: str,
        file: Path | None = None,
        text: str | None = None,
        spec: Mapping[str, Any] | None = None,
        tags: Mapping[str, Any] | Iterable[str] | None = None,
        page_id: str | None = None,
        cast_ids: Iterable[str] = (),
        rights: Mapping[str, Any] | None = None,
        provenance: Mapping[str, Any] | None = None,
        flags: Iterable[str] = (),
        status: str = "approved",
        attrs: Mapping[str, Any] | None = None,
        move_file: bool = False,
    ) -> dict[str, Any]:
        spec_kind = get_kind(kind)
        if status not in STATUSES:
            raise AssetError(f"status must be one of {STATUSES}")
        merged_attrs: dict[str, Any] = dict(attrs or {})
        if spec_kind.media in ("image", "video", "audio"):
            if file is None:
                raise AssetError(f"a {spec_kind.label.lower()} needs a file")
            actual = media_type_for(file)
            if actual != spec_kind.media:
                raise AssetError(
                    f"a {spec_kind.label.lower()} must be {spec_kind.media}, got {actual} "
                    f"({file.suffix or 'no extension'})"
                )
        elif spec_kind.media == "text":
            if not (text or "").strip():
                raise AssetError(f"a {spec_kind.label.lower()} needs text")
            merged_attrs["text"] = text.strip()  # type: ignore[union-attr]
        elif spec_kind.media == "spec":
            if not spec:
                raise AssetError("a format needs a spec")
            merged_attrs["spec"] = dict(spec)

        asset_id = self.db.next_id(spec_kind.prefix)
        stamp = now_iso()
        rel_file: str | None = None
        sha = mime = None
        size = None
        if file is not None:
            dest_dir = self.asset_dir(asset_id)
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / f"v1{file.suffix.lower()}"
            (shutil.move if move_file else shutil.copyfile)(str(file), str(dest))
            info = probe(dest, self.ffprobe_bin)
            merged_attrs.update({k: v for k, v in info.items() if v is not None})
            rel_file = str(dest.relative_to(self.files_dir))
            sha, mime, size = sha256_file(dest), mime_for(dest), dest.stat().st_size
            if spec_kind.needs_alpha and not info.get("has_alpha"):
                flags = [*flags, "no_transparency"]
        with self.db.tx() as conn:
            conn.execute(
                "INSERT INTO assets(id, kind, title, status, page_id, tags, attrs, cast_ids,"
                " rights, provenance, flags, current_version, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
                (
                    asset_id,
                    kind,
                    title.strip()[:200] or asset_id,
                    status,
                    page_id,
                    dumps(normalize_tags(tags)),
                    dumps(merged_attrs),
                    dumps(sorted(set(cast_ids))),
                    dumps(dict(rights or {"source": "uploaded"})),
                    dumps(dict(provenance or {})),
                    dumps(sorted(set(flags))),
                    stamp,
                    stamp,
                ),
            )
            conn.execute(
                "INSERT INTO asset_versions(asset_id, version, file, sha256, mime, bytes, note,"
                " created_at) VALUES (?, 1, ?, ?, ?, ?, ?, ?)",
                (asset_id, rel_file, sha, mime, size, "created", stamp),
            )
        self.db.log_event(
            asset_id,
            "created",
            {"kind": kind, "status": status, "made_by": (provenance or {}).get("provider")},
        )
        result = self.get(asset_id)
        assert result is not None
        return result

    def add_version(
        self,
        asset_id: str,
        file: Path,
        *,
        note: str = "",
        provenance: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        asset = self.require(asset_id)
        spec_kind = get_kind(asset["kind"])
        if spec_kind.media not in ("image", "video", "audio"):
            raise AssetError(f"a {spec_kind.label.lower()} has no file to replace")
        actual = media_type_for(file)
        if actual != spec_kind.media:
            raise AssetError(
                f"a {spec_kind.label.lower()} must be {spec_kind.media}, got {actual} "
                f"({file.suffix or 'no extension'})"
            )
        version = int(asset["current_version"]) + 1
        dest = self.asset_dir(asset_id) / f"v{version}{file.suffix.lower()}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, dest)
        info = probe(dest, self.ffprobe_bin)
        attrs = {**asset["attrs"], **{k: v for k, v in info.items() if v is not None}}
        stamp = now_iso()
        with self.db.tx() as conn:
            conn.execute(
                "INSERT INTO asset_versions(asset_id, version, file, sha256, mime, bytes, note,"
                " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    asset_id,
                    version,
                    str(dest.relative_to(self.files_dir)),
                    sha256_file(dest),
                    mime_for(dest),
                    dest.stat().st_size,
                    note,
                    stamp,
                ),
            )
            conn.execute(
                "UPDATE assets SET current_version = ?, attrs = ?, provenance = ?, updated_at = ?"
                " WHERE id = ?",
                (
                    version,
                    dumps(attrs),
                    dumps({**asset["provenance"], **(provenance or {})}),
                    stamp,
                    asset_id,
                ),
            )
        self.db.log_event(asset_id, "new_version", {"version": version, "note": note})
        return self.require(asset_id)

    def update(self, asset_id: str, **fields: Any) -> dict[str, Any]:
        asset = self.require(asset_id)
        allowed = {"title", "tags", "status", "rights", "flags", "cast_ids", "page_id", "attrs"}
        changes: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in allowed or value is None:
                continue
            if key == "status" and value not in STATUSES:
                raise AssetError(f"status must be one of {STATUSES}")
            if key == "tags":
                value = normalize_tags(value)
            if key in ("flags", "cast_ids"):
                value = sorted(set(value))
            if key == "attrs":
                value = {**asset["attrs"], **value}
            changes[key] = value
        if not changes:
            return asset
        sets = ", ".join(f"{k} = ?" for k in changes)
        params = [dumps(v) if not isinstance(v, str) else v for v in changes.values()]
        self.db.execute(
            f"UPDATE assets SET {sets}, updated_at = ? WHERE id = ?",
            (*params, now_iso(), asset_id),
        )
        self.db.log_event(asset_id, "updated", {k: changes[k] for k in changes if k != "attrs"})
        return self.require(asset_id)

    # ---- read --------------------------------------------------------------------------
    def get(self, asset_id: str) -> dict[str, Any] | None:
        return self.db.one("SELECT * FROM assets WHERE id = ?", (asset_id,))

    def require(self, asset_id: str) -> dict[str, Any]:
        asset = self.get(asset_id)
        if asset is None:
            raise KeyError(asset_id)
        return asset

    def versions(self, asset_id: str) -> list[dict[str, Any]]:
        return self.db.all(
            "SELECT version, sha256, mime, bytes, note, created_at FROM asset_versions"
            " WHERE asset_id = ? ORDER BY version DESC",
            (asset_id,),
        )

    def list(
        self,
        *,
        kind: str | None = None,
        status: str | None = None,
        page_id: str | None = None,
        tag: str | None = None,
        query: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM assets WHERE 1=1"
        params: list[Any] = []
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        if status:
            sql += " AND status = ?"
            params.append(status)
        if page_id:
            sql += " AND (page_id = ? OR page_id IS NULL)"
            params.append(page_id)
        if query:
            sql += " AND (title LIKE ? OR id LIKE ? OR tags LIKE ? OR attrs LIKE ?)"
            like = f"%{query.strip()}%"
            params += [like, like, like, like]
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(max(1, min(limit, 1000)))
        rows = self.db.all(sql, params)
        if tag:
            wanted = normalize_tags([tag])
            wanted_flat = flat_tags(wanted)
            rows = [
                r
                for r in rows
                if wanted_flat & flat_tags(r["tags"])
                or (
                    wanted.get("other")
                    and set(wanted["other"]) & {v for values in r["tags"].values() for v in values}
                )
            ]
        return rows

    def counts(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {k: {} for k in KINDS}
        for row in self.db.all("SELECT kind, status, COUNT(*) AS n FROM assets GROUP BY 1, 2"):
            out.setdefault(row["kind"], {})[row["status"]] = int(row["n"])
        return out

    # ---- usage & cooldown --------------------------------------------------------------
    def record_usage(
        self,
        *,
        asset_id: str,
        reel_id: str,
        page_id: str | None,
        role: str,
        decision: str,
        transform: Mapping[str, Any] | None = None,
    ) -> None:
        self.db.execute(
            "INSERT INTO asset_usage(asset_id, reel_id, page_id, role, decision, transform,"
            " used_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (asset_id, reel_id, page_id, role, decision, dumps(dict(transform or {})), now_iso()),
        )

    def usage(self, asset_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.db.all(
            "SELECT * FROM asset_usage WHERE asset_id = ? ORDER BY id DESC LIMIT ?",
            (asset_id, limit),
        )

    def use_counts(self) -> dict[str, int]:
        return {
            r["asset_id"]: int(r["n"])
            for r in self.db.all("SELECT asset_id, COUNT(*) AS n FROM asset_usage GROUP BY 1")
        }

    def recent_reels_on_page(self, page_id: str | None, limit: int) -> list[str]:
        """The page's most recent reel ids that used any asset, newest first."""

        rows = self.db.all(
            "SELECT reel_id, MAX(id) AS last FROM asset_usage WHERE page_id IS ?"
            " GROUP BY reel_id ORDER BY last DESC LIMIT ?",
            (page_id, limit),
        )
        return [r["reel_id"] for r in rows]

    def uses_in_reels(self, reel_ids: Iterable[str]) -> dict[str, list[dict[str, Any]]]:
        ids = list(reel_ids)
        if not ids:
            return {}
        marks = ",".join("?" for _ in ids)
        out: dict[str, list[dict[str, Any]]] = {}
        for row in self.db.all(
            f"SELECT * FROM asset_usage WHERE reel_id IN ({marks}) ORDER BY id DESC",
            ids,
        ):
            out.setdefault(row["asset_id"], []).append(row)
        return out

    # ---- compatibility -----------------------------------------------------------------
    def set_compatibility(self, a: str, b: str, score: float, reason: str = "") -> None:
        if a == b:
            raise AssetError("an asset is always compatible with itself")
        self.require(a)
        self.require(b)
        lo, hi = sorted((a, b))
        score = max(-1.0, min(1.0, float(score)))
        self.db.execute(
            "INSERT INTO compatibility(a, b, score, reason) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(a, b) DO UPDATE SET score = excluded.score, reason = excluded.reason",
            (lo, hi, score, reason),
        )
        self.db.log_event(a, "compatibility", {"with": b, "score": score, "reason": reason})
        self.db.log_event(b, "compatibility", {"with": a, "score": score, "reason": reason})

    def compatibility_for(self, asset_id: str) -> dict[str, float]:
        rows = self.db.all(
            "SELECT a, b, score FROM compatibility WHERE a = ? OR b = ?", (asset_id, asset_id)
        )
        return {(r["b"] if r["a"] == asset_id else r["a"]): float(r["score"]) for r in rows}

    def compatibility_pairs(self, ids: Iterable[str]) -> dict[tuple[str, str], float]:
        ids = list(ids)
        if not ids:
            return {}
        marks = ",".join("?" for _ in ids)
        rows = self.db.all(
            f"SELECT a, b, score FROM compatibility WHERE a IN ({marks}) OR b IN ({marks})",
            [*ids, *ids],
        )
        return {(r["a"], r["b"]): float(r["score"]) for r in rows}

    # ---- checks ------------------------------------------------------------------------
    @staticmethod
    def block_reason(asset: Mapping[str, Any], today: date | None = None) -> str | None:
        """Why an asset must not be used at all, or None."""

        if asset["status"] in ("rejected", "retired"):
            return f"{asset['status']}"
        flags = set(asset.get("flags") or [])
        if "looks_fake" in flags:
            return "marked as looking fake"
        expires = (asset.get("rights") or {}).get("expires")
        if expires:
            try:
                if date.fromisoformat(str(expires)[:10]) < (today or date.today()):
                    return f"rights expired on {expires}"
            except ValueError:
                pass
        return None

    def history(self, asset_id: str) -> dict[str, Any]:
        return {
            "versions": self.versions(asset_id),
            "usage": self.usage(asset_id),
            "events": self.db.events_for(asset_id),
            "compatibility": self.compatibility_for(asset_id),
        }


__all__ = ["STATUSES", "TAG_GROUPS", "AssetBank", "AssetError", "flat_tags", "normalize_tags"]
