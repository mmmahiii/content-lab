"""Animation reels always move: drawn places and an acting lead, never text cards on stills."""

from __future__ import annotations

from content_lab_factory.providers import voice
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
            scene(0, [{"kind": "counter", "to": 0, "x": 80, "y": 700}]),
            scene(1, [{"kind": "list", "items": ["phone x1", "mug x1"], "x": 80, "y": 760}]),
            scene(2, [{"kind": "media", "media": 2, "x": 90, "y": 700, "w": 840, "h": 700}]),
        ],
    }


def test_text_cards_become_an_acted_scene_in_a_drawn_place() -> None:
    design, notes = art.police_design(_card_design(), SCENES, media_count=3, kind="animation")
    places = {sc["background"].get("world") for sc in design["scenes"]}
    assert places == {"office"} or places == {"bedroom"}  # 2am / desk / lamp words
    leads = []
    for sc in design["scenes"]:
        kinds = [la["kind"] for la in sc["layers"]]
        assert sc["background"]["kind"] == "world"
        assert "character" in kinds and "media" not in kinds
        assert not {"list", "counter"} & set(kinds)
        lead = next(la for la in sc["layers"] if la["kind"] == "character")
        leads.append((lead["hair"], lead["skin"], lead["top_color"]))
        assert len(lead["actions"]) == 2 and lead["actions"][0]["action"] == "talk"
    assert len(set(leads)) == 1  # the same person all the way through
    # The script is still on screen.
    words = " ".join(la.get("text", "") for sc in design["scenes"] for la in sc["layers"])
    assert "mug" in words and "tipped" in words
    assert any("animation:" in n for n in notes)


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
    assert art.creative_seed("REEL_1") == art.creative_seed("REEL_1", kind="text")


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
    assert "3 words a second" in voice.paced_style("deadpan")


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
    assert seen[0]["system"] is writing.FREE_RULES
    assert "twist" not in writing.FREE_RULES and "payoff worth" not in writing.FREE_RULES
    assert any(kw["purpose"] == "review_script" for kw in seen)  # the critic did read it
