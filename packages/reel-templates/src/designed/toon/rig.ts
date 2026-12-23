/**
 * The drawing maths behind the drawn cast: colours that shade themselves, limbs that bend like
 * limbs instead of hinged pills, and the light a place throws on whoever stands in it.
 * Everything here is a pure function, so any frame can be drawn on its own.
 */
import { createContext, useContext } from 'react';

export type Pt = [number, number];

const DEG = Math.PI / 180;
export const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
export const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));
export const smooth = (x: number) => {
  const t = clamp(x, 0, 1);
  return t * t * (3 - 2 * t);
};
/** A move that starts gently, overshoots a touch and settles: how weight actually moves. */
export const settle = (u: number, speed = 1) => {
  if (u <= 0) return 0;
  const x = u * speed;
  return 1 - Math.exp(-10 * x) * (Math.cos(11 * x) + (10 / 11) * Math.sin(11 * x));
};

// ---- colour ------------------------------------------------------------------------------

function rgb(hex: string): [number, number, number] {
  const m = /^#([0-9a-f]{6}|[0-9a-f]{3})/i.exec(hex);
  if (!m) return [128, 128, 128];
  const h = m[1]!.length === 3 ? m[1]!.split('').map((c) => c + c).join('') : m[1]!;
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number];
}
export function mix(a: string, b: string, k: number): string {
  const [x, y] = [rgb(a), rgb(b)];
  return `#${x.map((v, i) => Math.round(clamp(lerp(v, y[i]!, k), 0, 255)).toString(16).padStart(2, '0')).join('')}`;
}
export const lum = (c: string) => {
  const [r, g, b] = rgb(c);
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
};
/** The same colour in shadow: darker and a little cooler, never just greyed. */
export const shade = (c: string, k = 0.24) => mix(c, mix(c, '#1c1440', 0.72), k * 1.6);
/** The same colour catching light: paler and a little warmer. */
export const tintUp = (c: string, k = 0.2) => mix(c, '#fff3da', k);

// ---- light -------------------------------------------------------------------------------

export interface Light {
  /** Which side of the frame the light comes from. */
  from: -1 | 1;
  /** A colour everything in the place takes on, and how much (0..1). */
  ambient?: string;
  amount?: number;
  /** A bright edge on the lit side (a lamp at night, a low sun). */
  rim?: string;
}
export const DAYLIGHT: Light = { from: -1 };
export const LightContext = createContext<Light>(DAYLIGHT);
export const useLight = () => useContext(LightContext);
export const lit = (c: string, l: Light) => (l.ambient && l.amount ? mix(c, l.ambient, l.amount) : c);

// ---- limbs -------------------------------------------------------------------------------

/** Two bones from `s` reaching for `to`; `bend` picks the side the joint goes. */
export function joint(s: Pt, to: Pt, a: number, b: number, bend: number): { j: Pt; end: Pt } {
  const dx = to[0] - s[0];
  const dy = to[1] - s[1];
  const raw = Math.hypot(dx, dy) || 0.001;
  const d = clamp(raw, Math.abs(a - b) + 2, a + b - 0.6);
  const ux = dx / raw;
  const uy = dy / raw;
  const along = (a * a - b * b + d * d) / (2 * d);
  const up = Math.sqrt(Math.max(0, a * a - along * along)) * bend;
  return { j: [s[0] + ux * along - uy * up, s[1] + uy * along + ux * up], end: [s[0] + ux * d, s[1] + uy * d] };
}

/** Points along a bent limb, the joint rounded off like flesh, with a 0..1 position each. */
export function limbLine(s: Pt, j: Pt, e: Pt, round = 0.42): Array<{ p: Pt; k: number }> {
  const at = (a: Pt, b: Pt, k: number): Pt => [lerp(a[0], b[0], k), lerp(a[1], b[1], k)];
  const a = at(j, s, round);
  const b = at(j, e, round);
  const out: Array<{ p: Pt; k: number }> = [];
  for (let i = 0; i <= 3; i++) out.push({ p: at(s, a, i / 3), k: (0.5 * (1 - round) * i) / 3 });
  for (let i = 1; i <= 7; i++) {
    const t = i / 8;
    out.push({ p: at(at(a, j, t), at(j, b, t), t), k: 0.5 * (1 - round) + round * t });
  }
  for (let i = 0; i <= 3; i++) out.push({ p: at(b, e, i / 3), k: 0.5 * (1 + round) + (0.5 * (1 - round) * i) / 3 });
  return out;
}

const r1 = (n: number) => Math.round(n * 10) / 10;

export interface Tube {
  /** The whole limb, tapered, with round ends. */
  body: string;
  /** The strip of it that falls in shadow, and the thin strip that catches the light. */
  dark: string;
  rim: string;
  /** Its outline, left open where it joins the body on the side facing `inward`. */
  edge: string;
}

/** A tapered tube along part of a line (`from`..`to`), `w0` wide at the start, `w1` at the end. */
export function tube(line: Array<{ p: Pt; k: number }>, w0: number, w1: number, lightX: number, from = 0, to = 1, inward = 0): Tube {
  const cut: Array<{ p: Pt; k: number }> = [];
  const point = (k: number) => {
    let i = 1;
    while (i < line.length - 1 && line[i]!.k < k) i += 1;
    const a = line[i - 1]!;
    const b = line[i]!;
    const q = clamp((k - a.k) / Math.max(1e-6, b.k - a.k), 0, 1);
    return { p: [lerp(a.p[0], b.p[0], q), lerp(a.p[1], b.p[1], q)] as Pt, k };
  };
  cut.push(point(from));
  for (const q of line) if (q.k > from + 1e-4 && q.k < to - 1e-4) cut.push(q);
  cut.push(point(to));
  const n = cut.length;
  const norm = cut.map((_, i): Pt => {
    const a = cut[Math.max(0, i - 1)]!.p;
    const b = cut[Math.min(n - 1, i + 1)]!.p;
    const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    return [-(b[1] - a[1]) / l, (b[0] - a[0]) / l];
  });
  const rad = cut.map((q) => lerp(w0, w1, q.k) / 2);
  const off = (i: number, k: number) => `${r1(cut[i]!.p[0] + norm[i]![0] * rad[i]! * k)} ${r1(cut[i]!.p[1] + norm[i]![1] * rad[i]! * k)}`;
  const side = (k: number) => cut.map((_, i) => off(i, k));
  const back = (k: number) => side(k).reverse();
  const cap = (i: number) => `A${r1(rad[i]!)} ${r1(rad[i]!)} 0 0 0 `;
  // The side facing away from the light (light comes from above and from `lightX`).
  const score = norm.reduce((sum, v) => sum + v[0] * lightX - v[1] * 0.6, 0);
  const away = score > 0 ? -1 : 1;
  const inner = norm[0]![0] * inward >= 0 ? 1 : -1;
  const joined = cut.map((q, i) => (q.k >= 0.15 ? off(i, inner) : '')).filter(Boolean);
  return {
    body: `M${side(1).join('L')}${cap(n - 1)}${off(n - 1, -1)}L${back(-1).join('L')}${cap(0)}${off(0, 1)}Z`,
    dark: `M${side(away).join('L')}L${back(away * 0.22).join('L')}Z`,
    edge: `M${joined.join('L')}A${r1(rad[n - 1]!)} ${r1(rad[n - 1]!)} 0 0 ${inner > 0 ? 0 : 1} ${off(n - 1, -inner)}L${back(-inner).join('L')}`,
    rim: `M${side(-away).join('L')}L${back(-away * 0.74).join('L')}Z`,
  };
}

export const angleOf = (a: Pt, b: Pt) => Math.atan2(b[1] - a[1], b[0] - a[0]) / DEG;
export const turn = (p: Pt, about: Pt, degrees: number): Pt => {
  const c = Math.cos(degrees * DEG);
  const s = Math.sin(degrees * DEG);
  const x = p[0] - about[0];
  const y = p[1] - about[1];
  return [about[0] + x * c - y * s, about[1] + x * s + y * c];
};
export const pathOf = (...n: Array<string | number>) => n.map((v) => (typeof v === 'number' ? r1(v) : v)).join(' ');
