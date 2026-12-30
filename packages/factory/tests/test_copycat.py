"""A style made from an uploaded reel (studio/copycat.py), and a new reel that uses it."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from content_lab_factory import server
from content_lab_factory.providers import listen
from content_lab_factory.reels import copied, delivery, linelook, neon, telling
from content_lab_factory.studio import copycat
from content_lab_factory.studio.npcs import NpcStore

SAID = "Forget hooks because nobody ever told you how curiosity really works in a story"


def _heard(**changes) -> copycat.Heard:
    return copycat.Heard.model_validate({
        "summary": "A quick, sure man over a soft beat.", "transcript": SAID, "speaking_seconds": 4.0, "speakers": 1,
        "gender": "male", "talks": "Quick and certain, leaning on key words.", "closest_voice": "Charon", "music": "under",
        "music_mood": "soft electronic beat", "unsure": "",
        "effects": [{"at": 1, "like": "tap", "lands_on": "word"}, {"at": 2, "like": "whoosh", "lands_on": "cut"}],
    } | changes)  # fmt: skip


DRAWN = {"line": "bold", "ink": "#101010", "fill": "flat", "colours": "limited", "light": "flat", "body": "natural", "face": "dots", "corners": "round", "steps": "smooth", "palette": ["#ffffff", "#111111"]}  # fmt: skip
SET = {
    "back": "room", "walls": ["#1f56a8", "#e0b64a", "#7a1f33"], "floor": "#7a4f34", "edge": "thick", "edge_color": "#fffaf0", "words": "torn",
    "paper": "#f5ecd8", "print": "#241a18", "lit": "#c8283a", "swap": "tear",
    "host": {"kind": "creature", "who": "", "color": "#4f8fd8", "shape": "round", "pixels": False, "eyes": "round", "limbs": "sticks", "top": "leaf", "hats": True},
}  # fmt: skip
SCREEN = {"screen": "texts", "paper": "#ffffff", "ink": "#101114", "accent": "#2f7bff", "font": "Inter", "backdrop": "plain", "motion": "snappy", "lines": 6, "seconds_each": 2}  # fmt: skip
PICTURES = {"look": "Grainy film photos at dusk. Follow @someone.", "words": "serif", "place": "lower", "lines": 9, "seconds_each": 1.2}  # fmt: skip
MORE = {
    "lines": {"look": {k: linelook.GLOWING[k] for k in copycat.Look.model_fields} | {"accent": "#00ffaa"}},
    "drawn": {"look": DRAWN | {"set": SET}, "acted": True},
    "modelled": {"look": DRAWN, "acted": False, "level": "modelled-good"},
    "screen": {"look": SCREEN},
    "pictures": {"look": PICTURES},
}


def _studied(kind="lines", **changes) -> copycat.Studied:
    return copycat.FORMS[kind].model_validate({
        "name": "White on black", "sees": "Words land on black. Nobody ever told you how curiosity works.",
        "match": "close", "cannot": ["The book by @someone at the end."],
        "pictures": "One chart that carries on.", "manner": "Short sentences to one person.", "readable_words": "",
    } | MORE[kind] | changes)  # fmt: skip


@pytest.fixture()
def app(factory, tmp_path, monkeypatch):
    """The app with an AI that listens and one that looks, both made up."""

    calls = SimpleNamespace(heard=0, looked=0, listen_fails=False, images=[], kind="lines")

    class Ear:
        def hear(self, wav, prompt, output):
            calls.heard += 1
            if calls.listen_fails:
                raise RuntimeError("no")
            assert wav[:4] == b"RIFF"
            return _heard(), 0.01

    def structured(**kw):
        if kw["output"] is copycat.FirstLook:
            return copycat.FirstLook(shows="Things.", depth="Flat.", kind=calls.kind, sure=True)
        calls.looked += 1
        calls.images = [p.name for p in kw["images"]]
        assert kw["subject"].startswith("COPYSTYLE-")
        assert kw["output"] is copycat.FORMS[calls.kind]
        return _studied(calls.kind)

    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(copycat._pool, "submit", lambda fn, *args: fn(*args))
    monkeypatch.setattr(copycat, "_listener", lambda f: Ear())
    monkeypatch.setattr(factory.writer.claude, "enabled", True)
    monkeypatch.setattr(factory.writer.claude, "structured", structured)
    calls.client = TestClient(server.app)
    calls.movie = tmp_path / "reel.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=180x320:rate=10:duration=4", "-f", "lavfi", "-i", "sine=440:duration=4", "-c:v", "mpeg4", "-shortest", str(calls.movie)], check=True)  # fmt: skip
    return calls


def _upload(app, movie: Path | None = None) -> dict:
    token = app.client.post("/scroll").json()["id"]
    data = (movie or app.movie).read_bytes()
    app.client.post(f"/scroll/{token}/chunk?offset=0", files={"file": ("part", data)})
    made = app.client.post("/copied-styles", json={"upload": token})
    assert made.status_code == 201, made.text
    return app.client.get(f"/copied-styles/{made.json()['id']}").json()


def test_an_uploaded_reel_becomes_a_style(app, factory) -> None:
    style = _upload(app)
    assert style["status"] == "ready", style
    assert (style["made"], style["voice"]["name"], style["look"]["accent"]) == ("neon", "Charon", "#00ffaa")
    assert app.images == ["overview.jpg", "moves.jpg", "close-1.jpg", "close-2.jpg"]
    assert style["cost_gbp"] > 0 and style["stills"]["original"] == [1, 2, 3]
    left = {p.name for p in copycat._folder(factory, style["id"]).iterdir()}
    assert left == {"original-1.jpg", "original-2.jpg", "original-3.jpg"}  # no video, sound or transcript


def test_nothing_the_reel_says_stays_in_the_style(app, factory) -> None:
    kept = str(copied.get(factory.db, _upload(app)["id"]))
    assert "curiosity" not in kept and "@someone" not in kept and "Words land on black." in kept


def test_trying_again_never_pays_twice(app, factory, monkeypatch) -> None:
    whole = factory.writer.claude.structured

    def fails(**kw):
        if kw["output"] is copycat.FirstLook:
            return whole(**kw)
        raise RuntimeError("connection lost")

    monkeypatch.setattr(factory.writer.claude, "structured", fails)
    style = _upload(app)
    assert (style["status"], style["again"], app.heard) == ("failed", True, 1)
    monkeypatch.setattr(factory.writer.claude, "structured", whole)
    app.client.post(f"/copied-styles/{style['id']}/again")
    assert app.client.get(f"/copied-styles/{style['id']}").json()["status"] == "ready"
    assert app.heard == 1


def test_a_listener_that_fails_says_so_instead_of_guessing(app) -> None:
    app.listen_fails = True
    style = _upload(app)
    assert style["status"] == "failed" and "listens" in style["error"] and app.looked == 0


def test_a_silent_reel_costs_no_listening(app, tmp_path) -> None:
    silent = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(app.movie), "-an", "-c:v", "copy", str(silent)], check=True)  # fmt: skip
    style = _upload(app, silent)
    assert style["status"] == "ready" and app.heard == 0 and "no sound" in style["hears"]


def test_a_file_that_is_no_video_costs_nothing(app, tmp_path) -> None:
    fake = tmp_path / "x.mp4"
    fake.write_bytes(b"not a video")
    style = _upload(app, fake)
    assert style["status"] == "failed" and not style["again"] and app.heard == app.looked == 0


def test_one_reel_can_never_cost_more_than_its_limit(factory) -> None:
    who = {"provider": "gemini", "model": listen.MODEL, "purpose": "copy_style", "subject": copycat._subject("copy-1")}  # fmt: skip
    factory.spend.authorize(estimate_gbp=0.14, **who)
    with pytest.raises(copycat.SpendBlocked):
        factory.spend.authorize(estimate_gbp=0.02, **who)
    factory.spend.authorize(estimate_gbp=0.02, **who | {"subject": copycat._subject("copy-2")})
    longest = factory.spend.to_gbp(listen.most_usd(copycat.LONGEST_S, copycat.hearing_prompt({"cuts": []}), copycat.Heard))  # fmt: skip
    assert longest < factory.spend.STYLE_GBP / 2


def test_what_was_heard_becomes_the_apps_own_choices() -> None:
    sound = copycat.as_sound(_heard(closest_voice="Kore"))
    assert copied.VOICES[sound["voice"]["name"]][0] == "male"  # never a woman's voice for a man's
    assert sound["effects"] == {"much": "few", "at": {"word": "tap"}}  # the whoosh is gone
    assert copycat.as_sound(_heard(effects=[]))["effects"]["much"] == "none"
    assert copycat.as_sound(_heard(gender="none", transcript=""))["voice"] == {}


def test_changes_are_kept_and_checked(app) -> None:
    ident = _upload(app)["id"]
    url = f"/copied-styles/{ident}"
    out = app.client.patch(url, json={"voice": "Kore", "effects": "none", "music": "none", "accent": "#ff8800"})
    assert out.status_code == 200
    now = app.client.get(url).json()
    assert (now["voice"]["name"], now["effects"]["much"], now["look"]["accent"]) == ("Kore", "none", "#ff8800")
    assert not now["drawing"]
    assert app.client.patch(url, json={"voice": "Nobody"}).status_code == 422
    assert app.client.patch(url, json={"track": "AST_404"}).status_code == 422
    assert app.client.get(f"{url}/files/heard.json").status_code == 404
    app.client.delete(url)
    assert app.client.get(url).status_code == 404


def test_a_restart_in_the_middle_can_be_picked_up(factory) -> None:
    copied.keep(factory.db, {"id": "copy-1", "status": "studying", "made": "neon", "created": "1"})
    copycat.clear_interrupted(factory.db)
    assert copied.get(factory.db, "copy-1")["again"]


def _ready(factory, **changes) -> dict:
    return copied.keep(factory.db, {"id": "copy-1", "status": "ready", "created": "1", "made": "neon", "look": {"accent": "#00ffaa"}, "voice": {"name": "Kore", "talks": "Calm.", "pace": 2.4}, "effects": {"much": "none"}, "music": {"want": "none"}, "manner": "Short sentences.", "pictures": "One chart."} | changes)  # fmt: skip


def test_a_new_reel_takes_the_style_over(factory) -> None:
    style = _ready(factory)
    brief = telling.settled({"kind": "animation", "style": "noir"} | copied.for_brief(style))
    assert brief == {"kind": "animation", "telling": "neon", "reel_style": "copy-1", "manner": "Short sentences."}
    factory.db.set_setting("reel_brief:REEL_1", brief)
    found = copied.of_reel(factory.db, "REEL_1")
    assert copied.drawing(found)["line_look"]["accent"] == "#00ffaa"
    assert copied.voice(found) == {"name": "Kore", "talks": "Calm.", "pace": 2.4}
    assert copied.heard_at(found) == {} and "Short sentences." in copied.manner_line(brief)[0]
    copied.remove(factory.db, "copy-1")
    assert copied.of_reel(factory.db, "REEL_1") is None


def test_without_a_copied_style_nothing_changes() -> None:
    assert copied.voice(None) == {"name": "", "talks": "", "pace": None}
    assert copied.heard_at(None) is None and copied.drawing(None) == {} and copied.music(None) is None
    assert delivery.direct("warm", ["Hello there."], None) == delivery.direct("warm", ["Hello there."], None, None)


def test_a_style_that_isnt_there_is_refused_before_anything_is_made(app) -> None:
    out = app.client.post("/studio/batch", json={"page_id": "x", "count": 1, "topic": "onions", "kinds": ["animation"], "reel_style": "copy-9"})  # fmt: skip
    assert out.status_code in (404, 409)


@pytest.mark.parametrize("look", [
    {"back": "#ffffff", "ink": "#fefefe", "accent": "#ffffee", "line": "glow"},
    {"back": "#ffd400", "caps": "all", "big_font": "anton", "drawings": "never"},
])  # fmt: skip
def test_any_look_can_be_read_and_drawn(look) -> None:
    clean = linelook.clean(look)
    assert linelook.contrast(clean["ink"], clean["back"]) >= 6.5
    assert linelook.contrast(clean["accent"], clean["back"]) >= 2.9
    props = copycat.sample(clean, 3.0)
    layers = [sc["layers"][0] for sc in props["scenes"]]
    assert all(la["pages"] for la in layers)
    assert bool(layers[0]["figures"]) == (clean["drawings"] != "never")
    assert props["direction"]["look"]["back"] == clean["back"]


def test_effects_of_a_style_land_where_it_says() -> None:
    props = copycat.sample(linelook.clean({}), 3.0)
    design = {"scenes": props["scenes"]}
    usual = [c for beat in neon.cues(design) for c in beat]
    assert usual and not [c for beat in neon.cues(design, {}) for c in beat]


def test_the_narrator_of_a_new_reel_talks_as_the_style_does(factory, monkeypatch, tmp_path) -> None:
    from test_narration import FAST, FakeClient

    from content_lab_factory.providers import voice as voice_provider
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    client = FakeClient(seconds=1.5)
    monkeypatch.setattr(voice_provider, "build_voice", lambda config: voice_provider.GeminiVoice("k", client=client))
    factory.db.set_setting("reel_brief:REEL_1", {"kind": "animation"} | copied.for_brief(_ready(factory)))
    plan = draft_plan(FAST, PlanContext())
    for beat in plan.beats:
        beat.say = "one plain line"
    factory.line._narrate(plan, None, "REEL_1", "animation", tmp_path, "claude")
    said = str(client.calls)
    assert "'voice': 'Kore'" in said and "Calm" in said and "2.4 words a second" in said


@pytest.mark.parametrize(("error", "charged"), [
    (httpx.ReadTimeout("slow"), True), (httpx.ReadError("cut off"), True), (TimeoutError(), True),
    (httpx.ConnectError("getaddrinfo failed"), False),
])  # fmt: skip
def test_a_listen_that_may_have_been_billed_counts(app, factory, monkeypatch, error, charged) -> None:
    def hear(*a):
        raise error

    monkeypatch.setattr(copycat, "_listener", lambda f: SimpleNamespace(hear=hear))
    style = _upload(app)
    assert style["status"] == "failed" and style["again"] and (style["cost_gbp"] > 0) == charged
    assert factory.spend.reserved_gbp() == 0


@pytest.mark.parametrize("much", ["none", "few"])
def test_no_effects_means_none_on_the_cuts_either(factory, monkeypatch, tmp_path, much) -> None:
    from content_lab_factory.reels import line, sound

    factory.db.set_setting("reel_brief:REEL_1", {"kind": "animation"} | copied.for_brief(_ready(factory, effects={"much": much})))
    base = tmp_path / "base.wav"
    base.write_bytes(b"x")
    mixed = []
    monkeypatch.setattr(line.director, "mix", lambda d, **kw: (mixed.append(d.layers), (base, []))[1])
    design = sound.Design(mode="ui", layers=[sound.Layer("pop-small-in", 1.0, -12.0)])
    factory.line._sound_state["REEL_1"] = {"design": design, "total": 4.0, "story": [], "music": None, "work": tmp_path, "page_id": None, "niche": ""}  # fmt: skip
    factory.line._score_sound("REEL_1", {"scenes": [{"seconds": 4.0, "layers": [], "cuts": [2.0]}]}, base, [[]])
    assert bool(mixed[0]) == (much != "none")


def test_a_reel_is_studied_by_the_stronger_claude(factory):
    """With the app's own writer, which calls Claude "anthropic"."""

    assert factory.writer.active_name == "anthropic"
    assert copycat._model(factory) == copycat.MODEL


ROUTES = {
    "lines": ("neon", {}), "drawn": ("acted", {}), "modelled": ("informative", {"quality": "modelled-good"}),
    "screen": ("text", {}), "pictures": ("pictures", {}),
}  # fmt: skip


@pytest.mark.parametrize("kind", ROUTES)
def test_each_kind_goes_to_the_part_that_makes_it(app, factory, kind) -> None:
    app.kind = kind
    made, more = ROUTES[kind]
    style = _upload(app)
    assert (style["status"], style["made"]) == ("ready", made), style
    assert more.items() <= style.items() and "@someone" not in str(copied.get(factory.db, style["id"]))
    if made in ("text", "pictures"):
        card = factory.templates.require(style["template_id"])["spec"]["cards"]
        assert card.get("style", "cards") == ("pictures" if made == "pictures" else "cards")
        assert made == "text" or len(card["scenes"]) == 5  # pictures are paid for, so never nine
    elif made != "neon":
        assert copied.for_brief(style)["style"] == style["drawn_as"]


@pytest.mark.parametrize("kind", list(copycat.NOT_YET))
def test_a_kind_nothing_can_make_stops_before_the_real_cost(app, factory, kind) -> None:
    app.kind = kind
    style = _upload(app)
    assert style["status"] == "cannot" and not style["again"] and app.heard == app.looked == 0
    assert style["error"] == copycat.NOT_YET[kind] and style["stills"]["original"] == [1, 2, 3]
    assert not style.get("template_id") and not style.get("drawn_as")
    assert not [p for p in copycat._folder(factory, style["id"]).iterdir() if not p.name.startswith("original-")]
    out = app.client.post("/studio/batch", json={"page_id": "x", "count": 1, "topic": "onions", "reel_style": style["id"]})  # fmt: skip
    assert out.status_code in (404, 409)


@pytest.mark.parametrize("screen", list(copycat.looks.screens()))
def test_every_screen_a_reel_can_look_like_makes_a_template(screen) -> None:
    look = copycat.clean_look("text", SCREEN | {"screen": screen, "paper": "#ffffff", "ink": "#fafafa"})
    style = {"id": "copy-1", "name": "x", "made": "text", "look": look, "manner": "Short."}
    assert copycat.contrast(look["paper"], look["ink"]) >= 4.5
    for example in (False, True):
        shown = copycat.deck(style, example=example)
        assert copycat.builder.template(shown) and shown.scenes


def _text_style(app, factory) -> dict:
    app.kind = "screen"
    return _upload(app)


def _store(factory) -> NpcStore:
    return NpcStore(db=factory.db, pages=factory.pages, templates=factory.templates, line=factory.line, spend=factory.spend)  # fmt: skip


def test_a_copied_text_style_is_only_used_when_picked(app, factory) -> None:
    ident = _text_style(app, factory)["template_id"]
    store = _store(factory)
    assert ident not in [t["id"] for t in store.templates_for("PAGE_1", "text")]
    assert ident not in [t["id"] for t in store.batch_templates("PAGE_1", "")]


@pytest.mark.parametrize(("kind", "asked", "line"), [
    ("screen", "animation", "text"), ("pictures", "animation", "text"), ("modelled", "animation", "modelled-good"), ("lines", "animation", "neon"),
])  # fmt: skip
def test_a_batch_in_a_copied_style_reaches_its_own_line(app, factory, monkeypatch, kind, asked, line) -> None:
    app.kind = kind
    style = _upload(app)
    page = factory.pages.create("@builders")
    factory.pages.set_dna(page["id"], {"niche": "founders"})
    factory.pages.approve_dna(page["id"])
    monkeypatch.setattr(factory.line._pool, "submit", lambda *_a, **_k: None)
    made = _store(factory).make(page_id=page["id"], count=1, topic="onions", kind=asked, reel_style=style["id"])
    reel = made["reel_ids"][0]
    brief = factory.db.get_setting(f"reel_brief:{reel}")
    assert brief["reel_style"] == style["id"] and brief["manner"] == "Short sentences to one person."
    if line == "text":
        assert [t["id"] for t in made["templates"]] == [style["template_id"]]
        assert "telling" not in brief and "quality" not in brief
    else:
        assert line in (brief.get("telling"), brief.get("quality"))


def test_deleting_a_text_style_takes_its_template_away(app, factory) -> None:
    style = _text_style(app, factory)
    app.client.delete(f"/copied-styles/{style['id']}")
    assert factory.templates.require(style["template_id"])["status"] == "archived"


def test_new_colours_reach_the_text_template(app, factory) -> None:
    style = _text_style(app, factory)
    out = app.client.patch(f"/copied-styles/{style['id']}", json={"accent": "#ff8800", "effects": "none"})
    assert out.status_code == 200, out.text
    card = factory.templates.require(style["template_id"])["spec"]["cards"]
    assert (card["accent"], card.get("sounds", False)) == ("#ff8800", False)


def test_the_expensive_level_is_never_a_styles_own(app) -> None:
    app.kind = "modelled"
    url = f"/copied-styles/{_upload(app)['id']}"
    assert app.client.patch(url, json={"quality": "filmed"}).status_code == 422
    assert app.client.patch(url, json={"quality": "standard"}).status_code == 200


@pytest.mark.parametrize("acted", [True, False])
def test_drawn_and_3d_samples_show_the_look(acted) -> None:
    look = copycat.clean_look("acted" if acted else "informative", DRAWN)
    props = copycat.stage(look)
    assert len(props["scenes"]) == 2 and props["durationInFrames"] > 60


def test_the_person_can_say_what_kind_it_is(app) -> None:
    app.kind = "drawn"  # the form the stand-in is asked for; a first look would say something else
    token = app.client.post("/scroll").json()["id"]
    app.client.post(f"/scroll/{token}/chunk?offset=0", files={"file": ("part", app.movie.read_bytes())})
    sorts = []
    whole = copycat._sorted
    copycat._sorted = lambda *a: sorts.append(a) or whole(*a)
    try:
        ident = app.client.post("/copied-styles", json={"upload": token, "kind": "drawn"}).json()["id"]
    finally:
        copycat._sorted = whole
    style = app.client.get(f"/copied-styles/{ident}").json()
    assert (style["status"], style["kind"], sorts) == ("ready", "drawn", [])
    assert app.client.post("/copied-styles", json={"upload": "x", "kind": "filmed"}).status_code == 422


def test_a_wrong_kind_can_be_put_right_when_trying_again(app, factory) -> None:
    app.kind, app.listen_fails = "modelled", True
    style = _upload(app)
    assert (style["status"], style["kind"]) == ("failed", "modelled")
    # As if it had been cut off while drawing its 3D sample.
    copied.keep(factory.db, copied.get(factory.db, style["id"]) | {"quality": "modelled-good", "compared": True})
    app.kind, app.listen_fails = "drawn", False
    app.client.post(f"/copied-styles/{style['id']}/again", json={"kind": "drawn"})
    done = app.client.get(f"/copied-styles/{style['id']}").json()
    assert (done["status"], done["kind"], done["made"]) == ("ready", "drawn", "acted")
    assert "quality" not in done and "quality" not in copied.for_brief(done)


def test_stuck_voice_calls_never_keep_it_from_listening(monkeypatch) -> None:
    import threading

    from content_lab_factory.providers import gemini

    stuck = threading.Event()
    pool = gemini.ThreadPoolExecutor(max_workers=1)
    monkeypatch.setattr(gemini, "_pool", pool)
    pool.submit(stuck.wait, 20)
    said = SimpleNamespace(output_text=_heard().model_dump_json(), outputs=[], usage=None)
    client = SimpleNamespace(interactions=SimpleNamespace(create=lambda **kw: said))
    monkeypatch.setattr("content_lab_factory.feed._text", lambda r: r.output_text)
    try:
        heard, _ = listen.Listener("k", client).hear(b"RIFF", "listen", copycat.Heard)
    finally:
        stuck.set()
    assert heard is not None and heard.transcript == SAID
