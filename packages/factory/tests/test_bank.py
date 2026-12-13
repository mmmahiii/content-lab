from __future__ import annotations

import pytest

from content_lab_factory.assets.bank import AssetError, normalize_tags


def test_normalize_tags_accepts_lists_and_maps():
    assert normalize_tags({"Mood": ["Soft ", "soft", "Warm"]}) == {"mood": ["soft", "warm"]}
    assert normalize_tags(["setting:Luxury Apartment", "night"]) == {
        "other": ["night"],
        "setting": ["luxury apartment"],
    }


def test_create_image_asset_with_ids_and_history(factory, image_file):
    bank = factory.bank
    a = bank.create(
        kind="background", title="Penthouse", file=image_file(), tags={"setting": ["penthouse"]}
    )
    b = bank.create(kind="background", title="Car", file=image_file("car.png"))
    assert (a["id"], b["id"]) == ("BG_0001", "BG_0002")
    assert a["attrs"]["width"] == 540 and a["attrs"]["has_alpha"] is False
    assert bank.file_path(a["id"]).exists()
    assert bank.thumb_path(a["id"]).suffix == ".webp"
    v2 = bank.add_version(a["id"], image_file("bg2.png", size=(1080, 1920)), note="sharper")
    assert v2["current_version"] == 2 and v2["attrs"]["width"] == 1080
    history = bank.history(a["id"])
    assert [v["version"] for v in history["versions"]] == [2, 1]
    assert {e["kind"] for e in history["events"]} >= {"created", "new_version"}


def test_kind_rules(factory, image_file, tmp_path):
    bank = factory.bank
    with pytest.raises(AssetError):
        bank.create(kind="background", title="no file")
    with pytest.raises(AssetError):
        bank.create(kind="hook", title="empty", text="  ")
    hook = bank.create(kind="hook", title="secret", text="Nobody tells you this about him…")
    assert hook["id"] == "HOOK_0001" and hook["attrs"]["text"].startswith("Nobody")
    flat = bank.create(kind="character", title="no alpha", file=image_file())
    assert "no_transparency" in flat["flags"]
    cut = bank.create(kind="character", title="her", file=image_file("c.png", alpha=True))
    assert cut["attrs"]["has_alpha"] and cut["flags"] == []
    wav = tmp_path / "x.txt"
    wav.write_text("nope")
    with pytest.raises(AssetError):
        bank.create(kind="music", title="bad", file=wav)


def test_update_list_and_block_reasons(factory, image_file):
    bank = factory.bank
    a = bank.create(
        kind="background",
        title="Penthouse",
        file=image_file(),
        tags={"setting": ["penthouse"], "mood": ["soft"]},
    )
    assert bank.list(tag="setting:penthouse")[0]["id"] == a["id"]
    assert bank.list(tag="soft")[0]["id"] == a["id"]
    assert bank.list(query="pent")[0]["id"] == a["id"]
    assert bank.block_reason(a) is None
    bank.update(a["id"], rights={"source": "licensed", "expires": "2001-01-01"})
    assert "expired" in bank.block_reason(bank.require(a["id"]))
    bank.update(a["id"], status="rejected")
    assert bank.block_reason(bank.require(a["id"])) == "rejected"
    with pytest.raises(AssetError):
        bank.update(a["id"], status="weird")


def test_compatibility(factory, image_file):
    bank = factory.bank
    a = bank.create(kind="background", title="A", file=image_file())
    o = bank.create(kind="object", title="watch", file=image_file("w.png", alpha=True))
    bank.set_compatibility(a["id"], o["id"], 0.8, "same light")
    assert bank.compatibility_for(o["id"]) == {a["id"]: 0.8}
    with pytest.raises(AssetError):
        bank.set_compatibility(a["id"], a["id"], 1)


def test_new_version_must_match_the_kind(factory, image_file, tmp_path):
    from content_lab_factory.assets.bank import AssetError

    bg = factory.bank.create(kind="background", title="Room", file=image_file())
    text = tmp_path / "replacement.txt"
    text.write_text("not a picture")
    with pytest.raises(AssetError):
        factory.bank.add_version(bg["id"], text)
    assert factory.bank.require(bg["id"])["current_version"] == 1
