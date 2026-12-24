"""Animation quality: how finely a reel is drawn, and nothing else about it."""

from pathlib import Path

import pytest

from content_lab_factory.reels import frame_check, history, line, quality
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.render import designed

LIGHT = Path(__file__).parents[2] / "reel-templates/src/designed/light/quality.ts"


@pytest.fixture
def make(factory, monkeypatch):
    """The real line with the browser and designer replaced; says what each was handed."""

    def run(level: str = "", *, broken: bool = False) -> dict:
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
            return [], {}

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
    assert list(levels) == [*quality.LEVELS, "filmed"]
    own = [x for x in levels.values() if x["status"] == "built"]
    assert {x["extra_gbp"] for x in own} == {0.0}
    assert levels["filmed"]["status"] == "not built"
    assert levels["filmed"]["typical_gbp"] > factory.spend.reel_cap_gbp


def test_an_unknown_level_is_the_standard_one() -> None:
    assert quality.known("3d") == "3d"
    assert quality.known("filmed") == quality.known(None) == quality.known(["3d"]) == "standard"


def test_the_drawing_side_knows_every_level() -> None:
    text = LIGHT.read_text(encoding="utf-8")
    for level in quality.LEVELS.keys() - {quality.STANDARD}:
        assert f"  {level}: {{" in text or f"  '{level}': {{" in text
