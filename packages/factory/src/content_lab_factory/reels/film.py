"""The AI-filmed 3D level: the finished drawing, filmed scene by scene by a video model.

Everything is settled before this runs: script, voice, scenes, who does what and when, words and
sounds. Each scene with a place or people in it is drawn at a few moments without its words, and
those pictures plus the scene's own choreography tell the model what to film. The clips take the
place of the drawing; words, captions, voice, sounds and scene lengths are the reel's own. What
the model draws inside a scene follows the pictures closely but is not guaranteed to match.
"""

from __future__ import annotations

import itertools
import subprocess
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from content_lab_factory.providers.film import (
    LONGEST,
    MAX_PICTURES,
    Filmer,
    FilmError,
    clip_usd,
    whole_seconds,
)
from content_lab_factory.providers.images import ImageProvider
from content_lab_factory.spend import FILM_PURPOSE, SpendGuard

TRANSITION_S = 0.4  # DesignedReel.tsx: a scene stays under the next one while that comes in
BOARDS = MAX_PICTURES - 1  # the last picture is the cast sheet
TRIES = 2
BUSY_WAITS_S = (15, 45)  # a busy service has made and billed nothing, so these are free


@dataclass(frozen=True)
class Scene:
    index: int
    length: float  # seconds it is on screen
    ask: int  # whole seconds to film
    marks: list[float]  # moments drawn for the storyboard
    cuts: list[float]  # when the camera cuts to another view


def scenes_to_film(props: dict[str, Any], shots: Sequence[Any]) -> list[Scene]:
    """The scenes that happen somewhere. Ones made only of words and graphics stay drawn."""

    found = []
    scenes = props["scenes"]
    for i, (scene, cameras) in enumerate(zip(scenes, shots, strict=True)):
        if cameras is None:
            continue
        after = scenes[i + 1].get("transition") if i + 1 < len(scenes) else None
        length = scene["seconds"] + (TRANSITION_S if after and after != "cut" else 0.0)
        starts = [c["at"] for c in cameras if 0 < c["at"] < scene["seconds"] - 0.3]
        found.append(
            Scene(i, length, whole_seconds(length), _marks(scene["seconds"], starts), starts)
        )
    return found


def _marks(seconds: float, cuts: Sequence[float]) -> list[float]:
    """The opening, just after each camera move, the end, and the middle of the longest gaps."""

    last = max(seconds - 0.1, 0.0)
    marks = {0.0, last}
    for cut in cuts:
        if len(marks) < BOARDS:
            marks.add(min(cut + 0.25, last))
    while len(marks) < min(BOARDS, 3 + int(seconds // 3)):
        order = sorted(marks)
        gap, start = max((b - a, a) for a, b in itertools.pairwise(order))
        if gap < 0.8:
            break
        marks.add(start + gap / 2)
    return [round(m, 2) for m in sorted(marks)]


def price_gbp(scenes: Sequence[Scene], sheet_usd: float, spend: SpendGuard) -> float:
    """What filming these scenes should cost, if every clip comes back first time."""

    return spend.to_gbp(sheet_usd + sum(clip_usd(s.ask) for s in scenes))


SHEET = (
    "These pictures are moments from one short animated reel, drawn as rough clay models. Make "
    "one clean reference sheet for turning it into a big-studio 3D animated film. Show every "
    "different person, animal and important object once, full figure, side by side on a plain "
    "pale background, evenly lit. Keep each one's face, hair, skin, build, clothes, colours and "
    "proportions as in the pictures, and give them the finish of a cinema 3D cartoon: soft skin, "
    "real fabric, real materials, expressive eyes. Add nobody and nothing new. No writing."
)


def _doing(scene: dict[str, Any]) -> list[str]:
    """The scene's choreography, in order, as the drawing itself follows it."""

    steps: list[tuple[float, str]] = []
    for layer in scene["layers"]:
        if layer.get("kind") not in ("character", "animal", "object"):
            continue
        who = str(
            layer.get("id") or layer.get("species") or layer.get("thing") or "the person"
        ).replace("-", " ")
        for act in layer.get("actions") or []:
            words = str(act.get("action") or "").replace("-", " ")
            if target := act.get("target"):
                words += f" ({str(target).replace('-', ' ')})"
            if feeling := act.get("expression"):
                words += f", looking {feeling}"
            steps.append((float(act.get("at") or 0), f"{who}: {words}"))
        for move in layer.get("moves") or []:
            what = str(move.get("do") or "").replace("-", " ")
            steps.append((float(move.get("at") or 0), f"{who}: {what}"))
    return [f"[{at:.1f}s] {what}" for at, what in sorted(steps)]


def direction(scene: Scene, drawn: dict[str, Any], written: dict[str, Any]) -> str:
    """What the video model is told about one scene."""

    count = len(scene.marks)
    times = ", ".join(f"picture {i + 1} at {m:.2f}s" for i, m in enumerate(scene.marks))
    camera = (
        "The camera cuts to its next view at "
        + ", ".join(f"{c:.2f}s" for c in scene.cuts)
        + ", as the pictures show, and nowhere else."
        if scene.cuts
        else "One single continuous shot. No cuts."
    )
    parts = [
        (
            f"Film this {scene.ask}-second scene as a finished big-studio 3D animated film: real"
            " depth, soft light, rich materials, lively natural movement."
        ),
        (
            f"The first {count} pictures are its storyboard, in order: {times}. They are rough"
            " models. Follow them exactly for who and what is in the scene, where each one is, which"
            " way they face, the framing, the place, the time of day and the colours. Picture"
            f" {count + 1} is the cast sheet: everyone and everything looks exactly as they do there."
        ),
    ]
    if action := str(written.get("action") or "").strip():
        parts.append(f"What happens: {action}")
    if setting := str(written.get("setting") or "").strip():
        parts.append(f"Where: {setting}")
    if steps := _doing(drawn):
        parts.append("When:\n" + "\n".join(steps))
    if scene.ask - scene.length > 0.4:
        parts.append(f"Everything is over by {scene.length:.1f}s. Then hold still.")
    parts.append(
        f"{camera} Add no people, animals, objects or events that the storyboard doesn't show, and"
        " leave none out. No captions, titles, logos or watermark. Keep lettering only on things"
        " that carry it in the pictures. No music and no dialogue."
    )
    return "\n\n".join(parts)


class Studio:
    """Films a reel's scenes, inside the filming limit and the month's cap."""

    def __init__(
        self, filmer: Filmer, painter: ImageProvider, spend: SpendGuard, *, ffmpeg: str = "ffmpeg"
    ) -> None:
        self.filmer = filmer
        self.painter = painter
        self.spend = spend
        self.ffmpeg = ffmpeg

    def film(
        self,
        props: dict[str, Any],
        written: Sequence[dict[str, Any]],
        shots: Sequence[Any],
        folder: Path,
        reel_id: str,
        draw: Callable[[dict[str, Any], list[int], Path], list[Path]],
    ) -> dict[str, Any]:
        """Film the reel into ``folder``. Returns what the browser needs to show it
        (``filmed``) and a record of it. Raises FilmError or SpendBlocked: then nothing is kept."""

        scenes = scenes_to_film(props, shots)
        if not scenes:
            raise FilmError("no scene in this reel has a place or people in it to film")
        if long := [s for s in scenes if s.ask > LONGEST]:
            raise FilmError(f"scene {long[0].index + 1} is longer than the {LONGEST}s it can film")
        real = self.filmer.name != "placeholder"
        if real:
            price = price_gbp(scenes, self.painter.estimate_usd(1), self.spend)
            self.spend.check_film(price, reel_id)
        boards = self._boards(props, scenes, folder, draw)
        sheet = self._sheet(scenes, boards, folder, reel_id)
        prompts = {
            s.index: direction(s, props["scenes"][s.index], written[s.index]) for s in scenes
        }

        def one(scene: Scene) -> str:
            return self._clip(
                scene, prompts[scene.index], [*boards[scene.index], sheet], folder, reel_id
            )

        # The first on its own: if the model won't film this reel, that is all it costs.
        names = {scenes[0].index: one(scenes[0])}
        pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="filming")
        try:
            filming = {s.index: pool.submit(one, s) for s in scenes[1:]}
            names |= {i: clip.result() for i, clip in filming.items()}
        finally:
            # After a scene that can't be filmed, no more are paid for.
            pool.shutdown(cancel_futures=True)
        return {
            "filmed": [names.get(i) for i in range(len(props["scenes"]))],
            "record": {
                "model": self.filmer.model,
                "scenes": len(scenes),
                "seconds": sum(s.ask for s in scenes),
                "cost_gbp": round(self.spend.spent_on(reel_id, FILM_PURPOSE), 4),
                "directions": [prompts[s.index] for s in scenes],
            }
            | ({} if real else {"stand_in": True}),
        }

    def _boards(
        self,
        props: dict[str, Any],
        scenes: Sequence[Scene],
        folder: Path,
        draw: Callable[[dict[str, Any], list[int], Path], list[Path]],
    ) -> dict[int, list[Path]]:
        fps, frames, starts, at = props["fps"], [], [], 0
        for scene in props["scenes"]:
            starts.append(at)
            at += max(1, round(scene["seconds"] * fps))
        for s in scenes:
            # Past the way in, so a scene fading up isn't drawn half through the last one.
            into = props["scenes"][s.index].get("transition")
            soft = s.index > 0 and into not in (None, "cut")
            for mark in s.marks:
                frames.append(starts[s.index] + round(max(mark, TRANSITION_S if soft else 0) * fps))
        paths = draw(props | {"quality": "3d", "bare": True}, frames, folder / "boards")
        out, k = {}, 0
        for s in scenes:
            out[s.index] = paths[k : k + len(s.marks)]
            k += len(s.marks)
        return out

    def _sheet(
        self, scenes: Sequence[Scene], boards: dict[int, list[Path]], folder: Path, reel_id: str
    ) -> Path:
        """One picture of the whole cast, so they look the same in every scene."""

        middles = [boards[s.index][len(boards[s.index]) // 2] for s in scenes]
        step = max(1.0, len(middles) / 4)
        seen = [middles[int(i * step)] for i in range(min(4, len(middles)))]
        hold = self.spend.authorize(
            provider=self.painter.name,
            model=self.painter.model,
            purpose=FILM_PURPOSE,
            estimate_gbp=self.spend.to_gbp(self.painter.estimate_usd(1)),
            subject=reel_id,
        )
        cost, status = self.painter.estimate_usd(1), "failed"
        try:
            made = self.painter.generate(SHEET, references=seen)
            cost, status = made.cost_usd, "ok"
        except Exception as exc:  # noqa: BLE001 - whatever went wrong, it can't be filmed
            raise FilmError(f"the cast sheet could not be made: {exc}") from None
        finally:
            self._paid(self.painter, cost, status, {"what": "cast sheet"}, reel_id, hold)
        path = folder / "boards" / "cast.jpg"
        (folder / "cast.png").write_bytes(made.png)
        with Image.open(folder / "cast.png") as image:
            image.convert("RGB").save(path, quality=92)
        return path

    def _clip(
        self, scene: Scene, prompt: str, pictures: list[Path], folder: Path, reel_id: str
    ) -> str:
        tries, waits = TRIES, list(BUSY_WAITS_S)
        while True:
            real = self.filmer.name != "placeholder"
            hold = self.spend.authorize(
                provider=self.filmer.name,
                model=self.filmer.model,
                purpose=FILM_PURPOSE,
                estimate_gbp=self.spend.to_gbp(clip_usd(scene.ask)) if real else 0.0,
                subject=reel_id,
            )
            units: dict[str, Any] = {"scene": scene.index, "seconds": scene.ask}
            try:
                clip = self.filmer.film(prompt, pictures, scene.ask)
            except FilmError as exc:
                units["error"] = str(exc)[:300]
                self._paid(self.filmer, exc.cost_usd, "failed", units, reel_id, hold)
                if exc.busy and waits:
                    time.sleep(waits.pop(0))
                    continue
                tries -= 1
                if not tries:
                    raise
                continue
            except BaseException:
                self._paid(self.filmer, clip_usd(scene.ask), "failed", units, reel_id, hold)
                raise
            self._paid(self.filmer, clip.cost_usd, "ok", units | clip.meta, reel_id, hold)
            return self._fit(clip.mp4, scene, folder)

    def _paid(
        self,
        who: Filmer | ImageProvider,
        cost_usd: float,
        status: str,
        units: dict[str, Any],
        reel_id: str,
        hold: str,
    ) -> None:
        self.spend.record(
            provider=who.name,
            model=who.model,
            purpose=FILM_PURPOSE,
            cost_usd=cost_usd,
            units=units,
            subject=reel_id,
            status=status,
            reservation=hold,
        )

    def _fit(self, mp4: bytes, scene: Scene, folder: Path) -> str:
        """The clip at the reel's size and speed, silent, and never shorter than its scene."""

        raw, name = folder / f"raw-{scene.index}.mp4", f"film-{scene.index}.mp4"
        raw.write_bytes(mp4)
        filters = (
            "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,"
            f"fps=30,tpad=stop_mode=clone:stop_duration={scene.ask},setsar=1,format=yuv420p"
        )
        cmd = [self.ffmpeg, "-y", "-v", "error", "-i", str(raw), "-an", "-vf", filters]
        cmd += ["-t", f"{scene.ask + 0.5:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "14"]
        done = subprocess.run(
            [*cmd, str(folder / name)], check=False, capture_output=True, text=True
        )
        raw.unlink(missing_ok=True)
        if done.returncode != 0:
            raise FilmError(f"a clip could not be read: {done.stderr[-300:]}")
        return name
