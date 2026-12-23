from __future__ import annotations

from content_lab_factory.assets.resolve import Slot, shows_match, tag_match


def _bg(factory, image_file, title, tags, **kw):
    return factory.bank.create(
        kind="background", title=title, file=image_file(f"{title}.png"), tags=tags, **kw
    )


def test_tag_match_weights():
    assert tag_match({}, {"mood": ["soft"]}) == 0.5
    assert tag_match({"setting": ["penthouse"]}, {"setting": ["penthouse"]}) == 1
    assert tag_match({"setting": ["penthouse"]}, {"other": ["penthouse"]}) == 0.6
    assert 0 < tag_match({"setting": ["luxury apartment"]}, {"setting": ["apartment"]}) < 0.5


def test_reuse_then_transform_then_create(factory, image_file):
    bank, resolver = factory.bank, factory.resolver
    pent = _bg(factory, image_file, "pent", {"setting": ["penthouse"], "mood": ["soft"]})
    _bg(factory, image_file, "gym", {"setting": ["gym"]})
    slot = Slot(role="bg", kind="background", tags={"setting": ["penthouse"]}, page_id="PAGE_001")

    first = resolver.resolve(slot)
    assert first.decision == "reuse" and first.asset_id == pent["id"]
    rejected = {c.asset_id: c for c in first.candidates}
    assert rejected[pent["id"]].match == 1

    bank.record_usage(
        asset_id=pent["id"], reel_id="REEL_0001", page_id="PAGE_001", role="bg", decision="reuse"
    )
    second = resolver.resolve(slot, seed="REEL_0002")
    assert second.decision == "reuse_with_transform"
    assert second.asset_id == pent["id"] and second.transform

    # A different page is not cooling.
    other = resolver.resolve(
        Slot(role="bg", kind="background", tags={"setting": ["penthouse"]}, page_id="PAGE_002")
    )
    assert other.decision == "reuse"

    beach = resolver.resolve(
        Slot(role="bg", kind="background", tags={"setting": ["beach"]}), can_create=True
    )
    assert beach.decision == "create" and beach.create_brief["tags"] == {"setting": ["beach"]}
    nothing = resolver.resolve(Slot(role="bg", kind="background", tags={"setting": ["beach"]}))
    assert nothing.decision == "none"


def test_blocked_assets_are_listed_with_reasons(factory, image_file):
    bank, resolver = factory.bank, factory.resolver
    a = _bg(factory, image_file, "a", {"setting": ["penthouse"]})
    b = _bg(factory, image_file, "b", {"setting": ["penthouse"]})
    bank.update(a["id"], flags=["looks_fake"])
    bank.create(
        kind="background",
        title="draft",
        file=image_file("d.png"),
        tags={"setting": ["penthouse"]},
        status="draft",
    )
    res = resolver.resolve(Slot(role="bg", kind="background", tags={"setting": ["penthouse"]}))
    assert res.asset_id == b["id"]
    reasons = {c.asset_id: c.rejected for c in res.candidates}
    assert reasons[a["id"]] == "marked as looking fake"
    assert reasons["BG_0003"] == "not approved yet"


def test_cast_and_alpha_requirements(factory, image_file):
    bank, resolver = factory.bank, factory.resolver
    her = bank.create(
        kind="character", title="her", file=image_file("h.png", alpha=True), cast_ids=["PERSON_001"]
    )
    bank.create(
        kind="character", title="him", file=image_file("m.png", alpha=True), cast_ids=["PERSON_002"]
    )
    res = resolver.resolve(Slot(role="lead", kind="character", cast_ids=["PERSON_001"]))
    assert res.asset_id == her["id"]
    assert any(c.rejected and "PERSON_001" in c.rejected for c in res.candidates)


def test_incompatible_pairs_are_skipped(factory, image_file):
    bank, resolver = factory.bank, factory.resolver
    a = _bg(factory, image_file, "a", {"setting": ["penthouse"]})
    b = _bg(factory, image_file, "b", {"setting": ["penthouse"]})
    watch = bank.create(kind="object", title="watch", file=image_file("w.png", alpha=True))
    bank.set_compatibility(a["id"], watch["id"], -1, "clashing light")
    res = resolver.resolve(
        Slot(role="bg", kind="background", tags={"setting": ["penthouse"]}), chosen=[watch["id"]]
    )
    assert res.asset_id == b["id"]


def test_transforms_change_between_reels(factory, image_file):
    a = _bg(factory, image_file, "a", {"setting": ["penthouse"]})
    uses = {a["id"]: [{"transform": {"grade": "warm", "mirror": True}}]}
    picks = {
        str(factory.resolver.pick_transform("background", a["id"], uses, str(i))) for i in range(10)
    }
    assert len(picks) > 3
    assert str({"grade": "warm", "mirror": True}) not in picks


def test_a_different_dish_is_never_reused(factory, image_file):
    stew = _bg(factory, image_file, "stew", {"setting": ["home kitchen"], "dish": ["lentil dal"]})
    wanted = {"setting": ["home kitchen"], "dish": ["jollof rice"]}
    res = factory.resolver.resolve(Slot(role="bg", kind="background", tags=wanted))
    assert res.decision != "reuse" and res.asset_id != stew["id"]
    same = {"setting": ["home kitchen"], "dish": ["lentil dal"]}
    assert (
        factory.resolver.resolve(Slot(role="bg", kind="background", tags=same)).asset_id
        == stew["id"]
    )


# Real pairs from the development reels: (what the scene needed, the picture it was given).
WRONG_PICTURES = [
    (
        "A cartoon bowl of plain pasta with a sulky face slumps on the counter, dry and sticky.",
        "a cartoon chickpea tin with dot eyes stands open on the counter beside a sink",
    ),
    (
        "Quick flash cards: founder raising arms at a launch, shaking hands, high five, confetti.",
        "same room. The folded flyer wad wedges under the chair leg and he sits level, typing.",
    ),
    (
        "Founder writes a sentence on a sticky note and presses it to the laptop screen",
        "cartoon founder smiling at the screen, the sticky note still on the monitor",
    ),
]


def test_a_picture_of_something_else_is_never_reused(factory, image_file):
    """The same room and mood used to be enough, so scenes showed the wrong thing."""

    tags = {"setting": ["cramped room"], "mood": ["warm"]}
    for i, (needed, shown) in enumerate(WRONG_PICTURES):
        picture = factory.bank.create(
            kind="scene",
            title=shown[:80],
            file=image_file(f"p{i}.png"),
            tags=tags,
            provenance={"description": shown},
        )
        slot = Slot(role="scene", kind="scene", tags=tags, shows=needed)
        res = factory.resolver.resolve(slot, can_create=True)
        assert res.decision == "create"
        reasons = {c.asset_id: c.rejected for c in res.candidates}
        assert reasons[picture["id"]] == "it shows something else"
        # The picture that shows it is still reused, reworded or not.
        again = Slot(role="scene", kind="scene", tags=tags, shows=shown)
        assert factory.resolver.resolve(again).asset_id == picture["id"]
        # A backdrop only needs the room and mood.
        assert factory.resolver.resolve(Slot(role="s", kind="scene", tags=tags)).asset_id


def test_shows_match_ignores_word_endings_and_filler():
    assert shows_match("a hand tips frozen peas", "both hands tip frozen pea bags") == 1
    assert shows_match("", "anything") == 1
    assert shows_match("a dog sleeps", "a red bicycle") == 0
