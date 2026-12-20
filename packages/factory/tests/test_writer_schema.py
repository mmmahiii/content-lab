"""Answers too big for structured outputs go through a forced tool call and are salvaged."""

from __future__ import annotations

import copy
from types import SimpleNamespace
from unittest.mock import Mock

from content_lab_factory.providers.llm import ANSWER_TOOL, ClaudeWriter, salvage, too_complex
from content_lab_factory.reels import design as art
from content_lab_factory.reels.design import ReelDesign
from content_lab_factory.reels.spec import TemplateSpec
from content_lab_factory.reels.writing import ScriptReview

SCENES = [
    {
        "index": 0,
        "role": "hook",
        "lines": ["nobody tells you this"],
        "seconds": 2.5,
        "media": 0,
        "picture": "a pan",
    },
    {
        "index": 1,
        "role": "line",
        "lines": ["the pan must be hot first"],
        "seconds": 3.0,
        "media": 1,
        "picture": "oil",
    },
]


def _design() -> dict:
    raw = art.procedural_design(
        SCENES, kind="animation", seed=art.creative_seed("REEL_T"), reel_id="REEL_T"
    )
    return ReelDesign.model_validate(raw).model_dump(by_alias=True, exclude_none=True)


def test_big_schemas_are_flagged_and_small_ones_are_not() -> None:
    assert too_complex(ReelDesign) and too_complex(TemplateSpec)
    assert not too_complex(ScriptReview)


def test_salvage_drops_only_the_broken_parts() -> None:
    good = _design()
    broken = copy.deepcopy(good)
    broken["made_up_field"] = 1
    broken["scenes"][1]["layers"].append({"kind": "text", "x": "far left"})
    fixed = salvage(ReelDesign, broken)
    assert fixed is not None
    out = fixed.model_dump(by_alias=True, exclude_none=True)
    assert len(out["scenes"]) == 2
    # The bad value goes; its layer and everything around it stay.
    assert out["scenes"][1]["layers"][:-1] == good["scenes"][1]["layers"]
    assert out["scenes"][1]["layers"][-1]["kind"] == "text"
    assert out["scenes"][0] == good["scenes"][0]
    assert "made_up_field" not in out
    assert salvage(ReelDesign, {"nothing": True}) is None


def test_design_uses_a_tool_call_not_structured_outputs(factory) -> None:
    client = Mock()
    client.beta.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name=ANSWER_TOOL, input=_design())],
        usage=SimpleNamespace(input_tokens=5000, output_tokens=3000),
        model="claude-haiku-5-5",
        stop_reason="tool_use",
    )
    writer = ClaudeWriter(
        spend=factory.spend, model="claude-haiku-5-5", enabled=True, client=client
    )
    design, source, _ = art.design_reel(
        writer=writer,
        script={"hook": "nobody tells you this"},
        scenes=SCENES,
        kind="animation",
        reel_id="REEL_T",
        recent_looks=[],
        page=None,
    )
    assert source == "claude" and design["scenes"]
    client.beta.messages.parse.assert_not_called()
    kw = client.beta.messages.create.call_args.kwargs
    # Forced tool choice is a 400 on Sonnet 5.5, Opus 5.5 and Fable: never send it.
    assert kw["tool_choice"] == {"type": "auto"}
    assert ANSWER_TOOL in kw["system"]
    assert "output_format" not in kw and kw["tools"][0]["input_schema"]["properties"]


def test_answer_written_as_text_is_still_used(factory) -> None:
    import json

    client = Mock()
    client.beta.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="Here it is:\n" + json.dumps(_design()))],
        usage=SimpleNamespace(input_tokens=5000, output_tokens=3000),
        model="claude-sonnet-5-5",
        stop_reason="end_turn",
    )
    writer = ClaudeWriter(
        spend=factory.spend, model="claude-sonnet-5-5", enabled=True, client=client
    )
    got = writer.structured(purpose="design_reel", system="s", prompt="p", output=ReelDesign)
    assert got.scenes
