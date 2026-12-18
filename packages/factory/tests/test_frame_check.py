from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from content_lab_factory.reels import frame_check, line
from content_lab_factory.reels.planner import Finding
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.render.captions import Caption, CaptionTrack


def test_black_frames_and_recent_look(tmp_path):
    frame = tmp_path / "1.png"
    img = Image.new("RGB", (64, 96))
    img.save(frame)
    issues, _ = frame_check._pictures([frame], [])
    assert issues[0].check == "blank"
    img.paste("orange", (16, 16, 48, 80))
    img.save(frame)
    issues, signature = frame_check._pictures([frame] * 6, [])
    assert not issues
    issues, _ = frame_check._pictures([frame] * 6, [[], signature])
    assert [i.check for i in issues] == ["repeat"]


def test_script_and_layout():
    plan = SimpleNamespace(beats=[SimpleNamespace(cuts=[SimpleNamespace(text="Hello")] * 2)])
    track = CaptionTrack([Caption("Hello", 0, 2), Caption("Bye", 1, 3)])
    track.items[0][1][0].x = -500
    issues = frame_check._layout(track, plan)
    assert {i.check for i in issues} == {"clipped", "overlap", "caption"}


def test_vision_budget_and_readability(tmp_path, monkeypatch):
    writer = Mock(spec=["enabled", "estimate_gbp", "structured"], enabled=True)
    writer.estimate_gbp.return_value = 0.005
    writer.structured.return_value = frame_check.Inspection(
        defects=[frame_check.Defect(frame=3, issue="busy")]
    )
    monkeypatch.setattr(frame_check, "_frames", lambda *_: [tmp_path] * 6)
    monkeypatch.setattr(frame_check, "_pictures", lambda *_: ([], []))
    args = (
        tmp_path,
        tmp_path,
        6,
        CaptionTrack([]),
        SimpleNamespace(beats=[]),
        [],
        writer,
        "r",
        "ffmpeg",
    )
    findings, info = frame_check.inspect(*args)
    assert not info["vision"] and findings[0].severity == "warning"
    writer.structured.assert_not_called()
    writer.estimate_gbp.return_value = frame_check.PASS_LIMIT
    frame_check.inspect(*args, budget=0.001)
    writer.structured.assert_not_called()
    findings, info = frame_check.inspect(*args)
    assert info["vision"] and findings[0].check == "busy"
    assert "Frame 3" in findings[0].message
    assert frame_check.PASS_LIMIT * 2 < 0.01


@pytest.mark.parametrize("outcome", ["fixed", "persistent", "render_error"])
def test_exactly_one_redo(factory, monkeypatch, outcome):
    looks = []

    def render(cuts, track, video, **kwargs):
        looks.append(track.items[0][0].look)
        if len(looks) == 2 and outcome == "render_error":
            raise RuntimeError("encoder failed")
        video.write_bytes(b"test movie")

    monkeypatch.setattr(line, "render_reel", render)
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    monkeypatch.setattr(line.qa, "check_media", lambda *a, **kw: ([], {}))
    bad = ([Finding("busy", "blocker", "Frame 2 is hard to read")], {"vision": True})
    check = Mock(side_effect=[bad, ([], {"vision": True}) if outcome == "fixed" else bad])
    monkeypatch.setattr(frame_check, "inspect", check)
    template = factory.templates.create(name="Check me", spec=SOFT_LUXURY_POV)
    [rid] = factory.line.queue(template_id=template["id"], run=False)
    reel = factory.line.make(rid)
    assert len(looks) == 2 and looks[1] == "boxed"
    assert len(reel["qa"]["frames"]["attempts"]) == 2
    if outcome == "fixed":
        assert reel["status"] == "ready" and not reel["error"]
    else:
        assert reel["status"] == "needs_look" and "Frame 2" in reel["error"]
        assert not reel["qa"]["postable"]
        with pytest.raises(line.ReelError):
            factory.line.set_status(rid, "approved")
        factory.line.set_status(rid, "killed")
        assert factory.line.set_status(rid, "ready")["status"] == "needs_look"
