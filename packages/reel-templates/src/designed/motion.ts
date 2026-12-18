/** Motion maths for designed reels: easing, entrances, idles and exits, all pure functions of time. */
import type { Effect, Exit, Idle } from './schema';

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
export const easeOut = (x: number) => 1 - (1 - clamp01(x)) ** 3;
export const easeInOut = (x: number) => {
  const t = clamp01(x);
  return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
};
export const backOut = (x: number) => {
  const t = clamp01(x);
  const c = 1.9;
  return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2;
};
export const elasticOut = (x: number) => {
  const t = clamp01(x);
  if (t === 0 || t === 1) return t;
  return 2 ** (-10 * t) * Math.sin((t * 10 - 0.75) * ((2 * Math.PI) / 3)) + 1;
};
export const bounceOut = (x: number) => {
  let t = clamp01(x);
  const n = 7.5625;
  const d = 2.75;
  if (t < 1 / d) return n * t * t;
  if (t < 2 / d) return n * (t -= 1.5 / d) * t + 0.75;
  if (t < 2.5 / d) return n * (t -= 2.25 / d) * t + 0.9375;
  return n * (t -= 2.625 / d) * t + 0.984375;
};

/** Deterministic pseudo-random numbers from a string seed. */
export function rng(seed: string | number): () => number {
  let h = 2166136261;
  const s = String(seed);
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return () => {
    h += 0x6d2b79f5;
    let t = h;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export interface Look {
  opacity: number;
  tx: number;
  ty: number;
  scale: number;
  sx: number;
  sy: number;
  rot: number;
  rotX: number;
  rotY: number;
  skew: number;
  blur: number;
  /** clip-path inset fractions (top right bottom left) or circle radius % */
  clip?: string;
  /** brightness multiplier for flicker */
  bright: number;
}

export const REST: Look = {
  opacity: 1,
  tx: 0,
  ty: 0,
  scale: 1,
  sx: 1,
  sy: 1,
  rot: 0,
  rotX: 0,
  rotY: 0,
  skew: 0,
  blur: 0,
  bright: 1,
};

/** Effects that animate per unit (word / letter / line) rather than the whole block. */
export const UNIT_OF: Partial<Record<Effect, 'word' | 'letter' | 'line'>> = {
  'word-pop': 'word',
  'word-rise': 'word',
  'word-slam': 'word',
  'word-blur': 'word',
  'letter-cascade': 'letter',
  'letter-flip': 'letter',
  'letter-rain': 'letter',
  wave: 'letter',
  'split-lines': 'line',
  'line-stagger': 'line',
};

/** The look of one unit `p` of the way (0..1) through its entrance. */
export function enter(effect: Effect, p: number, unitIndex = 0, seed = 0): Look {
  const l: Look = { ...REST };
  if (effect === 'none' || p >= 1) return l;
  const e = easeOut(p);
  switch (effect) {
    case 'settle':
      l.scale = 1.06 - 0.06 * e;
      break;
    case 'fade':
      l.opacity = e;
      break;
    case 'rise':
    case 'word-rise':
    case 'line-stagger':
      l.opacity = clamp01(p * 2);
      l.ty = 60 * (1 - e);
      break;
    case 'drop':
      l.opacity = clamp01(p * 2);
      l.ty = -140 * (1 - bounceOut(p));
      break;
    case 'slide-left':
      l.tx = 900 * (1 - easeOut(p));
      break;
    case 'slide-right':
      l.tx = -900 * (1 - easeOut(p));
      break;
    case 'slide-up':
      l.ty = 700 * (1 - easeOut(p));
      break;
    case 'slide-down':
      l.ty = -700 * (1 - easeOut(p));
      break;
    case 'pop':
    case 'word-pop':
      l.opacity = clamp01(p * 3);
      l.scale = 0.3 + 0.7 * backOut(p);
      break;
    case 'slam':
    case 'word-slam':
      l.opacity = clamp01(p * 4);
      l.scale = 1 + 1.6 * (1 - easeOut(p)) ** 2;
      l.blur = 10 * (1 - e);
      break;
    case 'zoom-out':
      l.opacity = clamp01(p * 2);
      l.scale = 2.4 - 1.4 * e;
      break;
    case 'blur-in':
    case 'word-blur':
      l.opacity = e;
      l.blur = 24 * (1 - e);
      l.scale = 1.04 - 0.04 * e;
      break;
    case 'letter-cascade':
      l.opacity = clamp01(p * 2);
      l.ty = -50 * (1 - backOut(p));
      l.rot = 18 * (1 - e) * (unitIndex % 2 ? 1 : -1);
      break;
    case 'letter-flip':
      l.opacity = clamp01(p * 2);
      l.rotX = 90 * (1 - e);
      break;
    case 'letter-rain': {
      const r = rng(seed * 997 + unitIndex)();
      l.opacity = clamp01(p * 2);
      l.ty = -(300 + 500 * r) * (1 - bounceOut(p));
      break;
    }
    case 'wave':
      l.opacity = clamp01(p * 2);
      l.ty = 40 * Math.sin(p * Math.PI) * (1 - p);
      l.scale = 0.6 + 0.4 * backOut(p);
      break;
    case 'glitch': {
      const r = rng(Math.floor(p * 14) + seed);
      l.opacity = p < 0.85 ? (r() > 0.3 ? 1 : 0.2) : 1;
      l.tx = (r() - 0.5) * 60 * (1 - p);
      l.skew = (r() - 0.5) * 30 * (1 - p);
      break;
    }
    case 'wipe-right':
      l.clip = `inset(0 ${100 * (1 - easeInOut(p))}% 0 0)`;
      break;
    case 'wipe-up':
      l.clip = `inset(${100 * (1 - easeInOut(p))}% 0 0 0)`;
      break;
    case 'iris':
      l.clip = `circle(${150 * easeOut(p)}% at 50% 50%)`;
      break;
    case 'stamp':
      l.opacity = clamp01(p * 5);
      l.scale = 1 + 0.9 * (1 - easeOut(p)) ** 3;
      l.rot = -8 * (1 - e);
      break;
    case 'spin-in':
      l.opacity = clamp01(p * 2);
      l.rot = -200 * (1 - e);
      l.scale = 0.2 + 0.8 * e;
      break;
    case 'bounce':
      l.opacity = clamp01(p * 3);
      l.ty = -260 * (1 - bounceOut(p));
      break;
    case 'elastic':
      l.opacity = clamp01(p * 3);
      l.sx = elasticOut(p);
      l.sy = 0.4 + 0.6 * elasticOut(p);
      break;
    case 'split-lines':
      l.tx = (unitIndex % 2 ? 1 : -1) * 1000 * (1 - easeOut(p));
      break;
    case 'stretch':
      l.sx = 0.05 + 0.95 * backOut(p);
      l.opacity = clamp01(p * 3);
      break;
    case 'flicker': {
      const steps = [0, 1, 0, 0, 1, 0, 1, 1, 0.4, 1];
      l.opacity = steps[Math.min(steps.length - 1, Math.floor(p * steps.length))] ?? 1;
      break;
    }
    case 'skew-in':
      l.opacity = clamp01(p * 2);
      l.tx = 200 * (1 - e);
      l.skew = -25 * (1 - e);
      break;
    default:
      // typewriter / scramble are handled by the text renderer (characters, not transforms).
      break;
  }
  return l;
}

/** Ongoing motion while a layer is on screen (`t` seconds since it arrived). */
export function idle(kind: Idle | undefined, t: number, seed = 0): Partial<Look> & { hue?: number } {
  switch (kind) {
    case 'float':
      return { ty: 10 * Math.sin(t * 1.6 + seed) };
    case 'pulse':
      return { scale: 1 + 0.035 * Math.sin(t * 5 + seed) };
    case 'wiggle':
      return { rot: 2.4 * Math.sin(t * 7 + seed) };
    case 'shake': {
      const r = rng(Math.floor(t * 24) + seed);
      return { tx: (r() - 0.5) * 9, ty: (r() - 0.5) * 9 };
    }
    case 'breathe':
      return { scale: 1 + 0.015 * t };
    case 'sway':
      return { rot: 3 * Math.sin(t * 1.4 + seed), tx: 6 * Math.sin(t * 1.4 + seed) };
    case 'glow-pulse':
      return { bright: 1 + 0.18 * (0.5 + 0.5 * Math.sin(t * 4 + seed)) };
    case 'jitter': {
      // Stop-motion: a new random pose 8 times a second.
      const r = rng(Math.floor(t * 8) + seed);
      return { tx: (r() - 0.5) * 6, ty: (r() - 0.5) * 6, rot: (r() - 0.5) * 2.4 };
    }
    case 'drift':
      return { tx: 14 * t, ty: -4 * t };
    case 'spin':
      return { rot: 40 * t };
    case 'flicker': {
      const r = rng(Math.floor(t * 12) + seed)();
      return { bright: r > 0.92 ? 0.45 : 1 };
    }
    case 'rainbow':
      return { hue: (t * 90) % 360 };
    default:
      return {};
  }
}

export function exit(kind: Exit | undefined, p: number): Partial<Look> {
  if (!kind || kind === 'none' || p <= 0) return {};
  const e = easeInOut(p);
  switch (kind) {
    case 'fade':
      return { opacity: 1 - e };
    case 'drop':
      return { opacity: 1 - e, ty: 220 * e };
    case 'blur':
      return { opacity: 1 - e, blur: 20 * e };
    case 'zoom':
      return { opacity: 1 - e, scale: 1 + 0.5 * e };
    case 'slide-left':
      return { tx: -1000 * e };
    case 'slide-up':
      return { ty: -900 * e };
    case 'shrink':
      return { scale: 1 - e, opacity: 1 - e * 0.5 };
    default:
      return {};
  }
}

export function combine(a: Look, ...more: Array<Partial<Look> & { hue?: number }>): Look {
  const out = { ...a };
  for (const m of more) {
    if (m.opacity !== undefined) out.opacity *= m.opacity;
    if (m.tx) out.tx += m.tx;
    if (m.ty) out.ty += m.ty;
    if (m.scale !== undefined) out.scale *= m.scale;
    if (m.rot) out.rot += m.rot;
    if (m.blur) out.blur += m.blur;
    if (m.bright !== undefined) out.bright *= m.bright;
    if (m.skew) out.skew += m.skew;
  }
  return out;
}

export function toStyle(l: Look, extraFilter = ''): React.CSSProperties {
  const filters = [
    l.blur > 0.3 ? `blur(${l.blur.toFixed(1)}px)` : '',
    l.bright !== 1 ? `brightness(${l.bright.toFixed(2)})` : '',
    extraFilter,
  ]
    .filter(Boolean)
    .join(' ');
  return {
    opacity: l.opacity,
    transform:
      `translate(${l.tx.toFixed(1)}px, ${l.ty.toFixed(1)}px) scale(${(l.scale * l.sx).toFixed(4)}, ${(l.scale * l.sy).toFixed(4)})` +
      (l.rot ? ` rotate(${l.rot.toFixed(2)}deg)` : '') +
      (l.rotX ? ` perspective(600px) rotateX(${l.rotX.toFixed(1)}deg)` : '') +
      (l.rotY ? ` perspective(600px) rotateY(${l.rotY.toFixed(1)}deg)` : '') +
      (l.skew ? ` skewX(${l.skew.toFixed(1)}deg)` : ''),
    filter: filters || undefined,
    clipPath: l.clip,
  };
}

/** Where a layer is in its life: entrance progress, idle time, exit progress. */
export function lifecycle(
  t: number,
  sceneSeconds: number,
  m: { delay?: number; duration?: number; until?: number; exit?: Exit },
) {
  const delay = Math.max(0, m.delay ?? 0);
  const dur = Math.max(0.05, m.duration ?? 0.5);
  const until = Math.min(sceneSeconds + 1, m.until ?? sceneSeconds + 1);
  const exitDur = 0.35;
  return {
    visible: t >= delay && t < until + (m.exit && m.exit !== 'none' ? exitDur : 0),
    p: (t - delay) / dur,
    since: t - delay,
    exitP: m.exit && m.exit !== 'none' && m.until !== undefined ? (t - until) / exitDur : 0,
  };
}
