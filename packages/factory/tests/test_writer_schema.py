"""Answers too big for structured outputs go through a forced tool call and are salvaged."""

from __future__ import annotations

import copy
import json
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


def _plan() -> dict:
    """The form a drawn reel's scenes are planned on (form.py)."""

    return {
        "direction": {"name": "Hot Pan", "palette": ["#20243a", "#efe6d2", "#141414", "#e0533d", "#3f8f7a", "#f2c14e"]},
        "cast": [{"name": "cook"}],
        "scenes": [
            {"beat": i, "place": "kitchen", "people": [{"name": "cook"}], "things": [{"name": "fridge"}]}
            for i in range(2)
        ],
    }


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
        content=[SimpleNamespace(type="tool_use", name=ANSWER_TOOL, input=_plan())],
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
    _check_schema(kw["tools"][0]["input_schema"])
    assert ANSWER_TOOL in kw["system"]
    assert "output_format" not in kw and kw["tools"][0]["input_schema"]["properties"]


def test_answer_written_as_text_is_still_used(factory) -> None:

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


def _check_schema(schema):
    nodes = [schema, *schema["$defs"].values()]
    assert sum(len(set(obj["properties"]) - set(obj.get("required", []))) for obj in nodes) <= 24
    encoded = json.dumps(schema)
    assert encoded.count('"anyOf"') + encoded.count('"oneOf"') <= 16
    for name in {"DLayer", "DBackground"} & set(schema["$defs"]):
        obj = schema["$defs"][name]
        assert obj["additionalProperties"] is True
        for field in ReelDesign.model_json_schema()["$defs"][name]["properties"]:
            assert field in obj["properties"] or field in obj["description"]


def test_openai_design_repairs_and_logs_fallback(factory, caplog):
    from content_lab_factory.providers.openai_llm import OpenAIWriter

    client = Mock()
    data = _plan()
    data["scenes"][0]["things"].append({"name": "kettle", "spot": "somewhere"})
    item = SimpleNamespace(type="function_call", name=ANSWER_TOOL, arguments=json.dumps(data))
    client.responses.create.return_value = SimpleNamespace(output=[item], usage=None)
    writer = OpenAIWriter(spend=factory.spend, client=client)

    def design():
        return art.design_reel(
            writer=writer,
            script={},
            scenes=SCENES,
            kind="animation",
            reel_id="REEL_T",
            recent_looks=[],
            page=None,
        )

    raw, source, _ = design()
    assert source == "openai"
    assert any(la.get("thing") == "kettle" for la in raw["scenes"][0]["layers"])
    client.responses.parse.assert_not_called()
    tool = client.responses.create.call_args.kwargs["tools"][0]
    assert tool["strict"] is False
    _check_schema(tool["parameters"])
    item.arguments = '{"partial":'
    assert design()[1] == "built-in"
    assert (
        "REEL_T using built-in procedural_design fallback: ChatGPT returned an incomplete design"
        in caplog.text
    )


def test_a_text_design_still_has_its_fields_spelled_out():
    from content_lab_factory.providers.llm import answer_schema

    schema = answer_schema(ReelDesign, "design_reel")
    assert {"DLayer", "DBackground"} <= set(schema["$defs"])
    _check_schema(schema)


def test_dear_models_hand_the_design_to_haiku(factory):
    """Sonnet and Opus cost more than a whole reel's limit for one text design. A storyboard is
    short enough for Sonnet, whichever model is chosen, and never goes to Opus."""
    client = Mock()
    client.beta.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name=ANSWER_TOOL, input=_plan())],
        usage=SimpleNamespace(input_tokens=5000, output_tokens=3000),
        model="claude-haiku-5-5",
        stop_reason="tool_use",
    )
    for model, kind, used in (
        ("claude-sonnet-5-5", "text", "claude-haiku-5-5"),
        ("claude-opus-5-5", "text", "claude-haiku-5-5"),
        ("claude-opus-5-5", "animation", "claude-sonnet-5-5"),
        ("claude-haiku-5-5", "animation", "claude-sonnet-5-5"),
    ):
        answer = _plan() if kind == "animation" else _design()
        client.beta.messages.create.return_value.content[0].input = answer
        reel = f"REEL_{model}_{kind}"
        writer = ClaudeWriter(spend=factory.spend, model=model, enabled=True, client=client)
        _, source, seed = art.design_reel(
            writer=writer,
            script={},
            scenes=SCENES,
            kind=kind,
            reel_id=reel,
            recent_looks=[],
            page=None,
            budget=factory.spend.reel_left_gbp(reel),
        )
        assert source == "claude" and "fallback" not in seed
        assert client.beta.messages.create.call_args.kwargs["model"] == used


def test_an_unusable_design_is_asked_for_again(factory):
    bad = SimpleNamespace(content=[], usage=None, model="claude-haiku-5-5", stop_reason="end_turn")
    good = SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name=ANSWER_TOOL, input=_plan())],
        usage=None,
        model="claude-haiku-5-5",
        stop_reason="tool_use",
    )
    client = Mock()
    client.beta.messages.create.side_effect = [bad, good, bad, bad]
    writer = ClaudeWriter(
        spend=factory.spend, model="claude-haiku-5-5", enabled=True, client=client
    )

    def design():
        return art.design_reel(
            writer=writer,
            script={},
            scenes=SCENES,
            kind="animation",
            reel_id="REEL_T",
            recent_looks=[],
            page=None,
        )

    assert design()[1] == "claude"
    _, source, seed = design()
    assert source == "built-in" and seed["fallback"] == "Claude returned no usable answer"
