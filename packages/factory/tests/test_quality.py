"""Animation quality: how finely a reel is drawn, and nothing else about it."""

from pathlib import Path

import pytest

from content_lab_factory.reels import frame_check, history, line, quality
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.render import designed
from content_lab_factory.spend import FILM_CAP_GBP
from content_lab_factory.studio.npcs import estimate

LIGHT = Path(__file__).parents[2] / "reel-templates/src/designed/light/quality.ts"


@pytest.fixture
def make(factory, monkeypatch):
    """The real line with the browser and designer replaced; says what each was handed."""

    def run(level: str = "", *, broken: bool = False, problems: tuple = ()) -> dict:
        did: dict = {"asked": [], "drawn": [], "previewed": [], "checked": []}

        def design(**kw):
            did["asked"].append({k: kw[k] for k in ("script", "scenes", "kind", "looks")})
            return {"scenes": []}, "claude", {"kind": kw["kind"]}

        def render(props, folder, out, **kw):
            did["drawn"].append(props)
            if broken and props.get("quality"):
                raise designed.DesignedRenderError("no graphics here")
            out.write_bytes(b"movie")
            return {"ms": 500}

        def frames(props, folder, marks, out):
            did["previewed"].append(props)
            return [out]

        clean = frame_check.Inspection(contrast="clear", subject_shown=True, defects=[])
        for target, name, value in (
            (designed, "available", lambda: True),
            (line.art, "design_reel", design),
            (factory.line, "_soundtrack", lambda *a, **kw: (None, {})),
            (line, "draw_frames", frames),
            (line, "stage_cues", lambda *a, **kw: []),
            (line, "render_designed", render),
            (line, "first_frame_jpeg", lambda _, out, **kw: out.write_bytes(b"cover")),
            (line.qa, "check_media", lambda *a, **kw: ([], {})),
        ):
            monkeypatch.setattr(target, name, value)
        monkeypatch.setattr(
            line.frame_check, "preview", lambda *a, **kw: frame_check.Preview([], [], clean)
        )

        def inspect(*a, **kw):
            did["checked"].append(kw["preview"].finer)
            return list(problems), {}

        monkeypatch.setattr(line.frame_check, "inspect", inspect)
        context = factory.line._context

        def told(*a, **kw):
            did["told"] = context(*a, **kw)
            return did["told"]

        monkeypatch.setattr(factory.line, "_context", told)
        template = factory.templates.create(name=f"Drawn {level}{broken}", spec=SOFT_LUXURY_POV)
        brief = {"kind": "animation"} | ({"quality": level} if level else {})
        [rid] = factory.line.queue(template_id=template["id"], run=False, brief=brief)
        did["row"] = factory.line.make(rid)
        did["design"] = did["row"]["recipe"]["design"]
        return did

    return run


def test_a_level_only_reaches_the_final_drawing(make) -> None:
    did = make("3d")
    assert did["design"]["quality"] == "3d"
    [drawn] = did["drawn"]
    [checked] = did["previewed"]
    # What was designed and checked is exactly what is drawn, plus the finish.
    assert drawn == checked | {"quality": "3d"}
    # Nobody who writes, judges or designs it is told.
    assert "3d" not in str(did["asked"])
    assert did["told"].brief["kind"] == "animation" and "quality" not in did["told"].brief
    assert did["checked"] == [True]


def test_the_usual_level_is_the_standard_one(make) -> None:
    did = make()
    assert "quality" not in did["drawn"][0]
    assert "quality" not in did["design"]
    assert did["checked"] == [False]


def test_a_computer_that_cannot_draw_a_level_still_makes_the_reel(factory, make) -> None:
    did = make("best", broken=True)
    assert [p.get("quality") for p in did["drawn"]] == ["best", None]
    assert did["design"]["rendered"] and did["design"]["quality_failed"]
    assert did["checked"] == [False]
    lines = {x["label"]: x["value"] for x in history.made_with(factory.db, did["row"])["lines"]}
    assert lines["Drawing quality"] == "Standard, because Much better could not be drawn"


def test_every_level_says_its_price_and_time_before_anything_is_made(factory) -> None:
    levels = {x["id"]: x for x in history.levels(factory.db)}
    assert list(levels) == list(quality.LEVELS)
    filmed = levels.pop("filmed")
    # Only the levels that are written by cheaper AI cost less, and none costs more.
    assert {k for k, x in levels.items() if x["extra_gbp"] < 0} <= set(quality.THRIFT)
    assert levels[quality.ROUGH]["typical_gbp"] == quality.THRIFTY_GBP[quality.ROUGH]
    assert {x["most_extra_gbp"] for x in levels.values()} == {0.0}
    built = [levels[k]["extra_minutes"] for k in (quality.ROUGH, quality.QUICK, quality.GOOD, quality.MODELLED)]
    assert built == sorted(set(built))
    assert filmed["typical_gbp"] > 10 * levels["standard"]["typical_gbp"]
    assert filmed["most_extra_gbp"] == FILM_CAP_GBP > filmed["extra_gbp"]


def test_an_unknown_level_is_the_standard_one() -> None:
    assert quality.known("3d") == "3d"
    assert quality.known("cinema") == quality.known(None) == quality.known(["3d"]) == "standard"


def test_the_drawing_side_knows_every_level() -> None:
    text = LIGHT.read_text(encoding="utf-8")
    for level in quality.LEVELS.keys() - {quality.STANDARD, *quality.CLIPS}:
        assert f"  {level}: {{" in text or f"  '{level}': {{" in text


@pytest.fixture
def filming(factory, monkeypatch):
    """Filming replaced: hands back clips, or the problem given."""

    def run(problem: Exception | None = None) -> None:
        def shoot(self, *a, **kw):
            if problem:
                raise problem
            record = {"scenes": 1, "seconds": 4, "cost_gbp": 1.0}
            return {"filmed": ["film-0.mp4"], "record": record}

        monkeypatch.setattr(line.film.Studio, "film", shoot)
        monkeypatch.setattr(line, "stage_shots", lambda *a: [[{"at": 0, "enter": "cut"}]])

    return run


def test_a_filmed_reel_shows_the_clips_and_is_looked_at_again(factory, make, filming) -> None:
    filming()
    did = make("filmed")
    [drawn] = did["drawn"]
    [checked] = did["previewed"]
    assert drawn == checked | {"quality": "3d", "filmed": ["film-0.mp4"]}
    assert "film" not in str(did["asked"]) and "quality" not in did["told"].brief
    assert "quality_failed" not in did["design"]
    # The film is a new picture: what was read off the drawing doesn't vouch for it.
    assert did["checked"] == [False]
    lines = {x["label"]: x["value"] for x in history.made_with(factory.db, did["row"])["lines"]}
    assert lines["Drawing quality"] == "AI-filmed 3D"
    assert lines["Filmed by AI"] == "1 scenes, 4 seconds"


def test_a_reel_that_cannot_be_filmed_is_still_made(factory, make, filming) -> None:
    filming(line.film.FilmError("declined"))
    did = make("filmed")
    [drawn] = did["drawn"]
    assert drawn["quality"] == "3d" and "filmed" not in drawn
    assert did["design"]["film_failed"] == "declined"
    lines = {x["label"]: x["value"] for x in history.made_with(factory.db, did["row"])["lines"]}
    assert lines["Drawing quality"] == "3D look, because the AI film could not be made"


def test_a_film_is_never_paid_for_twice(make, filming) -> None:
    filming()
    did = make("filmed", problems=(line.Finding("frame", "blocker", "a blank picture"),))
    assert len(did["drawn"]) == len(did["checked"]) == 1


def test_a_batch_says_what_filming_it_costs(factory) -> None:
    drawn = estimate(factory.db, factory.templates, [(None, 2)], 0.10)
    filmed = estimate(factory.db, factory.templates, [(None, 2)], 0.10, "filmed")
    extra = 2 * quality.FILM_TYPICAL_GBP
    assert filmed["typical_gbp"] == pytest.approx(drawn["typical_gbp"] + extra)
    assert filmed["most_gbp"] == pytest.approx(0.20 + 2 * FILM_CAP_GBP)


def test_a_film_does_not_change_what_a_drawn_reel_is_said_to_cost(factory, monkeypatch) -> None:
    def row(gbp: float, **design) -> dict:
        return {"id": "R", "cost_gbp": gbp, "recipe": {"design": {"kind": "animation"} | design}}

    film = {"cost_gbp": 0.95}
    rows = [row(1.0, quality="filmed", film=film), row(0.05), row(0.06), row(0.07)]
    monkeypatch.setattr(factory.db, "all", lambda *a: rows)
    monkeypatch.setattr(history, "_current", lambda recipe: True)
    monkeypatch.setattr(history, "_kind", lambda design: "animation")
    assert history.typical_cost(factory.db, "animation") == 0.06
    assert history.film_extra(factory.db) == 0.95


def test_a_modelled_reel_shows_the_clips_and_costs_nothing_more(factory, make, monkeypatch) -> None:
    made = {"filmed": ["modelled-0.mp4"], "record": {"scenes": 1, "pictures": 60}}
    monkeypatch.setattr(line.modelled, "build", lambda *a, **kw: made)
    did = make("modelled")
    [drawn] = did["drawn"]
    [checked] = did["previewed"]
    assert drawn == checked | {"quality": "3d", "filmed": ["modelled-0.mp4"]}
    assert "modelled" not in str(did["asked"])
    # It is a new picture, so it is looked at again.
    assert did["checked"] == [False]
    lines = {x["label"]: x["value"] for x in history.made_with(factory.db, did["row"])["lines"]}
    assert lines["Drawing quality"] == "Best 3D"


def test_a_reel_that_cannot_be_modelled_is_still_made(factory, make, monkeypatch) -> None:
    def build(*a, **kw):
        raise line.modelled.ModelledError("no Blender here")

    monkeypatch.setattr(line.modelled, "build", build)
    did = make("modelled")
    [drawn] = did["drawn"]
    assert drawn["quality"] == "3d" and "filmed" not in drawn
    lines = {x["label"]: x["value"] for x in history.made_with(factory.db, did["row"])["lines"]}
    assert lines["Drawing quality"] == "3D look, because the real 3D could not be made"


def test_only_the_cheap_levels_do_without_the_strong_ai(factory) -> None:
    def brief(level: str, kind: str = "animation") -> dict:
        return {"kind": kind, "quality": level}

    assert [quality.thrift(brief(k)) for k in (quality.ROUGH, quality.QUICK, quality.GOOD, "filmed")] == ["all", "some", "", ""]
    assert quality.thrift(brief(quality.ROUGH, "text")) == ""
    factory.spend.set_strong_scenes(True)
    for n, (level, planned) in enumerate([(quality.ROUGH, False), (quality.MODELLED, True)]):
        factory.db.set_setting(f"reel_brief:REEL_{n:04d}", brief(level))
        assert bool(factory.spend.scenes_left_gbp(f"REEL_{n:04d}")) is planned
    usual, cheap = (estimate(factory.db, factory.templates, [(None, 2)], 0.10, k) for k in ("", quality.ROUGH))
    assert cheap["typical_gbp"] == pytest.approx(2 * quality.THRIFTY_GBP[quality.ROUGH])
    assert cheap["most_gbp"] == pytest.approx(0.20) and cheap["typical_gbp"] < usual["typical_gbp"]
