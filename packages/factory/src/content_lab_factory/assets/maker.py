"""Making new visual assets, under the spend cap, and saving them back to the bank.

Every new asset is tagged from the brief that asked for it and carries its full recipe
(provider, model, prompt, the reference assets it was built from, cost), so it can be found
and reused later instead of being made again.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from content_lab_factory.assets.bank import AssetBank, normalize_tags
from content_lab_factory.assets.kinds import get_kind
from content_lab_factory.db import Database
from content_lab_factory.providers.images import (
    GeneratedImage,
    ImageProvider,
    ImageProviderError,
    has_real_alpha,
    key_out_green,
)
from content_lab_factory.spend import SpendGuard

MAKEABLE = ("background", "scene", "character", "object", "overlay")

_PHOTO = (
    "Vertical 9:16 photograph for a short-form video. Natural, believable, high-end phone or"
    " mirrorless camera look with soft real light and shadows."
)
_BASE_RULES = (
    "No text, captions, watermarks, logos or brand names anywhere in the image."
    " Any people are fictional adults, not real or"
    " famous individuals."
)


def build_prompt(
    *,
    kind: str,
    description: str,
    tags: Mapping[str, list[str]],
    style: str = "",
    cast: Sequence[Mapping[str, Any]] = (),
    has_references: bool = False,
) -> str:
    tag_words = "; ".join(f"{group}: {', '.join(values)}" for group, values in tags.items())
    lines: list[str] = []
    faceless = "faceless" in (tags.get("shot") or [])
    if kind == "background" and faceless and tags.get("dish"):
        lines.append(f"A faceless close-up for a short cooking video: {description or tag_words}.")
        lines.append(
            "Hands and forearms may appear; never a face or a head. The food is the hero:"
            " appetising, real, a little messy, natural light, shot from above or close at"
            " counter height."
        )
    elif kind == "background" and faceless:
        # Comics, explainers and food pages can all ask for a faceless shot.
        lines.append(f"A vertical backdrop for a faceless video: {description or tag_words}.")
        lines.append("Show only the requested subject, never a face or a head.")
    elif kind == "background":
        lines.append(f"An empty place with no people in it: {description or tag_words}.")
        lines.append("Leave calm space in the middle and lower third where people could stand.")
    elif kind == "scene":
        who = "; ".join(_cast_line(c) for c in cast) or "the people described"
        lines.append(f"A candid moment: {description or tag_words}.")
        lines.append(f"People: {who}.")
        if has_references:
            lines.append(
                "Use the reference images: keep each person's face, hair, build and outfit"
                " exactly consistent with their reference; use the place reference as the"
                " setting. Match lighting and add contact shadows so nobody looks pasted in."
            )
    elif kind == "character":
        who = "; ".join(_cast_line(c) for c in cast) or description
        lines.append(f"A single full-body portrait of {who}. {description}".strip())
        lines.append("Isolated subject on a transparent background, whole body in frame, no floor.")
        if has_references:
            lines.append("Keep the person identical to the reference images.")
    elif kind == "object":
        lines.append(f"A single product-style shot of {description or tag_words}.")
        lines.append("Isolated object on a transparent background, soft studio light.")
    elif kind == "overlay":
        lines.append(f"A subtle full-frame overlay texture: {description or tag_words}.")
    if any(word in style.lower() for word in ("illustrated", "cartoon", "comic-style")):
        lines.append("Vertical 9:16 illustration in the requested style.")
    else:
        lines.append(_PHOTO)
    lines.append(_BASE_RULES)
    if style:
        lines.append(f"Visual style: {style}.")
    if tag_words:
        lines.append(f"Feel: {tag_words}.")
    return " ".join(lines)


def _cast_line(character: Mapping[str, Any]) -> str:
    profile = character.get("profile") or {}
    bits = [character.get("name") or "", profile.get("archetype", ""), profile.get("look", "")]
    if profile.get("fashion_signature"):
        bits.append(f"wearing {profile['fashion_signature']}")
    return ", ".join(b for b in bits if b)


class AssetMaker:
    def __init__(
        self, *, db: Database, bank: AssetBank, provider: ImageProvider, spend: SpendGuard
    ) -> None:
        self.db = db
        self.bank = bank
        self.provider = provider
        self.spend = spend

    @property
    def is_placeholder(self) -> bool:
        return self.provider.name == "placeholder"

    def estimate_gbp(self, count: int = 1) -> float:
        return self.spend.to_gbp(self.provider.estimate_usd(count))

    def make(
        self,
        *,
        kind: str,
        description: str,
        tags: Mapping[str, Any] | Iterable[str] | None = None,
        title: str | None = None,
        cast_ids: Sequence[str] = (),
        reference_asset_ids: Sequence[str] = (),
        page_id: str | None = None,
        style: str = "",
        status: str = "draft",
        extra_flags: Iterable[str] = (),
        purpose: str = "make_asset",
        subject: str | None = None,
    ) -> dict[str, Any]:
        if kind not in MAKEABLE:
            raise ValueError(f"{kind} assets can't be generated; upload them instead")
        spec = get_kind(kind)
        clean_tags = normalize_tags(tags)
        cast = self._characters(cast_ids)
        refs = self._reference_files(
            [*reference_asset_ids, *(r for c in cast for r in c.get("reference_asset_ids") or [])]
        )
        prompt = build_prompt(
            kind=kind,
            description=description,
            tags=clean_tags,
            style=style,
            cast=cast,
            has_references=bool(refs),
        )
        free = self.is_placeholder
        reservation = None
        if not free:
            reservation = self.spend.authorize(
                provider=self.provider.name,
                model=self.provider.model,
                purpose=purpose,
                estimate_gbp=self.estimate_gbp(1),
                subject=subject,
            )
        try:
            image = self.provider.generate(
                prompt,
                references=[path for _id, path in refs],
                aspect_ratio="9:16" if kind in ("background", "scene", "overlay") else "3:4",
                transparent=spec.needs_alpha,
            )
        except ImageProviderError as exc:
            if free:
                raise
            # A call abandoned at the deadline may still finish and be billed: count the
            # most it can cost, so the caps stay honest.
            maybe_charged = getattr(exc, "maybe_charged", False)
            self.spend.record(
                provider=self.provider.name,
                model=self.provider.model,
                purpose=purpose,
                cost_usd=self.provider.estimate_usd(1) if maybe_charged else 0.0,
                subject=subject,
                status="failed",
                reservation=reservation,
            )
            raise
        except BaseException:
            self.spend.release(reservation)
            raise
        png = image.png
        flags = set(extra_flags)
        if spec.needs_alpha and not has_real_alpha(png):
            png = key_out_green(png)
            flags.add("keyed_background")
        if image.placeholder:
            flags.add("placeholder")
        cost_gbp = 0.0
        if not free:
            cost_gbp = self.spend.record(
                provider=image.provider,
                model=image.model,
                purpose=purpose,
                cost_usd=image.cost_usd,
                units={
                    "images": 1,
                    **{k: v for k, v in (image.meta or {}).items() if k.endswith("tokens")},
                },
                subject=subject,
                reservation=reservation,
            )
        return self._save(
            kind=kind,
            description=description,
            title=title or (description[:80] if description else f"New {spec.label.lower()}"),
            png=png,
            image=image,
            prompt=prompt,
            tags=clean_tags,
            cast_ids=cast_ids,
            refs=[asset_id for asset_id, _path in refs],
            page_id=page_id,
            status=status,
            flags=flags,
            cost_gbp=cost_gbp,
        )

    def _save(
        self,
        *,
        kind: str,
        title: str,
        description: str,
        png: bytes,
        image: GeneratedImage,
        prompt: str,
        tags: Mapping[str, list[str]],
        cast_ids: Sequence[str],
        refs: Sequence[str],
        page_id: str | None,
        status: str,
        flags: Iterable[str],
        cost_gbp: float,
    ) -> dict[str, Any]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image.png"
            path.write_bytes(png)
            return self.bank.create(
                kind=kind,
                title=title,
                file=path,
                tags=tags,
                page_id=page_id,
                cast_ids=cast_ids,
                rights={"source": "generated", "provider": image.provider, "licence": "own"},
                provenance={
                    "provider": image.provider,
                    "model": image.model,
                    "description": description,
                    "prompt": prompt,
                    "source_asset_ids": list(refs),
                    "cost_gbp": round(cost_gbp, 5),
                    **image.meta,
                },
                flags=flags,
                status=status,
                move_file=True,
            )

    def _characters(self, ids: Sequence[str]) -> list[dict[str, Any]]:
        out = []
        for cid in ids:
            row = self.db.one("SELECT * FROM characters WHERE id = ?", (cid,))
            if row:
                out.append(row)
        return out

    def _reference_files(self, asset_ids: Iterable[str]) -> list[tuple[str, Path]]:
        seen: set[str] = set()
        out: list[tuple[str, Path]] = []
        for asset_id in asset_ids:
            if asset_id in seen:
                continue
            seen.add(asset_id)
            asset = self.bank.get(asset_id)
            if not asset or self.bank.block_reason(asset):
                continue
            path = self.bank.file_path(asset_id)
            if path is not None and path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                out.append((asset_id, path))
        return out[:8]
