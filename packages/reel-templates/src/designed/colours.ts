/**
 * How a reel uses its colours. Left natural, grass is green and a jumper is the colour it was
 * given. An illustrator with six pots of paint does otherwise: everything in the picture is mixed
 * from those six, or from one of them, or is only a line on the paper.
 *
 * The drawings themselves know nothing about it. Once a frame is drawn, every colour in it is
 * exchanged for the one this reel would have used.
 */
import type { VisualStyle } from './schema';

export type Part = 'place' | 'front' | 'piece';
type Lab = readonly [number, number, number];
type Role = 'fill' | 'solid' | 'stroke' | 'band' | 'soft' | 'words';

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const line = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const gamma = (c: number) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

/** Colour as the eye sees it: lightness, then how red or green and how yellow or blue (OKLab). */
export function labOf(r: number, g: number, b: number): Lab {
  const [R, G, B] = [line(r / 255), line(g / 255), line(b / 255)];
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B);
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B);
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
}
function hexOf([L, a, b]: Lab): string {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const out = [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
  return `#${out.map((c) => Math.round(clamp01(gamma(clamp01(c))) * 255).toString(16).padStart(2, '0')).join('')}`;
}
const chroma = (c: Lab) => Math.hypot(c[1], c[2]);
const blend = (a: Lab, b: Lab, k: number): Lab => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
/** Between two hues, 0 to 1 (opposite). */
const turn = (a: Lab, b: Lab) => {
  const d = Math.abs(Math.atan2(a[2], a[1]) - Math.atan2(b[2], b[1]));
  return Math.min(d, 2 * Math.PI - d) / Math.PI;
};

const NAMED: Record<string, string> = { white: '#ffffff', black: '#000000' };
/** Red, green, blue and how solid; nothing for what is not a plain colour (none, url(#wash)). */
export function parse(raw: string): [number, number, number, number] | undefined {
  const text = NAMED[raw] ?? raw;
  let m = /^#([0-9a-f]{3,8})$/i.exec(text);
  if (m) {
    const h = m[1]!.length < 6 ? [...m[1]!].map((c) => c + c).join('') : m[1]!;
    if (h.length < 6) return undefined;
    const at = (i: number) => parseInt(h.slice(i, i + 2), 16);
    return [at(0), at(2), at(4), h.length >= 8 ? at(6) / 255 : 1];
  }
  m = /^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:[\s,/]+([\d.]+))?\s*\)$/i.exec(text);
  return m ? [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])] : undefined;
}
const lab = (hex: string): Lab => {
  const p = parse(hex) ?? [127, 127, 127, 1];
  return labOf(p[0], p[1], p[2]);
};

/**
 * A colour of nature leaning towards another without turning to mud: grass under a red palette
 * gets a little yellower, the sea a little greener. Mixing the two would make both grey.
 */
export function leaning(usual: string, towards: string): string {
  const [a, b] = [lab(usual), lab(towards)];
  const [ca, cb] = [chroma(a), chroma(b)];
  if (ca < 0.02) return usual;
  const hue = Math.atan2(a[2], a[1]);
  const gap = ((Math.atan2(b[2], b[1]) - hue + 3 * Math.PI) % (2 * Math.PI)) - Math.PI;
  const turn = cb < 0.03 ? 0 : Math.max(-0.2, Math.min(0.2, gap * 0.25));
  // A muted reel has muted grass.
  const c = ca * (0.72 + 0.28 * Math.min(1, cb / 0.12));
  return hexOf([a[0], c * Math.cos(hue + turn), c * Math.sin(hue + turn)]);
}

const pens = new WeakMap<VisualStyle, VisualStyle>();
/**
 * The style as the drawing code sees it. A line drawing is always made in black: the exchange
 * turns that into chalk or white ink, so what is light and what is a line never get mixed up.
 */
export function drawnStyle(style: VisualStyle): VisualStyle {
  if (style.colours !== 'lines') return style;
  let out = pens.get(style);
  if (!out) pens.set(style, (out = { ...style, ink: '#1b1b1b', pen: style.ink }));
  return out;
}

export type Treatment = (raw: string, role: Role, part: Part) => string;

/** The exchange a style asks for, or nothing when colours are left as they are. */
export function treatment(style: VisualStyle): Treatment | undefined {
  const mode = style.colours ?? 'natural';
  const pots = (style.palette ?? []).map(lab);
  if (!['limited', 'mono', 'lines'].includes(mode) || pots.length < 2) return undefined;
  const paper = pots[0]!;
  const night = paper[0] < 0.45;
  const pen = style.pen ?? style.ink;
  const inkAsked = pen ? lab(pen) : undefined;
  const far = [...pots].sort((a, b) => Math.abs(b[0] - paper[0]) - Math.abs(a[0] - paper[0]))[0]!;
  const ink = inkAsked && Math.abs(inkAsked[0] - paper[0]) > 0.4 ? inkAsked : Math.abs(far[0] - paper[0]) > 0.4 ? far : night ? lab('#f7f3e8') : lab('#1d1b24');
  // The one strong colour that is allowed to stand out.
  const accent = [...pots].sort((a, b) => chroma(b) - chroma(a))[0]!;
  const base = pots.filter((p) => p !== accent && p !== paper).sort((a, b) => chroma(b) - chroma(a))[0] ?? ink;
  const dark = [ink, paper, ...pots].reduce((a, b) => (a[0] < b[0] ? a : b));
  const light = [ink, paper, ...pots].reduce((a, b) => (a[0] > b[0] ? a : b));
  const warm = lab('#e0a070');
  /** Skin of any shade sits between orange and yellow and is never very strong: it must not take the accent. */
  const skinny = (c: Lab, most: number, near = 0.12) => chroma(c) < most && turn(c, warm) < near;
  const stands = (c: Lab, part: Part) => part !== 'place' && chroma(c) > 0.085 && turn(c, accent) < 0.1 && !skinny(c, 0.135);
  const again = new Map<string, string>();

  /** At night the place sinks into the paper and the people stay lit. */
  const sunk = (L: number, part: Part) => (night && part === 'place' ? paper[0] + (L - 0.45) * 0.42 : L);

  const limited = (c: Lab, part: Part): Lab => {
    const L = sunk(c[0], part);
    let best = pots[0]!;
    let near = Infinity;
    // Faces and hands are never one of the pots: a brown face printed in the tomato pot is a red one.
    // People keep their own colour, a touch quieter so that they still belong to the print.
    // Hair and wood too: a boss with turquoise hair is a joke nobody wrote.
    if (part !== 'place' && (part === 'piece' ? skinny(c, 0.125, 0.45) && chroma(c) > 0.012 : skinny(c, 0.125, 0.2) && chroma(c) > 0.02)) return [c[0], c[1] * 0.92, c[2] * 0.92];
    // Grey hair and grey laptops are grey, warmed by the paper: mid-grey used to land in the turquoise pot.
    // So is a stone wall: it came out bright orange.
    if (chroma(c) < 0.02 && c[0] > 0.4 && c[0] < 0.88) return [part === 'place' ? L : c[0], paper[1] * 0.6, paper[2] * 0.6];
    for (const p of pots) {
      const grey = chroma(c) < 0.035;
      const d = (c[0] - p[0]) ** 2 * (grey ? 1.2 : 0.35) + (c[1] - p[1]) ** 2 * 3 + (c[2] - p[2]) ** 2 * 3 + (!grey && chroma(p) < 0.04 ? 0.03 : 0);
      if (d < near) [best, near] = [p, d];
    }
    // The pot's own colour, let down with light or dark as far as the drawing asks.
    const to = clamp01(L * 0.72 + (night && part === 'place' ? L : best[0]) * 0.28);
    const fade = Math.max(0.3, 1 - Math.abs(to - best[0]) * 1.1);
    return [to, best[1] * fade, best[2] * fade];
  };
  const mono = (c: Lab, part: Part): Lab => {
    const L = sunk(c[0], part);
    if (stands(c, part)) return [clamp01(L * 0.4 + accent[0] * 0.6), accent[1], accent[2]];
    // On dark paper people are lit, or they would be lost in it.
    const k = clamp01((L - 0.18) / 0.8 + (night && part !== 'place' ? 0.1 : 0));
    const mid = 0.52;
    return k < mid ? blend(dark, base, k / mid) : blend(base, light, (k - mid) / (1 - mid));
  };
  const lines = (c: Lab, role: Role, part: Part): Lab => {
    const back = part === 'place' ? 0.45 : 0;
    if (role === 'words') return blend(ink, paper, back);
    if (stands(c, part)) return role === 'soft' ? blend(paper, accent, 0.5) : accent;
    if (role === 'stroke') return c[0] > 0.75 ? paper : blend(ink, paper, back);
    if (role === 'soft') return blend(paper, ink, 0.12);
    if (role === 'band') return blend(paper, ink, 0.4 * (1 - back));
    if (c[0] > 0.36) return blend(paper, ink, part === 'place' ? 0 : 0.03);
    // Solid blacks (hair, a pupil, a tyre) stay solid. In chalk a big one is rubbed in, not filled.
    return night && role === 'solid' ? blend(paper, ink, 0.3 * (1 - back)) : blend(ink, paper, back);
  };

  return (raw, role, part) => {
    const key = `${raw}|${role}|${part}`;
    const known = again.get(key);
    if (known !== undefined) return known;
    const p = parse(raw);
    let out = raw;
    if (p) {
      const c = labOf(p[0], p[1], p[2]);
      const hex = hexOf(mode === 'limited' ? limited(c, part) : mode === 'mono' ? mono(c, part) : lines(c, p[3] < 0.8 ? 'soft' : role, part));
      out = p[3] < 1 ? `${hex}${Math.round(p[3] * 255).toString(16).padStart(2, '0')}` : hex;
    }
    again.set(key, out);
    return out;
  };
}

const PAINTS = ['fill', 'stroke', 'stop-color', 'flood-color'] as const;
/** What each mark was drawn with and what it was given instead, so a frame is never treated twice. */
const seen = new WeakMap<Element, Partial<Record<(typeof PAINTS)[number], [string, string]>>>();

/** Whether a dark shape is a big one, like hair, and not a pupil. Asked once for each. */
const sizes = new WeakMap<Element, boolean>();
function big(el: Element): boolean {
  const known = sizes.get(el);
  if (known !== undefined) return known;
  let is = false;
  try {
    const b = (el as SVGGraphicsElement).getBBox();
    is = Math.max(b.width, b.height) > 60;
  } catch {
    // Not a shape, or not on the page.
  }
  sizes.set(el, is);
  return is;
}

/** Exchange every colour of a drawing that has just been put on the page. */
export function recolour(root: Element, treat: Treatment, part: Part, lined = false): void {
  const roleOf = (el: Element, name: string): Role => {
    if (el.tagName === 'text' || el.tagName === 'tspan') return 'words';
    if (name === 'stroke') {
      // A finger is drawn as a thick line of skin: a shape, not an outline.
      if (el.hasAttribute('data-shape')) return 'fill';
      return Number(el.getAttribute('stroke-width') ?? 0) >= 15 ? 'band' : 'stroke';
    }
    if (Number(el.getAttribute('opacity') ?? 1) < 0.8) return 'soft';
    return lined && big(el) ? 'solid' : 'fill';
  };
  root.querySelectorAll('svg *').forEach((el) => {
    // Words that have to read on anything keep the colours they were given.
    if (el.closest?.('[data-plain]')) return;
    const had = seen.get(el);
    let now = had;
    for (const name of PAINTS) {
      const raw = el.getAttribute(name);
      if (!raw || raw === 'none' || raw.startsWith('url(')) continue;
      const before = had?.[name];
      if (before && before[1] === raw) continue;
      const given = treat(raw, roleOf(el, name), part);
      now = { ...now, [name]: [raw, given] };
      if (given !== raw) el.setAttribute(name, given);
    }
    if (lined && !had && el.tagName === 'text' && !el.getAttribute('stroke')) {
      // The sign behind the words may be solid or bare paper: a paper edge keeps them readable on both.
      const css = (el as SVGElement).style;
      css.stroke = treat('#ffffff', 'fill', part);
      css.strokeWidth = '0.16em';
      css.paintOrder = 'stroke';
      css.strokeLinejoin = 'round';
    }
    if (now && now !== had) seen.set(el, now);
  });
}
