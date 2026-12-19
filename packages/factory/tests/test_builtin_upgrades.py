"""Startup upgrades on existing and new SQLite template libraries."""

import pytest

from content_lab_factory.db import Database, dumps
from content_lab_factory.reels.templates import (
    COOKING_LIBRARY,
    LIBRARY,
    SOFT_LUXURY_POV_V2,
    STARTER_NAME,
    TemplateStore,
)
from content_lab_factory.studio.formats import demo_templates, ensure_demo_templates, template_kind


@pytest.fixture
def store(tmp_path):
    db = Database(tmp_path / "factory.db")
    templates = TemplateStore(db)
    templates.ensure_starters()
    ensure_demo_templates(templates, db)
    yield templates
    db.close()


def restart(store):
    store.ensure_starters()
    assert ensure_demo_templates(store, store.db) == []


def old_nova(store, tid):
    # Before 4efbac7 all demo beats used the background-only route.
    spec = store.require(tid)["spec"]
    for beat in spec["beats"]:
        beat["shot"]["route"] = "background_only"
    store.db.execute("UPDATE templates SET spec = ? WHERE id = ?", (dumps(spec), tid))
    store.db.execute("DELETE FROM settings WHERE key = ?", (f"builtin_spec:{tid}",))


def test_existing_nova_library_upgrades_once_and_keeps_history(store):
    db = store.db
    ids = ["TPL_052", "TPL_053", "TPL_054", "TPL_055"]
    for tid in ids:
        old_nova(store, tid)
    store.update(ids[0], status="archived")
    db.set_setting("template_kind:TPL_052", "text")
    db.execute(
        "INSERT INTO reels(id, template_id, status, created_at, updated_at)"
        " VALUES ('REEL_0001', 'TPL_052', 'posted', 'then', 'then')"
    )
    before = [store.require(tid) for tid in ids]
    restart(store)
    current = dict(demo_templates())
    scenes = 0
    for row in before:
        updated = store.require(row["id"])
        expected = current[row["name"]]
        assert updated == {**row, "spec": expected.model_dump(), "description": expected.summary}
        scenes += sum(b["shot"]["route"] == "scene_still" for b in updated["spec"]["beats"])
    assert scenes == 9
    assert db.get_setting("template_kind:TPL_052") == "text"
    assert db.scalar("SELECT template_id FROM reels WHERE id = 'REEL_0001'") == ids[0]
    changes = db.scalar("SELECT total_changes()")
    restart(store)
    assert db.scalar("SELECT total_changes()") == changes


def test_unrecognised_legacy_edits_and_changed_descriptions_are_preserved(store):
    for tid in ("TPL_052", "TPL_053", "TPL_054"):
        old_nova(store, tid)
    store.db.execute("UPDATE templates SET version = 2 WHERE id = 'TPL_052'")
    spec = store.spec("TPL_053")
    spec.example = "Personal example"
    store.db.execute(
        "UPDATE templates SET spec = ? WHERE id = 'TPL_053'", (dumps(spec.model_dump()),)
    )
    store.update("TPL_054", description="Personal description")
    before = store.list()
    restart(store)
    assert store.list() == before


def test_fingerprints_follow_upgrades_but_never_follow_user_edits(store, monkeypatch):
    for library in (LIBRARY, COOKING_LIBRARY):
        name, original = library[-1]
        tid = next(t["id"] for t in store.list() if t["name"] == name)
        for summary in ("First release", "Second release"):
            revised = original.model_copy(update={"summary": summary})
            monkeypatch.setattr(
                "content_lab_factory.reels.templates."
                + ("LIBRARY" if library is LIBRARY else "COOKING_LIBRARY"),
                [*library[:-1], (name, revised)],
            )
            restart(store)
            assert store.spec(tid) == revised and store.require(tid)["description"] == summary
        personal = revised.model_copy(update={"example": "Personal example"})
        edited = store.update(tid, spec=personal)
        restart(store)
        assert store.require(tid) == edited


def test_fresh_library_has_original_ids_specs_and_kinds(store):
    expected = dict(LIBRARY + COOKING_LIBRARY + demo_templates())
    del expected["Quiet secret POV"]
    assert len(store.list()) == len(expected) + 1
    assert store.require("TPL_001")["name"] == STARTER_NAME
    assert store.spec("TPL_001") == SOFT_LUXURY_POV_V2
    for i, (name, spec) in enumerate(expected.items(), 2):
        tid = f"TPL_{i:03}"
        row = store.require(tid)
        assert row["name"] == name and row["spec"] == spec.model_dump()
        status = "active" if template_kind(store.db, row) == "text" else "archived"
        assert row["version"] == 1 and row["status"] == status
        assert store.db.get_setting(f"builtin_spec:{tid}")
    assert store.db.get_setting("template_kind:TPL_052") == "animation"
    restart(store)
