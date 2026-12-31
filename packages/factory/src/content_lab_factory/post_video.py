"""Check the actual streams and MP4 box order. Never write to the package."""

import json
import subprocess
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory


class VideoError(Exception):
    pass


def fast_start(path):
    with path.open("rb") as f:
        while header := f.read(8):
            size = int.from_bytes(header[:4], "big")
            if header[4:] == b"moov":
                return True
            if header[4:] == b"mdat" or size < 8:
                return False
            f.seek(size - 8, 1)
    return False


def inspect(path, config):
    data = json.loads(
        subprocess.check_output(
            [
                config.ffprobe_bin,
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(path),
            ],
            timeout=45,
            stderr=subprocess.DEVNULL,
        )
    )
    seconds = float(data["format"]["duration"])
    if not 3 <= seconds <= 900:
        raise VideoError("Choose a video from 3 seconds to 15 minutes long.")
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    audio = [s for s in data["streams"] if s["codec_type"] == "audio"]
    valid = (
        path.stat().st_size < 300_000_000
        and "mp4" in data["format"]["format_name"].split(",")
        and data["format"].get("tags", {}).get("major_brand", "").strip() not in ("qt", "3gp4")
        and fast_start(path)
        and video["codec_name"] in ("h264", "hevc")
        and video.get("pix_fmt") in ("yuv420p", "yuvj420p")
        and 23 <= Fraction(video["avg_frame_rate"]) <= 60
        and len(audio) == 1
        and audio[0]["codec_name"] == "aac"
        and int(audio[0]["sample_rate"]) <= 48000
    )
    return valid, seconds, bool(audio)


@contextmanager
def prepare(path, config):
    with TemporaryDirectory() as folder:
        try:
            valid, seconds, audio = inspect(path, config)
            if not valid:
                output = Path(folder) / "reel.mp4"
                rate = min(8000, int(2_200_000 / seconds) - 160)
                silence = (
                    []
                    if audio
                    else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest"]
                )
                subprocess.run(
                    [
                        config.ffmpeg_bin,
                        "-v",
                        "error",
                        "-nostdin",
                        "-i",
                        str(path),
                        *silence,
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0" if audio else "1:a:0",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        "-r",
                        "30",
                        "-maxrate",
                        f"{rate}k",
                        "-bufsize",
                        f"{2 * rate}k",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "128k",
                        "-ar",
                        "48000",
                        "-movflags",
                        "+faststart",
                        str(output),
                    ],
                    check=True,
                    timeout=1800,
                    stderr=subprocess.DEVNULL,
                )
                valid, seconds, _ = inspect(output, config)
                if not valid:
                    raise VideoError("Try a smaller video.")
                path = output
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            StopIteration,
            ZeroDivisionError,
        ):
            raise VideoError("Could not prepare this video. Check the file and FFmpeg.") from None
        yield path, round(seconds * 100)
