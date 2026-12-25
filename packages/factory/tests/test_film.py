"""The AI-filmed 3D level: what is filmed, what it may cost, and what happens when it can't be."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from content_lab_factory.providers.film import (
    Clip,
    FilmError,
    GeminiFilmer,
    PlaceholderFilmer,
    clip_usd,
    whole_seconds,
)
from content_lab_factory.providers.images import PlaceholderImageProvider
from content_lab_factory.reels import film
from content_lab_factory.spend import FILM_CAP_GBP, FILM_PURPOSE, SpendBlocked

REEL = "REEL_0001"
MUM = {
    "kind": "character",
    "id": "mum",
    "actions": [{"at": 1.6, "action": "pick-up", "target": "mug", "expression": "tired"}],
}


def scene(seconds: float, transition: str = "cut") -> dict:
    return {"seconds": seconds, "transition": transition, "layers": [MUM]}


PROPS = {"fps": 30, "scenes": [scene(3.8), scene(5.4), scene(2.0, "fade"), scene(4.0)]}
CUT = {"at": 0, "enter": "cut"}
SHOTS = [[CUT], [CUT, {"at": 2.5, "enter": "cut"}], None, [CUT]]
WRITTEN = [{"action": f"beat {i}", "setting": "a kitchen"} for i in range(4)]


def draw(props, frames, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for i in range(len(frames)):
        paths.append(out / f"{i}.jpg")
        Image.new("RGB", (72, 128), (40 * (i % 6), 90, 120)).save(paths[-1])
    return paths


class Filmer:
    name, model = "gemini", "test-film"

    def __init__(self, tmp: Path, fail: dict[int, FilmError] | None = None) -> None:
        self.asked: list[tuple[str, int, int]] = []
        self.fail = fail or {}
        self.mp4 = tmp / "clip.mp4"
        source = ["-f", "lavfi", "-i", "testsrc=size=72x128:rate=24:duration=3"]
        subprocess.run(["ffmpeg", "-y", "-v", "error", *source, str(self.mp4)], check=True)

    def film(self, prompt, pictures, seconds) -> Clip:
        self.asked.append((prompt, len(pictures), seconds))
        if error := self.fail.get(len(self.asked)):
            raise error
        return Clip(self.mp4.read_bytes(), clip_usd(seconds))


@pytest.fixture
def spend(factory):
    factory.db.set_setting(f"reel_brief:{REEL}", {"kind": "animation", "quality": "filmed"})
    return factory.spend


@pytest.fixture
def shoot(spend, tmp_path, monkeypatch):
    monkeypatch.setattr(film, "BUSY_WAITS_S", (0, 0))

    def run(filmer, props=PROPS, shots=SHOTS):
        studio = film.Studio(filmer, PlaceholderImageProvider(), spend)
        return studio.film(props, WRITTEN, shots, tmp_path, REEL, draw)

    return run


def length(path: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0"]
    return float(subprocess.check_output([*cmd, str(path)], text=True))


def test_only_scenes_that_happen_somewhere_are_filmed_in_whole_seconds() -> None:
    first, second, last = film.scenes_to_film(PROPS, SHOTS)
    assert (first.index, second.index, last.index) == (0, 1, 3)
    # The second stays on screen while the next fades in over it.
    assert (first.ask, second.ask, last.ask) == (4, 6, 4)
    assert second.cuts == [2.5] and 2.75 in second.marks
    assert all(len(s.marks) <= film.BOARDS and s.marks[0] == 0 for s in (first, second, last))
    assert whole_seconds(1.2) == 3


def test_a_scene_is_directed_by_its_own_drawing_and_script(shoot, tmp_path) -> None:
    filmer = Filmer(tmp_path)
    made = shoot(filmer)
    assert [bool(n) for n in made["filmed"]] == [True, True, False, True]
    prompt = next(p for p, *_ in filmer.asked if "beat 1" in p)
    assert "[1.6s] mum: pick up (mug), looking tired" in prompt
    assert "cuts to its next view at 2.50s" in prompt
    assert "a kitchen" in prompt and "no dialogue" in prompt
    for name, seconds in zip(made["filmed"], (3.8, 5.8, 0, 4.0), strict=True):
        # The model's clip was only 3 s: its last picture holds, so no scene ever runs out.
        assert name is None or length(tmp_path / name) >= seconds


def test_filming_never_touches_the_usual_limit(shoot, spend, tmp_path) -> None:
    before = spend.reel_left_gbp(REEL)
    made = shoot(Filmer(tmp_path))
    paid = spend.spent_on(REEL, FILM_PURPOSE)
    assert paid == pytest.approx(spend.to_gbp(clip_usd(4) + clip_usd(6) + clip_usd(4)), abs=1e-3)
    assert paid > spend.reel_cap_gbp and made["record"]["cost_gbp"] == round(paid, 4)
    assert spend.reel_left_gbp(REEL) == before
    with pytest.raises(SpendBlocked, match="per-reel limit"):
        spend.authorize(
            provider="x", model="m", purpose="plan_reel", estimate_gbp=0.11, subject=REEL
        )


def film_call(spend, gbp: float, subject: str = REEL) -> str:
    return spend.authorize(
        provider="gemini", model="m", purpose=FILM_PURPOSE, estimate_gbp=gbp, subject=subject
    )


def test_only_a_reel_picked_for_filming_can_be_filmed(factory, spend) -> None:
    factory.db.set_setting("reel_brief:REEL_0002", {"kind": "animation", "quality": "3d"})
    for subject in ("REEL_0002", "REEL_0003", "PAGE_1"):
        with pytest.raises(SpendBlocked) as refused:
            film_call(spend, 0.01, subject)
        assert refused.value.reason == "film_cap"
    film_call(spend, FILM_CAP_GBP - 0.1)
    with pytest.raises(SpendBlocked):
        film_call(spend, 0.2)


def test_the_monthly_cap_and_the_pause_button_still_count(spend) -> None:
    spend.set_cap(0.5)
    with pytest.raises(SpendBlocked, match="cap is reached"):
        film_call(spend, 1.0)
    spend.set_cap(100)
    spend.set_paused(True)
    with pytest.raises(SpendBlocked, match="paused"):
        film_call(spend, 0.1)


def test_a_reel_too_long_to_pay_for_is_refused_before_the_first_penny(
    shoot, spend, tmp_path
) -> None:
    filmer = Filmer(tmp_path)
    props = PROPS | {"scenes": [scene(12)] * 4}
    with pytest.raises(SpendBlocked):
        shoot(filmer, props, [[CUT]] * 4)
    assert not filmer.asked and spend.spent_on(REEL) == 0 and spend.reserved_gbp(REEL) == 0


def test_a_first_scene_that_cannot_be_filmed_stops_the_rest(shoot, spend, tmp_path) -> None:
    declined = FilmError("declined")
    filmer = Filmer(tmp_path, {1: declined, 2: declined})
    with pytest.raises(FilmError):
        shoot(filmer)
    assert len(filmer.asked) == film.TRIES and spend.spent_on(REEL) == 0
    assert spend.reserved_gbp(REEL) == 0


def test_a_busy_service_is_waited_for_and_a_lost_clip_is_counted(shoot, spend, tmp_path) -> None:
    busy = FilmError("busy", busy=True)
    lost = FilmError("lost", cost_usd=clip_usd(4))
    filmer = Filmer(tmp_path, {1: busy, 2: busy, 3: lost})
    assert shoot(filmer)["filmed"][0]
    assert len(filmer.asked) == 6
    assert spend.spent_on(REEL) == pytest.approx(
        spend.to_gbp(3 * clip_usd(4) + clip_usd(6)), abs=1e-3
    )


def test_the_stand_in_is_free_and_says_so(shoot, spend) -> None:
    made = shoot(PlaceholderFilmer())
    assert made["record"]["stand_in"] and spend.spent_on(REEL) == 0


def client(answer):
    def create(**kw):
        client.sent = kw
        if isinstance(answer, Exception):
            raise answer
        return answer

    files = SimpleNamespace(download=lambda file: b"mp4")
    return SimpleNamespace(interactions=SimpleNamespace(create=create), files=files)


def test_what_google_is_sent_and_what_it_cost(tmp_path) -> None:
    [picture] = draw({}, [0], tmp_path)
    usage = SimpleNamespace(total_output_tokens=23_000, total_input_tokens=3_000)
    video = SimpleNamespace(data=None, uri="files/1")
    clip = GeminiFilmer("k", client(SimpleNamespace(output_video=video, usage=usage))).film(
        "go", [picture], 4
    )
    assert clip.mp4 == b"mp4"
    assert clip.cost_usd == pytest.approx(23_000 * 12e-6 + 3_000 * 1.5e-6)
    sent = client.sent
    assert sent["model"] == "gemini-omni-1.2-flash"
    assert sent["response_format"]["duration"] == "4s"
    # Uploaded video is refused in the UK, so only pictures and words are ever sent.
    assert [part["type"] for part in sent["input"]] == ["image", "text"]


def test_a_refusal_is_free_and_an_unknown_ending_is_not(tmp_path) -> None:
    [picture] = draw({}, [0], tmp_path)
    refused = RuntimeError("blocked")
    refused.code = 400
    for problem, cost in ((refused, 0.0), (ConnectionError("cut off"), clip_usd(4))):
        with pytest.raises(FilmError) as failed:
            GeminiFilmer("k", client(problem)).film("go", [picture], 4)
        assert failed.value.cost_usd == cost
    empty = SimpleNamespace(
        output_video=None, usage=SimpleNamespace(total_output_tokens=0, total_input_tokens=0)
    )
    with pytest.raises(FilmError) as failed:
        GeminiFilmer("k", client(empty)).film("go", [picture], 4)
    assert failed.value.cost_usd == 0
