from __future__ import annotations

from content_lab_factory.reels import design as art


def _scenes() -> list[dict]:
    return [
        {"beat": 0, "seconds": 3.0, "lines": ["the blueberries in avengers"], "media": 0},
        {"beat": 1, "seconds": 3.5, "lines": ["were never in the script"], "media": 1},
    ]


def test_creative_seed_varies_and_avoids_recent_looks() -> None:
    seeds = {tuple(art.creative_seed(f"REEL_{i:04d}").values()) for i in range(30)}
    assert len(seeds) > 20
    first = art.creative_seed("REEL_0001")
    movement = first["movement"].split(":")[0].lower()
    again = art.creative_seed("REEL_0001", recent=[movement])
    assert again["movement"].split(":")[0].lower() != movement


def test_procedural_designs_render_after_policing() -> None:
    for i in range(12):
        reel = f"REEL_{i:04d}"
        raw = art.procedural_design(
            _scenes(), kind="text", seed=art.creative_seed(reel), reel_id=reel
        )
        design, _ = art.police_design(raw, _scenes(), media_count=2)
        assert len(design["scenes"]) == 2
        props = art.to_props(design, media=[{"src": "a.mp4"}, {"src": "b.mp4"}])
        assert props["durationInFrames"] == round(3.0 * 30) + round(3.5 * 30)


def test_police_puts_missing_script_back_and_shows_hook_at_once() -> None:
    raw = {
        "direction": {"name": "x", "palette": ["#000000", "#ffffff", "#ff0000"]},
        "scenes": [
            {
                "beat": 0,
                "background": {"kind": "solid"},
                "layers": [{"kind": "text", "text": "the blueberries in avengers", "delay": 1.5}],
            },
            {"beat": 1, "background": {"kind": "solid"}, "layers": []},
        ],
    }
    design, notes = art.police_design(raw, _scenes(), media_count=0)
    first = [layer for layer in design["scenes"][0]["layers"] if layer["kind"] == "text"]
    assert first[0]["delay"] == 0
    words = " ".join(layer.get("text", "") for layer in design["scenes"][1]["layers"])
    assert "never in the script" in words
    assert notes


def test_police_clamps_text_into_safe_area_and_unknown_fonts() -> None:
    raw = {
        "scenes": [
            {
                "beat": 0,
                "layers": [
                    {
                        "kind": "text",
                        "text": "the blueberries in avengers",
                        "x": -300,
                        "y": 1900,
                        "w": 3000,
                        "font": "comic-sans",
                        "color": "red; x",
                    }
                ],
            }
        ]
    }
    design, _ = art.police_design(raw, _scenes()[:1], media_count=0)
    text = design["scenes"][0]["layers"][0]
    assert text["x"] >= art.SAFE["left"]
    assert text["x"] + text["w"] <= art.SAFE["right"]
    assert text["y"] <= art.SAFE["bottom"]
    assert text["font"] == "inter"
    assert text["color"].startswith("#")


def test_text_never_runs_into_the_block_below() -> None:
    raw = {
        "scenes": [
            {
                "beat": 0,
                "layers": [
                    {
                        "kind": "text",
                        "text": "the blueberries in avengers",
                        "x": 90,
                        "y": 340,
                        "w": 840,
                        "size": 132,
                    },
                    {
                        "kind": "text",
                        "text": "were never in the script",
                        "x": 160,
                        "y": 700,
                        "w": 700,
                    },
                ],
            }
        ]
    }
    design, _ = art.police_design(raw, _scenes()[:1], media_count=0)
    top = design["scenes"][0]["layers"][0]
    assert top["y"] + top["max_h"] <= 700


def test_svg_is_sanitised() -> None:
    bad = (
        "<svg><script>alert(1)</script><a href='http://x'><circle r='3'/></a>"
        "<image href='http://evil/x.png'/><rect onclick='x()' width='3' height='3'/></svg>"
    )
    clean = art.sanitize_svg(bad) or ""
    assert "script" not in clean
    assert "http" not in clean
    assert "onclick" not in clean
    assert "viewBox" in clean
    assert art.sanitize_svg("not svg") is None


def test_design_document_accepts_free_form_layers() -> None:
    doc = art.ReelDesign.model_validate(
        {
            "direction": {"name": "chat", "palette": ["#000000", "#ffffff", "#25d366"]},
            "scenes": [
                {
                    "beat": 0,
                    "background": {"kind": "world", "world": "city"},
                    "layers": [
                        {
                            "kind": "chat",
                            "skin": "whatsapp",
                            "messages": [{"from": "them", "text": "hi"}],
                        },
                        {"kind": "counter", "from_number": 0, "to_number": 5343},
                    ],
                }
            ],
        }
    )
    dumped = doc.model_dump(by_alias=True, exclude_none=True)
    assert dumped["scenes"][0]["layers"][1]["to_number"] == 5343


def test_installed_browser_avoids_download(monkeypatch):
    from content_lab_factory.render import designed

    monkeypatch.delenv("REMOTION_BROWSER_EXECUTABLE", raising=False)
    monkeypatch.setattr(designed.shutil, "which", {"chromium": "/usr/bin/chromium"}.get)
    assert designed.browser_binary() == "/usr/bin/chromium"
    monkeypatch.setenv("REMOTION_BROWSER_EXECUTABLE", "/custom/chrome")
    assert designed.browser_binary() == "/custom/chrome"


def test_designed_render_failure_requires_review(factory, monkeypatch):
    from content_lab_factory.reels.spec import SOFT_LUXURY_POV
    from content_lab_factory.render import designed

    spec = SOFT_LUXURY_POV.model_copy(deep=True)
    for beat in spec.beats:
        beat.seconds = 1.2
    spec.min_seconds, spec.max_seconds = 3, 5
    template = factory.templates.create(name="Fast POV", spec=spec)

    monkeypatch.delenv("CONTENT_LAB_DESIGNED")
    monkeypatch.setattr(designed, "available", lambda: True)

    def broken(*args, **kwargs):
        raise designed.DesignedRenderError("chrome went away")

    monkeypatch.setattr(designed, "render_designed", broken)
    monkeypatch.setattr("content_lab_factory.reels.line.render_designed", broken, raising=False)
    [reel_id] = factory.line.queue(template_id=template["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "needs_look", reel["error"]
    assert "classic layout" in reel["error"]
    record = reel["recipe"]["design"]
    assert record["rendered"] is False
    assert record["designer"] == "built-in"


def _one_scene(lines, layers):
    spec = [{"beat": 0, "seconds": 4.0, "lines": lines, "media": 0}]
    raw = {"scenes": [{"beat": 0, "background": {"kind": "solid"}, "layers": layers}]}
    return art.police_design(raw, spec, media_count=0)


def test_dropped_word_is_caught_and_restored_lines_do_not_stack() -> None:
    design, notes = _one_scene(
        ["you should never share your password", "not even with your mum"],
        [{"kind": "text", "text": "you should share your password", "y": 300}],
    )
    texts = [la for la in design["scenes"][0]["layers"] if la["kind"] == "text"]
    restored = [
        la
        for la in texts
        if la["text"] in ("you should never share your password", "not even with your mum")
    ]
    assert len(restored) == 2
    a, b = sorted(restored, key=lambda la: la["y"])
    assert a["y"] + a["max_h"] <= b["y"]
    assert len(notes) == 2


def test_every_part_of_a_split_hook_shows_on_frame_one() -> None:
    design, _ = _one_scene(
        ["the blueberries in avengers"],
        [
            {"kind": "text", "text": "the blueberries", "y": 300, "delay": 0.4},
            {"kind": "text", "text": "in avengers", "y": 600, "delay": 1.5},
        ],
    )
    assert all(la["delay"] == 0 for la in design["scenes"][0]["layers"])


def test_hook_in_a_chat_shows_on_frame_one() -> None:
    design, _ = _one_scene(
        ["why is everyone angry about robin"],
        [
            {
                "kind": "chat",
                "skin": "whatsapp",
                "y": 400,
                "messages": [
                    {"from": "them", "text": "why is everyone angry about robin", "at": 1.2}
                ],
            }
        ],
    )
    chat = design["scenes"][0]["layers"][0]
    assert chat["messages"][0]["at"] <= 0


def test_character_layers_are_policed() -> None:
    design, _ = _one_scene(
        ["me explaining my side project"],
        [
            {"kind": "text", "text": "me explaining my side project", "y": 300},
            {
                "kind": "character",
                "x": 300,
                "y": 1900,
                "hair": "a very tall one",
                "skin": "javascript:x",
                "actions": [
                    {"at": 0, "action": "wave", "expression": "happy"},
                    {"at": 99, "action": "moonwalk"},
                ],
            },
        ],
    )
    char = next(la for la in design["scenes"][0]["layers"] if la["kind"] == "character")
    assert char["hair"] == "short" and char["skin"].startswith("#")
    assert char["actions"] == [{"at": 0.0, "action": "wave", "expression": "happy"}]
    assert char["y"] <= art.H - 300
    doc = art.ReelDesign.model_validate(
        {
            "direction": {"name": "x", "palette": ["#000000", "#ffffff", "#ff0000"]},
            "scenes": [
                {
                    "beat": 0,
                    "background": {"kind": "solid"},
                    "layers": [{"kind": "character", "actions": [{"at": 0, "action": "talk"}]}],
                }
            ],
        }
    )
    assert doc.scenes[0].layers[0].actions[0].action == "talk"


def test_light_room_gets_dark_list_text_and_missing_scene_keeps_the_look() -> None:
    scenes = [
        {"beat": 0, "seconds": 3.0, "lines": ["boil them for 10 minutes"], "media": 0},
        {"beat": 1, "seconds": 3.0, "lines": ["then shake them in the pan"], "media": 0},
    ]
    raw = {
        "direction": {"name": "x", "palette": ["#6d4c41", "#fff3e0", "#e8590c", "#ffffff"]},
        "scenes": [
            {
                "beat": 0,
                "background": {
                    "kind": "world",
                    "world": "kitchen",
                    "colors": ["#6d4c41", "#fff3e0"],
                },
                "layers": [
                    {"kind": "list", "items": ["boil them for 10 minutes"], "color": "#ffffff"},
                    {"kind": "character", "x": 500, "y": 880},
                ],
            }
        ],
    }
    design, notes = art.police_design(raw, scenes, media_count=0)
    listed = next(la for la in design["scenes"][0]["layers"] if la["kind"] == "list")
    assert listed["color"] != "#ffffff"
    second = design["scenes"][1]
    assert second["background"].get("world") == "kitchen"
    assert any(la["kind"] == "character" for la in second["layers"])
    caption = next(la for la in second["layers"] if la["kind"] == "text")
    assert caption["y"] < 800
    assert any("previous scene" in n for n in notes)


def test_grid_collage_background_is_policed() -> None:
    scenes = [{"beat": 0, "seconds": 3.0, "lines": ["three meals one tray"], "media": 0}]
    raw = {
        "scenes": [
            {
                "beat": 0,
                "background": {"kind": "grid", "tiles": [0, 1, 9, "x"], "gutter": 500},
                "camera": "punch",
                "layers": [{"kind": "text", "text": "three meals one tray"}],
            }
        ]
    }
    design, _ = art.police_design(raw, scenes, media_count=3)
    bg = design["scenes"][0]["background"]
    assert bg["kind"] == "grid" and bg["tiles"] == [0, 1, 2]
    assert bg["gutter"] <= 60
    assert design["scenes"][0]["camera"] == "punch"
    from content_lab_factory.render.designed import scenes_using_media

    assert scenes_using_media(design) == {0, 1, 2}


def test_wordwall_counts_as_script_and_shows_hook() -> None:
    design, notes = _one_scene(
        ["nobody is coming to save you"],
        [{"kind": "wordwall", "text": "nobody is coming to save you", "y": 100, "delay": 1.0}],
    )
    wall = design["scenes"][0]["layers"][0]
    assert wall["kind"] == "wordwall" and wall["delay"] == 0
    assert wall["y"] >= art.SAFE["top"]
    assert not notes


def test_same_character_does_not_re_enter_on_the_next_scene() -> None:
    scenes = [
        {"beat": 0, "seconds": 2.0, "lines": ["hi mum"], "media": 0},
        {"beat": 1, "seconds": 2.0, "lines": ["so a calendar"], "media": 0},
    ]
    person = {"kind": "character", "hair": "bob", "top_color": "#4dabf7", "skin": "#f1c27d"}
    raw = {
        "scenes": [
            {
                "beat": 0,
                "background": {"kind": "solid"},
                "layers": [{"kind": "text", "text": "hi mum"}, dict(person)],
            },
            {
                "beat": 1,
                "background": {"kind": "solid"},
                "layers": [
                    {"kind": "text", "text": "so a calendar"},
                    dict(person, effect="rise", delay=0.5),
                ],
            },
        ]
    }
    design, _ = art.police_design(raw, scenes, media_count=0)
    again = next(la for la in design["scenes"][1]["layers"] if la["kind"] == "character")
    assert again["effect"] == "none" and again["delay"] == 0


def test_plain_captions_over_footage_get_a_scrim() -> None:
    scenes = [{"beat": 0, "seconds": 2.0, "lines": ["six sausages one tin"], "media": 0}]
    raw = {
        "scenes": [
            {
                "beat": 0,
                "background": {"kind": "media", "media": 0},
                "layers": [{"kind": "text", "text": "six sausages one tin", "y": 1150}],
            }
        ]
    }
    design, _ = art.police_design(raw, scenes, media_count=1)
    assert design["scenes"][0]["background"]["scrim"] == "bottom"


def test_text_never_matches_a_drawn_worlds_big_shapes() -> None:
    from content_lab_factory.reels import design as d

    city = {
        "kind": "world",
        "world": "city",
        "colors": ["#0b0b0f", "#1c1f2a", "#ffd43b", "#ffd43b"],
    }
    palette = ["#0b0b0f", "#ffd43b", "#f8f9fa"]
    layers = [
        {"kind": "wordwall", "colors": ["#ffd43b"]},
        {"kind": "text", "color": "#ffd43b", "size": 90, "plate": "none"},
    ]
    d._contrast(layers, city, palette)
    assert layers[0]["colors"] == ["#f8f9fa"] and layers[0]["shadow"] == "#000000"
    assert layers[1]["color"] == "#f8f9fa" and layers[1]["stroke"] == "#000000"
    # thin line worlds leave the colour alone
    tunnel = {**city, "world": "tunnel"}
    lines = [{"kind": "wordwall", "colors": ["#ffd43b"]}]
    d._contrast(lines, tunnel, palette)
    assert lines[0]["colors"] == ["#ffd43b"]


def test_charts_only_plot_numbers_the_script_gives() -> None:
    from content_lab_factory.reels import design as d

    said = d._script_numbers("Endgame made 2.8 billion, Titanic 2,264 million")
    assert d._number_said(2800, said) and d._number_said(2264, said)
    assert not d._number_said(1500, said)
    card = d._police_layer(
        {
            "kind": "card",
            "skin": "poll",
            "title": "which suit?",
            "lines": ["89", "2022"],
            "values": [61, 39],
        },
        5,
        ["#111111", "#ffd43b", "#ffffff"],
        0,
    )
    assert card and card["skin"] == "poll" and card["values"] == [61, 39]
    assert (
        d._police_layer({"kind": "chart", "items": ["a"], "values": [1]}, 5, ["#111111"], 0) is None
    )


def test_stickers_sit_under_the_words() -> None:
    from content_lab_factory.reels import design as d

    assert d._sticker_for("then someone pays for it") == "coin"
    assert d._sticker_for("plain words") is None
    sticker = d._police_layer(
        {"kind": "sticker", "sticker": "fire", "x": 2000, "size": 300}, 4, ["#000"], 0
    )
    assert sticker and sticker["x"] == 1080 - 150
    assert d._police_layer({"kind": "sticker", "sticker": "dragon"}, 4, ["#000"], 0) is None


def test_animals_keep_known_actions_and_stay_in_frame() -> None:
    from content_lab_factory.reels import design as d

    pet = d._police_layer(
        {
            "kind": "animal",
            "species": "dog",
            "x": 2000,
            "y": 1500,
            "w": 400,
            "actions": [
                {"at": 0, "action": "wag"},
                {"at": 1, "action": "moonwalk"},
                {"at": 2, "action": "gribble"},
            ],
        },
        3,
        ["#000"],
        0,
    )
    assert pet and pet["species"] == "dog" and pet["x"] + pet["w"] / 2 <= 1080
    # What only people have a drawing for becomes the nearest thing a dog does.
    assert [a["action"] for a in pet["actions"]] == ["wag", "dance"]


def test_narrated_facts_may_be_shown_and_close_ups_need_a_figure() -> None:
    scenes = [
        {
            "beat": 0,
            "seconds": 5.0,
            "lines": ["the crown went back"],
            "media": 0,
            "said": "Avatar climbed to 2.92 billion in March 2021, past Endgame's 2.79, and took the crown back.",
        },
        {"beat": 1, "seconds": 3.0, "lines": ["so who deserves it"], "media": 0},
    ]
    card = {
        "kind": "card",
        "skin": "headline",
        "title": "avatar climbed to 2.92 billion",
        "lines": ["march 2021 box office"],
    }
    chart = {"kind": "chart", "skin": "bar", "items": ["avatar", "endgame"], "values": [2.92, 2.79]}
    raw = {
        "scenes": [
            {
                "beat": 0,
                "background": {"kind": "solid"},
                "camera": "close-up",
                "layers": [{"kind": "text", "text": "the crown went back"}, card, chart],
            },
            {
                "beat": 1,
                "background": {"kind": "solid"},
                "camera": "reaction-zoom",
                "layers": [{"kind": "text", "text": "so who deserves it"}, {"kind": "character"}],
            },
        ]
    }
    design, _ = art.police_design(raw, scenes, media_count=0)
    kinds = [layer["kind"] for layer in design["scenes"][0]["layers"]]
    assert "card" in kinds and "chart" in kinds
    assert design["scenes"][0]["camera"] == "push"  # nobody to frame
    assert design["scenes"][1]["camera"] == "reaction-zoom"
