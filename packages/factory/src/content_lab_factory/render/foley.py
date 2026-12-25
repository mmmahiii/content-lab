"""Free, generated real-world sounds: sizzling, chopping, pouring, bubbling, clinking, rain.

When the bank has no recording of a sound a scene needs, one is synthesised here from how
the real thing makes its noise (oil spitting is thousands of tiny clicks, a bubble is a
short rising whistle, a knife on a board is a knock through a few wooden resonances), saved
to the bank and reused from then on. Nothing is paid for and there is no licence question.

Every sound is either a *bed* (a seamless loop that runs under a scene: sizzle, simmer,
rain) or a *hit* (a one-shot that lands on a moment: a chop, a clink, a crunch).

Deliberately absent: drones, sustained tones, minor-key anything, and loud hiss. Beds are
textures made of many small real events, which is what keeps them from sounding eerie.
"""

from __future__ import annotations

import hashlib
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SR = 48_000


def _rng(seed: str) -> np.random.Generator:
    return np.random.default_rng(int(hashlib.sha256(seed.encode()).hexdigest(), 16) % 2**32)


def _band(x: np.ndarray, lo: float, hi: float, order: int = 4) -> np.ndarray:
    """Smooth spectral band-pass (lo=0 for low-pass, hi=0 for high-pass)."""

    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    gain = np.ones_like(f)
    if hi:
        gain *= 1 / np.sqrt(1 + (f / hi) ** order)
    if lo:
        gain *= 1 - 1 / np.sqrt(1 + (f / lo) ** order)
    return np.fft.irfft(spec * gain, n=len(x))


def low_pass(x: np.ndarray, top_hz: float) -> np.ndarray:
    """What is left of a sound heard through a wall or from far off."""

    return _band(x, 0, top_hz)


def _resonate(x: np.ndarray, modes: list[tuple[float, float, float]]) -> np.ndarray:
    """Excite damped resonances (freq Hz, decay s, gain) with signal x (convolution by FFT)."""

    n = len(x)
    t = np.arange(n) / SR
    ir = np.zeros(n)
    for freq, decay, gain in modes:
        ir += gain * np.sin(2 * np.pi * freq * t) * np.exp(-t / decay)
    size = 2 * n
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:n]


def _slow_wave(n: int, rng: np.random.Generator, rate: float, depth: float) -> np.ndarray:
    """A smooth random level wander around 1 (the 'breathing' of real textures)."""

    points = max(int(n / SR * rate) + 3, 4)
    knots = 1 + depth * rng.uniform(-1, 1, points)
    return np.interp(np.arange(n), np.linspace(0, n, points), knots)


def _events(n: int, rate: float, rng: np.random.Generator) -> np.ndarray:
    """Indices of random (Poisson) events at ``rate`` per second."""

    count = rng.poisson(rate * n / SR)
    return np.sort(rng.integers(0, n, count))


def _bubble(f0: float, rng: np.random.Generator, gain: float = 1.0) -> np.ndarray:
    """One bubble: a short sine whose pitch rises as it decays (van den Doel's model)."""

    decay = 1 / (0.13 * f0 + 0.0072 * f0**1.5)
    length = min(int(decay * 6 * SR), int(0.12 * SR))
    t = np.arange(length) / SR
    rise = rng.uniform(0.1, 0.6) * f0 * t / max(decay * 6, 1e-3)
    phase = 2 * np.pi * np.cumsum(f0 + rise) / SR
    env = np.exp(-t / decay) * np.clip(t / 0.0008, 0, 1)
    return gain * np.sin(phase) * env


def _scatter(n: int, at: np.ndarray, sounds: list[np.ndarray]) -> np.ndarray:
    out = np.zeros(n + int(0.15 * SR))
    for i, s in zip(at, sounds, strict=False):
        m = min(len(s), len(out) - i)
        if m > 0:
            out[i : i + m] += s[:m]
    return out[:n]


def _loop(x: np.ndarray, fade: float = 0.5) -> np.ndarray:
    """Make a bed loop seamlessly: crossfade its tail into its head."""

    k = int(fade * SR)
    if len(x) <= 2 * k:
        return x
    ramp = np.linspace(0, 1, k)[:, None] if x.ndim == 2 else np.linspace(0, 1, k)
    head = x[:k] * ramp + x[-k:] * (1 - ramp)
    return np.concatenate([head, x[k:-k]])


def _stereo(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    return np.stack([left, right], axis=1)


# ---- beds ------------------------------------------------------------------------------


def sizzle(seconds: float, rng: np.random.Generator, heat: float = 1.0) -> np.ndarray:
    """Oil frying: dense tiny crackles, the odd spit, a soft bright hiss that breathes."""

    n = int(seconds * SR)

    def channel(r: np.random.Generator) -> np.ndarray:
        crackle = np.zeros(n)
        idx = _events(n, 1500 * heat, r)
        crackle[idx] = r.lognormal(0, 0.9, len(idx)) * r.choice([-1, 1], len(idx))
        crackle = _band(crackle, 2000, 8000, order=8)
        spits = np.zeros(n)
        idx = _events(n, 5 * heat, r)
        spits[idx] = r.lognormal(0.8, 0.5, len(idx)) * r.choice([-1, 1], len(idx))
        spits = _band(spits, 900, 4200, order=2)
        hiss = _band(r.standard_normal(n), 3000, 9000, order=8) * 0.04
        wave_ = _slow_wave(n, r, 0.8, 0.3)
        return (crackle * 0.5 + spits * 0.5 + hiss) * wave_

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))))


def simmer(seconds: float, rng: np.random.Generator, boil: bool = False) -> np.ndarray:
    """A pot bubbling: gentle blips (simmer) or a busy rolling boil."""

    n = int(seconds * SR)
    rate, lo, hi = (55, 260, 900) if boil else (14, 380, 1300)

    def channel(r: np.random.Generator) -> np.ndarray:
        at = _events(n, rate, r)
        bubbles = [_bubble(r.uniform(lo, hi), r, r.lognormal(0, 0.4)) for _ in at]
        x = _scatter(n, at, bubbles)
        if boil:
            x += _band(r.standard_normal(n), 60, 420) * 0.06 * _slow_wave(n, r, 1.5, 0.4)
        return _band(x, 120, 5000)

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))))


def running_water(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A tap running into a sink: a cloud of small bubbles over splashy noise."""

    n = int(seconds * SR)

    def channel(r: np.random.Generator) -> np.ndarray:
        at = _events(n, 700, r)
        bubbles = [_bubble(r.uniform(900, 4200), r, r.lognormal(-0.5, 0.5)) for _ in at]
        splash = _band(r.standard_normal(n), 700, 7000) * 0.12 * _slow_wave(n, r, 6, 0.25)
        return _scatter(n, at, bubbles) * 0.6 + splash

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))))


def stir(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A wooden spoon going round a pan: soft scrapes in a circular rhythm, a little sizzle."""

    n = int(seconds * SR)
    t = np.arange(n) / SR
    speed = rng.uniform(0.9, 1.4)
    cycle = 0.5 + 0.5 * np.sin(2 * np.pi * speed * t) ** 2
    scrape = _band(rng.standard_normal(n), 900, 3800) * cycle**2 * 0.25
    scrape = scrape * 0.7 + _resonate(scrape, [(1150, 0.04, 0.02), (2700, 0.03, 0.015)]) * 0.3
    under = sizzle(seconds, rng, heat=0.35)[:, 0] * 0.35
    m = min(len(under), n)
    scrape, under = scrape[:m], under[:m]
    left = scrape + under
    right = np.roll(scrape, int(0.004 * SR)) + under
    return _loop(_stereo(left, right))


def fire(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A wood fire or fireplace: warm low crackle and snaps (cosy scenes)."""

    n = int(seconds * SR)

    def channel(r: np.random.Generator) -> np.ndarray:
        crackle = np.zeros(n)
        idx = _events(n, 90, r)
        crackle[idx] = r.lognormal(0, 1.0, len(idx)) * r.choice([-1, 1], len(idx))
        crackle = _band(crackle, 600, 5000, order=2)
        snaps = np.zeros(n)
        idx = _events(n, 1.5, r)
        snaps[idx] = r.lognormal(1.2, 0.4, len(idx))
        snaps = _band(snaps, 1500, 7000, order=2)
        roar = _band(r.standard_normal(n), 40, 260) * 0.08 * _slow_wave(n, r, 0.6, 0.4)
        return crackle * 0.4 + snaps * 0.4 + roar

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))))


def rain(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """Rain on a window: thousands of soft drops, a gentle wash, no wind howl."""

    n = int(seconds * SR)

    def channel(r: np.random.Generator) -> np.ndarray:
        drops = np.zeros(n)
        idx = _events(n, 2200, r)
        drops[idx] = r.lognormal(-0.3, 0.7, len(idx)) * r.choice([-1, 1], len(idx))
        drops = _band(drops, 1200, 8000, order=2)
        wash = _band(r.standard_normal(n), 300, 5000) * 0.05 * _slow_wave(n, r, 0.3, 0.2)
        plinks = [_bubble(r.uniform(1800, 4500), r, 0.6) for _ in range(int(seconds * 4))]
        at = np.sort(r.integers(0, n, len(plinks)))
        return drops * 0.3 + wash + _scatter(n, at, plinks) * 0.25

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))))


def room(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A quiet room: soft, dark air. Only ever mixed very low, so silence never sounds dead."""

    n = int(seconds * SR)
    white = rng.standard_normal((n, 2))
    pinkish = np.stack([_band(white[:, c], 70, 900, order=2) for c in range(2)], axis=1)
    return _loop(pinkish * _slow_wave(n, rng, 0.2, 0.15)[:, None])


def wind(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """Outdoor breeze: soft broadband air that swells and settles, no whistling howl."""

    n = int(seconds * SR)

    def channel(r: np.random.Generator) -> np.ndarray:
        air = _band(r.standard_normal(n), 120, 1400, order=2)
        rustle = _band(r.standard_normal(n), 2000, 7000, order=2) * 0.12
        gust = _slow_wave(n, r, 0.12, 0.55) ** 2
        return (air + rustle * _slow_wave(n, r, 0.5, 0.6)) * gust

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))), 1.5)


def waves(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """Sea on a shore: slow washes that build, break and fizz back out."""

    n = int(seconds * SR)
    t = np.arange(n) / SR

    def channel(r: np.random.Generator) -> np.ndarray:
        period = r.uniform(4.5, 6.0)
        phase = (t / period + r.uniform(0, 1)) % 1.0
        env = np.where(phase < 0.35, (phase / 0.35) ** 2, np.exp(-(phase - 0.35) * 4.0))
        roar = _band(r.standard_normal(n), 150, 2500, order=2) * env
        fizz = _band(r.standard_normal(n), 2500, 9000, order=2) * 0.35 * np.clip(env - 0.2, 0, 1)
        return roar + fizz + _band(r.standard_normal(n), 60, 400, order=2) * 0.15

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))), 1.5)


def _chirp(rng: np.random.Generator) -> np.ndarray:
    """A short songbird phrase: 2-5 quick frequency sweeps."""

    parts = []
    for _ in range(int(rng.integers(2, 6))):
        dur = rng.uniform(0.04, 0.12)
        k = int(dur * SR)
        tt = np.arange(k) / SR
        f0, f1 = rng.uniform(2500, 4500), rng.uniform(3000, 6500)
        f = np.linspace(f0, f1, k) + 300 * np.sin(2 * np.pi * rng.uniform(20, 60) * tt)
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / dur) ** 2
        parts += [tone, np.zeros(int(rng.uniform(0.02, 0.08) * SR))]
    return np.concatenate(parts)


def birds(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """Morning outside: a few distant birds over soft air."""

    n = int(seconds * SR)

    def channel(r: np.random.Generator) -> np.ndarray:
        calls = [_chirp(r) * r.uniform(0.2, 0.7) for _ in range(int(seconds * 1.2))]
        at = np.sort(r.integers(0, n, len(calls)))
        air = _band(r.standard_normal(n), 100, 1500, order=2) * 0.08 * _slow_wave(n, r, 0.2, 0.3)
        return _scatter(n, at, calls) * 0.5 + air

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))))


def night(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A warm night outside: crickets pulsing gently, a little air."""

    n = int(seconds * SR)
    t = np.arange(n) / SR

    def channel(r: np.random.Generator) -> np.ndarray:
        out = np.zeros(n)
        for _ in range(4):
            f = r.uniform(4200, 5200)
            rate = r.uniform(14, 22)  # wing pulses per second
            gate = (np.sin(2 * np.pi * rate * t + r.uniform(0, 6)) > 0.3).astype(float)
            chirps = np.sin(2 * np.pi * r.uniform(0.6, 1.1) * t + r.uniform(0, 6)) > 0.0
            env = _band(gate * chirps, 0, 200, order=2)
            out += np.sin(2 * np.pi * f * t) * env * r.uniform(0.3, 0.8)
        return out * 0.25 + _band(r.standard_normal(n), 80, 800, order=2) * 0.06

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))))


def city(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A city street from a window: low traffic rumble, passing cars, distant bustle."""

    n = int(seconds * SR)
    t = np.arange(n) / SR

    def channel(r: np.random.Generator) -> np.ndarray:
        rumble = _band(r.standard_normal(n), 40, 400, order=2) * _slow_wave(n, r, 0.15, 0.3)
        cars = np.zeros(n)
        for _ in range(int(seconds / 3)):
            c, w = r.uniform(0, seconds), r.uniform(1.2, 2.5)
            cars += np.exp(-(((t - c) / w) ** 2) * 3)
        swish = _band(r.standard_normal(n), 300, 3000, order=2) * cars * 0.6
        return rumble + swish + _band(r.standard_normal(n), 800, 4000, order=2) * 0.03

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))), 1.0)


def crowd(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A busy cafe or room of people: an indistinct murmur of many voices."""

    n = int(seconds * SR)
    t = np.arange(n) / SR

    def channel(r: np.random.Generator) -> np.ndarray:
        out = np.zeros(n)
        for _ in range(18):  # each 'voice': band noise under a soft syllable envelope
            f = r.uniform(250, 900)
            rate = r.uniform(3, 6) * (1 + 0.15 * np.sin(2 * np.pi * r.uniform(0.1, 0.3) * t))
            syll = np.sin(np.pi * np.cumsum(rate) / SR + r.uniform(0, 6)) ** 2
            talk = np.clip(_slow_wave(n, r, 0.35, 0.8) - 0.6, 0, 1)
            out += _band(r.standard_normal(n), f * 0.7, f * 2.2, order=2) * syll * talk
        return out

    return _loop(_stereo(channel(rng), channel(np.random.default_rng(rng.integers(1 << 31)))), 1.0)


def clock(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """A wall clock in a quiet room: a small wooden tick and a slightly lower tock."""

    tail = 0.5  # what _loop folds back in, so the beat stays even across the loop
    n = int((seconds + tail) * SR)
    k = int(0.12 * SR)
    out = np.zeros(n)
    pitch = rng.uniform(0.92, 1.08)
    knock = rng.standard_normal(k) * np.exp(-np.arange(k) / SR / 0.0015)
    for i in range(int(seconds + tail) + 1):
        low = 0.82 if i % 2 else 1.0
        at = int((i + 0.25) * SR)
        if at + k > n:
            break
        modes = [(1150 * pitch * low, 0.012, 1.0), (2600 * pitch * low, 0.006, 0.6)]
        out[at : at + k] += _resonate(knock, modes)
    return _loop(_stereo(out, out * 0.8), tail)


def page_turn(rng: np.random.Generator) -> np.ndarray:
    """A paper page turned: a soft rising swish with a crisp flick at the end."""

    k = int(rng.uniform(0.35, 0.5) * SR)
    tt = np.linspace(0, 1, k)
    swish = _band(rng.standard_normal(k), 1500, 9000, order=2) * np.sin(np.pi * tt) ** 1.5
    flick = np.zeros(k)
    i = int(k * 0.8)
    m = min(int(0.03 * SR), k - i)
    flick[i : i + m] = rng.standard_normal(m) * np.exp(-np.linspace(0, 8, m))
    x = swish * 0.6 + _band(flick, 2500, 10000) * 1.2
    return _stereo(x, x)


# ---- hits ------------------------------------------------------------------------------


def chop(rng: np.random.Generator) -> np.ndarray:
    """One knife chop through a vegetable onto a wooden board."""

    n = int(0.32 * SR)
    burst = np.zeros(n)
    k = int(0.003 * SR)
    burst[:k] = rng.standard_normal(k) * np.linspace(1, 0, k)
    base = rng.uniform(150, 230)
    wood = _resonate(
        burst,
        [
            (base, 0.045, 1.0),
            (base * rng.uniform(2.2, 2.6), 0.03, 0.6),
            (base * rng.uniform(5.0, 6.0), 0.015, 0.35),
        ],
    )
    crisp_len = int(rng.uniform(0.018, 0.04) * SR)
    crisp = np.zeros(n)
    grains = rng.standard_normal(crisp_len) * (rng.random(crisp_len) < 0.35)
    crisp[:crisp_len] = grains * np.exp(-np.arange(crisp_len) / (crisp_len / 3))
    crisp = _band(crisp, 2000, 7500)
    hit = wood / (np.max(np.abs(wood)) + 1e-9) + crisp * rng.uniform(0.6, 1.2) / (
        np.max(np.abs(crisp)) + 1e-9
    )
    return _stereo(hit, np.roll(hit, int(0.0006 * SR)))


def crunch(rng: np.random.Generator) -> np.ndarray:
    """A crispy bite: a fast run of tiny cracks with a little body."""

    n = int(0.55 * SR)
    t = np.arange(n) / SR
    density = np.exp(-t / rng.uniform(0.12, 0.22))
    grains = np.zeros(n)
    for _ in range(int(rng.integers(50, 95))):
        i = int(rng.exponential(0.09) * SR)
        if i >= n - 400:
            continue
        g = int(rng.uniform(0.002, 0.007) * SR)
        grains[i : i + g] += rng.standard_normal(g) * np.exp(-np.arange(g) / (g / 3)) * density[i]
    cracks = _band(grains, 900, 7000)
    body = _band(grains, 60, 400) * 0.6
    hit = cracks + body
    return _stereo(hit, hit)


def clink(rng: np.random.Generator, size: str = "plate") -> np.ndarray:
    """China or cutlery: a strike into a few bright, slightly inharmonic partials."""

    n = int(0.9 * SR)
    f0 = rng.uniform(1700, 2600) if size == "plate" else rng.uniform(3200, 4800)
    burst = np.zeros(n)
    k = int(0.0015 * SR)
    burst[:k] = rng.standard_normal(k)
    ratios = (1.0, 2.32, 4.25, 6.63) if size == "plate" else (1.0, 2.76, 5.4)
    decay = 0.2 if size == "plate" else 0.12
    modes = [(f0 * r, decay / (1 + i * 1.2), 1 / (1 + i)) for i, r in enumerate(ratios)]
    tone = _resonate(burst, modes)
    tone /= np.max(np.abs(tone)) + 1e-9
    if size == "plate":
        # Set down on a wooden table: a soft knock under the china.
        base = rng.uniform(120, 170)
        thud = _resonate(burst, [(base, 0.05, 1.0), (base * 2.4, 0.03, 0.5)])
        hit = tone * 0.45 + thud / (np.max(np.abs(thud)) + 1e-9)
    else:
        hit = tone
    return _stereo(hit, np.roll(hit, int(0.0004 * SR)))


def whisk(rng: np.random.Generator, seconds: float = 1.6) -> np.ndarray:
    """A whisk in a bowl: quick metal ticks with a soft swish."""

    n = int(seconds * SR)
    out = np.zeros(n)
    rate = rng.uniform(7, 10)
    t = 0.0
    while t < seconds - 0.1:
        i = int(t * SR)
        tick = clink(rng, "fork")[:, 0][: int(0.08 * SR)] * rng.uniform(0.15, 0.35)
        out[i : i + len(tick)] += tick[: n - i]
        t += 1 / rate * rng.uniform(0.85, 1.15)
    swish = _band(rng.standard_normal(n), 1500, 6000) * 0.05
    swish *= 0.5 + 0.5 * np.sin(2 * np.pi * rate * np.arange(n) / SR) ** 2
    env = np.clip(np.arange(n) / (0.05 * SR), 0, 1) * np.clip((n - np.arange(n)) / (0.2 * SR), 0, 1)
    x = (out + swish) * env
    return _stereo(x, np.roll(x, int(0.002 * SR)))


def pour(rng: np.random.Generator, seconds: float = 1.8) -> np.ndarray:
    """Liquid poured into a glass or pan: a bubbly stream whose pitch rises as it fills."""

    n = int(seconds * SR)
    t = np.arange(n) / SR
    fill = t / seconds
    at = _events(n, 380, rng)
    bubbles = [
        _bubble(rng.uniform(700, 1700) * (1 + 1.2 * fill[i]), rng, rng.lognormal(-0.3, 0.5))
        for i in at
    ]
    stream = _scatter(n, at, bubbles)
    noise = rng.standard_normal(n)
    centre = 500 * (1 + 1.6 * fill)
    # A rising resonance: band-pass the noise in short windows around the moving centre.
    body = np.zeros(n)
    w = int(0.05 * SR)
    for s in range(0, n, w // 2):
        seg = noise[s : s + w]
        if len(seg) < 64:
            break
        c = centre[min(s + w // 2, n - 1)]
        part = _band(seg, c * 0.7, c * 1.4) * np.hanning(len(seg))
        body[s : s + len(seg)] += part
    env = np.clip(t / 0.06, 0, 1) * np.clip((seconds - t) / 0.25, 0, 1)
    x = (stream * 0.6 + body * 0.25) * env
    return _stereo(x, np.roll(x, int(0.0015 * SR)))


def egg_crack(rng: np.random.Generator) -> np.ndarray:
    """An egg tapped on a bowl's edge and cracked open."""

    n = int(0.6 * SR)
    tap = clink(rng, "plate")[:, 0][:n] * 0.35
    crack_at = int(rng.uniform(0.12, 0.2) * SR)
    g = int(0.05 * SR)
    crack = np.zeros(n)
    crack[crack_at : crack_at + g] = (
        rng.standard_normal(g) * (rng.random(g) < 0.4) * np.exp(-np.arange(g) / (g / 4))
    )
    crack = _band(crack, 1500, 7000)
    x = tap / (np.max(np.abs(tap)) + 1e-9) * 0.5 + crack / (np.max(np.abs(crack)) + 1e-9)
    return _stereo(x, x)


def smash(rng: np.random.Generator) -> np.ndarray:
    """China hitting a hard floor: the knock, the break, then pieces skittering to a stop."""

    n = int(1.25 * SR)
    out = np.zeros((n, 2))
    k = int(0.002 * SR)
    burst = np.zeros(int(0.3 * SR))
    burst[:k] = rng.standard_normal(k)
    base = rng.uniform(140, 200)
    knock = _resonate(burst, [(base, 0.035, 1.0), (base * 2.6, 0.02, 0.6)])
    out[: len(knock)] += (knock / (np.max(np.abs(knock)) + 1e-9) * 0.55)[:, None]
    g = int(0.09 * SR)
    crack = _band(rng.standard_normal(g) * np.exp(-np.arange(g) / (g / 5)), 1800, 9000)
    out[:g] += (crack / (np.max(np.abs(crack)) + 1e-9) * 0.8)[:, None]
    # The pieces: many at once, then fewer, smaller and quieter as they come to rest.
    for _ in range(int(rng.integers(26, 38))):
        at = min(rng.exponential(0.16), 0.95) + 0.004
        i = int(at * SR)
        length = min(int(rng.uniform(0.05, 0.16) * SR), n - i)
        hit = np.zeros(length)
        hit[: min(48, length)] = rng.standard_normal(min(48, length))
        f0 = rng.uniform(2100, 5200)
        ring = _resonate(
            hit,
            [
                (f0 * r, rng.uniform(0.012, 0.045), 1 / (1 + j))
                for j, r in enumerate((1, 1.83, 2.71))
            ],
        )
        ring /= np.max(np.abs(ring)) + 1e-9
        pan = rng.uniform(0.25, 0.75)
        gain = rng.uniform(0.12, 0.42) * np.exp(-at / 0.45)
        out[i : i + length, 0] += ring * gain * (1 - pan) * 2
        out[i : i + length, 1] += ring * gain * pan * 2
    return out


def zap(rng: np.random.Generator) -> np.ndarray:
    """A loose wire: a handful of dry snaps close together, each with a rasp of mains buzz."""

    n = int(0.5 * SR)
    out = np.zeros((n, 2))
    at = 0.0
    for _ in range(int(rng.integers(3, 6))):
        i = int(at * SR)
        length = min(int(rng.uniform(0.03, 0.09) * SR), n - i)
        t = np.arange(length) / SR
        rasp = np.clip(np.sin(2 * np.pi * 100 * t + rng.uniform(0, 6)) * 6, 0, 1)
        snap = _band(rng.standard_normal(length) * np.exp(-t / 0.004), 1200, 5500, order=6)
        buzz = _band(rng.standard_normal(length) * rasp * np.exp(-t / 0.03), 700, 3800, order=6)
        x = snap / (np.max(np.abs(snap)) + 1e-9) + 0.45 * buzz / (np.max(np.abs(buzz)) + 1e-9)
        pan = rng.uniform(0.35, 0.65)
        gain = rng.uniform(0.5, 1.0)
        out[i : i + length, 0] += x * gain * (1 - pan) * 2
        out[i : i + length, 1] += x * gain * pan * 2
        at += rng.uniform(0.04, 0.12)
        if at > 0.4:
            break
    return out


def boom(rng: np.random.Generator) -> np.ndarray:
    """Something going up in a puff of smoke: a deep thump, the blast, bits raining down."""

    n = int(1.6 * SR)
    t = np.arange(n) / SR
    pitch = 52 + 130 * np.exp(-t / 0.06)
    thump = np.sin(2 * np.pi * np.cumsum(pitch) / SR) * np.exp(-t / 0.12)
    sides = []
    for _ in range(2):
        blast = _band(rng.standard_normal(n), 180, 1500)  # what a phone's speaker can play
        blast *= np.clip(t / 0.004, 0, 1) * np.exp(-t / 0.19)
        bits = np.zeros(n)
        at = _events(n, 70, rng)
        bits[at] = rng.lognormal(0, 0.6, len(at)) * np.exp(-t[at] / 0.5) * (t[at] > 0.12)
        bits = _band(bits, 900, 5000, order=2)
        sides.append(
            thump * 0.55
            + blast / (np.max(np.abs(blast)) + 1e-9) * 1.3
            + bits / (np.max(np.abs(bits)) + 1e-9) * 0.16
        )
    return np.tanh(_stereo(*sides) * 1.3)


def spray(rng: np.random.Generator) -> np.ndarray:
    """One squeeze of a spray bottle: the trigger, then a short breath of mist."""

    n = int(0.34 * SR)
    t = np.arange(n) / SR
    env = np.clip((t - 0.02) / 0.025, 0, 1) * np.exp(-np.clip(t - 0.05, 0, None) / 0.07)
    click = _band(rng.standard_normal(n) * np.exp(-t / 0.002), 900, 5000)
    click /= np.max(np.abs(click)) + 1e-9
    mist = [_band(rng.standard_normal(n), 1800, 5200, order=6) * env for _ in range(2)]
    return _stereo(
        *(0.25 * click + 0.6 * m / (np.max(np.abs(m)) + 1e-9) for m in mist),
    )


def splat(rng: np.random.Generator) -> np.ndarray:
    """Something soft and wet meeting the floor: a dull slap, then the drops round it."""

    n = int(0.6 * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    low = _band(noise * np.exp(-t / 0.03), 90, 420)
    wet = _band(noise * np.exp(-t / 0.05), 500, 2600)
    out = low / (np.max(np.abs(low)) + 1e-9) * 0.8 + wet / (np.max(np.abs(wet)) + 1e-9) * 0.6
    for _ in range(int(rng.integers(7, 13))):
        drop = _bubble(rng.uniform(500, 1500), rng, 0.16)
        at = int((0.05 + rng.exponential(0.09)) * SR)
        if at + len(drop) < n:
            out[at : at + len(drop)] += drop
    return _stereo(out, np.roll(out, int(0.0005 * SR)))


def footstep(rng: np.random.Generator, *, soft: bool = False) -> np.ndarray:
    """One shoe coming down: heel, then sole. On grass or sand there is only the brush of it."""

    n = int(0.2 * SR)
    out = np.zeros(n)
    k = int(0.004 * SR)
    burst = np.zeros(n)
    burst[:k] = rng.standard_normal(k) * np.hanning(k)
    base = rng.uniform(85, 125)
    heel = _resonate(burst, [(base, 0.03, 1.0), (base * 2.3, 0.018, 0.5), (base * 5.2, 0.008, 0.2)])
    out += heel / (np.max(np.abs(heel)) + 1e-9) * (0.35 if soft else 0.8)
    late = int(rng.uniform(0.028, 0.045) * SR)
    g = int((0.11 if soft else 0.045) * SR)
    shape = np.hanning(2 * g)[g:] * np.linspace(0.4, 1, g) ** 0.5
    grains = rng.standard_normal(g) * (rng.random(g) < (0.35 if soft else 1.0)) * shape
    sole = _band(grains, 900 if soft else 500, 5200 if soft else 2600)
    out[late : late + g] += sole / (np.max(np.abs(sole)) + 1e-9) * (0.8 if soft else 0.3)
    return _stereo(out, np.roll(out, int(0.0004 * SR)))


def clap(rng: np.random.Generator, *, one_hand: bool = False) -> np.ndarray:
    """Two palms meeting (or one on a forehead): a cupped pop of air with a bright edge."""

    n = int(0.16 * SR)
    noise = rng.standard_normal(n)
    t = np.arange(n) / SR
    body = _band(noise * np.exp(-t / 0.012), 700, 1900 if one_hand else 2800)
    edge = _band(noise * np.exp(-t / 0.0035), 2500, 9000)
    hit = body / (np.max(np.abs(body)) + 1e-9)
    hit += edge / (np.max(np.abs(edge)) + 1e-9) * (0.25 if one_hand else 0.5)
    return _stereo(hit, np.roll(hit, int(0.0003 * SR)))


# ---- the catalogue ---------------------------------------------------------------------


@dataclass(frozen=True)
class Recipe:
    kind: str  # "bed" or "hit"
    make: Callable[[np.random.Generator], np.ndarray]
    title: str


BED_SECONDS = 10.0

RECIPES: dict[str, Recipe] = {
    "sizzle": Recipe("bed", lambda r: sizzle(BED_SECONDS, r, r.uniform(0.8, 1.2)), "Oil sizzling"),
    "simmer": Recipe("bed", lambda r: simmer(BED_SECONDS, r), "Pot simmering"),
    "boil": Recipe("bed", lambda r: simmer(BED_SECONDS, r, boil=True), "Water at a rolling boil"),
    "stir": Recipe("bed", lambda r: stir(BED_SECONDS, r), "Spoon stirring a pan"),
    "running water": Recipe("bed", lambda r: running_water(BED_SECONDS, r), "Tap running"),
    "fire": Recipe("bed", lambda r: fire(BED_SECONDS, r), "Fire crackling"),
    "rain": Recipe("bed", lambda r: rain(BED_SECONDS, r), "Rain on a window"),
    "room": Recipe("bed", lambda r: room(BED_SECONDS, r), "Quiet room air"),
    "wind": Recipe("bed", lambda r: wind(BED_SECONDS, r), "Breeze outside"),
    "waves": Recipe("bed", lambda r: waves(BED_SECONDS, r), "Waves on a shore"),
    "birds": Recipe("bed", lambda r: birds(BED_SECONDS, r), "Birds outside"),
    "night": Recipe("bed", lambda r: night(BED_SECONDS, r), "Crickets at night"),
    "city": Recipe("bed", lambda r: city(BED_SECONDS, r), "City street"),
    "crowd": Recipe("bed", lambda r: crowd(BED_SECONDS, r), "People murmuring"),
    "clock": Recipe("bed", lambda r: clock(BED_SECONDS, r), "Clock ticking"),
    "page turn": Recipe("hit", page_turn, "Page turning"),
    "chop": Recipe("hit", chop, "Knife chop on a board"),
    "crunch": Recipe("hit", crunch, "Crispy bite"),
    "clink": Recipe("hit", lambda r: clink(r, "plate"), "Plate clink"),
    "cutlery": Recipe("hit", lambda r: clink(r, "fork"), "Fork on a plate"),
    "whisk": Recipe("hit", whisk, "Whisking in a bowl"),
    "pour": Recipe("hit", pour, "Pouring"),
    "egg crack": Recipe("hit", egg_crack, "Egg cracking"),
    "smash": Recipe("hit", smash, "China smashing on the floor"),
    "splat": Recipe("hit", splat, "Something soft hitting the floor"),
    "zap": Recipe("hit", zap, "Sparks from a loose wire"),
    "boom": Recipe("hit", boom, "Something blowing up"),
    "spray": Recipe("hit", spray, "One squeeze of a spray bottle"),
    "step": Recipe("hit", footstep, "Footstep on a hard floor"),
    "soft step": Recipe("hit", lambda r: footstep(r, soft=True), "Footstep on grass"),
    "clap": Recipe("hit", clap, "One clap"),
    "slap": Recipe("hit", lambda r: clap(r, one_hand=True), "A palm on a forehead"),
}


def make(name: str, seed: str) -> np.ndarray:
    """A finished, levelled stereo sound: beds at a steady level, hits peaking at -3 dBFS."""

    recipe = RECIPES[name]
    x = recipe.make(_rng(f"{name}|{seed}"))
    x = x - x.mean(axis=0, keepdims=True)
    # Soft edges: no clicks at the start or end of a hit.
    edge = min(int(0.002 * SR), len(x) // 4)
    x[:edge] *= np.linspace(0, 1, edge)[:, None]
    x[-edge * 4 :] *= np.linspace(1, 0, edge * 4)[:, None]
    if recipe.kind == "bed":
        rms = float(np.sqrt(np.mean(x**2))) or 1.0
        x = x * (10 ** (-20 / 20) / rms)
        peak = float(np.max(np.abs(x)))
        if peak > 0.89:  # rare spits: tame them rather than clip
            x = np.tanh(x / 0.89) * 0.89
    else:
        x = _small_room(x, _rng(f"room|{name}|{seed}"))
        x = x * (10 ** (-3 / 20) / (float(np.max(np.abs(x))) or 1.0))
    return x.astype(np.float32)


def _small_room(x: np.ndarray, rng: np.random.Generator, wet: float = 0.18) -> np.ndarray:
    """Put a dry one-shot in a small kitchen: a few early reflections and a short, dark tail.
    Bone-dry synthetic hits are what make them sound fake; real ones always carry the room."""
    n_ir = int(0.28 * SR)
    t = np.arange(n_ir) / SR
    out = np.zeros((len(x) + n_ir, 2))
    out[: len(x)] += x
    for c in range(2):
        ir = rng.standard_normal(n_ir) * np.exp(-t / 0.07)
        ir = _band(ir, 150, 5000, order=2)  # walls soak up the very top and bottom
        for delay, gain in ((0.006, 0.5), (0.011, 0.35), (0.017, 0.25)):  # nearby surfaces
            k = int((delay + rng.uniform(0, 0.002)) * SR)
            ir[k] += gain
        ir /= np.sqrt(np.sum(ir**2)) or 1.0
        n = len(x) + n_ir
        size = 1 << (n - 1).bit_length()
        wet_c = np.fft.irfft(np.fft.rfft(x[:, c], size) * np.fft.rfft(ir, size), size)[:n]
        out[:, c] += wet * wet_c
    fade = min(int(0.05 * SR), len(out) // 4)
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return out


def write_wav(samples: np.ndarray, out: Path) -> Path:
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return out
