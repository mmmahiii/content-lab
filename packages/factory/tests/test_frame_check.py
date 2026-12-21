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


def test_inspect_settled_caption_without_changing_the_movie():
    # Original check at 7.3s caught the outgoing line, 0.1s into the transition.
    track = CaptionTrack([Caption("mash it", 4.8, 7.2), Caption("pile it on", 7.2, 9.6)])
    marks = frame_check._sample_marks(360, 12, track)
    assert marks[3] == 252  # 8.4s, halfway through the toast line
    assert len(set(marks)) == 6 and marks == sorted(marks)
    assert [(c.start, c.end) for c, _, _ in track.items] == [(4.8, 7.2), (7.2, 9.6)]
    assert frame_check._sample_marks(6, 0.2, track) == list(range(6))


def test_vision_budget_and_readability(tmp_path, monkeypatch):
    writer = Mock(spec=["enabled", "estimate_gbp", "structured"], enabled=True)
    writer.estimate_gbp.return_value = 0.005
    writer.structured.return_value = frame_check.Inspection(
        subject_shown=True, defects=[frame_check.Defect(frame=3, issue="busy")]
    )
    monkeypatch.setattr(frame_check, "_frames", lambda *_: [tmp_path] * 6)
    monkeypatch.setattr(frame_check, "_pictures", lambda *_: ([], []))
    args = (
        tmp_path,
        tmp_path,
        6,
        CaptionTrack([]),
        SimpleNamespace(beats=[], subject="toast", subject_visuals=["toast"]),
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


def test_reel_0019_samples_encoded_frames_not_planned_length(tmp_path):
    import subprocess

    from content_lab_factory.media import probe_av

    # Like a designed export, the MP4 has H.264 video and a longer AAC stream.
    video = tmp_path / "designed reel.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=360x640:r=30:d=2.7",
            "-f",
            "lavfi",
            # FFmpeg 4.2 on Windows has no duration option on anullsrc.
            "-t",
            "3",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(video),
        ],
        check=True,
    )
    info = probe_av(video)
    assert info["video_frames"] == 81 and info["duration"] == 3
    work = tmp_path / "frames"
    args = (
        video,
        work,
        info["video_duration"],
        CaptionTrack([]),
        SimpleNamespace(beats=[], subject="toast", subject_visuals=["toast"]),
        [],
        SimpleNamespace(enabled=False),
        "REEL_0019",
        "ffmpeg",
    )
    findings, report = frame_check.inspect(*args, video_frames=info["video_frames"])
    assert not [f for f in findings if f.severity == "blocker"]
    assert report["frames"] == 6 and len(report["signature"]) == 6 * 8 * 12 * 3
    assert len({path.read_bytes() for path in work.glob("*.jpg")}) == 6
    # Older builds can fail the JPEG sequence but still support timestamp seeks.
    findings, report = frame_check.inspect(*args, video_frames=81, seek=True)
    assert not [f for f in findings if f.severity == "blocker"]
    assert len({path.read_bytes() for path in work.glob("*.png")}) == 6
    # Stale frames must never turn a broken movie into a pass.
    video.write_bytes(b"broken")
    findings, report = frame_check.inspect(*args, video_frames=81)
    assert findings[0].check == "frames" and findings[0].severity == "blocker"
    assert report["decoder_error"]


def test_decoder_retry_keeps_the_movie(factory, monkeypatch):
    render = Mock(side_effect=lambda cuts, track, path, **kw: path.write_bytes(b"movie"))
    monkeypatch.setattr(line, "render_reel", render)
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    monkeypatch.setattr(line.qa, "check_media", lambda *a, **kw: ([], {}))
    checks = Mock(
        side_effect=[([Finding("frames", "blocker", "decoder busy")], {}), ([], {"frames": 6})]
    )
    monkeypatch.setattr(frame_check, "inspect", checks)
    template = factory.templates.create(name="Check again", spec=SOFT_LUXURY_POV)
    [rid] = factory.line.queue(template_id=template["id"], run=False)
    reel = factory.line.make(rid)
    assert reel["status"] == "ready" and reel["qa"]["frames"]["frames"] == 6
    assert checks.call_count == 2
    assert checks.call_args.kwargs["seek"]
    render.assert_called_once()


def test_sound_only_redo_does_not_render_picture_again(factory, monkeypatch, tmp_path):
    render = Mock(side_effect=lambda cuts, track, path, **kw: path.write_bytes(b"original"))
    remux = Mock(side_effect=lambda video, sound, out, *a: out.write_bytes(b"fixed audio"))
    monkeypatch.setattr(line, "render_reel", render)
    monkeypatch.setattr(line, "remux", remux)
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (tmp_path / "mix.wav", {}))
    check = Mock(side_effect=[([Finding("sound", "blocker", "no sound track")], {}), ([], {})])
    monkeypatch.setattr(line.qa, "check_media", check)
    monkeypatch.setattr(frame_check, "inspect", Mock(return_value=([], {})))
    template = factory.templates.create(name="Fix audio", spec=SOFT_LUXURY_POV)
    [rid] = factory.line.queue(template_id=template["id"], run=False)
    reel = factory.line.make(rid)
    assert reel["status"] == "ready" and check.call_count == 2
    assert (
        factory.config.files_dir / reel["package_dir"] / "reel.mp4"
    ).read_bytes() == b"fixed audio"
    render.assert_called_once()
    remux.assert_called_once()


def test_redo_reuses_only_identical_vision_requests(tmp_path, monkeypatch):
    paths = [tmp_path / f"{i}.jpg" for i in range(6)]
    for path in paths:
        path.write_bytes(b"frame")
    local = Mock(return_value=([], []))
    monkeypatch.setattr(frame_check, "_frames", lambda *_: paths)
    monkeypatch.setattr(frame_check, "_pictures", local)
    writer = Mock(spec=["enabled", "estimate_gbp", "structured"], enabled=True)
    writer.estimate_gbp.return_value = 0.001
    writer.structured.return_value = frame_check.Inspection(subject_shown=False, defects=[])
    plan = SimpleNamespace(beats=[], subject="toast", subject_visuals=["toast"])
    args = (tmp_path, tmp_path, 6, CaptionTrack([]), plan, [], writer, "r", "ffmpeg")
    cache = {}
    first, _ = frame_check.inspect(*args, vision_cache=cache)
    again, report = frame_check.inspect(*args, vision_cache=cache, budget=0)
    assert first == again and first[0].check == "subject" and report["vision_reused"]
    assert local.call_count == 2 and writer.structured.call_count == 1
    paths[-1].write_bytes(b"different")
    frame_check.inspect(*args, vision_cache=cache)
    plan.subject = "bread"
    frame_check.inspect(*args, vision_cache=cache)
    assert writer.structured.call_count == 3
