/**
 * The pen everything in a drawn world is drawn with: shapes that carry their own outline,
 * shadow side and highlight, in the reel's line style and the place's light. Things.tsx,
 * Furniture.tsx, Outdoors.tsx and Places.tsx are all drawn with it, so a mug, a sofa and the
 * person holding the mug look like one hand drew them.
 */
import React from 'react';
import type { VisualStyle } from '../schema';
import { lineWeight } from '../Style';
import { clamp, lit, lum, mix, shade, tintUp, type Light } from './rig';

type N = React.ReactNode;

export interface Ink {
  /** Outline colour for a part of this colour, and its weight in figure units. */
  edge: (fill: string) => string;
  w: number;
  /** How round corners are, against the usual (0 = square). */
  corner?: number;
}

export function inkOf(style: VisualStyle, line?: string): Ink {
  const lw = lineWeight(style);
  const ink = line ?? style.ink ?? '#1b1b1b';
  return { edge: (fill) => (lw >= 1.4 ? ink : mix(shade(fill, 0.34), ink, 0.55)), w: lw === 0 ? 0 : 1.2 + 3.1 * lw, corner: style.corners === 'sharp' ? 0.15 : style.corners === 'round' ? 1.8 : 1 };
}

export interface LetterStyle {
  font?: string;
  fill?: string;
  /** Largest size allowed. */
  max?: number;
  align?: 'start' | 'middle';
  weight?: number;
  rotate?: number;
  upper?: boolean;
  lines?: number;
}

/** How wide a font's letters are, against its size: near enough to fit words on a sign. */
const WIDE: Record<string, number> = { caveat: 0.42, kalam: 0.5, 'permanent-marker': 0.6, bungee: 0.74, 'archivo-black': 0.66, inter: 0.57, 'vt323': 0.42, 'special-elite': 0.55, playfair: 0.52 };

/** Break words into lines at the largest size that fits the box. */
export function fitWords(text: string, w: number, h: number, font: string, max: number, most = 5): { size: number; lines: string[] } {
  const wide = WIDE[font] ?? 0.58;
  const words = text.trim().split(/\s+/);
  let size = max;
  for (; size > 7; size *= 0.93) {
    const room = Math.max(1, Math.floor(w / (size * wide)));
    const lines: string[] = [];
    for (const word of words) {
      const last = lines[lines.length - 1];
      if (last !== undefined && last.length + 1 + word.length <= room) lines[lines.length - 1] = `${last} ${word}`;
      else lines.push(word);
    }
    if (lines.length <= most && lines.length * size * 1.08 <= h && lines.every((l) => l.length <= room)) return { size, lines };
  }
  return { size, lines: [text] };
}

const COUNT: Record<string, number> = { zero: 0, no: 0, one: 1, two: 2, three: 3, four: 4, five: 5 };
/** "2 stars", "★★☆☆☆", "3/5 stars": how many are lit, out of how many are drawn. */
export function starsIn(text: string): [number, number] | undefined {
  const t = text.trim().toLowerCase();
  if (/^[★☆⭐\s]+$/u.test(t)) {
    const all = [...t].filter((c) => /[★☆⭐]/u.test(c));
    return [all.filter((c) => c !== '☆').length, Math.min(5, all.length)];
  }
  const m = /^(\d|zero|no|one|two|three|four|five)(?:\s*(?:\/|out of|of)\s*(\d|five))?[\s-]*(?:stars?|★|⭐)$/u.exec(t);
  if (!m) return undefined;
  const got = COUNT[m[1]!] ?? Number(m[1]);
  const of = m[2] ? COUNT[m[2]] ?? Number(m[2]) : got || 5;
  return got <= 5 && of <= 5 && of >= got ? [got, of] : undefined;
}

export class Kit {
  readonly t: number;
  readonly L: Light;
  readonly ink: Ink;
  readonly seed: number;
  /** 0..1: lit, open, switched on. */
  readonly on: number;
  readonly says?: string;
  /** A plant: 0 fresh, 1 wilted, a little under 0 when it is thrilled. */
  readonly sag: number;
  /** It has a face on it: leave that part of the drawing plain. */
  readonly plain: boolean;
  private readonly own: string[];
  private readonly id: string;
  /** Drawn mirrored: lettering turns itself back. */
  private readonly mir: boolean;
  private clips = 0;

  constructor(o: { t: number; light: Light; ink: Ink; colors?: string[]; on?: number; says?: string; sag?: number; seed?: number; id: string; mirrored?: boolean; plain?: boolean }) {
    this.plain = !!o.plain;
    this.t = o.t;
    this.L = o.light;
    this.ink = o.ink;
    this.own = o.colors ?? [];
    this.on = o.on ?? 0;
    this.says = o.says;
    this.sag = o.sag ?? 0;
    this.seed = o.seed ?? 0;
    this.id = o.id;
    this.mir = !!o.mirrored;
  }

  /** The same kit without the colours asked for: for the part of a drawing that keeps its own. */
  uncoloured(): Kit {
    return new Kit({ t: this.t, light: this.L, ink: this.ink, on: this.on, sag: this.sag, seed: this.seed, id: `${this.id}u`, mirrored: this.mir, plain: this.plain });
  }
  /** The thing's colour number `i`, or its usual one. */
  c(i: number, usual: string): string {
    return this.own[i] ?? usual;
  }
  /** A steady 0..1 for small differences between two of the same thing. */
  r(n: number): number {
    const x = Math.sin((this.seed + 1) * 127.1 + n * 311.7) * 43758.5453;
    return x - Math.floor(x);
  }
  lit(c: string): string {
    return lit(c, this.L);
  }
  line(fill: string, w = 1) {
    return this.ink.w > 0 && w > 0 ? { stroke: this.ink.edge(this.lit(fill)), strokeWidth: this.ink.w * w, strokeLinejoin: 'round' as const, strokeLinecap: 'round' as const } : {};
  }
  /** A filled shape with its outline. */
  p(d: string, fill: string, w = 1, more?: React.SVGProps<SVGPathElement>): N {
    return <path d={d} fill={this.lit(fill)} {...this.line(fill, w)} {...more} />;
  }
  /** A flat shape with no outline (a detail, a pattern). */
  f(d: string, fill: string, opacity = 1): N {
    return <path d={d} fill={this.lit(fill)} opacity={opacity} />;
  }
  e(x: number, y: number, rx: number, ry: number, fill: string, w = 1): N {
    return <ellipse cx={x} cy={y} rx={rx} ry={ry} fill={this.lit(fill)} {...this.line(fill, w)} />;
  }
  /** A line on its own: a wire, a crease, a stem. */
  s(d: string, color: string, w = 5, opacity = 1): N {
    return <path d={d} fill="none" stroke={this.lit(color)} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" opacity={opacity} />;
  }
  /** A bar, a tube, a handle: a thick line with the outline a shape would have. */
  rod(d: string, color: string, w: number): N {
    const edge = this.ink.w > 0 ? this.ink.edge(this.lit(color)) : undefined;
    return (
      <>
        {edge ? <path data-ink d={d} fill="none" stroke={edge} strokeWidth={w + this.ink.w * 1.6} strokeLinecap="round" strokeLinejoin="round" /> : null}
        {this.s(d, color, w)}
      </>
    );
  }
  /** Shadow and light laid over a shape. */
  dk(d: string, k = 0.2): N {
    return <path d={d} fill="#1c1440" opacity={k} />;
  }
  hi(d: string, k = 0.4): N {
    return <path d={d} fill="#fffaf0" opacity={k} />;
  }
  glow(x: number, y: number, r: number, color: string, k = 0.6): N {
    const id = `${this.id}g${this.clips++}`;
    return (
      <>
        <radialGradient id={id}>
          <stop offset="0" stopColor={color} stopOpacity={k} />
          <stop offset="0.45" stopColor={color} stopOpacity={k * 0.35} />
          <stop offset="1" stopColor={color} stopOpacity={0} />
        </radialGradient>
        <circle cx={x} cy={y} r={r} fill={`url(#${id})`} />
      </>
    );
  }
  /** A box with one side in shadow, a lit top edge and an outline. */
  box(x: number, y: number, w: number, h: number, r: number, fill: string, line = 1): N {
    const side = Math.min(w * 0.26, 60);
    const lx = this.L.from < 0 ? x + w - side : x;
    const flat = this.lit(fill);
    const q = Math.min(r * (this.ink.corner ?? 1), h / 2, w / 2);
    const right = this.L.from < 0;
    return (
      <>
        <rect x={x} y={y} width={w} height={h} rx={q} fill={flat} />
        <path data-shade d={right ? rr(lx, y, side, h, 0, q, q, 0) : rr(lx, y, side, h, q, 0, 0, q)} fill={shade(flat, 0.16)} />
        {h > 26 ? <path data-shade d={rr(x + q * 0.6 + 3, y + 4, w - q * 1.2 - 6, Math.min(7, h * 0.12), 3, 3, 3, 3)} fill="#fffaf0" opacity={0.28} /> : null}
        {this.ink.w > 0 && line > 0 ? <rect x={x} y={y} width={w} height={h} rx={q} fill="none" {...this.line(fill, line)} /> : null}
      </>
    );
  }
  /** Draw `inside` only where `d` is. */
  within(d: string, inside: N): N {
    const id = `${this.id}c${this.clips++}`;
    return (
      <>
        <clipPath id={id}>
          <path d={d} />
        </clipPath>
        <g clipPath={`url(#${id})`}>{inside}</g>
      </>
    );
  }
  /** Lettering that fits a box (x, y is the box's top left). */
  words(text: string | undefined, x: number, y: number, w: number, h: number, o: LetterStyle & { always?: boolean } = {}): N {
    if (!text || (this.plain && !o.always)) return null;
    const stars = starsIn(text);
    if (stars) return this.stars(stars, x, y, w, h, o.max ?? 90);
    const font = o.font ?? 'archivo-black';
    const said = o.upper ? text.toUpperCase() : text;
    const { size, lines } = fitWords(said, w, h, font, o.max ?? 90, o.lines ?? 5);
    const step = size * 1.08;
    const top = y + (h - lines.length * step) / 2 + size * 0.84;
    const mid = o.align === 'start' ? x : x + w / 2;
    const text_ = (
      <text textAnchor={o.align === 'start' ? 'start' : 'middle'} fontFamily={`"cl-${font}", "cl-inter", sans-serif`} fontWeight={o.weight ?? 700} fontSize={size} fill={o.fill ?? '#1d1a22'} transform={o.rotate ? `rotate(${o.rotate} ${x + w / 2} ${y + h / 2})` : undefined}>
        {lines.map((l, i) => (
          <tspan key={i} x={mid} y={top + i * step}>
            {l}
          </tspan>
        ))}
      </text>
    );
    return this.mir ? <g transform={`translate(${2 * x + w} 0) scale(-1 1)`}>{text_}</g> : text_;
  }
  /** A rating is read from its stars, not from the word. */
  stars([got, of]: [number, number], x: number, y: number, w: number, h: number, max: number): N {
    const rows = of > 3 && h > w * 0.62 ? 2 : 1;
    const each = Math.ceil(of / rows);
    const r = Math.min(w / each / 2.1, h / rows / 2.15, max * 0.62);
    return Array.from({ length: of }, (_, i) => {
      const row = Math.floor(i / each);
      const inRow = Math.min(each, of - row * each);
      const cx = x + w / 2 + ((i % each) - (inRow - 1) / 2) * r * 2.08;
      const cy = y + h / 2 + (row - (rows - 1) / 2) * r * 2.08 + r * 0.06;
      const d = Array.from({ length: 10 }, (_, n) => { const a = ((n * 36 - 90) * Math.PI) / 180; const q = n % 2 ? r * 0.44 : r; return `${n ? 'L' : 'M'}${(cx + Math.cos(a) * q).toFixed(1)} ${(cy + Math.sin(a) * q).toFixed(1)}`; }).join('');
      return <React.Fragment key={i}>{this.p(`${d}Z`, i < got ? '#ffc21f' : '#e4e0e8', i < got ? 1 : 0.6)}</React.Fragment>;
    });
  }
  /** Dark or light lettering, whichever reads on this colour. */
  on_(fill: string): string {
    return lum(this.lit(fill)) > 0.42 ? '#1d1a22' : '#fffdf6';
  }
  steam(x: number, y: number, k = 1, big = 1): N {
    return (
      <g>
        {[0, 1, 2].map((i) => {
          const p = (this.t * 0.55 + i / 3) % 1;
          const sx = x + (i - 1) * 13 * big + 5 * Math.sin(this.t * 2 + i);
          return <path key={i} d={`M${sx} ${y - p * 80 * big} q${9 * big} ${-13 * big} 0 ${-26 * big} q${-9 * big} ${-13 * big} 0 ${-26 * big}`} stroke="#fff" strokeWidth={6 * big} fill="none" strokeLinecap="round" opacity={0.6 * k * Math.sin(p * Math.PI)} />;
        })}
      </g>
    );
  }
}

/** A rounded rectangle with its own radius at every corner (clockwise from top left). */
export function rr(x: number, y: number, w: number, h: number, a: number, b = a, c = a, d = a): string {
  return `M${x + a} ${y}H${x + w - b}Q${x + w} ${y} ${x + w} ${y + b}V${y + h - c}Q${x + w} ${y + h} ${x + w - c} ${y + h}H${x + d}Q${x} ${y + h} ${x} ${y + h - d}V${y + a}Q${x} ${y} ${x + a} ${y}Z`;
}
/** A circle or oval as a path, for clipping and holes. */
export const oval = (x: number, y: number, rx: number, ry = rx) => `M${x - rx} ${y}a${rx} ${ry} 0 1 0 ${2 * rx} 0a${rx} ${ry} 0 1 0 ${-2 * rx} 0Z`;
export const up = tintUp;
export const down = shade;
export const blend = mix;
export const hold = clamp;

/** How far a plant hangs now: it stands up over a second once it has had its water. */
export function sagging(layer: { sag?: number; perks?: number }, t: number): number {
  const k = layer.perks === undefined ? 0 : clamp((t - layer.perks) / 1.1, 0, 1);
  return (layer.sag ?? 0) * (1 - k * k * (3 - 2 * k)) - 0.2 * Math.sin(k * Math.PI);
}

/** Where a face goes on a thing that is somebody: from its base middle (y up is negative), how
 *  wide it is, the colour it is drawn on, how far out and how high up the arms start. */
export type FaceSpot = { x?: number; y: number; size: number; on?: string; half?: number; arm?: number };

export interface Thing {
  /** Its face, when it is somebody (toon/alive.ts has the usual place for the rest). */
  face?: FaceSpot;
  /** Its size next to a person 820 tall (drawn a little large, as cartoons do). */
  w: number;
  h: number;
  /** Where a hand holds it, from its base middle (y up is negative). Default: its middle. */
  grip?: [number, number];
  /** stand: sits on the floor or a surface. wall: hangs. float: in the air. */
  sits?: 'stand' | 'wall' | 'float';
  /** Its usual height off the floor when it stands on something or hangs, in figure units. */
  up?: number;
  /** Held up over the head, not in front of the chest (an umbrella). */
  over?: boolean;
  /** Held by a handle: turned so the handle is on the holder's side. */
  turn?: boolean;
  /** Lit from the start (a lamp, a screen) unless told otherwise. */
  lit?: boolean;
  /** Draws with its base middle at 0,0. */
  draw: (k: Kit) => N;
}
