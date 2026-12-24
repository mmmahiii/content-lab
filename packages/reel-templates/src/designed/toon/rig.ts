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
  /** The inks a place is printed in, dark to light, and how much of it is only those. */
  grade?: { ramp: [string, string, string]; k: number };
}
export const DAYLIGHT: Light = { from: -1 };
export const LightContext = createContext<Light>(DAYLIGHT);
export const useLight = () => useContext(LightContext);
export function lit(c: string, l: Light): string {
  const seen = l.ambient && l.amount ? mix(c, l.ambient, l.amount) : c;
  if (!l.grade) return seen;
  const [dark, middle, light] = l.grade.ramp;
  const [at, half] = [lum(seen), lum(middle)];
  return mix(seen, at < half ? mix(dark, middle, at / half) : mix(middle, light, (at - half) / (1 - half)), l.grade.k);
}
const hueOf = (c: string): [number, number] => {
  const [r, g, b] = rgb(c).map((v) => v / 255) as [number, number, number];
  const [hi, lo] = [Math.max(r, g, b), Math.min(r, g, b)];
  const d = hi - lo;
  if (d < 0.02) return [0, 0];
  const h = hi === r ? ((g - b) / d + 6) % 6 : hi === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [h * 60, hi ? d / hi : 0];
};
/** How far apart two colours are round the wheel, 0..1; greys are never far from anything. */
const apart = (a: string, b: string) => {
  const [[x, p], [y, q]] = [hueOf(a), hueOf(b)];
  const d = Math.abs(x - y) % 360;
  return ((d > 180 ? 360 - d : d) / 180) * Math.min(1, 2 * p, 2 * q);
};
/** Three inks out of a reel's colours for its places: dark, a middle that isn't the lead's own colour, and paper. */
export function inks(palette: string[], lead?: string): [string, string, string] {
  const by = [...palette].sort((a, b) => lum(a) - lum(b));
  const [first, last] = [by[0] ?? '#1c1a2b', by[by.length - 1] ?? '#fff6e6'];
  const dark = lum(first) > 0.25 ? mix(first, '#14121f', 0.7) : first;
  const paper = lum(last) < 0.72 ? mix(last, '#fff8ea', 0.65) : last;
  const middles = by.filter((c) => lum(c) > 0.16 && lum(c) < 0.72);
  const score = (c: string) => hueOf(c)[1] * 0.6 - Math.abs(lum(c) - 0.42) + (lead ? apart(c, lead) * 1.6 : 0);
  const middle = middles.sort((a, b) => score(b) - score(a))[0] ?? mix(dark, paper, 0.45);
  return [dark, middle, paper];
}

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
  for (let i = 1; i <= 11; i++) {
    // Most of the turn happens in the middle, so that is where the points go.
    const u = i / 6 - 1;
    const t = 0.5 + 0.5 * u * (0.35 + 0.65 * Math.abs(u));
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

/** On the inside of a sharp bend an offset line crosses itself: cut the loop off where it does. */
function unknot(pts: Pt[]): Pt[] {
  for (let i = 0; i < pts.length - 3; i++) {
    for (let j = pts.length - 2; j > i + 1; j--) {
      const [a, b, c, d] = [pts[i]!, pts[i + 1]!, pts[j]!, pts[j + 1]!];
      const den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0]);
      if (Math.abs(den) < 1e-6) continue;
      const u = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den;
      const v = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / den;
      if (u < 0 || u > 1 || v < 0 || v > 1) continue;
      return [...pts.slice(0, i + 1), [a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1])], ...unknot(pts.slice(j + 1))];
    }
  }
  return pts;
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
  // Which way the limb bends and by how much, and how long it is.
  const [u, v] = [norm[0]!, norm[n - 1]!];
  const turned = Math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]);
  const long = cut.slice(1).reduce((sum, q, i) => sum + Math.hypot(q.p[0] - cut[i]!.p[0], q.p[1] - cut[i]!.p[1]), 0);
  const strip = (k: number, reverse = false) => {
    const all = cut.map((q, i): Pt => [q.p[0] + norm[i]![0] * rad[i]! * k, q.p[1] + norm[i]![1] * rad[i]! * k]);
    // Folded so tight that the inside of the bend has no room for a strip at all.
    if (k * turned > 0 && (Math.abs(k) * rad[Math.floor(n / 2)]!) / Math.max(0.01, Math.tan((Math.PI - Math.abs(turned)) / 2)) > long * 0.42) return '';
    const pts = unknot(all);
    return (reverse ? pts.reverse() : pts).map((p) => `${r1(p[0])} ${r1(p[1])}`).join('L');
  };
  const ribbon = (outer: number, within: number) => {
    const [a, b] = [strip(outer), strip(within, true)];
    return a && b ? `M${a}L${b}Z` : '';
  };
  // The side facing away from the light (light comes from above and from `lightX`).
  const score = norm.reduce((sum, v) => sum + v[0] * lightX - v[1] * 0.6, 0);
  const away = score > 0 ? -1 : 1;
  const inner = norm[0]![0] * inward >= 0 ? 1 : -1;
  const joined = cut.map((q, i) => (q.k >= 0.15 ? off(i, inner) : '')).filter(Boolean);
  return {
    body: `M${side(1).join('L')}${cap(n - 1)}${off(n - 1, -1)}L${back(-1).join('L')}${cap(0)}${off(0, 1)}Z`,
    dark: ribbon(away, away * 0.22),
    edge: `M${joined.join('L')}A${r1(rad[n - 1]!)} ${r1(rad[n - 1]!)} 0 0 ${inner > 0 ? 0 : 1} ${off(n - 1, -inner)}L${back(-inner).join('L')}`,
    rim: ribbon(-away, -away * 0.74),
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
