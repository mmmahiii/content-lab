"""Real video in reels: clips from the bank or stock, moving stills, sound on the motion."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from content_lab_factory.reels import clips as clips_mod
from content_lab_factory.reels.clips import ClipChoice, ClipSource, search_words
from content_lab_factory.reels.cooking import COOKING_LIBRARY
from content_lab_factory.render.captions import CaptionTrack
from content_lab_factory.render.edit import Cut, render_reel
from content_lab_factory.render.motion import (
    StillMotion,
    effects_for,
    first_frame,
    motion_energy,
    peaks,
)


def _clip(path: Path, seconds: float = 3.0) -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=s=720x1280:r=30:d={seconds}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    return path


def test_clip_cuts_and_moving_stills_render(tmp_path):
    clip = _clip(tmp_path / "c.mp4")
    frame = first_frame(clip)
    assert frame.size[1] > frame.size[0]
    still = Image.new("RGB", (1100, 1960), (120, 80, 50))
    out = render_reel(
        [
            Cut(frame, 1.0, camera="push_slow", video=clip, video_start=2.5),  # loops past the end
            Cut(still, 1.0, transition="whip", motion=("steam", "shimmer")),
        ],
        CaptionTrack([]),
        tmp_path / "r.mp4",
    )
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert abs(float(probe.stdout) - 2.0) < 0.1


def test_steam_only_on_hot_food():
    assert effects_for(["sizzle"]) == ["steam", "shimmer"]
    assert effects_for(["clink"]) == ["steam"]
    assert effects_for(["chop"]) == [] and effects_for([]) == []
    base = Image.new("RGB", (1080, 1920), (60, 40, 30))
    moved = StillMotion(["steam"], seed="x").apply(base.copy(), 0.5)
    assert np.asarray(moved).mean() > np.asarray(base).mean()  # wisps drawn


def test_motion_peaks_find_the_moments():
    e = [0.1] * 90
    for i in (15, 45, 75):
        e[i] = 5.0
    assert peaks(e) == [0.5, 1.5, 2.5]
    assert peaks([0.0, 0.0]) == []


def test_motion_energy_of_a_real_clip(tmp_path):
    energy = motion_energy(_clip(tmp_path / "m.mp4"), duration=1.0)
    assert len(energy) == 30 and max(energy) > 0


def test_search_words_make_a_short_query():
    assert search_words("jollof rice", "hands stirring the jollof rice in a pot") == (
        "jollof rice hands stirring pot"
    )


def test_stock_search_parses_pexels_and_files_the_clip(factory, tmp_path, monkeypatch):
    raw = _clip(tmp_path / "stock.mp4")
    payload = {
        "videos": [
            {
                "id": 7,
                "url": "https://www.pexels.com/video/7/",
                "image": "",
                "duration": 9,
                "user": {"name": "Ana", "url": "https://www.pexels.com/@ana"},
                "video_files": [
                    {"file_type": "video/mp4", "height": 1920, "link": "https://x/hd.mp4"},
                    {"file_type": "video/mp4", "height": 640, "link": "https://x/small.mp4"},
                ],
            }
        ]
    }

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        url = req.full_url
        assert url.startswith(("https://api.pexels.com/", "https://x/hd.mp4"))
        return Resp(json.dumps(payload).encode() if "api.pexels" in url else raw.read_bytes())

    monkeypatch.setattr(clips_mod.urllib.request, "urlopen", fake_urlopen)
    src = factory.line._clips()
    assert src.from_stock(query="x", description="d", tags={}, page_id=None, reel_id="r") is None
    src.env = {"PEXELS_API_KEY": "k" * 30}
    choice = src.from_stock(
        query="garlic chopping",
        description="hands chopping garlic",
        tags={"dish": ["garlic"]},
        page_id=None,
        reel_id="r",
    )
    assert choice is not None and choice.source == "clip"
    asset = factory.bank.require(choice.asset_id)
    assert asset["kind"] == "clip" and asset["rights"]["source"] == "Pexels"
    assert asset["rights"]["credit"] == "Ana" and asset["tags"]["dish"] == ["garlic"]


def test_ai_video_is_off_by_default(factory, tmp_path):
    src = factory.line._clips()
    assert src.ai_video_on is False
    pic = tmp_path / "p.jpg"
    Image.new("RGB", (8, 8)).save(pic)
    assert src.from_still(picture=pic, prompt="x", tags={}, page_id=None, reel_id="r") is None


def test_cooking_reel_uses_video_and_says_so(factory, tmp_path, monkeypatch):
    clip = _clip(tmp_path / "cook.mp4", 4.0)

    def fake_stock(self, *, query, description, tags, page_id, reel_id):
        asset = self.bank.create(
            kind="clip",
            title=f"Stock: {query}",
            file=clip,
            tags=tags,
            rights={"source": "Pexels", "licence": "free"},
            attrs={"duration": 4.0},
        )
        return ClipChoice(
            self.bank.file_path(asset["id"]),
            asset["id"],
            "clip",
            {"decision": "create", "reason": "stock"},
        )

    monkeypatch.setattr(ClipSource, "from_stock", fake_stock)
    spec = dict(COOKING_LIBRARY)["3-ingredient dinner"].model_copy(deep=True)
    t = factory.templates.create(name="Test cooking video", spec=spec)
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    recipe = reel["recipe"]
    assert {b["visual_source"] for b in recipe["beats"]} == {"clip"}
    assert recipe["visual_sources"]["clip"] == len(recipe["beats"])
    assert any("clip_start" in c for b in recipe["beats"] for c in b["cuts"])
    assert recipe["sound"]["mode"] == "no music: real sounds only"


def test_drawn_templates_get_free_animation():
    from types import SimpleNamespace

    from PIL import Image

    from content_lab_factory.render.motion import (
        StillMotion,
        animation_effects,
        is_animated,
    )
    from content_lab_factory.render.text import HEIGHT, WIDTH

    assert is_animated(SimpleNamespace(niche="visionary", reel_type="x", visual_style=""))
    assert is_animated(SimpleNamespace(niche="", reel_type="Animated explainer", visual_style=""))
    assert not is_animated(SimpleNamespace(niche="cooking", reel_type="3-ingredient dinner"))
    fx = animation_effects("a")
    assert fx[:2] == ["parallax", "breathe"] and fx[2] in ("sweep", "sparkle")
    img = Image.linear_gradient("L").convert("RGB").resize((WIDTH, HEIGHT))
    life = StillMotion(["parallax", "breathe", "sweep", "sparkle"], seed="s")
    a = life.apply(img.copy(), 0.4)
    b = life.apply(img.copy(), 1.9)
    assert a.size == (WIDTH, HEIGHT)
    assert a.tobytes() != b.tobytes()  # it moves


def test_picture_spend_keeps_the_token_breakdown():
    from types import SimpleNamespace

    from content_lab_factory.providers.images import _usage

    usage = SimpleNamespace(
        total_input_tokens=300,
        total_thought_tokens=0,
        total_output_tokens=1730,
        total_tokens=2030,
        output_tokens_by_modality=[
            SimpleNamespace(modality=SimpleNamespace(value="IMAGE"), tokens=1290),
            SimpleNamespace(modality="text", tokens=440),
        ],
    )
    got = _usage(SimpleNamespace(usage=usage))
    assert got["output_tokens"] == 1730 and got["tokens"] == 2030
    assert got["output_image_tokens"] == 1290 and got["output_text_tokens"] == 440
    assert _usage(SimpleNamespace()) == {"input_tokens": 0, "thought_tokens": 0}


def test_pixabay_stock_when_pexels_has_no_key(factory, tmp_path, monkeypatch):
    raw = _clip(tmp_path / "stock.mp4")
    payload = {
        "hits": [
            {  # wide: comes second
                "id": 1,
                "pageURL": "https://pixabay.com/videos/wide-1/",
                "duration": 12,
                "user": "wideguy",
                "user_id": 5,
                "videos": {
                    "medium": {
                        "url": "https://x/wide.mp4",
                        "width": 1280,
                        "height": 720,
                        "thumbnail": "",
                    },
                },
            },
            {  # upright: first choice
                "id": 2,
                "pageURL": "https://pixabay.com/videos/tall-2/",
                "duration": 8,
                "user": "Bea",
                "user_id": 9,
                "videos": {
                    "large": {"url": "", "width": 0, "height": 0, "size": 0},
                    "medium": {
                        "url": "https://x/tall.mp4",
                        "width": 720,
                        "height": 1280,
                        "thumbnail": "",
                    },
                    "tiny": {"url": "https://x/tiny.mp4", "width": 360, "height": 640},
                },
            },
        ]
    }
    calls = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=0):
        url = req.full_url
        calls.append(url)
        assert url.startswith(("https://pixabay.com/api/videos/", "https://x/tall.mp4"))
        return Resp(json.dumps(payload).encode() if "pixabay.com/api" in url else raw.read_bytes())

    monkeypatch.setattr(clips_mod.urllib.request, "urlopen", fake_urlopen)
    src = factory.line._clips()
    src.env = {"PIXABAY_API_KEY": "p" * 30}
    assert src.stock_sources() == ["pixabay"]
    choice = src.from_stock(
        query="garlic chopping", description="d", tags={}, page_id=None, reel_id="r"
    )
    assert choice is not None
    asset = factory.bank.require(choice.asset_id)
    assert asset["rights"]["source"] == "Pixabay" and asset["rights"]["credit"] == "Bea"
    assert "no attribution" in asset["rights"]["licence"]
    # The same search inside 24 hours is answered from memory (Pixabay's caching rule).
    searches = sum("pixabay.com/api" in c for c in calls)
    src.from_stock(query="garlic chopping", description="d", tags={}, page_id=None, reel_id="r2")
    assert sum("pixabay.com/api" in c for c in calls) == searches


def test_busy_veo_retries_then_keeps_still(factory, image_file, monkeypatch):
    from unittest.mock import Mock

    from google import genai

    src = factory.line._clips()
    factory.db.set_setting("ai_video_on", True)
    factory.spend.set_reel_cap(1.0)
    monkeypatch.setattr(src, "env", {"GEMINI_API_KEY": "unused"})
    client = Mock()
    error = RuntimeError("busy")
    error.code = 503
    client.models.generate_videos.side_effect = error
    monkeypatch.setattr(genai, "Client", lambda **kw: client)
    monkeypatch.setattr(clips_mod.time, "sleep", lambda seconds: None)
    assert (
        src.from_still(picture=image_file(), prompt="x", tags={}, page_id=None, reel_id="r") is None
    )
    assert client.models.generate_videos.call_count == 4
    assert factory.spend.reserved_gbp() == 0


def test_real_stock_caches_files_and_filters_repeats_and_rights(factory, tmp_path, monkeypatch):
    raw = _clip(tmp_path / "stock.mp4")
    src = factory.line._clips()
    src.env = {"PIXABAY_API_KEY": "fake", "PEXELS_API_KEY": "fake"}
    assert src.stock_sources() == ["pixabay", "pexels"]
    downloads = []

    def video(source, number, tags):
        return dict(
            id=number,
            source=source,
            source_name=source.capitalize(),
            url="",
            image="",
            file=f"https://example.com/{source}/{number}",
            duration=3,
            user="",
            user_url="",
            tags=tags,
        )

    def search(source, query):
        if source == "pixabay":
            return [
                video(source, 3, "forest"),
                video(source, 1, "chop"),
                video(source, 2, "garlic knife"),
            ]
        return [video(source, 2, "garlic")]

    def download(req, timeout):
        downloads.append(req.full_url)
        return io.BytesIO(raw.read_bytes())

    monkeypatch.setattr(src, "_search", search)
    monkeypatch.setattr(clips_mod.urllib.request, "urlopen", download)

    def choose(q, **kw):
        return src.from_stock(
            query=q, description="chop garlic with knife", tags={}, page_id=None, reel_id="r", **kw
        )

    first = choose("garlic chopping", seconds=2.5)
    assert downloads == ["https://example.com/pixabay/2"]
    assert choose("garlic", seconds=1).asset_id == first.asset_id
    assert len(downloads) == 1
    assert choose("garlic", seconds=4) is None
    assert choose("garlic", chosen=[first.asset_id]).asset_id != first.asset_id
    factory.bank.record_usage(
        asset_id=first.asset_id, reel_id="earlier", page_id=None, role="clip", decision="create"
    )
    second = choose("garlic")
    assert second.asset_id != first.asset_id
    assert downloads[-1].endswith("/pixabay/1")
    factory.bank.update(second.asset_id, rights={"licence": "credit required"})
    backup = choose("garlic")
    assert factory.bank.require(backup.asset_id)["rights"]["source"] == "Pexels"
    assert len(downloads) == 3


def test_real_kind_searches_even_shared_beats_and_cuts_to_length(factory, tmp_path, monkeypatch):
    from content_lab_factory.reels import line
    from content_lab_factory.reels.spec import SOFT_LUXURY_POV

    clip = _clip(tmp_path / "real.mp4")
    monkeypatch.setitem(factory.config.env, "PIXABAY_API_KEY", "fake")
    searches = []

    def stock(self, **kw):
        searches.append(kw)
        a = self.bank.create(kind="clip", title=kw["query"], file=clip)
        return ClipChoice(clip, a["id"], "clip")

    def render(cuts, track, video, **kw):
        assert all(c.video == clip for c in cuts)
        render_reel(cuts, track, video, **kw)

    monkeypatch.setattr(ClipSource, "from_stock", stock)
    monkeypatch.setattr(line, "render_reel", render)
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    spec = SOFT_LUXURY_POV.model_copy(deep=True)
    spec.min_seconds, spec.max_seconds = 3, 5
    spec.sound.mode = "none"
    for beat in spec.beats:
        beat.seconds = 1.2
    spec.beats[1].shot.picture = "previous"
    t = factory.templates.create(name="real", spec=spec)
    [rid] = factory.line.queue(template_id=t["id"], brief={"kind": "real"}, run=False)
    reel = factory.line.make(rid)
    assert reel["status"] == "ready", reel["error"]
    assert len(searches) == len(spec.beats)
    for i, (q, beat) in enumerate(zip(searches, reel["recipe"]["beats"], strict=True)):
        assert len(q["chosen"]) == i and q["query"]
        cuts = beat["cuts"]
        assert all(c["text"] in q["description"] for c in cuts)
        assert abs(sum(c["seconds"] for c in cuts) - q["seconds"]) < 0.01
        assert cuts[0]["clip_start"] == 0
