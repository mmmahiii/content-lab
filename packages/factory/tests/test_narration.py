from __future__ import annotations

import base64
import io
import json
import math
import struct
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from content_lab_factory.providers import voice as voice_provider
from content_lab_factory.reels.line import ReelLine, only_the_pictures_failed
from content_lab_factory.reels.spec import SOFT_LUXURY_POV

FAST = SOFT_LUXURY_POV.model_copy(deep=True)
for beat in FAST.beats:
    beat.seconds = 1.2
FAST.min_seconds, FAST.max_seconds = 3, 5


def _tone(seconds: float, rate: int = 24000) -> bytes:
    frames = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * i / rate)))
        for i in range(int(seconds * rate))
    )
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return out.getvalue()


class FakeClient:
    def __init__(self, seconds: float = 1.0, fail_models: tuple[str, ...] = ()):
        self.calls: list[dict] = []
        self.seconds = seconds
        self.fail_models = fail_models
        self.interactions = self

    def create(self, **kw):
        self.calls.append(kw)
        if kw["model"] in self.fail_models:
            raise RuntimeError("404 model not found")
        pcm = _tone(self.seconds)[44:]  # raw PCM, as the API sends it
        item = SimpleNamespace(
            type="audio", data=base64.b64encode(pcm).decode(), mime_type="audio/L16;rate=24000"
        )
        return SimpleNamespace(
            steps=[SimpleNamespace(content=[item])],
            usage=SimpleNamespace(total_input_tokens=40),
        )


def test_voice_speaks_and_prices():
    client = FakeClient(seconds=2.0)
    spoken = voice_provider.GeminiVoice("k", client=client).speak(
        "hello there", voice="Kore", style="warm"
    )
    assert spoken.seconds == pytest.approx(2.0, abs=0.01)
    assert spoken.wav[:4] == b"RIFF"
    call = client.calls[0]
    assert call["generation_config"] == {"speech_config": [{"voice": "Kore"}]}
    assert call["input"][0]["type"] == "user_input"
    assert call["input"][0]["content"][0]["annotations"][0]["style"] == "warm"
    # 2s of audio = 50 output tokens: pennies, far under the per-reel limit
    assert 0 < spoken.cost_usd < 0.01


def test_a_dropped_connection_is_tried_again(monkeypatch):
    """REEL_0039 lost its whole voice because one line's connection dropped once."""

    monkeypatch.setattr(voice_provider.time, "sleep", lambda _s: None)
    client = FakeClient()
    answer, drops = client.create, [1, 2]

    def flaky(**kw):
        if drops:
            drops.pop()
            raise RuntimeError("Server disconnected without sending a response.")
        return answer(**kw)

    client.create = flaky
    assert voice_provider.GeminiVoice("k", client=client).speak("hello there").seconds > 0
    drops[:] = [1, 2, 3]
    with pytest.raises(voice_provider.VoiceError):
        voice_provider.GeminiVoice("k", client=client).speak("hello there")


def test_voice_skips_a_model_it_cannot_use():
    first, second = voice_provider.MODELS[:2]
    client = FakeClient(fail_models=(first,))
    speaker = voice_provider.GeminiVoice("k", client=client)
    assert speaker.speak("hi").model == second
    assert first not in speaker.models


def test_mouth_follows_the_voice(tmp_path):
    path = tmp_path / "v.wav"
    path.write_bytes(_tone(1.0))
    env = voice_provider.mouth_envelope(path, seconds=2.0)
    assert len(env) == 60
    assert env[0] == 0.0  # before the line starts
    assert max(env[10:30]) > 0.5  # talking
    assert max(env[45:]) < 0.1  # finished


def test_only_whoever_is_talking_moves_their_lips(tmp_path):
    path = tmp_path / "v.wav"
    path.write_bytes(_tone(1.0))
    asleep = {"kind": "character", "actions": [{"at": 0, "action": "sleep"}]}
    teller = {"kind": "character", "actions": [{"at": 0, "action": "talk", "target": "camera"}]}
    parrot = {"kind": "animal", "species": "parrot", "actions": [{"at": 0, "action": "talk"}]}
    scene = {"seconds": 1.4, "layers": [asleep, teller, parrot]}
    line = SimpleNamespace(_voices={"r": [{"path": str(path), "seconds": 1.0}]}, db=None)
    ReelLine._lip_sync(line, {"scenes": [scene]}, "r")
    assert "voice" not in asleep
    assert max(teller["voice"]) > 0.3 and parrot["voice"] == teller["voice"]


def _speaker(seconds: float):
    class Speaker:
        def __init__(self):
            self.models = list(voice_provider.MODELS)

        def speak(self, text, *, voice="Puck", style=""):
            return voice_provider.Spoken(
                wav=_tone(seconds),
                seconds=seconds,
                model=self.models[0],
                cost_usd=0.0003,
                input_tokens=20,
            )

    return Speaker()


def _template(factory, kind: str):
    t = factory.templates.create(name=f"Fast {kind}", spec=FAST)
    factory.db.set_setting(f"template_kind:{t['id']}", kind)
    return t


def test_narrated_reel_is_timed_to_the_voice(factory, monkeypatch):
    monkeypatch.setattr(voice_provider, "build_voice", lambda config: _speaker(2.5))
    t = _template(factory, "text")
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    folder = factory.config.files_dir / reel["package_dir"]
    recipe = json.loads((folder / "recipe.json").read_text())
    narration = recipe["narration"]
    assert narration["on"] is True
    beats = len(reel["plan"]["beats"])
    assert narration["seconds"] == pytest.approx(2.5 * beats)
    # Every line gets heard in full: the reel outlasts the narration, even past the template's 5s.
    import subprocess

    length = float(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                str(folder / "reel.mp4"),
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    assert length >= 2.5 * beats
    spent = factory.db.all("SELECT * FROM spend")
    assert any(r["purpose"] == "narration" for r in spent), spent


def test_real_video_and_switched_off_reels_stay_silent(factory, monkeypatch):
    monkeypatch.setattr(voice_provider, "build_voice", lambda config: _speaker(2.5))
    factory.db.set_setting("narration", "off")
    t = _template(factory, "text")
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "ready", reel["error"]
    recipe = json.loads(
        (factory.config.files_dir / reel["package_dir"] / "recipe.json").read_text()
    )
    assert recipe["narration"] == {"on": False}


def test_a_line_that_never_answers_is_asked_for_again():
    client = FakeClient(seconds=2.0)
    answer, silences = client.create, [1]

    def slow(**kw):
        if silences:
            silences.pop()
            raise TimeoutError
        return answer(**kw)

    client.create = slow
    once = voice_provider.GeminiVoice("k", client=FakeClient(seconds=2.0)).speak("hello there")
    said = voice_provider.GeminiVoice("k", client=client).speak("hello there")
    assert said.cost_usd == pytest.approx(2 * once.cost_usd)  # the lost one may be billed
    silences[:] = [1, 2]
    with pytest.raises(voice_provider.VoiceError, match="TimeoutError"):
        voice_provider.GeminiVoice("k", client=client).speak("hello there")


def test_a_model_that_is_full_for_today_hands_over_to_the_next(monkeypatch):
    """REEL_0090 and REEL_0091 went silent on the 100th line of the day."""

    monkeypatch.setattr(voice_provider, "_full_since", {})
    client, asked = FakeClient(), []
    answer = client.create
    full = {voice_provider.MODELS[0]}

    def create(**kw):
        asked.append(kw["model"])
        if kw["model"] in full:
            raise RuntimeError("429 RESOURCE_EXHAUSTED GenerateRequestsPerDayPerProjectPerModel, limit: 100")
        return answer(**kw)

    client.create = create
    speaker = voice_provider.GeminiVoice("k", client=client)
    assert speaker.speak("hello there").model == voice_provider.MODELS[1]
    speaker.speak("hello again")
    assert asked == [voice_provider.MODELS[0], voice_provider.MODELS[1], voice_provider.MODELS[1]]
    full.update(voice_provider.MODELS)
    with pytest.raises(voice_provider.VoiceError, match="limit for recording voices"):
        voice_provider.GeminiVoice("k", client=client).speak("hello there")


def test_the_sdk_never_sleeps_on_a_refusal_by_itself():
    from google.genai._gaos.google_genai import _translate_retry_config

    client = voice_provider.GeminiVoice("k").client
    assert _translate_retry_config(client._api_client._http_options).max_retries == 0


def test_failed_voice_stops_the_reel_before_its_pictures(factory, monkeypatch):
    class Broken:
        def __init__(self):
            self.models = list(voice_provider.MODELS)

        def speak(self, *a, **k):
            raise voice_provider.VoiceError("busy")

    monkeypatch.setattr(voice_provider, "build_voice", lambda config: Broken())
    t = _template(factory, "animation")
    [reel_id] = factory.line.queue(template_id=t["id"], run=False)
    reel = factory.line.make(reel_id)
    assert reel["status"] == "failed" and "could not record" in reel["error"]
    assert not list((factory.config.files_dir / "reels" / reel_id).glob("*.mp4"))
    assert only_the_pictures_failed(factory.db, reel)  # a redo keeps the script and the good takes
    assert any(f["check"] == "narration" for f in reel["qa"]["findings"])


def test_voice_fallback_survives_another_call_pruning_the_model():
    first, second = voice_provider.MODELS[:2]
    client = FakeClient(fail_models=(first,))
    speaker = voice_provider.GeminiVoice("k", client=client)
    real_create = client.create

    def create(**kw):
        if kw["model"] == first:
            speaker.models.remove(first)  # a parallel narration line got there first
        return real_create(**kw)

    client.create = create
    assert speaker.speak("hi").model == second
    assert first not in speaker.models


def test_animation_reels_choose_their_own_structure():
    from content_lab_factory.reels import canvas
    from content_lab_factory.reels.planner import PlanContext, draft_plan, plan_prompt

    free = canvas.open_canvas(FAST)
    prompt = plan_prompt(free, PlanContext(brief={"kind": "animation", "topic": "rain"}))
    assert "OPEN CANVAS" in prompt and "Write one reel with exactly" not in prompt
    plan = draft_plan(FAST, PlanContext())
    plan.beats = plan.beats[:1] * 7  # the writer chose seven scenes
    for i, b in enumerate(plan.beats):
        plan.beats[i] = b.model_copy(update={"role": f"scene {i}", "seconds": 2.0})
    shaped = canvas.fit(free, plan)
    assert len(shaped.beats) == 7 and shaped.max_seconds >= 14
    assert canvas.fit(FAST, plan) is FAST  # a real template keeps its own beats


def test_written_script_with_no_spoken_lines_stays_silent(factory, monkeypatch, tmp_path):
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    monkeypatch.setattr(voice_provider, "build_voice", lambda config: _speaker(1.0))
    plan = draft_plan(FAST, PlanContext())
    assert not any(b.say for b in plan.beats)
    silent = factory.line._narrate(plan, None, "REEL_x", "animation", tmp_path, "claude")
    assert silent == [None] * len(plan.beats)


def test_voice_client_uses_the_beta_api(monkeypatch):
    seen = {}

    class Client:
        def __init__(self, **kw):
            seen.update(kw)

    from google import genai

    monkeypatch.setattr(genai, "Client", Client)
    voice_provider.GeminiVoice("k").client  # noqa: B018 - builds the client
    assert seen["http_options"]["api_version"] == "v1beta"


def test_retry_reuses_the_paid_narration_takes(factory, monkeypatch, tmp_path):
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    client = FakeClient(seconds=1.5)
    speaker = voice_provider.GeminiVoice("k", client=client)
    monkeypatch.setattr(voice_provider, "build_voice", lambda config: speaker)
    plan = draft_plan(FAST, PlanContext())
    for i, beat in enumerate(plan.beats):
        beat.say = f"line number {i}"
    for name in "abcd":
        (tmp_path / name).mkdir()
    first = factory.line._narrate(plan, None, "REEL_r", "animation", tmp_path / "a", "claude")
    paid = len(client.calls)
    assert paid == len(plan.beats)
    # The same reel tries again (pictures were busy): same lines, voice and style, no new calls.
    again = factory.line._narrate(plan, None, "REEL_r", "animation", tmp_path / "b", "claude")
    assert len(client.calls) == paid
    for a, b in zip(first, again, strict=True):
        assert a["seconds"] == b["seconds"] and a["model"] == b["model"]
        assert Path(a["path"]).read_bytes() == Path(b["path"]).read_bytes()
        assert b["path"].startswith(str(tmp_path / "b"))
    # A changed line, or another reel, is recorded fresh.
    plan.beats[0].say = "a new first line"
    factory.line._narrate(plan, None, "REEL_r", "animation", tmp_path / "c", "claude")
    assert len(client.calls) == paid + 1
    factory.line._narrate(plan, None, "REEL_other", "animation", tmp_path / "d", "claude")
    assert len(client.calls) == paid + 1 + len(plan.beats)


def test_takes_are_reused_after_a_model_fallback(factory, monkeypatch, tmp_path):
    from content_lab_factory.reels.planner import PlanContext, draft_plan

    client = FakeClient(seconds=1.0, fail_models=(voice_provider.MODELS[0],))
    monkeypatch.setattr(
        voice_provider, "build_voice", lambda config: voice_provider.GeminiVoice("k", client=client)
    )
    plan = draft_plan(FAST, PlanContext())
    for i, beat in enumerate(plan.beats):
        beat.say = f"line number {i}"
    for name in "ab":
        (tmp_path / name).mkdir()
    factory.line._narrate(plan, None, "REEL_f", "animation", tmp_path / "a", "claude")
    paid = len(client.calls)
    factory.line._narrate(plan, None, "REEL_f", "animation", tmp_path / "b", "claude")
    assert len(client.calls) == paid


def test_only_the_lost_line_is_asked_for_again(factory, monkeypatch):
    """The others may still be recording when it fails: they are waited for, never bought twice."""

    import time

    from content_lab_factory.reels.planner import PlanContext, draft_plan

    plan = draft_plan(FAST, PlanContext())
    for i, beat in enumerate(plan.beats):
        beat.say = f"line number {i} of this reel"
    asked: list[str] = []
    lost = [plan.beats[0].say]

    class Flaky:
        models = tuple(voice_provider.MODELS)

        def speak(self, text, **k):
            asked.append(text)
            if text in lost:
                lost.remove(text)
                raise voice_provider.VoiceError("busy")
            time.sleep(0.2)
            return voice_provider.Spoken(_tone(1.0), 1.0, self.models[0], 0.001)

    monkeypatch.setattr(voice_provider, "build_voice", lambda config: Flaky())
    folder = factory.config.files_dir / "reels" / "R1"
    folder.mkdir(parents=True)
    assert not any(factory.line._narrate(plan, None, "R1", "animation", folder))
    assert all(factory.line._narrate(plan, None, "R1", "animation", folder))
    assert sorted(asked) == sorted([b.say for b in plan.beats] + [plan.beats[0].say])
