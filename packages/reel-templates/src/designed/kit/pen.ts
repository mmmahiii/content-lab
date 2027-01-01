/**
 * The pen a style's own drawing code is given (safe.ts runs it, studio/kitmaker.py tells the AI about it:
 * `PEN` there and this file say the same). A small, forgiving layer over the browser's canvas: nothing in
 * it leads back to the page.
 */
import { backOut, bounceOut, clamp01, easeInOut, easeOut, elasticOut, rng } from '../motion';
import { KitError } from './safe';
import type { KitPicture, KitSaid } from './types';

export type Paint = string | { k$paint: CanvasGradient };
type Point = [number, number];

export interface Brush {
  fill?: Paint;
  stroke?: Paint;
  width?: number;
  /** 0 to 1: how much of the line is drawn, from its start. */
  part?: number;
  close?: boolean;
  smooth?: boolean;
  dash?: number[];
  cap?: 'round' | 'butt' | 'square';
  round?: number;
}
export interface Letters {
  font?: string;
  size?: number;
  weight?: number;
  colour?: Paint;
  align?: 'left' | 'center' | 'right';
  /** Letter spacing, in px. */
  space?: number;
  /** Widest line; longer text wraps. */
  wide?: number;
  /** Most lines; the letters shrink until it fits. */
  lines?: number;
  /** Line height, 1.2 is usual. */
  high?: number;
  caps?: boolean;
  edge?: string;
  edgeWidth?: number;
  /** Where y is: the middle of the block (usual), its top or its bottom. */
  from?: 'middle' | 'top' | 'bottom';
}

/** What is known about text that was drawn, for the check before a style is saved. */
export interface Drawn {
  text: string;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  size: number;
  alpha: number;
}

export interface Surface {
  ctx: CanvasRenderingContext2D;
  family: (font: string) => string;
  weight: (font: string, weight?: number) => number;
  fonts: string[];
  /** Ready drawings by the key in an item's `art`. */
  pictures?: Map<string, CanvasImageSource>;
  seen?: (d: Drawn) => void;
}

const COLOUR = /^(#[0-9a-f]{3}|#[0-9a-f]{6}|#[0-9a-f]{8}|rgba?\([\d.,%\s/]+\)|hsla?\([\d.,%\s/deg]+\)|transparent|white|black)$/i;
const MOST_DRAWN = 90_000;
const BLENDS = ['normal', 'lighter', 'screen', 'multiply', 'overlay', 'soft-light', 'darken', 'lighten', 'erase'];

const channels = (c: string): [number, number, number] => {
  const h = /^#[0-9a-f]{3}$/i.test(c) ? c.replace(/[0-9a-f]/gi, '$&$&') : c;
  if (!/^#[0-9a-f]{6}/i.test(h)) throw new KitError(`mix and alpha need a #rrggbb colour, not ${c}`);
  return [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number];
};

/** Smooth noise, -1 to 1, the same for the same place. */
const TABLE = (() => {
  const next = rng('kit-noise');
  const t = Array.from({ length: 256 }, (_, i) => i);
  for (let i = 255; i > 0; i--) {
    const j = Math.floor(next() * (i + 1));
    [t[i], t[j]] = [t[j]!, t[i]!];
  }
  return [...t, ...t];
})();
const grad = (h: number, x: number, y: number, z: number) => {
  const a = h & 15;
  const u = a < 8 ? x : y;
  const v = a < 4 ? y : a === 12 || a === 14 ? x : z;
  return (a & 1 ? -u : u) + (a & 2 ? -v : v);
};
const soft = (v: number) => v * v * v * (v * (v * 6 - 15) + 10);
const mixed = (a: number, b: number, k: number) => a + (b - a) * k;
export function noise(x: number, y = 0, z = 0): number {
  const [X, Y, Z] = [Math.floor(x) & 255, Math.floor(y) & 255, Math.floor(z) & 255];
  const [fx, fy, fz] = [x - Math.floor(x), y - Math.floor(y), z - Math.floor(z)];
  const [u, v, w] = [soft(fx), soft(fy), soft(fz)];
  const P = TABLE as number[];
  const A = P[X]! + Y;
  const B = P[X + 1]! + Y;
  const at = (h: number, dx: number, dy: number, dz: number) => grad(P[h & 511]!, fx - dx, fy - dy, fz - dz);
  const AA = P[A & 511]! + Z;
  const AB = P[(A + 1) & 511]! + Z;
  const BA = P[B & 511]! + Z;
  const BB = P[(B + 1) & 511]! + Z;
  return mixed(
    mixed(mixed(at(AA, 0, 0, 0), at(BA, 1, 0, 0), u), mixed(at(AB, 0, 1, 0), at(BB, 1, 1, 0), u), v),
    mixed(mixed(at(AA + 1, 0, 0, 1), at(BA + 1, 1, 0, 1), u), mixed(at(AB + 1, 0, 1, 1), at(BB + 1, 1, 1, 1), u), v),
    w,
  );
}

/** How far letters reach over and under their line, as a part of their size. Arabic goes deep, and its vowel marks high. */
const reach = (s: string): [number, number] =>
  /[\u064b-\u0655\u0670]/.test(s) ? [1.12, 0.52] : /[\u0590-\u08ff]/.test(s) ? [0.84, 0.52] : [0.72, 0.04];

export function pen({ ctx, family, weight, fonts, pictures, seen }: Surface) {
  let drawn = 0;
  let alpha = 1;
  const held: number[] = [];
  const count = (n = 1) => {
    drawn += n;
    if (drawn > MOST_DRAWN) throw new KitError('more than 90,000 strokes and points in one frame');
  };
  const num = (v: unknown, what: string): number => {
    if (typeof v !== 'number' || !Number.isFinite(v)) throw new KitError(`${what} is ${String(v)}, not a number`);
    return v;
  };
  const paint = (c: Paint | undefined): string | CanvasGradient => {
    if (c && typeof c === 'object' && 'k$paint' in c) return c.k$paint;
    if (typeof c !== 'string' || !COLOUR.test(c.trim())) throw new KitError(`"${String(c)}" isn't a colour`);
    return c;
  };
  const along = (b: Brush, length: number) => {
    ctx.lineWidth = Math.max(0, b.width ?? 4);
    ctx.lineCap = b.cap ?? 'round';
    ctx.lineJoin = 'round';
    const part = clamp01(b.part ?? 1);
    if (part < 1) {
      ctx.setLineDash([length * part, length * 2 + 10]);
    } else ctx.setLineDash(b.dash ?? []);
  };
  const finish = (b: Brush | undefined, length: number) => {
    const use = b ?? {};
    if (use.fill !== undefined) {
      ctx.fillStyle = paint(use.fill);
      ctx.fill();
    }
    if (use.stroke !== undefined && (use.width ?? 4) > 0 && (use.part ?? 1) > 0) {
      ctx.strokeStyle = paint(use.stroke);
      along(use, length);
      ctx.stroke();
      ctx.setLineDash([]);
    }
  };
  const trace = (points: Point[], b: Brush | undefined): number => {
    count(points.length);
    ctx.beginPath();
    let length = 0;
    const n = points.length;
    if (!n) return 0;
    points.forEach(([x, y], i) => {
      num(x, 'a point');
      num(y, 'a point');
      if (i) length += Math.hypot(x - points[i - 1]![0], y - points[i - 1]![1]);
    });
    ctx.moveTo(points[0]![0], points[0]![1]);
    if (b?.smooth && n > 2) {
      const at = (i: number) => (b.close ? points[(i + n) % n]! : points[Math.max(0, Math.min(n - 1, i))]!);
      for (let i = 0; i < (b.close ? n : n - 1); i++) {
        const [a, c, d, e] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
        ctx.bezierCurveTo(
          c[0] + (d[0] - a[0]) / 6, c[1] + (d[1] - a[1]) / 6,
          d[0] - (e[0] - c[0]) / 6, d[1] - (e[1] - c[1]) / 6, d[0], d[1],
        );
      }
      length *= 1.08;
    } else for (let i = 1; i < n; i++) ctx.lineTo(points[i]![0], points[i]![1]);
    if (b?.close) {
      ctx.closePath();
      length += Math.hypot(points[0]![0] - points[n - 1]![0], points[0]![1] - points[n - 1]![1]);
    }
    return length;
  };
  const face = (l: Letters) => {
    const font = l.font ?? fonts[0] ?? 'inter';
    if (!fonts.includes(font)) throw new KitError(`the font "${font}" isn't one of this kit's fonts`);
    return font;
  };
  const dress = (l: Letters, size: number) => {
    const font = face(l);
    ctx.font = `${weight(font, l.weight)} ${size}px ${family(font)}`;
    ctx.letterSpacing = `${l.space ?? 0}px`;
    ctx.textBaseline = 'alphabetic';
    ctx.textAlign = 'left';
  };
  const wide = (s: string) => ctx.measureText(s).width;
  const broken = (s: string, most: number): string[] => {
    const out: string[] = [];
    for (const row of s.split('\n')) {
      let line = '';
      for (const w of row.split(' ')) {
        const next = line ? `${line} ${w}` : w;
        if (line && wide(next) > most) {
          out.push(line);
          line = w;
        } else line = next;
      }
      out.push(line);
    }
    return out;
  };
  /** The lines and the size at which it fits. */
  const fitted = (text: string, l: Letters) => {
    const s = l.caps ? text.toUpperCase() : text;
    let size = Math.max(4, num(l.size ?? 60, 'a text size'));
    const most = l.wide ?? 960;
    for (let go = 0; ; go++) {
      dress(l, size);
      const lines = broken(s, most);
      const widest = Math.max(0, ...lines.map(wide));
      if (go > 24 || (widest <= most + 1 && lines.length <= (l.lines ?? 99))) return { lines, size, widest };
      size *= 0.94;
    }
  };
  /** What this part has written in this frame, on the screen. */
  const written: Array<{ text: string; x0: number; x1: number; y0: number; y1: number; size: number; moved: number }> = [];
  let moved = 0;
  /** How far down (or up) a text has to go so that it doesn't touch what is already there. Only for a
   * near miss: what was put mostly on top of another is meant, like one line fading into the next. */
  const apart = (text: string, x0: number, y0: number, x1: number, y1: number, size: number): number => {
    const m = ctx.getTransform();
    if (Math.abs(m.b) > 0.01 || Math.abs(m.c) > 0.01 || m.a <= 0 || m.d <= 0) return 0;
    const [l, r, top, low] = [m.a * x0 + m.e, m.a * x1 + m.e, m.d * y0 + m.f, m.d * y1 + m.f];
    let by = 0;
    let way = 0;
    for (let go = 0; go < 4; go++) {
      const before = by;
      for (const o of written) {
        if (o.text === text || Math.min(r, o.x1) - Math.max(l, o.x0) < 4) continue;
        // Arabic under or over other letters needs more air to be read as a line of its own.
        const [air, most] = reach(text)[1] > 0.1 || reach(o.text)[1] > 0.1 ? [0.35, 14] : [0.1, 8];
        const gap = way || !o.moved ? 0 : o.moved > 0 ? top - (o.y1 - o.moved) : o.y0 - o.moved - low;
        // What stood at a distance from something that was moved keeps some of it.
        const room = Math.max(Math.min(most, air * Math.min(size * m.d, o.size)), Math.min(24, gap));
        const over = Math.min(low + by, o.y1) - Math.max(top + by, o.y0);
        // As the two were put, before either was moved.
        const [y0, y1] = [o.y0 - o.moved, o.y1 - o.moved];
        const side = top + low >= y0 + y1 ? 1 : -1;
        if (over <= -room || Math.min(low, y1) - Math.max(top, y0) > 0.6 * Math.min(low - top, y1 - y0)) continue;
        // Going on the way it was first sent, or it would be pushed back and forth.
        way ||= side;
        if (side === way) by = way > 0 ? o.y1 + room - top : o.y0 - room - low;
      }
      if (Math.abs(by - before) < 0.5) break;
    }
    return by / m.d;
  };
  const report = (text: string, x0: number, y0: number, x1: number, y1: number, size: number) => {
    if (!text.trim()) return;
    const m = ctx.getTransform();
    // Turned text has no box that says where it is.
    if (alpha > 0.03 && Math.abs(m.b) < 0.01 && Math.abs(m.c) < 0.01)
      written.push({ text, x0: m.a * x0 + m.e, x1: m.a * x1 + m.e, y0: m.d * y0 + m.f, y1: m.d * y1 + m.f, size: size * Math.hypot(m.a, m.b), moved: moved * m.d });
    if (!seen) return;
    const corner = (x: number, y: number) => [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f] as const;
    const all = [corner(x0, y0), corner(x1, y0), corner(x0, y1), corner(x1, y1)];
    seen({
      text,
      x0: Math.min(...all.map((c) => c[0])), x1: Math.max(...all.map((c) => c[0])),
      y0: Math.min(...all.map((c) => c[1])), y1: Math.max(...all.map((c) => c[1])),
      size: size * Math.hypot(m.a, m.b), alpha,
    });
  };
  const letters = (s: string, x: number, y: number, l: Letters, size: number) => {
    // Decides on which side a full stop or a number goes.
    ctx.direction = /[\u0590-\u08ff]/.test(s) ? 'rtl' : 'ltr';
    if (l.edge) {
      ctx.strokeStyle = paint(l.edge);
      ctx.lineWidth = l.edgeWidth ?? size * 0.12;
      ctx.lineJoin = 'round';
      ctx.strokeText(s, x, y);
    }
    ctx.fillStyle = paint(l.colour ?? '#ffffff');
    ctx.fillText(s, x, y);
    count(3);
  };

  const p = {
    W: 1080,
    H: 1920,
    // ---- state
    save() {
      held.push(alpha);
      ctx.save();
    },
    restore() {
      if (!held.length) return;
      alpha = held.pop()!;
      ctx.restore();
    },
    move: (x: number, y: number) => ctx.translate(num(x, 'move'), num(y, 'move')),
    turn: (r: number) => ctx.rotate(num(r, 'turn')),
    scale: (x: number, y?: number) => ctx.scale(num(x, 'scale'), num(y ?? x, 'scale')),
    /** Everything after it is this much see-through, until restore. */
    fade(a: number) {
      alpha *= clamp01(num(a, 'fade'));
      ctx.globalAlpha = alpha;
    },
    glow(colour: string, size: number) {
      ctx.shadowColor = paint(colour) as string;
      ctx.shadowBlur = Math.max(0, num(size, 'glow'));
      ctx.shadowOffsetX = ctx.shadowOffsetY = 0;
    },
    shadow(colour: string, size: number, dx = 0, dy = 0) {
      ctx.shadowColor = paint(colour) as string;
      ctx.shadowBlur = Math.max(0, num(size, 'shadow'));
      ctx.shadowOffsetX = num(dx, 'shadow');
      ctx.shadowOffsetY = num(dy, 'shadow');
    },
    blur(px: number) {
      ctx.filter = px > 0.2 ? `blur(${Math.min(60, num(px, 'blur')).toFixed(1)}px)` : 'none';
    },
    blend(mode: string) {
      if (!BLENDS.includes(mode)) throw new KitError(`no blend called "${mode}"`);
      ctx.globalCompositeOperation = (mode === 'normal' ? 'source-over' : mode === 'erase' ? 'destination-out' : mode) as GlobalCompositeOperation;
    },
    clip(x: number, y: number, w: number, h: number, round = 0) {
      ctx.beginPath();
      ctx.roundRect(num(x, 'clip'), num(y, 'clip'), Math.max(0, num(w, 'clip')), Math.max(0, num(h, 'clip')), Math.max(0, round));
      ctx.clip();
    },
    clipCircle(x: number, y: number, r: number) {
      ctx.beginPath();
      ctx.arc(num(x, 'clip'), num(y, 'clip'), Math.max(0, num(r, 'clip')), 0, Math.PI * 2);
      ctx.clip();
    },
    clipPoly(points: Point[]) {
      trace(points, { close: true });
      ctx.clip();
    },
    // ---- shapes
    line(x1: number, y1: number, x2: number, y2: number, b: Brush) {
      finish({ ...b, fill: undefined }, trace([[x1, y1], [x2, y2]], {}));
    },
    poly(points: Point[], b: Brush) {
      finish(b, trace(points, b));
    },
    circle(x: number, y: number, r: number, b: Brush) {
      count();
      const R = Math.max(0, num(r, 'a radius'));
      ctx.beginPath();
      ctx.arc(num(x, 'a circle'), num(y, 'a circle'), R, -Math.PI / 2, Math.PI * 1.5);
      finish(b, 2 * Math.PI * R);
    },
    ellipse(x: number, y: number, rx: number, ry: number, b: Brush, turn = 0) {
      count();
      ctx.beginPath();
      ctx.ellipse(num(x, 'an ellipse'), num(y, 'an ellipse'), Math.max(0, num(rx, 'a radius')), Math.max(0, num(ry, 'a radius')), num(turn, 'turn'), 0, Math.PI * 2);
      finish(b, Math.PI * (rx + ry));
    },
    /** Angles in radians, 0 is to the right, clockwise. */
    arc(x: number, y: number, r: number, from: number, to: number, b: Brush) {
      count();
      ctx.beginPath();
      ctx.arc(num(x, 'an arc'), num(y, 'an arc'), Math.max(0, num(r, 'a radius')), num(from, 'an angle'), num(to, 'an angle'));
      if (b?.close) {
        ctx.lineTo(x, y);
        ctx.closePath();
      }
      finish(b, Math.abs(to - from) * r);
    },
    rect(x: number, y: number, w: number, h: number, b: Brush) {
      count();
      ctx.beginPath();
      const [W, H] = [Math.max(0, num(w, 'a width')), Math.max(0, num(h, 'a height'))];
      ctx.roundRect(num(x, 'a rect'), num(y, 'a rect'), W, H, Math.max(0, Math.min(b?.round ?? 0, W / 2, H / 2)));
      finish(b, 2 * (W + H));
    },
    /** An SVG path in its own numbers: move and scale first. */
    path(d: string, b: Brush) {
      count(4);
      const shape = new Path2D(String(d));
      if (b?.fill !== undefined) {
        ctx.fillStyle = paint(b.fill);
        ctx.fill(shape);
      }
      if (b?.stroke !== undefined) {
        ctx.strokeStyle = paint(b.stroke);
        along(b, 4000);
        ctx.stroke(shape);
        ctx.setLineDash([]);
      }
    },
    /** Many small round dots of one colour: [x, y, r, alpha?]. */
    dots(all: Array<[number, number, number, number?]>, colour: string) {
      count(all.length);
      ctx.fillStyle = paint(colour);
      const usual = ctx.globalAlpha;
      for (const [x, y, r, a] of all) {
        if (!(r > 0)) continue;
        ctx.globalAlpha = usual * clamp01(a ?? 1);
        ctx.beginPath();
        ctx.arc(num(x, 'a dot'), num(y, 'a dot'), r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = usual;
    },
    /** A soft ball of light, cheaper than glow. */
    light(x: number, y: number, r: number, colour: string, a = 1) {
      count();
      if (!(num(r, 'a light') > 0)) return;
      const [R, G, B] = channels(colour);
      const g = ctx.createRadialGradient(num(x, 'a light'), num(y, 'a light'), 0, x, y, r);
      for (const [at, k] of [[0, 1], [0.25, 0.55], [0.55, 0.16], [1, 0]] as const)
        g.addColorStop(at, `rgba(${R},${G},${B},${(k * clamp01(a)).toFixed(3)})`);
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
    },
    radial(x: number, y: number, r: number, stops: Array<[number, string]>): Paint {
      const g = ctx.createRadialGradient(num(x, 'radial'), num(y, 'radial'), 0, x, y, Math.max(0.01, num(r, 'radial')));
      for (const [at, c] of stops) g.addColorStop(clamp01(at), paint(c) as string);
      return { k$paint: g };
    },
    linear(x1: number, y1: number, x2: number, y2: number, stops: Array<[number, string]>): Paint {
      const g = ctx.createLinearGradient(num(x1, 'linear'), num(y1, 'linear'), num(x2, 'linear'), num(y2, 'linear'));
      for (const [at, c] of stops) g.addColorStop(clamp01(at), paint(c) as string);
      return { k$paint: g };
    },
    // ---- letters
    /** Draws text that wraps and shrinks to fit. Gives back how much room it took. */
    text(s: unknown, x: number, y: number, l: Letters = {}) {
      const text = String(s ?? '');
      if (!text.trim()) return { w: 0, h: 0, lines: 0, size: l.size ?? 60 };
      const { lines, size, widest } = fitted(text, l);
      const step = size * (l.high ?? 1.2);
      const h = step * lines.length;
      num(x, 'text x');
      let top = num(y, 'text y') - (l.from === 'top' ? 0 : l.from === 'bottom' ? h : h / 2);
      const align = l.align ?? 'center';
      const first = top + step / 2 + size * 0.35;
      const [over, under] = reach(text);
      const W = widest - (l.space ?? 0);
      const from = x - (align === 'center' ? W / 2 : align === 'right' ? W : 0);
      moved = apart(lines[0]!, from, first - size * over, from + W, first + step * (lines.length - 1) + size * under, size);
      top += moved;
      lines.forEach((line, i) => {
        const w = wide(line) - (l.space ?? 0);
        const left = x - (align === 'center' ? w / 2 : align === 'right' ? w : 0);
        const base = top + step * i + step / 2 + size * 0.35;
        letters(line, left, base, l, size);
        report(line, left, base - size * over, left + w, base + size * under, size);
      });
      moved = 0;
      return { w: widest, h, lines: lines.length, size };
    },
    measure(s: unknown, l: Letters = {}) {
      const { lines, size, widest } = fitted(String(s ?? ''), l);
      return { w: widest, h: size * (l.high ?? 1.2) * lines.length, lines: lines.length, size };
    },
    /** The narrator's words, each from the moment it is said. `how` is how a word comes in. */
    say(
      w: KitSaid,
      t: number,
      x: number,
      y: number,
      l: Letters & { how?: string; takes?: number; key?: Letters; gone?: number } = {},
    ) {
      const size0 = num(l.size ?? 60, 'a text size');
      const most = l.wide ?? 940;
      const kind = (key: boolean): Letters => (key && l.key ? { ...l, ...l.key } : l);
      let size = size0;
      let rows: Array<{ words: Array<{ s: string; at: number; key: boolean; w: number; k: Letters; size: number }>; w: number }> = [];
      for (let go = 0; go < 24; go++) {
        rows = [];
        let row = { words: [] as (typeof rows)[number]['words'], w: 0 };
        for (const word of w.words) {
          const k = kind(word.key);
          const px = (size / size0) * (k.size ?? size0);
          dress(k, px);
          const s = k.caps ? word.t.toUpperCase() : word.t;
          const own = wide(s);
          const gap = row.words.length ? size * 0.27 : 0;
          if (row.words.length && row.w + gap + own > most) {
            rows.push(row);
            row = { words: [], w: 0 };
          }
          row.w += (row.words.length ? gap : 0) + own;
          row.words.push({ s, at: word.at, key: word.key, w: own, k, size: px });
        }
        if (row.words.length) rows.push(row);
        if (rows.length <= (l.lines ?? 3) && rows.every((r) => r.w <= most + 1)) break;
        size *= 0.94;
      }
      const highs = rows.map((r) => Math.max(...r.words.map((o) => o.size)) * (l.high ?? 1.25));
      const h = highs.reduce((a, b) => a + b, 0);
      let top = num(y, 'say y') - (l.from === 'top' ? 0 : l.from === 'bottom' ? h : h / 2);
      const takes = Math.max(0.01, l.takes ?? 0.25);
      const how = l.how ?? 'fade';
      rows.forEach((r, i) => {
        const big = Math.max(...r.words.map((o) => o.size));
        const align = l.align ?? 'center';
        let left = num(x, 'say x') - (align === 'center' ? r.w / 2 : align === 'right' ? r.w : 0);
        const base = top + highs[i]! / 2 + big * 0.35;
        for (const o of r.words) {
          const k = how === 'cut' || how === 'type' ? (t >= o.at ? 1 : 0) : how === 'whole' ? clamp01((t - w.at) / takes) : clamp01((t - o.at) / takes);
          if (k > 0) {
            p.save();
            p.fade(how === 'pop' ? clamp01(k * 3) : easeOut(k));
            if (how === 'rise') p.move(0, (1 - easeOut(k)) * o.size * 0.5);
            if (how === 'pop') {
              p.move(left + o.w / 2, base - o.size * 0.35);
              p.scale(0.6 + 0.4 * backOut(k));
              p.move(-left - o.w / 2, -base + o.size * 0.35);
            }
            dress(o.k, o.size);
            letters(o.s, left, base, o.k, o.size);
            const [over, under] = reach(o.s);
            report(o.s, left, base - o.size * over, left + o.w, base + o.size * under, o.size);
            p.restore();
          }
          left += o.w + size * 0.27;
        }
        top += highs[i]!;
      });
      return { h, lines: rows.length, size };
    },
    /** The ready drawing of an item's thing, centred: `line` in one colour, or `drawn` as it is. */
    thing(it: { icon?: { d: string[] }; art?: string } | undefined, x: number, y: number, size: number, b: Brush & { how?: 'line' | 'drawn' } = {}) {
      count(6);
      const S = Math.max(1, num(size, 'a size'));
      const ready = it?.art ? pictures?.get(it.art) : undefined;
      if (ready && b.how !== 'line') {
        const [w, h] = [(ready as HTMLImageElement).width || 1, (ready as HTMLImageElement).height || 1];
        const k = S / Math.max(w, h);
        ctx.drawImage(ready, num(x, 'a thing') - (w * k) / 2, num(y, 'a thing') - (h * k) / 2, w * k, h * k);
        return true;
      }
      if (!it?.icon?.d.length) return false;
      p.save();
      p.move(x - S / 2, y - S / 2);
      p.scale(S / 24);
      const width = (b.width ?? 6) / (S / 24);
      for (const d of it.icon.d) p.path(d, { ...b, stroke: b.stroke ?? '#ffffff', width });
      p.restore();
      return true;
    },
    // ---- numbers
    /** 0 to 1 over `takes` seconds from `at`. */
    since: (t: number, at: number, takes: number) => clamp01((t - at) / Math.max(0.001, takes)),
    clamp: (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v)),
    lerp: mixed,
    out: easeOut,
    both: easeInOut,
    in: (k: number) => clamp01(k) ** 3,
    back: backOut,
    spring: elasticOut,
    bounce: bounceOut,
    noise,
    /** Which way a smooth current goes at a place. It turns in closed whorls and never runs together. */
    flow(x: number, y: number, o: { scale?: number; time?: number; seed?: number } = {}) {
      const k = 0.5 / Math.max(8, num(o.scale ?? 160, 'flow scale'));
      const [u, v, z] = [num(x, 'flow') * k, num(y, 'flow') * k, num(o.time ?? 0, 'flow') + num(o.seed ?? 0, 'flow') * 7.3];
      const here = noise(u, v, z);
      return Math.atan2(here - noise(u + 0.01, v, z), noise(u, v + 0.01, z) - here);
    },
    /** Its own run of numbers from 0 to 1, always the same for the same seed. */
    rand: (seed: string | number) => rng(`kit-${String(seed)}`),
    alpha(c: string, a: number) {
      const [r, g, b] = channels(c);
      return `rgba(${r},${g},${b},${clamp01(num(a, 'alpha')).toFixed(3)})`;
    },
    mix(a: string, b: string, k: number) {
      const [x, y] = [channels(a), channels(b)];
      return `#${x.map((v, i) => Math.round(mixed(v, y[i]!, clamp01(k))).toString(16).padStart(2, '0')).join('')}`;
    },
    /** 1234.5 as 1,234.5, with what stood round the number ("£1,234.50", "40%"). */
    count(d: Pick<KitPicture, 'value' | 'num' | 'from'>, k: number) {
      if (d.num == null) return k > 0 ? d.value : '';
      const start = d.from ?? 0;
      return said(d.value, mixed(start, d.num, clamp01(k)));
    },
  };
  return p;
}
export type Pen = ReturnType<typeof pen>;

/** `value` with its number exchanged, written the way it was. */
export function said(value: string, n: number): string {
  const m = /-?\d[\d,]*(?:\.\d+)?/.exec(value);
  if (!m) return value;
  const places = m[0].split('.')[1]?.length ?? 0;
  const fixed = Math.abs(n).toFixed(places);
  const [whole, part] = fixed.split('.') as [string, string?];
  const grouped = m[0].includes(',') ? whole.replace(/\B(?=(\d{3})+$)/g, ',') : whole;
  return `${value.slice(0, m.index)}${n < 0 ? '-' : ''}${grouped}${part ? `.${part}` : ''}${value.slice(m.index + m[0].length)}`;
}
