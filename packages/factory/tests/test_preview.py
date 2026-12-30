"""Six frames are drawn and checked before a designed reel's full render."""

from unittest.mock import Mock

import pytest
from PIL import Image

from content_lab_factory.reels import frame_check, line
from content_lab_factory.reels.planner import Finding
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.render import designed

CLIPPED = Finding("clipped", "blocker", "Frame 3: Text runs off the screen")


def reading(*issues: str) -> frame_check.Inspection:
    return frame_check.Inspection(
        contrast="clear",
        subject_shown=True,
        defects=[{"frame": 3, "issue": issue} for issue in issues],
    )


@pytest.fixture
def studio(factory, monkeypatch):
    """The real line with the browser, designer and checks replaced; records what they did."""

    did = {"designs": [], "renders": 0, "previews": [], "checks": []}

    def design(**kw):
        did["designs"].append(kw["script"].get("drawing_feedback", ""))
        return {"scenes": []}, "claude", {"kind": kw["kind"]}

    def render(props, folder, out, **kw):
        did["renders"] += 1
        out.write_bytes(b"movie")
        return {"ms": 500}

    def look(paths, *a, **kw):
        did["looked"] = paths
        return did["previews"].pop(0)

    def inspect(*a, **kw):
        did["checks"].append(kw["preview"])
        return did.get("after") or ([], {"vision": True})

    monkeypatch.setattr(designed, "available", lambda: True)
    monkeypatch.setattr(line.art, "design_reel", design)
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    monkeypatch.setattr(line, "draw_frames", lambda props, folder, marks, out: [out])
    monkeypatch.setattr(line, "render_designed", render)
    monkeypatch.setattr(line, "first_frame_jpeg", lambda _, out, **kw: out.write_bytes(b"cover"))
    monkeypatch.setattr(line.qa, "check_media", lambda *a, **kw: ([], {}))
    monkeypatch.setattr(line.frame_check, "preview", look)
    monkeypatch.setattr(line.frame_check, "inspect", inspect)
    template = factory.templates.create(name="Previewed", spec=SOFT_LUXURY_POV)
    [rid] = factory.line.queue(template_id=template["id"], run=False)
    did["make"] = lambda: factory.line.make(rid)
    return did


def test_a_mistake_is_redesigned_before_the_only_full_render(studio) -> None:
    good = frame_check.Preview([], [], reading())
    studio["previews"] = [frame_check.Preview([], [CLIPPED], reading("clipped")), good]
    row = studio["make"]()
    assert row["status"] == "ready"
    assert studio["renders"] == 1
    first, second = studio["designs"]
    assert not first
    assert "Text runs off the screen" in second and "Scene" in second
    assert studio["checks"] == [good]
    assert row["recipe"]["design"]["preview_redesign"]["kept"] == "second design"


def test_a_worse_second_design_is_not_used_and_no_third_is_drawn(studio) -> None:
    first = frame_check.Preview([], [CLIPPED], reading("clipped"))
    worse = [CLIPPED, Finding("overlap", "blocker", "Frame 2: Text overlaps other text")]
    studio["previews"] = [first, frame_check.Preview([], worse, reading("clipped", "overlap"))]
    studio["after"] = ([CLIPPED], {"vision": True})
    row = studio["make"]()
    assert row["status"] == "needs_look"
    assert studio["renders"] == 1 and len(studio["designs"]) == 2
    assert studio["checks"] == [first]
    assert row["recipe"]["design"]["preview_redesign"]["kept"] == "first design"


def test_a_clean_preview_still_allows_one_redo_that_says_what_failed(studio) -> None:
    clean = frame_check.Preview([], [], reading())
    studio["previews"] = [clean, clean]
    studio["after"] = ([CLIPPED], {"vision": True, "times": [0, 1, 2, 3, 4, 5]})
    studio["make"]()
    # The designer returned the same design again, so it isn't drawn twice.
    assert studio["renders"] == 1
    assert len(studio["designs"]) == 2 and "Text runs off" in studio["designs"][1]


def test_a_preview_that_cannot_be_drawn_never_stops_the_reel(studio, monkeypatch) -> None:
    monkeypatch.setattr(line, "draw_frames", Mock(side_effect=designed.DesignedRenderError("no")))
    row = studio["make"]()
    assert studio["renders"] == 1 and studio["checks"] == [None]
    # Made all the same, but it says that nobody looked at its pictures first.
    assert row["status"] == "needs_look"
    assert row["recipe"]["design"]["unwatched"] == "no"


def test_the_movie_is_read_again_only_when_its_frames_changed(tmp_path) -> None:
    def frames(name: str, shade: int, words_at: int) -> list:
        paths = [tmp_path / f"{name}-{i}.jpg" for i in range(6)]
        for i, path in enumerate(paths):
            image = Image.new("RGB", (360, 640), (shade, 40 * i, 90))
            image.paste((250, 250, 250), (60, words_at, 300, words_at + 50))
            image.save(path)
        return paths

    seen = frame_check.Preview(frames("drawn", 60, 200), [], reading())
    assert seen.matches(frames("encoded", 62, 200))
    assert not seen.matches(frames("moved", 60, 260))
    assert not seen.matches(frames("short", 60, 200)[:5])


def test_a_clean_reel_finishes_after_its_drawing_folder_is_cleared(
    studio, monkeypatch, tmp_path
) -> None:
    """The preview's pictures sit among the plates, which go once the movie is drawn."""

    drawn, movie, same = [], [], []

    def draw(props, folder, marks, out):
        out.mkdir(parents=True, exist_ok=True)
        for i in range(6):
            image = Image.new("RGB", (360, 640), (60, 40 * i, 90))
            drawn.append(out / f"{i}.png")
            movie.append(tmp_path / f"movie-{i}.png")
            image.save(drawn[-1])
            image.save(movie[-1])
        return drawn

    def inspect(*a, preview, **kw):
        assert not any(path.exists() for path in drawn)
        same.append(preview.matches(movie))
        return [], {"vision_reused": True}

    monkeypatch.setattr(line, "draw_frames", draw)
    monkeypatch.setattr(
        line.frame_check,
        "preview",
        lambda paths, *a, **kw: frame_check.Preview(paths, [], reading()),
    )
    monkeypatch.setattr(line.frame_check, "inspect", inspect)
    assert studio["make"]()["status"] == "ready"
    assert same == [True]


def test_feedback_names_the_scene_and_moment() -> None:
    subject = Finding("subject", "blocker", "subject not shown")
    text = frame_check.feedback([CLIPPED, subject], [0.5, 2.0, 5.5, 7, 8, 9], [4.0, 3.0, 3.0])
    assert "Scene 1, 1.5s in: Text runs off the screen." in text
    assert "first two seconds" in text
    # A movie the decoder gave no times for still says what was wrong.
    assert "- Text runs off the screen." in frame_check.feedback([CLIPPED], [], [4.0])


def test_a_reel_nobody_understood_is_drawn_again_and_told_why(factory, studio, monkeypatch) -> None:
    """The stranger watches the drawn pictures; what they saw goes back to the designer."""

    from content_lab_factory.providers.openai_llm import RoutedWriter
    from content_lab_factory.reels import intent

    def saw(lands: int) -> dict:
        stranger = {"pictures": ["people in a desert"], "what_happens": "no idea", "point": "unclear"}
        return {"stranger": stranger, "lands": lands, "missing": "show the laptop"}

    answers = [saw(0), saw(2)]
    good = frame_check.Preview([], [], reading())
    studio["previews"] = [good, good]
    monkeypatch.setattr(RoutedWriter, "enabled", True)
    monkeypatch.setattr(intent, "check", lambda *a, **kw: answers.pop(0))
    monkeypatch.setattr(line, "draw_frames", lambda props, folder, marks, out: [out for _ in marks])
    monkeypatch.setattr(line, "plan_reel", _planned)
    [rid] = factory.line.queue(template_id=None, run=False, brief={"kind": "animation", "angle": "x"})
    row = factory.line.make(rid)
    assert len(studio["designs"]) == 2, row.get("error")
    assert "people in a desert" in studio["designs"][1] and "show the laptop" in studio["designs"][1]
    design = row["recipe"]["design"]
    assert design["intention_redesign"]["lands"] == 2
    assert design["preview_redesign"]["kept"] == "second design"
    assert studio["renders"] == 1


def _planned(template, ctx, **_kw):
    from content_lab_factory.reels.planner import draft_plan
    from content_lab_factory.reels.writing import ScriptReview

    plan = draft_plan(template, ctx)
    plan.review = ScriptReview(
        makes_sense=2, hook_clear=2, beats_follow=2, payoff=2, voice=2, problem="", unsure_facts=[]
    )
    plan.intention = "a laugh at an app that is all on the left"
    return plan, "brief"
