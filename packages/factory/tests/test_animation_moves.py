"""Animation reels are drawn and acted, in whatever style the director picks."""

from __future__ import annotations

import pytest

from content_lab_factory.providers import voice
from content_lab_factory.reels import delivery
from content_lab_factory.reels import design as art

SCENES = [
    {
        "role": "hook",
        "seconds": 6.7,
        "lines": ["no lamp. just one mug"],
        "media": 0,
        "picture": "dark desk, one mug",
        "said": "2am. no money for a lamp.",
    },
    {
        "role": "line",
        "seconds": 5.8,
        "lines": ["phone in the mug. light's on"],
        "media": 1,
        "picture": "phone in mug",
        "said": "phone goes in, flashlight up.",
    },
    {
        "role": "line",
        "seconds": 5.0,
        "lines": ["then it tipped. dark again"],
        "media": 2,
        "picture": "mug tipped",
        "said": "then it slid, tipped, and the room went black.",
    },
]


def _card_design() -> dict:
    """What the designer wrote for REEL_0028: solid colours, text, a list, a counter, a still."""

    def scene(i: int, extra: list[dict]) -> dict:
        return {
            "beat": i,
            "background": {"kind": "solid", "colors": ["#1d2440"]},
            "layers": [
                {"kind": "text", "text": SCENES[i]["lines"][0], "x": 80, "y": 330, "size": 100},
                *extra,
            ],
            "camera": "push",
        }

    return {
        "direction": {"name": "butter ledger receipt", "palette": ["#fff8dc", "#ffe9a8"]},
        "scenes": [
            scene(0, [{"kind": "counter", "to_number": 0, "x": 80, "y": 700}]),
            scene(1, [{"kind": "list", "items": ["phone x1", "mug x1"], "x": 80, "y": 760}]),
            scene(2, [{"kind": "media", "media": 2, "x": 90, "y": 700, "w": 840, "h": 700}]),
        ],
    }


def _reel_39() -> dict:
    """What the designer wrote for REEL_0039: every scene a full-screen still under words."""

    raw = _card_design()
    for i, sc in enumerate(raw["scenes"]):
        sc["background"] = {"kind": "media", "media": i, "dim": 0.3}
        sc["camera"] = "punch"
        sc["layers"] = [{**sc["layers"][0], "idle": "shake"}]
    return raw


# Mahi's rule, twice over (2026-12-20 and 2026-12-22): an animation reel is drawn and acted,
# never stills with zooms and moving words. PR 108 dropped it by rewriting this test. If one of
# these fails, fix the change, not the test, unless Mahi has asked for the rule to go.
@pytest.mark.parametrize("raw", [_card_design(), _reel_39()], ids=["cards", "stills"])
def test_animation_reels_are_drawn_and_acted_never_stills(raw) -> None:
    design, notes = art.police_design(raw, SCENES, media_count=3, kind="animation")
    leads = set()
    for sc in design["scenes"]:
        assert sc["background"]["kind"] == "world"
        assert all(la["kind"] != "media" for la in sc["layers"])
        lead = next(la for la in sc["layers"] if la["kind"] == "character")
        assert len(lead["actions"]) == 2
        leads.add((lead["hair"], lead["skin"], lead["top_color"]))
    assert len(leads) == 1  # the same person all the way through
    assert art.still_scenes(design) == []
    assert any("redrawn" in n for n in notes)
    words = " ".join(la.get("text", "") for sc in design["scenes"] for la in sc["layers"])
    assert "mug" in words and "tipped" in words


def test_the_app_can_tell_a_stills_reel_from_an_animation() -> None:
    stills, _ = art.police_design(_reel_39(), SCENES, media_count=3, kind="text")
    assert art.still_scenes(stills) == [0, 1, 2]


def test_the_designer_is_told_to_draw_and_is_offered_no_pictures() -> None:
    seed = art.creative_seed("r", kind="animation")
    prompt = art.design_prompt(
        script={}, scenes=SCENES, kind="animation", seed=seed, recent_looks=[], page=None
    )
    assert "DRAWN and MOVES" in prompt and "| media 0" not in prompt
    # The look may be a surprise; who does what is the script's alone.
    assert seed["movement"] in prompt and seed["layout"] not in prompt


def test_learning_is_optional_for_both_creatives_and_scenes_are_uncapped():
    from content_lab_factory.reels import canvas
    from content_lab_factory.reels.planner import PlanContext, draft_plan, plan_prompt
    from content_lab_factory.reels.spec import SOFT_LUXURY_POV

    ctx = PlanContext(
        learned=["try contrast"], feed_hooks=["sample"], brief={"angle": "Secret hook: trees"}
    )
    free = canvas.open_canvas(canvas.blank_animation())
    prompt = art.design_prompt(
        script={"ideas": ctx.ideas()},
        scenes=SCENES,
        kind="animation",
        seed=art.creative_seed("r"),
        recent_looks=[],
        page=None,
    )
    for text in (prompt, plan_prompt(free, ctx)):
        assert all(
            word in text for word in ("try contrast", "sample", "trees", "Optional ideas only")
        )
    plan = draft_plan(SOFT_LUXURY_POV, ctx)
    plan.beats = [plan.beats[0].model_copy(update={"seconds": 17, "text": ""})] * 12
    fitted = canvas.fit(free, plan)
    assert len(fitted.beats) == 12 and fitted.max_seconds == 90
    assert fitted.beats[0].text == "none"


def test_a_designer_who_already_animates_is_left_alone() -> None:
    raw = _card_design()
    for sc in raw["scenes"]:
        sc["background"] = {"kind": "world", "world": "stars"}
        sc["layers"] = [
            sc["layers"][0],
            {"kind": "character", "hair": "afro", "x": 300, "y": 1000, "actions": []},
        ]
    design, _ = art.police_design(raw, SCENES, media_count=3, kind="animation")
    assert {sc["background"]["world"] for sc in design["scenes"]} == {"stars"}
    assert all(
        [la["kind"] for la in sc["layers"]].count("character") == 1 for sc in design["scenes"]
    )


def test_text_reels_keep_their_cards() -> None:
    design, _ = art.police_design(_card_design(), SCENES, media_count=3, kind="text")
    kinds = {la["kind"] for sc in design["scenes"] for la in sc["layers"]}
    assert "character" not in kinds and {"list", "counter"} <= kinds


def test_animation_seeds_are_cartoon_looks() -> None:
    for n in range(30):
        seed = art.creative_seed(f"REEL_{n}", kind="animation")
        assert seed["layout"] in art.ANIM_LAYOUTS and seed["movement"] in art.ANIM_MOVEMENTS


def test_slow_narration_is_brought_up_to_pace() -> None:
    import numpy as np

    rate = voice.SAMPLE_RATE
    t = np.arange(rate * 4) / rate
    speech = (np.sin(2 * np.pi * 200 * t) * 8000).astype("<i2")
    pad = np.zeros(rate, dtype="<i2")
    wav = voice._wav(np.concatenate([pad, speech, pad]).tobytes(), rate)
    slow = voice.tighten(wav, "one two three four five six seven eight")  # 2 words/s
    assert voice.wav_seconds(slow) < 3.1  # dead air gone and sped up (at most 1.35x)
    brisk = voice.tighten(wav, " ".join(["word"] * 13))  # already 3+ words/s
    assert 3.8 < voice.wav_seconds(brisk) < 4.2  # only the dead air goes
    assert "3 words a second" in delivery.direct("deadpan", ["Hi."], None)[0]


def test_free_form_plan_is_not_failed_for_missing_payoff_or_reasons() -> None:
    """REEL_0030 failed outright: more reasons than scenes. Free-form plans need only a story."""

    from content_lab_factory.reels import canvas, writing
    from content_lab_factory.reels.planner import PlanContext, ReelPlan, draft_plan, plan_reel
    from content_lab_factory.reels.spec import SOFT_LUXURY_POV

    free = canvas.open_canvas(canvas.blank_animation())
    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    plan.story = "a man fights his dying laptop screen and wins with a stack of books"
    plan.payoff = ""
    plan.logic = ["a", "b", "c", "d", "e"]
    plan.reaction = "sent to the friend whose laptop is held together with tape"
    plan.first_frame = "the laptop screen flickering, the man mid-slap"
    plan.intention = "it makes you laugh at fixing a dying laptop with brute force"
    seen: list[dict] = []

    class Writer:
        enabled = True
        model = "claude-haiku-5-5"

        def structured(self, **kw):
            seen.append(kw)
            if kw["output"] is ReelPlan:
                return plan.model_copy(deep=True)
            return writing.ScriptReview(
                makes_sense=2,
                hook_clear=2,
                beats_follow=2,
                payoff=2,
                voice=2,
                problem="",
                unsure_facts=[],
            )

    got, source = plan_reel(free, PlanContext(brief={"kind": "animation"}), writer=Writer())
    assert source == "claude" and got.review is not None and got.review.passed
    assert len(got.logic) == len(got.beats) < 5
    script = next(kw for kw in seen if kw["purpose"] == "plan_reel")
    assert script["system"] is writing.FREE_RULES
    assert "twist" not in writing.FREE_RULES and "payoff worth" not in writing.FREE_RULES
    assert any(kw["purpose"] == "review_script" for kw in seen)  # the critic did read it


def test_ninety_second_limit_includes_open_canvas(monkeypatch, tmp_path):
    from content_lab_factory.reels import canvas, qa

    monkeypatch.setattr(qa, "probe_av", lambda *_: {"duration": 120})
    monkeypatch.setattr(qa, "_black_seconds", lambda *_: 0)
    monkeypatch.setattr(qa, "_volume_mean_db", lambda *_: None)
    fixed = canvas.blank_animation()
    for template in (fixed, canvas.open_canvas(fixed)):
        checks, _ = qa.check_media(tmp_path / "reel.mp4", template)
        assert any(f.check == "length" for f in checks)


def test_custom_animation_palette_reaches_policing():
    from unittest.mock import Mock

    from content_lab_factory.reels import form

    raw = {
        "direction": {"name": "Own", "palette": _card_design()["direction"]["palette"]},
        "scenes": [{"beat": 0, "place": "kitchen", "people": [{"name": "her"}]}],
    }
    writer = Mock(enabled=True)
    writer.active.estimate_gbp.return_value = 0.0
    writer.active.structured.return_value = form.Form.model_validate(raw)
    design, _, _ = art.design_reel(
        writer=writer,
        script={},
        scenes=SCENES,
        kind="animation",
        reel_id="REEL_T",
        recent_looks=[],
        page=None,
    )
    assert design["direction"]["palette"] == raw["direction"]["palette"]


def test_static_svg_moves_without_replacing_the_scene():
    raw = _card_design()
    raw["scenes"][0]["layers"].append({"kind": "svg", "markup": '<svg><circle r="40"/></svg>'})
    design, _ = art.police_design(raw, SCENES, media_count=3, kind="animation")
    scene = design["scenes"][0]
    assert scene["background"]["kind"] == "solid"
    assert next(la for la in scene["layers"] if la["kind"] == "svg")["idle"] == "float"


def test_animation_timing_keeps_the_cap_unless_the_voice_needs_longer():
    from content_lab_factory.reels import canvas
    from content_lab_factory.reels.line import ReelLine
    from content_lab_factory.reels.planner import PlanContext, draft_plan
    from content_lab_factory.reels.spec import SOFT_LUXURY_POV

    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    plan.beats = [plan.beats[0].model_copy(update={"seconds": 50}) for _ in range(2)]
    fitted = canvas.fit(canvas.open_canvas(canvas.blank_animation()), plan)
    _, counts = ReelLine._timing(plan, fitted, 0.5)
    assert sum(counts) * 0.5 == 90
    # A paid voice that runs past the cap is never clipped or thrown away: the reel is
    # made at the voice's length, and the finished video's check warns about it.
    _, counts = ReelLine._timing(plan, fitted, 0.5, [50, 50])
    assert all(count * 0.5 >= 50 for count in counts)
