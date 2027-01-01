"""The good copy: drawing parts written for one style (studio/kitmaker.py) and reels that use them (reels/kits.py)."""

from __future__ import annotations

import copy
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from tests.test_copycat import _studied

from content_lab_factory import server
from content_lab_factory.reels import copied, design, frame_check, kits, neon, telling
from content_lab_factory.render import designed
from content_lab_factory.spend import SpendBlocked
from content_lab_factory.studio import copycat, kitmaker

NUMBER = """function bigNumber(p, t, d) {
  p.fade(p.since(t, 0, 0.4) * (1 - p.since(t, d.seconds - 0.35, 0.35)));
  p.circle(540, 960, 320, { stroke: GOLD, width: 5, part: p.both(p.since(t, 0, 1)) });
  p.text(p.count(d, p.since(t, 0, d.hit)), 540, 960, { font: 'dm-serif', size: 220, colour: GOLD });
  p.text(d.label, 540, 1360, { size: 34, caps: true, space: 8 });
}"""
ROW = """function dotRow(p, t, d) {
  const n = Math.max(1, d.items.length), w = Math.min(300, 880 / n);
  d.items.forEach((it, i) => {
    const x = 540 + (i - (n - 1) / 2) * w;
    p.dots(Array.from({ length: Math.min(40, it.num || 0) }, (_, j) => [x + ((j % 5) - 2) * w * 0.15, 800 + Math.floor(j / 5) * 30, 8, p.since(t, it.at + j * 0.02, 0.2)]), '#ffffff');
    p.text(it.label, x, 1200, { size: 30, wide: w * 0.9, lines: 2 });
    p.thing(it, x, 1400, w * 0.5, { stroke: GOLD });
  });
}"""
RAW = {
    "recipe": "Navy, one gold number.", "how": "One number at a time.", "colours": ["#070d22", "#ffffff", "#f5d77a"], "fonts": ["inter", "dm-serif", "no-such-font"],
    "speech": "sentence", "things": "line", "second_language": "Arabic", "shared": "const GOLD = '#f5d77a';",
    "back": "function back(p, t, r) { p.rect(0, 0, p.W, p.H, { fill: '#070d22' }); p.light(540, 960, 500, GOLD, 0.2 * r.busy); }",
    "words": "function words(p, t, w) { const b = p.say(w, t, 540, 330, { size: 52, from: 'top', key: { colour: GOLD } }); p.text(w.also, 540, 350 + b.h, { size: 46, from: 'top', lines: 2 }); }",
    "page": "function page(p, t, name) { p.text(name, 540, 180, { size: 30 }); }",
    "shapes": [{"name": "bigNumber", "use": "One number in a ring.", "code": NUMBER}, {"name": "dotRow", "use": "Two to four amounts as dots.", "code": ROW}, {"name": "never", "use": "Not in the example.", "code": "function never() {}"}],
    "scenes": [
        {"like": 1, "said": "A leap year has 366 days in it.", "marks": ["366 days"], "also": "السنة", "picture": {"kind": "bigNumber", "value": "366", "label": "days", "lands_words": "366"}},
        {"like": 3, "said": "A team has 11 players, and a week has 7 days.", "picture": {"kind": "dotRow", "items": [{"value": "11", "label": "players", "thing": "football", "from_words": "11 players"}, {"value": "7", "label": "days", "thing": "calendar"}]}},
    ],
}  # fmt: skip


def _kit(**changes):
    return kitmaker.sorted_out(kitmaker.Kit.model_validate(RAW | changes).model_dump())


def _spoken(line: str, seconds: float = 4.0) -> dict:
    return {"said": line, "seconds": seconds, "lines": [], "action": "", "media": 0, "timed": [(w, 0.2 + 0.3 * n) for n, w in enumerate(line.split())]}  # fmt: skip


def _plan(*scenes) -> dict:
    return kits.Planned.model_validate({"direction": {"name": "x"}, "scenes": list(scenes)}).model_dump()


def test_only_kinds_somebody_has_seen_drawn_are_offered() -> None:
    kit = _kit()
    assert set(kit["shapes"]) == {"bigNumber", "dotRow"} and kit["fonts"] == ["inter", "dm-serif"]
    assert "never" not in kits.can_show(kit) and "bigNumber" in kits.menu(kit)
    with pytest.raises(kitmaker.NoKit):
        _kit(shapes=RAW["shapes"][2:])


def test_pictures_and_words_come_at_the_narrators_times() -> None:
    scenes = [_spoken("Most people sleep 8 hours. Some need less."), _spoken("Babies sleep for 16 hours a day.")]
    plan = _plan(
        {"beat": 0, "marks": ["8 hours"], "also": ["a", "b"], "pictures": [{"kind": "bigNumber", "value": "8", "label": "hours", "lands_words": "8 hours"}]},
        {"beat": 1, "pictures": [{"kind": "bigNumber", "from_words": "16 hours", "value": "16"}, {"kind": "nonsense"}]},
    )  # fmt: skip
    doc = kits.to_document(plan, scenes, _kit(), {})
    first, second = doc["kit"]["shows"]
    assert (first["at"], first["d"]["num"], first["d"]["hit"]) == (0, 8, 1.1)
    assert first["until"] == second["at"] == pytest.approx(4 + 1.1 - 0.15)
    assert second["until"] > 8  # it ends on its picture
    says = doc["kit"]["says"]
    assert [s["also"] for s in says] == ["a", "b", ""] and [w["t"] for w in says[0]["words"] if w["key"]] == ["8", "hours."]
    assert says[-1]["at"] + says[-1]["seconds"] > 8 and says[1]["at"] == pytest.approx(1.64)


def test_a_picture_can_carry_on_and_the_screen_can_be_cleared() -> None:
    scenes = [_spoken("One thing is true here."), _spoken("It stays true for long."), _spoken("Now think about it.")]
    plan = _plan({"beat": 0, "pictures": [{"kind": "dotRow"}]}, {"beat": 1, "stays": True}, {"beat": 2, "pictures": [{"kind": "none"}]})
    shows = kits.to_document(plan, scenes, _kit(), {})["kit"]["shows"]
    assert [(s["kind"], s["at"], s["until"]) for s in shows] == [("dotRow", 0, 8)]


def test_a_long_sentence_is_shown_in_parts() -> None:
    line = "When you wake up in the night and look at the clock, your brain starts counting the hours that are left until morning."
    timed = _spoken(line)["timed"]
    parts = kits.sentences(timed, 15)
    assert len(parts) == 2 and [n for p in parts for n in p] == list(range(len(timed))) and timed[parts[0][-1]][0] == "clock,"


def test_the_design_goes_through_the_same_checks_as_any_other() -> None:
    scenes = [_spoken("A week has 7 days.")]
    doc = kits.to_document(_plan({"beat": 0, "pictures": [{"kind": "bigNumber", "value": "7", "label": "days"}]}), scenes, _kit(), {})
    made, _ = design.police_design(doc, scenes, media_count=0, kind="animation")
    props = design.to_props(made, media=[], handle="me")
    assert props["direction"]["kit"]["shows"] and len(props["direction"]["palette"]) == 6
    assert neon.is_one(made) and neon.calm(made) and neon.cover_at(made) > 0 and "days" in frame_check.drawn_words(made)
    neon.cues(made, {"drawing": "pop"})


def test_a_solid_style_gets_solid_things_and_a_page_keeps_its_own_rules() -> None:
    scenes, plan = [_spoken("A book and a church.")], _plan({"beat": 0, "pictures": [{"kind": "dotRow", "items": [{"thing": "book"}, {"thing": "church"}]}]})
    art = kits.to_document(plan, scenes, _kit(things="drawn"), {}, lambda icon, _="": "" if icon == "church" else icon)["kit"]["art"]
    assert set(art) == {"book"} and "xmlns" in art["book"] and "width='" in art["book"]


def test_the_planner_and_the_writer_are_told_what_this_style_can_show(factory) -> None:
    style = {"id": "good-1", "made": "neon", "status": "ready", "look": {}, "kit": _kit(), "pictures": "One at a time."}
    brief = {"kind": "animation"} | copied.for_brief(style)
    rules = telling.words(telling.STORY, brief) + telling.words(telling.MEDIUM, brief)
    assert "One number in a ring" in rules and "glowing line drawings on black" not in rules and "on black" not in rules and "black screen" not in rules
    assert "One number in a ring" in telling.ways(brief).think
    script = {"glows": True} | copied.drawing(style)
    asked = design.board_prompt(script=script, scenes=[_spoken("x") | {"role": "hook", "picture": ""}], seed={}, recent_looks=[], page=None)
    assert "bigNumber" in asked and '"figures"' not in asked
    assert "Arabic" in design._told(script) and "One at a time." in design._told(script)


def test_a_planned_reel_is_drawn_with_the_styles_parts(factory) -> None:
    script = {"glows": True, "explains": False, "line_kit": _kit()}
    board = _plan({"beat": 0, "pictures": [{"kind": "bigNumber", "value": "7"}]})
    how = {"scenes": [_spoken("A week has 7 days.")], "kind": "animation", "reel_id": "REEL_1", "recent_looks": [], "page": None}
    made, who, _ = design.design_reel(writer=None, script=script, board=board, **how)
    assert who == "kept" and made["kit"]["shows"][0]["kind"] == "bigNumber"
    made, who, _ = design.design_reel(writer=None, script=script, **how)  # nobody to plan it: its words, on its ground
    assert who == "built-in" and made["kit"]["says"] and not made["kit"]["shows"]


# ---- trying the code --------------------------------------------------------------------------------

node = pytest.mark.skipif(not designed.available(), reason="needs Node and the renderer")


@node
def test_sound_parts_pass_and_others_are_named(tmp_path) -> None:
    assert not [f for f in kitmaker.faults(_kit(), tmp_path) if f["kind"] == "broken"]
    bad = copy.deepcopy(_kit())
    bad["shapes"]["dotRow"]["code"] = "function dotRow(p, t, d) { fetch('http://localhost'); }"
    assert [(f["part"], f["kind"]) for f in kitmaker.tried(bad, tmp_path)] == [("dotRow", "broken")]
    bad["shapes"]["dotRow"]["code"] = "function dotRow(p, t, d) { p.text('words of the reel', 540, 900, {}); }"
    assert "no words in the code" in kitmaker.tried(bad, tmp_path)[0]["what"]


# ---- the whole job, with a made-up AI and no browser --------------------------------------------------


@pytest.fixture()
def app(factory, tmp_path, monkeypatch):
    calls = SimpleNamespace(prompts=[], asked=[], models=[], kind="lines", mend=[], better="B", broke=set(), wrong=[])

    def structured(**kw):
        calls.asked.append(kw["output"].__name__)
        calls.models.append(kw["model"])
        calls.prompts.append(kw.get("prompt", ""))
        if kw["output"].__name__ in calls.broke:
            raise SpendBlocked("no more", reason="reel_cap")
        if kw["output"] is copycat.FirstLook:
            return copycat.FirstLook(shows="Things.", depth="Flat.", kind=calls.kind, sure=True)
        if kw["output"] is kitmaker.Kit:
            assert len(kw["images"]) >= 6 and "recognisable" in str(kw["output"].model_json_schema())
            return kitmaker.Kit.model_validate(RAW)
        if kw["output"] is kitmaker.Mended:
            if not calls.mend:  # the purse is empty
                raise SpendBlocked("no more", reason="reel_cap")
            return kitmaker.Mended.model_validate(calls.mend.pop(0))
        if kw["output"] is kitmaker.Better:
            return kitmaker.Better(better=calls.better, match="close", differs=["The stars are fewer."])
        if kw["output"] is copycat.CORRECTED["lines"]:
            raise RuntimeError("not this time")
        return _studied(calls.kind)

    def draw(props, folder, marks, out, *, size=(360, 640), timeout=0):
        out.mkdir(parents=True, exist_ok=True)
        paths = [out / f"{n}.jpg" for n in range(len(marks))]
        for p in paths:
            Image.new("RGB", size, "#102030").save(p)
        return paths

    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(copycat._pool, "submit", lambda fn, *args: fn(*args))
    monkeypatch.setattr(copycat, "_listener", lambda f: None)
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    monkeypatch.setattr(factory.writer.claude, "structured", structured)
    monkeypatch.setattr(factory.line, "_bundle", SimpleNamespace(start=lambda: None, wait=lambda: None))
    monkeypatch.setattr(designed, "draw_frames", draw)
    monkeypatch.setattr(designed, "render_designed", lambda props, folder, out, **kw: out.write_bytes(b"movie"))
    monkeypatch.setattr(kitmaker, "faults", lambda kit, folder: calls.wrong.pop(0) if calls.wrong else [])
    monkeypatch.setattr(kitmaker, "tried", lambda kit, folder, **kw: [])
    monkeypatch.setattr(kitmaker, "words_band", lambda kit, folder: (0.14, 0.24))
    movie = tmp_path / "reel.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=180x320:rate=10:duration=5", "-c:v", "mpeg4", str(movie)], check=True)  # fmt: skip
    client = TestClient(server.app)

    def upload(how="good") -> dict:
        token = client.post("/scroll").json()["id"]
        client.post(f"/scroll/{token}/chunk?offset=0", files={"file": ("part", movie.read_bytes())})
        made = client.post("/copied-styles", json={"upload": token, "way": how})
        assert made.status_code == 201, made.text
        return client.get(f"/copied-styles/{made.json()['id']}").json()

    calls.upload, calls.client = upload, client
    return calls


def _mend(good=False, **parts) -> dict:
    return {"off": ["The number is too small."], "match": "partly", "good_enough": good, "parts": [{"name": k, "code": v} for k, v in parts.items()]}  # fmt: skip


def test_a_good_copy_is_written_compared_corrected_and_kept(app, factory) -> None:
    app.mend = [_mend(bigNumber=NUMBER.replace("220", "300")), _mend(good=True)]
    style = app.upload()
    assert style["status"] == "ready", style
    assert (style["made"], style["copy"], style["match"]) == ("neon", "good", "partly")
    assert "size: 300" in style["kit"]["shapes"]["bigNumber"]["code"] and "scenes" not in style["kit"]
    assert app.asked == ["FirstLook", "LinesStudied", "Kit", "Mended", "Mended"]
    assert app.models[2:] == [kitmaker.STRONG] * 3
    # Numbers of the original before anything is written, and of both when they are compared.
    written, compared = app.prompts[2], app.prompts[3]
    assert "MEASURED, on the 1080" in written and written.count("px") + written.count("fills the screen") >= 4
    assert "MEASURED:\n- " in compared and " there" in compared
    left = {p.name for p in copycat._folder(factory, style["id"]).iterdir()}
    assert left == {*(f"{k}-{n}.jpg" for k in ("original", "sample") for n in (1, 2)), "sample.mp4"}


def test_the_last_version_only_stays_if_it_is_no_worse(app) -> None:
    app.mend, app.better = [_mend(back="function back(p) { p.fade(1); }")], "A"
    style = app.upload()
    assert style["kit"]["parts"]["back"] == RAW["back"]
    assert style["match"] == "close" and "The stars are fewer." in style["cannot"]


def test_without_usable_parts_it_is_the_cheap_copy_and_says_so(app) -> None:
    app.broke = {"Kit"}
    style = app.upload()
    assert style["status"] == "ready" and not style.get("kit") and any("cheap copy" in c for c in style["cannot"])


def test_a_part_that_never_runs_is_left_out(app) -> None:
    broken = [{"part": "dotRow", "kind": "broken", "what": "no"}]
    app.wrong = [broken, broken, broken]
    app.mend = [_mend(), _mend(), _mend(good=True)]
    assert set(app.upload()["kit"]["shapes"]) == {"bigNumber"}


def test_one_unreadable_part_does_not_hide_another(app, monkeypatch) -> None:
    """Found in a rehearsal: the second one came to light after the first was left out, and everything was thrown away."""
    from content_lab_factory.studio.kitmaker import Maker, sorted_out

    kit = sorted_out(kitmaker.Kit.model_validate(RAW).model_dump())
    a, b = [*kit["shapes"]][:2]
    kit["shapes"]["c"] = kit["shapes"][a]
    left = [[{"part": b, "kind": "broken", "what": "now seen"}], []]
    monkeypatch.setattr(kitmaker, "tried", lambda kit, folder, **kw: left.pop(0))
    maker = Maker(None, "x", None, claude=True, said="", tidy=None)
    monkeypatch.setattr(maker, "ask", lambda *a, **k: (_ for _ in ()).throw(SpendBlocked("no more", reason="reel_cap")))
    assert [*maker.mended(kit, [{"part": a, "kind": "broken", "what": "unreadable"}])["shapes"]] == ["c"]


def test_a_restart_never_pays_for_the_parts_twice(app, factory, monkeypatch) -> None:
    compare = kitmaker.Maker.compare

    def dies(*a):
        raise RuntimeError("the app restarted")

    monkeypatch.setattr(kitmaker.Maker, "compare", dies)
    style = app.upload()
    assert style["status"] == "failed" and style["again"]
    monkeypatch.setattr(kitmaker.Maker, "compare", compare)
    app.mend = [_mend(good=True)]
    app.client.post(f"/copied-styles/{style['id']}/again")
    assert app.client.get(f"/copied-styles/{style['id']}").json()["kit"]
    assert app.asked.count("Kit") == 1


def test_parts_can_be_corrected_by_hand_without_any_ai(app, factory) -> None:
    app.mend = [_mend(good=True)]
    style = app.upload()
    asked, url = len(app.asked), f"/copied-styles/{style['id']}/parts"
    scenes = _kit()["scenes"]
    bigger = NUMBER.replace("220", "300")
    made = app.client.post(url, json={"parts": {"bigNumber": bigger}, "scenes": scenes, "differs": ["The moon is smoother."]})
    assert made.status_code == 200, made.text
    now = app.client.get(f"/copied-styles/{style['id']}").json()
    assert now["kit"]["shapes"]["bigNumber"]["code"] == bigger and now["by_hand"] and not now["drawing"]
    assert "scenes" not in now["kit"] and len(app.asked) == asked
    assert now["cannot"][0] == "The moon is smoother." and not any("cheap" in c for c in now["cannot"])
    assert (copycat._folder(factory, style["id"]) / "kit-before-corrections.json").exists()
    app.wrong = [[{"part": "bigNumber", "kind": "broken", "what": "no"}]]
    for parts in ({"bigNumber": "x"}, {"nothing": "x"}):
        assert app.client.post(url, json={"parts": parts, "scenes": scenes}).status_code == 422
    assert app.client.post(url, json={"parts": {"dotRow": "x"}, "scenes": scenes[:1]}).status_code == 422  # never tried
    assert app.client.get(f"/copied-styles/{style['id']}").json()["kit"] == now["kit"]


def test_the_last_paid_correction_is_used_after_a_stop(tmp_path, monkeypatch) -> None:
    old, new = _kit(), _kit(how="corrected")
    kept = kitmaker.Draft(kit=old, next=new, rounds=kitmaker.ROUNDS)
    (tmp_path / "kit.json").write_text(kept.model_dump_json(), "utf-8")
    monkeypatch.setattr(kitmaker, "faults", lambda *_: [])
    monkeypatch.setattr(kitmaker, "Reel", lambda *_: None)
    monkeypatch.setattr(kitmaker.Maker, "mended", lambda self, kit, found: kit)
    monkeypatch.setattr(kitmaker.Maker, "compare", lambda *_: pytest.fail("no more rounds"))
    same = kitmaker.Better(better="B", match="close", differs=[])
    monkeypatch.setattr(kitmaker.Maker, "better", lambda *_: same)
    made = kitmaker.make(None, subject="s", folder=tmp_path, rate=30.0, prompt="", claude=True, said="", tidy=None, step=lambda _: None)  # fmt: skip
    assert made.kit["how"] == "corrected" and made.next is None


def test_the_cheap_copy_is_still_what_it_was(app) -> None:
    style = app.upload("cheap")
    assert style["id"].startswith("copy-") and not style.get("kit") and "Kit" not in app.asked


def test_a_kind_code_cant_draw_stays_cheap(app) -> None:
    app.kind = "pictures"
    style = app.upload()
    assert style["made"] == "pictures" and "Kit" not in app.asked and any("cheap way" in c for c in style["cannot"])


def test_each_copy_has_its_own_limit(factory) -> None:
    who = {"provider": "anthropic", "model": kitmaker.STRONG, "purpose": "copy_style_kit"}
    good, cheap = copycat._subject("good-1"), copycat._subject("copy-1")
    factory.spend.authorize(estimate_gbp=0.5, subject=good, **who)
    with pytest.raises(SpendBlocked):
        factory.spend.authorize(estimate_gbp=0.11, subject=good, **who)
    with pytest.raises(SpendBlocked):
        factory.spend.authorize(estimate_gbp=0.16, subject=cheap, **who)
    assert server.app and factory.spend.GOOD_STYLE_GBP == 0.60
