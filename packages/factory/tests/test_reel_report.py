from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from content_lab_factory import server
from content_lab_factory.reels import frame_check, line, report
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.render.captions import CaptionTrack


def test_partial_evidence_and_failed_checks():
    review = {"clear_subject": 2, "scroll_stop": 1, "density": 0, "sendable": 2}
    row = {"plan": {"review": review}, "qa": {"findings": [{"check": "subject"}]}}
    assert report._checks(row) == {
        "Subject clear early": "Failed",
        "Stops the scroll": "Weak",
        "New detail every 2s": "Failed",
        "Worth sharing": "Passed",
        "Point comes across": "Not checked",
        "Facts": "Not checked",
        "Text contrast": "Not checked",
    }
    # The finished drawing's check wins over the script's score, and a failed check says so.
    review["lands"] = 2
    assert report._checks(row)["Point comes across"] == "Passed"
    row["recipe"] = {"design": {"intention_check": {"lands": 0}}}
    assert report._checks(row)["Point comes across"] == "Failed"
    row["recipe"]["design"]["intention_redesign"] = {"lands": None, "why": "cut off"}
    assert report._checks(row)["Point comes across"] == "Not checked"
    row["plan"]["source"] = "built-in"
    row["qa"] = {"frames": {"contrast": "poor", "vision": True}}
    checks = report._checks(row)
    assert checks["Text contrast"] == "Failed" and checks["Stops the scroll"] == "Not checked"
    assert set(report._checks({}).values()) == {"Not checked"}
    rejected = {
        "plan": {"review": {"clear_subject": 0, "density": 0, "problem": "subject not shown"}}
    }
    assert report._checks(rejected)["New detail every 2s"] == "Not checked"
    assert report._checks(rejected)["Subject clear early"] == "Failed"


def test_failed_step_and_retries_include_only_real_charges(factory, monkeypatch):
    db = factory.db
    timer = report.StepTimer(db, "R")
    monkeypatch.setattr(report, "perf_counter", iter([10, 12, 13, 14]).__next__)
    with pytest.raises(ValueError):
        timer.run("Script and review", int, "bad")
    timer.run("Script and review", int, "3")
    for subject, purpose, status in [
        ("R", "plan_reel", "ok"),
        ("R", "review_script", "failed"),
        ("R", "plan_reel", "blocked"),
        ("R", "narration", "ok"),
        ("Q", "plan_reel", "ok"),
    ]:
        db.execute(
            "INSERT INTO spend(at,month,provider,purpose,subject,status,cost_gbp) VALUES ('a','b','test',?,?,?,0.001)",
            (purpose, subject, status),
        )
    result = report.detail(db, {"id": "R"})
    script, voice = result["steps"]
    assert script == {
        "name": "Script and review",
        "seconds": 3,
        "interrupted": True,
        "cost_gbp": 0.002,
    }
    assert voice["seconds"] is None and voice["cost_gbp"] == 0.001


def test_detail_includes_timing_even_when_render_fails(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    monkeypatch.setattr(line, "render_reel", Mock(side_effect=RuntimeError("encoder failed")))
    monkeypatch.setattr(factory.line, "_soundtrack", lambda *a, **kw: (None, {}))
    template = factory.templates.create(name="Report", spec=SOFT_LUXURY_POV)
    [rid] = factory.line.queue(template_id=template["id"], run=False)
    factory.line._run_safely(rid)
    data = server.get_reel(rid)
    assert data["status"] == "failed" and "encoder failed" in data["error"]
    steps = {s["name"]: s for s in data["report"]["steps"]}
    assert steps["Rendering"]["interrupted"] and steps["Script and review"]["seconds"] >= 0
    assert "Video checks" not in steps
    assert all(e["kind"] != "reel_step" for e in data["events"])


def test_contrast_comes_from_existing_vision_call(tmp_path, monkeypatch):
    monkeypatch.setattr(frame_check, "_frames", lambda *_: [tmp_path] * 6)
    monkeypatch.setattr(frame_check, "_pictures", lambda *_: ([], []))
    writer = Mock(spec=["enabled", "estimate_gbp", "structured"], enabled=True)
    writer.estimate_gbp.return_value = 0
    writer.structured.return_value = frame_check.Inspection(
        contrast="clear", subject_shown=True, defects=[]
    )
    plan = SimpleNamespace(beats=[], subject="toast", subject_visuals=["toast"])
    _, frames = frame_check.inspect(
        tmp_path, tmp_path, 6, CaptionTrack([]), plan, [], writer, "R", "ffmpeg"
    )
    assert report._checks({"qa": {"frames": frames}})["Text contrast"] == "Passed"
    writer.structured.assert_called_once()
