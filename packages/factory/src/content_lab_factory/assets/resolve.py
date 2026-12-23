"""Reuse, reuse with a transform, create, or block: the decision for every part a reel needs.

"Never pay to make the same thing twice." For each slot (a part a reel needs, described by
its kind, wanted tags and cast), every candidate in the bank is scored and either kept or
rejected with a reason, so the reel's record can say why other assets were not used:

* blocked: rejected/retired, marked as looking fake, rights expired, wrong cast, needs a
  transparent background and has none;
* the wrong picture: when the slot says what the picture must show, one of something else;
* score: how well its tags match (weighted by group), plus hand-set compatibility with the
  parts already chosen for the reel, minus a small penalty for heavy use;
* cooling: used on this page within the kind's cooldown window.

Decision, in order:

1. the best fresh candidate with a strong match -> ``reuse`` (as is);
2. the best cooling candidate with a strong match, if its kind has transforms ->
   ``reuse_with_transform``, picking transforms unlike the ones it got recently;
3. creating is allowed (budget and a generator) -> ``create``, with a brief built from the
   slot so the new asset is tagged and reusable afterwards;
4. any candidate with a fair match -> ``reuse_with_transform`` flagged ``weak_match``;
5. otherwise ``none``: nothing usable and nothing may be made.

All of it is deterministic: the same bank and slot give the same answer (the "seed" only
varies transform choices between reels).
"""

from __future__ import annotations

import hashlib
import random
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from content_lab_factory.assets.bank import AssetBank, normalize_tags
from content_lab_factory.assets.kinds import get_kind
from content_lab_factory.pilot.pages import page_niche

Decision = Literal["reuse", "reuse_with_transform", "create", "none"]

STRONG_MATCH = 0.55
FAIR_MATCH = 0.25
# Share of what a scene must show that a picture's own description has to mention. In the
# development reels every reuse of the right picture scored 1.0 and every wrong one 0.4 or less
# (a bowl of pasta was given a chickpea tin, "strong match", because the kitchen matched).
SHOWS_MATCH = 0.6
# How much each tag group counts when matching.
GROUP_WEIGHTS: dict[str, float] = {
    "dish": 2.0,
    "setting": 1.5,
    "niche": 1.2,
    "style": 1.2,
    "mood": 1.0,
    "emotion": 1.0,
    "theme": 1.0,
    "topic": 0.8,
    "other": 0.6,
}

# Render-time transforms and the options each can take (see the renderer).
TRANSFORMS: dict[str, list[Any]] = {
    "mirror": [True],
    "crop_zoom": [1.08, 1.15, 1.25],
    "reframe": ["left", "right", "top", "bottom"],
    "grade": ["warm", "cool", "muted", "film", "golden", "night"],
    "grain": [0.04, 0.08],
    "camera": ["push_in", "pull_out", "pan_left", "pan_right", "drift_up", "handheld"],
    "scale": [0.9, 1.1],
    "shadow": ["soft", "hard"],
    "speed": [0.85, 1.15],
    "restyle": ["serif", "sans", "boxed"],
    "trim": ["start", "middle", "end"],
    "fade": [True],
}


@dataclass(frozen=True)
class Slot:
    """One part a reel needs."""

    role: str
    kind: str
    tags: Mapping[str, Any] | Iterable[str] = field(default_factory=dict)
    cast_ids: Sequence[str] = ()
    description: str = ""
    page_id: str | None = None
    avoid_ids: Sequence[str] = ()
    # What must be happening, when the picture tells the story. Empty for a backdrop, where
    # the right room and mood are enough.
    shows: str = ""


@dataclass
class Candidate:
    asset_id: str
    title: str
    score: float = 0.0
    match: float = 0.0
    cooling: bool = False
    rejected: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "asset_id": self.asset_id,
            "title": self.title,
            "score": round(self.score, 3),
            "match": round(self.match, 3),
            "cooling": self.cooling,
            "rejected": self.rejected,
        }


@dataclass
class Resolution:
    slot: Slot
    decision: Decision
    asset_id: str | None = None
    transform: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    flags: list[str] = field(default_factory=list)
    create_brief: dict[str, Any] | None = None
    candidates: list[Candidate] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "role": self.slot.role,
            "kind": self.slot.kind,
            "decision": self.decision,
            "asset_id": self.asset_id,
            "transform": self.transform,
            "reason": self.reason,
            "flags": self.flags,
            "create_brief": self.create_brief,
            "considered": [c.as_dict() for c in self.candidates[:12]],
        }


def tag_match(wanted: Mapping[str, list[str]], have: Mapping[str, list[str]]) -> float:
    """Weighted share of the wanted tags the asset has (0..1). No wanted tags -> 0.5."""

    if not wanted:
        return 0.5
    have_any = {v for values in have.values() for v in values}
    total = got = 0.0
    for group, values in wanted.items():
        weight = GROUP_WEIGHTS.get(group, 0.8)
        for value in values:
            total += weight
            if value in have.get(group, ()):
                got += weight
            elif value in have_any:
                got += weight * 0.6  # right word, different group
            elif any(_word_overlap(value, h) for h in have_any):
                got += weight * 0.3
    return got / total if total else 0.5


def _word_overlap(a: str, b: str) -> bool:
    stop = {"the", "a", "of", "and", "in", "on", "at", "with"}
    wa = {w for w in re.split(r"[\s_-]+", a) if w and w not in stop}
    wb = {w for w in re.split(r"[\s_-]+", b) if w and w not in stop}
    return bool(wa & wb)


_SHOWS_STOP = {
    "a", "an", "and", "are", "as", "at", "by", "for", "from", "her", "him", "his", "in", "into",
    "is", "it", "its", "no", "not", "of", "off", "on", "onto", "or", "over", "she", "so", "the",
    "their", "them", "then", "they", "to", "two", "one", "under", "until", "up", "while", "with",
}  # fmt: skip


def _shows_words(text: str) -> set[str]:
    out = set()
    for word in re.findall(r"[a-z0-9]+", text.lower().replace("’", "'").replace("'s", "")):
        if len(word) < 3 or word in _SHOWS_STOP:
            continue
        for ending in ("ing", "ed", "es", "s"):
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[: -len(ending)]
                break
        out.add(word.rstrip("e"))
    return out


def shows_match(wanted: str, description: str) -> float:
    """Share of the things and actions in ``wanted`` that a picture's description mentions."""

    want = _shows_words(wanted)
    return len(want & _shows_words(description)) / len(want) if want else 1.0


class AssetResolver:
    def __init__(self, bank: AssetBank) -> None:
        self.bank = bank

    def resolve(
        self,
        slot: Slot,
        *,
        chosen: Sequence[str] = (),
        can_create: bool = False,
        seed: str = "",
        any_match: bool = False,
    ) -> Resolution:
        """``any_match`` is the last resort when a new part was wanted but the maker is
        down: the closest usable part is taken however loosely it fits, and flagged."""

        kind = get_kind(slot.kind)
        wanted = normalize_tags(slot.tags)
        # Clips have search queries or filenames, never the generated picture brief.
        picture = slot.kind in ("background", "scene") and "faceless" in wanted.get("shot", [])
        niche = page_niche(self.bank.db, slot.page_id) if picture else None
        dishes = wanted.get("dish")
        rows = self.bank.list(kind=slot.kind, status="approved", page_id=slot.page_id, limit=1000)
        # Assets still waiting for approval are listed as rejected so the record is honest.
        drafts = self.bank.list(kind=slot.kind, status="draft", page_id=slot.page_id, limit=200)

        recent = self.bank.recent_reels_on_page(slot.page_id, max(kind.cooldown_reels, 1))
        recent_uses = self.bank.uses_in_reels(recent[: kind.cooldown_reels])
        use_counts = self.bank.use_counts()
        compat = self.bank.compatibility_pairs(chosen)

        candidates: list[Candidate] = []
        for asset in rows:
            cand = Candidate(asset_id=asset["id"], title=asset["title"])
            candidates.append(cand)
            reason = self.bank.block_reason(asset)
            if reason is None and asset["id"] in slot.avoid_ids:
                reason = "already used in this reel"
            if reason is None and slot.cast_ids:
                missing = set(slot.cast_ids) - set(asset.get("cast_ids") or [])
                if missing:
                    reason = f"does not show {', '.join(sorted(missing))}"
            if reason is None and kind.needs_alpha and not asset["attrs"].get("has_alpha"):
                reason = "no transparent background"
            if (
                reason is None
                and "placeholder" in (asset.get("flags") or [])
                and any("placeholder" not in (r.get("flags") or []) for r in rows)
            ):
                # Prefer real assets; placeholders only when nothing real exists.
                cand.score -= 0.3
            if reason is None and dishes and not set(dishes) & set(asset["tags"].get("dish", [])):
                # On a food page a different dish is never a match, however alike the kitchen.
                reason = "a different dish"
            if reason is None and niche == "cooking" and not dishes:
                # A missing dish used to match any food in the same kitchen. Only
                # reuse the same shot, comparing the full brief (titles are clipped).
                original = (asset.get("provenance") or {}).get("description")
                if not slot.description.strip() or original != slot.description:
                    reason = "no dish specified and the shot descriptions differ"
            if reason is None and slot.shows:
                about = (asset.get("provenance") or {}).get("description") or asset["title"]
                if shows_match(slot.shows, str(about)) < SHOWS_MATCH:
                    reason = "it shows something else"
            if (
                reason is None
                and niche
                and niche != "cooking"
                and "unreviewed" in (asset.get("flags") or [])
                and str((asset.get("provenance") or {}).get("prompt", "")).startswith(
                    "A faceless close-up for a short cooking video:"
                )
            ):
                reason = "made with an old cooking prompt for a non-food page"
            if reason:
                cand.rejected = reason
                continue
            cand.match = tag_match(wanted, asset["tags"])
            bonus = 0.0
            for other in chosen:
                lo, hi = sorted((asset["id"], other))
                value = compat.get((lo, hi))
                if value is not None:
                    if value <= -0.5:
                        cand.rejected = f"marked as not suiting {other}"
                        break
                    bonus += 0.15 * value
            if cand.rejected:
                continue
            fatigue = min(use_counts.get(asset["id"], 0) * 0.01, 0.15)
            cand.cooling = asset["id"] in recent_uses
            cand.score += cand.match + bonus - fatigue
        for asset in drafts:
            candidates.append(
                Candidate(asset_id=asset["id"], title=asset["title"], rejected="not approved yet")
            )

        usable = sorted(
            (c for c in candidates if c.rejected is None),
            key=lambda c: (-c.score, c.asset_id),
        )
        for cand in usable:
            if cand.cooling and cand.match >= STRONG_MATCH and not kind.transforms:
                cand.rejected = "used too recently on this page"
        ordered = usable + [c for c in candidates if c.rejected is not None and c not in usable]

        fresh = [c for c in usable if not c.cooling and c.match >= STRONG_MATCH]
        if fresh:
            best = fresh[0]
            return Resolution(
                slot,
                "reuse",
                best.asset_id,
                reason=self._why(best, "strong match, not used recently"),
                candidates=ordered,
            )
        cooling = [
            c for c in usable if c.cooling and c.match >= STRONG_MATCH and c.rejected is None
        ]
        if cooling and kind.transforms:
            best = cooling[0]
            return Resolution(
                slot,
                "reuse_with_transform",
                best.asset_id,
                transform=self.pick_transform(slot.kind, best.asset_id, recent_uses, seed),
                reason=self._why(best, "strong match but used recently, so it is changed"),
                candidates=ordered,
            )
        if can_create:
            return Resolution(
                slot,
                "create",
                reason="no strong match in the bank, so a new asset is made and saved for reuse",
                create_brief={
                    "kind": slot.kind,
                    "role": slot.role,
                    "tags": wanted,
                    "cast_ids": list(slot.cast_ids),
                    "description": slot.description,
                    "page_id": slot.page_id,
                },
                candidates=ordered,
            )
        fair = [c for c in usable if (any_match or c.match >= FAIR_MATCH) and c.rejected is None]
        if fair:
            best = fair[0]
            transform = (
                self.pick_transform(slot.kind, best.asset_id, recent_uses, seed)
                if kind.transforms
                else {}
            )
            return Resolution(
                slot,
                "reuse_with_transform" if transform else "reuse",
                best.asset_id,
                transform=transform,
                reason=self._why(best, "closest match; making new assets is not possible now"),
                flags=["weak_match"],
                candidates=ordered,
            )
        return Resolution(
            slot,
            "none",
            reason="nothing suitable in the bank and a new asset cannot be made now",
            candidates=ordered,
        )

    @staticmethod
    def _why(c: Candidate, text: str) -> str:
        return f"{c.asset_id} ({c.title}): {text} (match {c.match:.0%})"

    def pick_transform(
        self,
        kind_name: str,
        asset_id: str,
        recent_uses: Mapping[str, list[dict[str, Any]]],
        seed: str,
    ) -> dict[str, Any]:
        """Two or three transforms, avoiding the exact combos this asset got recently."""

        kind = get_kind(kind_name)
        previous = [u.get("transform") or {} for u in recent_uses.get(asset_id, [])]
        rng = random.Random(int(hashlib.sha256(f"{asset_id}|{seed}".encode()).hexdigest(), 16))
        names = list(kind.transforms)
        for _attempt in range(12):
            picked = rng.sample(names, k=min(len(names), rng.choice((2, 3))))
            transform = {name: rng.choice(TRANSFORMS[name]) for name in sorted(picked)}
            if transform not in previous:
                return transform
        return transform  # every combo used: still changed from the original
