/**
 * What a narrator is talking about, shown as they say it (reels/explain.py).
 *
 * The planner only says which things a phrase needs and how they belong together: side by side, one
 * leading to the next, one inside the other, an amount. Where everything goes is worked out here, so
 * nothing overlaps, nothing is cut off and the band for the spoken words stays free.
 */
import React, { useMemo } from 'react';
import { AbsoluteFill } from 'remotion';
import { closeUp, CONTACTS, holdAt, onFloor, roomOf, type ContactKind } from './contact';
import { backOut, clamp01, easeInOut, easeOut } from './motion';
import type { AnimalLayer, Around, CharacterLayer, ExplainItem, ExplainLayer, ExplainPicture, StyleSet } from './schema';
import { Creature, doing, FEET, Heading, PaperCard, RoomView } from './Set';
import { Drawn, lineWeight, useVisualStyle } from './Style';
import { ActorView, shapeOf } from './toon/Actor';
import { bonesOf, frameAt, momentOf, onScreen, palmOf, paceOf, type Aim } from './toon/acting';
import { Beast } from './toon/Beast';
import { creatureFor, extentOf } from './toon/creatures';
import { goingOn, Happen } from './toon/Happen';
import { fromAbove } from './toon/FromAbove';
import { homemade } from './toon/Homemade';
import { fitWords, inkOf, Kit, type Thing } from './toon/kit';
import { nameOf, thingFor } from './toon/library';
import { clamp, DAYLIGHT, lerp, lum, mix } from './toon/rig';
import { beastAt, enrol } from './toon/zoo';

export interface Box { x: number; y: number; w: number; h: number }
const FONT = '"cl-archivo-black", "cl-inter", sans-serif';
const SWAP = 0.3;
const LABEL = 104;
/** Somebody flat on the ground: how wide for how high. */
const LYING = 2.9;
const LIBRARY_HOWS = new Set(['one', 'together', 'side-by-side', 'leads-to', 'inside', 'parts', 'steps', 'bars', 'many']);

/** Everything but the words being said, which have the band from 1370 down (captions.py EXPLAINED_Y). */
export const roomFor = (titled: boolean): Box => ({ x: 70, y: titled ? 400 : 230, w: 940, h: titled ? 925 : 1095 });

/** How high the style's own figure stands: big beside a single picture, small under a full one. */
export const hostTall = (p: ExplainPicture | undefined): number => (!p || p.items.length < 2 ? 560 : 380);

/** The room left for a picture when a figure stands there and a heading hangs above it. */
export function besideHost(p: ExplainPicture, around: Around, top: number): Box {
  if (hostTall(p) > 400) return { x: around.left ? 470 : 90, y: top, w: 520, h: Math.min(800, FEET - 20 - top) };
  return { x: 70, y: top, w: 940, h: FEET - 400 - top };
}

/** Where each item of a picture goes. */
export function layout(how: string, n: number, r: Box, shapes: number[] = [], downs: Array<number | undefined> = []): Box[] {
  const cols = (count: number, gap = 36): Box[] => {
    const w = (r.w - gap * (count - 1)) / count;
    return Array.from({ length: count }, (_, i) => ({ x: r.x + i * (w + gap), y: r.y, w, h: r.h }));
  };
  if (n <= 0) return [];
  if (how === 'leads-to' && n > 1) {
    // Down the tall frame, each a step to the side so the arrow between them has room.
    const h = r.h / n;
    const w = Math.min(r.w * 0.66, 620);
    return Array.from({ length: n }, (_, i) => ({ x: i % 2 ? r.x + r.w - w : r.x, y: r.y + i * h, w, h: h - 14 }));
  }
  if (how === 'steps' && n > 1) {
    const h = Math.min(320, r.h / n);
    const top = r.y + (r.h - h * n) / 2;
    return Array.from({ length: n }, (_, i) => ({ x: r.x, y: top + i * h, w: r.w, h: h - 24 }));
  }
  if (how === 'inside' && n > 1) {
    const lens = Math.min(r.w * 0.6, r.h * 0.6);
    const inner = lens * 0.7;
    const at = { x: r.x + r.w - lens, y: r.y + r.h - lens };
    const each = inner / (n - 1);
    return [
      { x: r.x, y: r.y, w: r.w * 0.8, h: r.h * 0.74 },
      ...Array.from({ length: n - 1 }, (_, i) => ({ x: at.x + (lens - inner) / 2 + i * each, y: at.y + (lens - inner) / 2, w: each, h: inner })),
    ];
  }
  if (how === 'parts' && n > 1) {
    const chip = { w: 400, h: 150 };
    // Names of what is high up go above and the others below, so no line crosses the picture.
    let spots: Array<[number, number]> = [[0, 0], [1, 1], [1, 0], [0, 1]];
    if (n > 2 && n < 6 && downs.slice(1, n).every((d) => d !== undefined)) {
      const order = Array.from({ length: n - 1 }, (_, i) => i).sort((a, b) => downs[a + 1]! - downs[b + 1]! || a - b);
      const top = Math.ceil((n - 1) / 2);
      spots = [];
      order.forEach((i, rank) => { spots[i] = rank < top ? [rank, 0] : [1 - (rank - top), 1]; });
    } else if (n === 2 && (downs[1] ?? 0) > 0.6) spots = [[0, 1]];
    return [
      { x: r.x + 150, y: r.y + chip.h + 20, w: r.w - 300, h: r.h - 2 * chip.h - 40 },
      ...Array.from({ length: n - 1 }, (_, i) => {
        const [sx, sy] = spots[i % 4]!;
        return { x: sx ? r.x + r.w - chip.w : r.x, y: sy ? r.y + r.h - chip.h : r.y, ...chip };
      }),
    ];
  }
  if (n === 1) return [{ ...r }];
  // Four side by side are slivers: two rows of two.
  if (n === 4 && how !== 'bars') {
    const h = r.h / 2;
    return cols(2).flatMap((c) => [{ ...c, h: h - 16 }, { ...c, y: r.y + h, h: h - 16 }]).sort((a, b) => a.y - b.y || a.x - b.x);
  }
  if (how !== 'bars' && stacks(n, r, shapes)) {
    const h = r.h / n;
    return Array.from({ length: n }, (_, i) => ({ x: r.x, y: r.y + i * h, w: r.w, h: h - 24 }));
  }
  return cols(n);
}

/**
 * Things of known sizes, standing on one line, each as tall as it is beside the others: the widths
 * share the room, so that the giant one is never squeezed smaller than the ordinary one.
 */
export function toScale(r: Box, shapes: number[], scales: number[], labels: number, gap = 30, /** Everyone in one scene stands close: elbows may overlap. */ near = 1): Array<Box & { tall: number }> {
  // Its longer side is what is big about it: a car is twice a man's length, not twice his height.
  const high = shapes.map((a, i) => scales[i]! / Math.max(1, a));
  const wide = shapes.map((a, i) => a * high[i]! * near);
  const most = Math.max(...high);
  const tall = Math.min((r.h - labels) / most, (r.w - gap * (shapes.length - 1)) / wide.reduce((a, b) => a + b, 0));
  const spare = Math.max(0, r.w - gap * (shapes.length - 1) - wide.reduce((a, b) => a + b, 0) * tall) / shapes.length;
  const top = r.y + (r.h - labels - tall * most) / 2;
  let x = r.x;
  return shapes.map((_, i) => {
    const w = wide[i]! * tall + spare;
    const box = { x, y: top, w, h: tall * most + labels, tall: tall * high[i]! };
    x += w + gap;
    return box;
  });
}

/** Rows of people or things one under the other, everybody the same height and the first ones level: which is longer is plain. */
export function rows(r: Box, shapes: number[], labels: number, /** Room for an arrow down to the next, and each in the middle. */ arrows = false): Array<Box & { tall: number }> {
  const n = shapes.length;
  const gap = arrows ? 150 : 24;
  const tall = Math.min(r.h / n - labels - gap, r.w / Math.max(...shapes));
  const each = tall + labels + gap;
  const top = r.y + (r.h - each * n) / 2;
  return shapes.map((a, i) => ({ x: arrows ? r.x + (r.w - Math.max(a * tall, 60)) / 2 : r.x, y: top + i * each, w: Math.max(a * tall, 60), h: tall + labels, tall }));
}

/** People next to each other are as tall as each other, however broad: a hero twice as wide was drawn half as high. */
export function level(r: Box, shapes: number[], labels: number, gap = 36): Array<Box & { tall: number }> {
  const w = (r.w - gap * (shapes.length - 1)) / shapes.length;
  const tall = Math.min(r.h - labels, ...shapes.map((a) => w / a));
  return shapes.map((_, i) => ({ x: r.x + i * (w + gap), y: r.y + (r.h - labels - tall) / 2, w, h: tall + labels, tall }));
}

/** Somebody with two things: three abreast they were all tiny (REEL_0087), so the things go one above the other. */
export function besidePerson(r: Box, items: ExplainItem[]): Box[] {
  const who = items.findIndex((it) => it.is === 'person');
  const left = who < 2;
  const w = r.w * 0.38;
  let row = 0;
  return items.map((_, i) => (i === who
    ? { x: left ? r.x : r.x + r.w - w, y: r.y, w, h: r.h }
    : { x: left ? r.x + w + 20 : r.x, y: r.y + (row++ * r.h) / 2, w: r.w - w - 20, h: r.h / 2 - 20 }));
}

/** Wide things go one above the other, tall ones next to each other: whichever shows them bigger. */
export function stacks(n: number, r: Box, shapes: number[]): boolean {
  if (n < 2 || n > 3 || shapes.length !== n) return false;
  const size = (w: number, h: number) => Math.min(...shapes.map((a) => Math.min(w * w / a, h * h * a)));
  return size(r.w, r.h / n - LABEL) > size(r.w / n - 36, r.h - LABEL);
}

/** What it does by itself, as a shift of the whole drawing. */
export function moved(does: ExplainItem['does'], t: number, seed: number, round = false): { s: number; r: number; x: number; y: number; a: number; on?: number } {
  const out: { s: number; r: number; x: number; y: number; a: number; on?: number } = { s: 1, r: 0, x: 0, y: 0, a: 1 };
  for (const m of does ?? []) {
    const u = t - m.at;
    if (u < 0) {
      if (m.do === 'grow') out.s *= 0.5;
      if (m.do === 'appear') out.a = 0;
      continue;
    }
    const k = easeInOut(clamp01(u / 1.1));
    if (m.do === 'grow') out.s *= lerp(0.5, 1, k);
    if (m.do === 'shrink') out.s *= lerp(1, 0.42, k);
    if (m.do === 'shake') { out.x += 9 * Math.sin(u * 46); out.r += 1.6 * Math.sin(u * 39 + 1); }
    if (m.do === 'spin' || m.do === 'roll') out.r += 150 * u;
    if (m.do === 'bounce') out.y -= 46 * Math.abs(Math.sin(u * 5.2));
    if (m.do === 'fall') {
      // A coin that toppled lay with its pound sign on its side (REEL_0096): what is round is tossed, bounces and stays upright.
      if (round) { out.y -= u < 0.6 ? 220 * Math.sin((Math.PI * u) / 0.6) : 70 * Math.abs(Math.sin((u - 0.6) * 7)) * Math.exp(-3.2 * (u - 0.6)); } else out.r += 82 * easeOut(clamp01(u / 0.5));
    }
    if (m.do === 'fly') { out.y -= 1300 * clamp01(u / 1.1) ** 2; out.x += 160 * clamp01(u / 1.1); }
    if (m.do === 'drive' || m.do === 'slide') out.x += 1200 * clamp01(u / 1.4) ** 2;
    if (m.do === 'vanish') { out.s *= lerp(1, 0.3, clamp01(u / 0.3)); out.a *= 1 - clamp01(u / 0.3); }
    if (m.do === 'crumble') out.a *= 1 - clamp01((u - 0.1) / 0.7);
    if (m.do === 'explode') out.a *= u > 0.12 ? 0 : 1;
    if (m.do === 'appear') { out.a = clamp01(u / 0.12); out.s *= lerp(0.5, 1, backOut(clamp01(u / 0.3))); }
    if (m.do === 'on' || m.do === 'open') out.on = clamp01(u / 0.15);
    if (m.do === 'off' || m.do === 'close') out.on = 1 - clamp01(u / 0.15);
  }
  // Nothing on a phone screen is ever quite still.
  out.y += 5 * Math.sin(t * 1.7 + seed * 2.1);
  out.r += 0.9 * Math.sin(t * 1.2 + seed);
  return out;
}

const drawingOf = (item: ExplainItem): Thing | undefined => (item.markup ? homemade({ markup: item.markup, w: item.w, h: item.h, words_at: item.words_at, sits: item.sits }, nameOf(item.thing)) : fromAbove(item.thing) ?? thingFor(item.thing));

/** "£2.92" counts up to itself; a year or a word is just there. */
export function counting(text: string, k: number): string {
  const m = /^([^\d]*)(\d[\d,]*)(\.\d+)?(.*)$/.exec(text);
  if (!m || k >= 1) return text;
  const whole = Number(m[2]!.replace(/,/g, ''));
  const places = (m[3] ?? '.').length - 1;
  if (!m[1]!.trim() && !m[3] && !m[2]!.includes(',') && whole >= 1000 && whole <= 2100) return text;
  if (/\d/.test(m[4]!)) return text; // "3 out of 10", "1:30"
  const now = ((whole + Number(m[3] ?? 0)) * k).toFixed(places);
  const [a, b] = now.split('.');
  return `${m[1]}${m[2]!.includes(',') ? Number(a).toLocaleString('en-GB') : a}${b ? `.${b}` : ''}${m[4]}`;
}

/** How far each of a row stands from the next, by its own width. */
const STEP = { person: 0.72, other: 0.86 };
const stepOf = (item: ExplainItem) => (item.is === 'person' ? STEP.person : STEP.other);
const inRow = (item: ExplainItem) => (item.row && item.row > 1 && !item.close ? item.row : 0);

/** A queue is one line; four wide things next to each other are slivers, so those stand two deep. */
export function linesOf(item: ExplainItem): [number, number] {
  const n = inRow(item);
  return n > 2 && item.is === 'thing' && shapeOfOne(item) > 1.1 ? [Math.ceil(n / 2), 2] : [Math.max(1, n), 1];
}

/** Width over height of what an item draws: a queue is as wide as everybody in it. */
export function shapeOfItem(item: ExplainItem): number {
  const [cols, deep] = linesOf(item);
  return (shapeOfOne(item) * (1 + (cols - 1) * stepOf(item))) / deep;
}

function shapeOfOne(item: ExplainItem): number {
  if (item.is === 'number' || item.is === 'words') return 2.2;
  if (item.is === 'person' && item.close) return 1;
  if (item.is === 'person' && item.who?.perch?.ground) return LYING;
  if (item.is === 'person') return item.who?.build === 'mighty' ? 0.78 : 0.5;
  if (item.is === 'animal') { const e = extentOf(creatureFor(item.species)); return e.w / e.h; }
  const d = drawingOf(item);
  return d ? d.w / d.h : 1;
}

/** So many out of so many, drawn with at most 40: 50 in 100 is 20 of 40, never all of them. */
export function outOf(all: number, some: number): [number, number] {
  const real = Math.max(2, Math.round(all));
  const part = clamp(Math.round(some), 0, real);
  if (real <= 40) return [real, part];
  // Few enough to count, and as near to the true share as can be drawn.
  let best: [number, number] = [40, 0];
  let off = Infinity;
  for (let n = 40; n >= 10; n--) {
    const k = part ? Math.max(1, Math.round((n * part) / real)) : 0;
    const miss = Math.abs(k / n - part / real);
    if (miss < off - 1e-9) { best = [n, k]; off = miss; }
  }
  return best;
}

const inkOn = (tone: string | undefined) => (tone && lum(tone) > 0.42 ? '#17141f' : '#ffffff');

const Words: React.FC<{ text: string; box: Box; fill: string; edge?: string; max?: number; align?: 'start' | 'middle'; lines?: number }> = ({ text, box, fill, edge, max = 260, align = 'middle', lines = 3 }) => {
  const { size, lines: rows } = fitWords(text, box.w, box.h, 'archivo-black', max, lines);
  const step = size * 1.06;
  const top = box.y + (box.h - rows.length * step) / 2 + size * 0.86;
  return (
    <text data-plain="" textAnchor={align} fontFamily={FONT} fontWeight={900} fontSize={size} fill={fill} stroke={edge} strokeWidth={edge ? size * 0.13 : undefined} strokeLinejoin="round" paintOrder="stroke">
      {rows.map((l, i) => <tspan key={i} x={align === 'start' ? box.x : box.x + box.w / 2} y={top + i * step}>{l}</tspan>)}
    </text>
  );
};

/** What it is called: a chip that always reads, whatever is behind it. */
const Label: React.FC<{ text: string; cx: number; y: number; w: number; k: number }> = ({ text, cx, y, w, k }) => {
  const { size, lines } = fitWords(text, w - 48, LABEL - 26, 'archivo-black', 56, 2);
  const wide = Math.min(w, Math.max(...lines.map((l) => [...l].reduce((q, c) => q + (/[MWmw]/.test(c) ? 1 : /[A-Z]/.test(c) ? 0.8 : /[ il.,']/.test(c) ? 0.36 : 0.66), 0))) * size + 48);
  const h = lines.length * size * 1.08 + 26;
  const x = clamp(cx, 30 + wide / 2, 1050 - wide / 2);
  return (
    <g data-plain="" transform={`translate(${x} ${y + LABEL / 2}) scale(${k})`} opacity={clamp01(k * 3)}>
      <rect x={-wide / 2} y={-h / 2} width={wide} height={h} rx={20} fill="#fffdf6" stroke="#17141f" strokeWidth={5} />
      <text textAnchor="middle" fontFamily={FONT} fontWeight={900} fontSize={size} fill="#17141f">
        {lines.map((l, i) => <tspan key={i} x={0} y={-h / 2 + 13 + size * 0.88 + i * size * 1.08}>{l}</tspan>)}
      </text>
    </g>
  );
};

interface Shown { item: ExplainItem; box: Box; t: number; seconds: number; index: number; tone?: string; /** 0..1: how far it has come in. */ inK: number; /** In one scene with others. */ tight?: boolean }

/** How tall somebody is drawn in this box, by the 820 units of a standing figure, and where their feet are. */
function figureIn(item: ExplainItem, box: Box, body: string | undefined, tight?: boolean): { k: number; feet: number } {
  const shape = shapeOf(item.who as CharacterLayer, body);
  const down = !!item.who!.perch?.ground;
  const tall = down ? 330 : 820 * Math.max(0.8, shape.tall);
  const k = Math.min(box.h / (tall * 1.03), box.w / (down ? 330 * LYING : (item.who!.build === 'mighty' ? 640 : 410) * (tight ? 0.76 : 1)));
  // Three side by side are small: in the middle of their boxes, as things are, not at the foot.
  return { k, feet: Math.min(box.y + box.h, box.y + box.h / 2 + (tall * k) / 2 + 20) };
}

/** Walking and running happen on the spot: a runner was out of the picture in a second. */
const onTheSpot = (who: CharacterLayer): CharacterLayer => ({ ...who, actions: who.actions?.map((a) => (paceOf(who, a.action) ? { ...a, still: true } : a)) });

/** Whoever stands in this box, as the engine draws them. */
function standing(item: ExplainItem, box: Box, body: string | undefined, tight?: boolean): CharacterLayer {
  const { k, feet } = figureIn(item, box, body, tight);
  return { ...onTheSpot(item.who as CharacterLayer), kind: 'character', x: box.x + box.w / 2 - 210 * k, y: feet - 800 * k, w: 420 * k, h: 820 * k, effect: 'none', delay: 0, exit: undefined } as CharacterLayer;
}

/** Where a part of somebody is in the frame, whatever they are doing. */
export function partAt(layer: CharacterLayer, body: string | undefined, t: number, seconds: number, index: number, part: 'head' | 'palm' | 'feet' | 'waist'): [number, number] {
  const m = shapeOf(layer, body);
  const f = frameAt(layer, Math.max(0, t), seconds, index);
  const b = bonesOf(f, m);
  const p: [number, number] = part === 'palm' ? palmOf(b, f).at : part === 'feet' ? [(b.aL[0] + b.aR[0]) / 2, (b.aL[1] + b.aR[1]) / 2] : part === 'waist' ? [(b.pelvis[0] + b.chest[0]) / 2, (b.pelvis[1] + b.chest[1]) / 2] : b.head;
  return onScreen(layer, f, p, m.tall);
}

/** One item, or a row of it: a queue comes in one after the other, the last one first behind. */
const Item: React.FC<Shown> = (q) => {
  const n = inRow(q.item);
  if (!n) return <One {...q} />;
  const { item, box, t, index } = q;
  const [cols, deep] = linesOf(item);
  const wide = box.w / (1 + (cols - 1) * stepOf(item));
  const high = box.h / deep;
  const others = item.others ?? [];
  return (
    <>
      {Array.from({ length: n }, (_, i) => {
        const who = i % (others.length + 1) ? { ...item.who, ...others[(i % (others.length + 1)) - 1] } : item.who;
        const inK = q.inK >= 1 && t - item.at > 0.3 + i * 0.07 ? 1 : q.inK * clamp01((t - item.at - i * 0.07) / 0.2 + (q.inK >= 1 && item.at < 0.1 ? 1 : 0));
        return inK > 0 ? <One key={i} {...q} item={{ ...item, who, row: undefined }} box={{ x: box.x + (i % cols) * wide * stepOf(item), y: box.y + Math.floor(i / cols) * high, w: wide, h: high }} index={index + i * 31} inK={inK} /> : null;
      })}
    </>
  );
};

/** One of them, drawn as big as its box allows, standing on the bottom of it. */
const One: React.FC<Shown> = ({ item, box, t, seconds, index, tone, inK, tight }) => {
  const style = useVisualStyle();
  const ink = inkOf(style);
  const m = moved(item.does, t, index, /coin|penny|ball|wheel|clock|medal|button|badge|plate|token/.test(item.thing ?? ''));
  const cx = box.x + box.w / 2;
  const base = box.y + box.h;
  const mid = box.y + box.h / 2;
  const s = m.s * inK;
  const around = `translate(${(cx + m.x).toFixed(1)} ${(mid + m.y).toFixed(1)}) rotate(${m.r.toFixed(2)}) scale(${s.toFixed(4)}) translate(${-cx} ${-mid})`;
  if (item.is === 'number' || item.is === 'words') {
    const text = item.is === 'number' ? counting(item.text ?? '', easeOut(clamp01((t - item.at) / 0.8))) : item.text ?? '';
    const fill = inkOn(tone);
    if (style.set && style.set.words !== 'outlined') {
      return <g transform={around} opacity={m.a}><PaperCard text={text} box={box} set={style.set} loud={item.is === 'number'} seed={index} lines={item.is === 'number' ? 2 : 4} /></g>;
    }
    return <g transform={around} opacity={m.a}><Words text={text} box={box} fill={item.is === 'number' ? '#ffd84a' : fill} edge={item.is === 'number' ? '#17141f' : tone ? undefined : '#17141f'} max={item.is === 'number' ? 330 : 210} lines={item.is === 'number' ? 2 : 4} /></g>;
  }
  if (item.is === 'person' && item.who && item.close) {
    // The head alone, in a round frame of its own.
    const d = Math.min(box.w, box.h);
    const small = shapeOf(item.who as CharacterLayer, style.body);
    const h = (d * 2.05) / Math.max(0.62, Math.min(1.1, small.head * small.tall));
    const there = { ...onTheSpot(item.who as CharacterLayer), kind: 'character', x: 0, y: 0, w: (h * 420) / 820, h, effect: 'none', delay: 0, exit: undefined, shadow: false } as CharacterLayer;
    // The frame goes where the head goes: a run, a push or a bow took it out of the picture.
    const near = [-0.4, -0.2, 0, 0.2, 0.4].map((q) => partAt(there, style.body, t + q, seconds, index, 'head'));
    const follow = (n: 0 | 1) => clamp(near.reduce((sum, p) => sum + p[n], 0) / near.length, near[2]![n] - d * 0.07, near[2]![n] + d * 0.07);
    return (
      <foreignObject x={0} y={0} width={1080} height={1920} style={{ overflow: 'visible' }}>
        <div style={{ position: 'absolute', left: cx - d / 2, top: mid - d / 2, width: d, height: d, borderRadius: '50%', overflow: 'hidden', boxSizing: 'border-box', border: '10px solid #17141f', background: tone ? mix(tone, '#ffffff', 0.45) : '#fffaf0', transform: `translate(${m.x}px, ${m.y}px) scale(${s})`, opacity: m.a }}>
          <div style={{ position: 'absolute', left: d / 2 - follow(0), top: d * 0.47 - follow(1) }}><ActorView layer={there} t={t} sceneSeconds={seconds} index={index} /></div>
        </div>
      </foreignObject>
    );
  }
  if (item.is === 'person' && item.who) {
    const layer = standing(item, box, style.body, tight);
    const { flip } = momentOf(layer, Math.max(0, t), seconds);
    const thing = item.holds ? drawingOf(item.holds) : undefined;
    const held = thing && item.holds ? () => {
      // A board, a box or a bag is held near its top, or it hides the face of whoever shows it.
      const broad = !thing.over && thing.w > thing.h * 0.4 && Math.min(thing.w, thing.h) > 110;
      const grip = broad ? [0, -thing.h * 0.97] : thing.grip ?? [0, -Math.min(thing.h * 0.45, 90)];
      const kit = new Kit({ t, light: { ...DAYLIGHT, from: (DAYLIGHT.from * flip) as -1 | 1 }, ink, colors: item.holds!.colors, says: item.holds!.says, on: thing.lit ? 1 : 0, id: `eh${index}`, mirrored: flip < 0 });
      // Nothing in a hand is bigger than whoever holds it can carry.
      const fits = Math.min(1, (broad ? 290 : 340) / Math.max(thing.w, thing.h));
      return <g transform={`scale(${fits}) translate(${-grip[0]!} ${-grip[1]!})`}>{thing.draw(kit)}</g>;
    } : undefined;
    return (
      <foreignObject x={0} y={0} width={1080} height={1920} style={{ overflow: 'visible' }}>
        <div style={{ position: 'absolute', left: 0, top: 0, width: 1080, height: 1920, transformOrigin: `${cx}px ${layer.y + (layer.h * 800) / 820}px`, transform: `translate(${m.x}px, 0px) scale(${s})`, opacity: m.a }}>
          <ActorView layer={layer} t={t} sceneSeconds={seconds} index={index} held={held} />
        </div>
      </foreignObject>
    );
  }
  if (item.is === 'animal') {
    const c = creatureFor(item.species);
    const e = extentOf(c);
    const k = Math.min(box.w / (e.w * 1.12), box.h / (e.h * 1.12));
    const acts = item.acts?.length ? item.acts : [{ at: 0, action: 'idle' }];
    const layer = { kind: 'animal', species: item.species, x: 0, y: 0, w: 380, actions: acts, color: item.colors?.[0] } as AnimalLayer;
    const a = enrol(layer, index, 1, 0);
    const f = beastAt(a, t, seconds).f;
    const kit = new Kit({ t, light: DAYLIGHT, ink: { ...ink, w: (ink.w * 1.5) / Math.max(1, k) }, seed: index, id: `eb${index}` });
    return <g transform={around} opacity={m.a}><g transform={`translate(${cx} ${mid + (e.h * k) / 2}) scale(${k})`}><Beast c={c} k={kit} f={f} coat={item.colors?.[0]} since={t} gone={0} seed={index} /></g></g>;
  }
  const thing = drawingOf(item);
  if (!thing) return <g transform={around}><Words text={item.thing ?? ''} box={box} fill={inkOn(tone)} /></g>;
  const k = Math.min(box.w / thing.w, box.h / thing.h) * 0.94;
  const foot = mid + (thing.h * k) / 2;
  const kit = new Kit({ t, light: DAYLIGHT, ink: { ...ink, w: (ink.w * 1.9) / Math.max(1, k) }, colors: item.colors, on: m.on ?? (thing.lit ? 1 : 0), says: item.says, seed: index, id: `et${index}` });
  return (
    <g>
      <g transform={around} opacity={m.a}><g transform={`translate(${cx} ${foot}) scale(${k})`}>{thing.draw(kit)}</g></g>
      {goingOn(item.does, t, seconds).map((q) => (
        <foreignObject key={q.what} x={0} y={0} width={1080} height={1920} style={{ overflow: 'visible' }}>
          <Happen it={{ ...q, x: cx, y: foot, w: thing.w * k, h: thing.h * k, floor: foot, k: clamp((thing.w * k) / 260, 0.8, 2.2), ink: style.ink ?? '#1b1b1b', lw: lineWeight(style), seed: index }} />
        </foreignObject>
      ))}
    </g>
  );
};

/** How far in it is: a quick pop, or already there in the reel's first frame. */
const cameIn = (at: number, t: number, still: number) => (at <= still ? 1 : t < at ? 0 : 0.6 + 0.4 * backOut(clamp01((t - at) / 0.26)));

const Arrow: React.FC<{ from: [number, number]; to: [number, number]; k: number; color: string; edge: string }> = ({ from: [x0, y0], to: [x1, y1], k, color, edge }) => {
  if (k <= 0) return null;
  const mx = (x0 + x1) / 2 + (y1 - y0) * 0.22;
  const my = (y0 + y1) / 2 - (x1 - x0) * 0.22;
  const at = (q: number): [number, number] => [(1 - q) ** 2 * x0 + 2 * q * (1 - q) * mx + q * q * x1, (1 - q) ** 2 * y0 + 2 * q * (1 - q) * my + q * q * y1];
  const pts = Array.from({ length: 21 }, (_, i) => at((i / 20) * k));
  const [hx, hy] = pts[20]!;
  const [bx, by] = at(Math.max(0, k - 0.12));
  const a = (Math.atan2(hy - by, hx - bx) * 180) / Math.PI;
  const d = `M${pts.map((p) => p.map((v) => v.toFixed(1)).join(' ')).join('L')}`;
  const head = 'M26 0L-34 -40L-20 0L-34 40Z';
  return (
    <g strokeLinecap="round" strokeLinejoin="round" fill="none">
      <path d={d} stroke={edge} strokeWidth={34} />
      <path d={head} transform={`translate(${hx} ${hy}) rotate(${a})`} fill={edge} stroke={edge} strokeWidth={18} />
      <path d={d} stroke={color} strokeWidth={18} />
      <path d={head} transform={`translate(${hx} ${hy}) rotate(${a})`} fill={color} />
    </g>
  );
};

/** What joins two people: a web line, a rope, a lead. Painted on its own it was a stick figure (REEL_0072). */
const Tether: React.FC<{ a: [number, number]; b: [number, number]; what: string; color?: string; k: number; t: number; round: boolean; ink: string }> = ({ a, b, what, color, k, t, round, ink }) => {
  if (k <= 0) return null;
  const fill = color ?? (what === 'web' ? '#ffffff' : what === 'chain' ? '#aab3bf' : '#b98a55');
  const end: [number, number] = [lerp(a[0], b[0], k), lerp(a[1], b[1], k)];
  const sag = 10 + 6 * Math.sin(t * 3);
  const d = `M${a[0]} ${a[1]}Q${(a[0] + end[0]) / 2} ${(a[1] + end[1]) / 2 + sag} ${end[0]} ${end[1]}`;
  const dash = what === 'chain' ? '26 12' : undefined;
  return (
    <g fill="none" strokeLinecap="round">
      <path d={d} stroke={ink} strokeWidth={what === 'web' ? 17 : 22} />
      <path d={d} stroke={fill} strokeWidth={what === 'web' ? 9 : 14} strokeDasharray={dash} />
      {round && k >= 1 ? [-16, 0, 16].map((y) => <g key={y}><ellipse cx={b[0]} cy={b[1] + y} rx={54} ry={12} stroke={ink} strokeWidth={15} /><ellipse cx={b[0]} cy={b[1] + y} rx={54} ry={12} stroke={fill} strokeWidth={8} /></g>) : null}
    </g>
  );
};

/** What somebody does while they do it to the other one, and after. */
const DOING: Record<ContactKind, Array<[number, string]>> = {
  hit: [[0, 'punch'], [0.55, 'idle']], kick: [[0, 'kick'], [1.05, 'idle']], push: [[-0.05, 'push'], [0.8, 'idle']], hug: [[-0.1, 'hug']],
  drag: [[-0.1, 'pull']], lift: [[0, 'idle']], throw: [[0, 'idle']], slam: [[0, 'idle']], grab: [[0, 'idle']], 'grab-by-leg': [[0, 'idle']], carry: [[0, 'idle']], catch: [[0, 'idle']],
};
const ON_ARMS = new Set<ContactKind>(['lift', 'throw', 'carry', 'catch']);
/** The other one is still standing there, whatever is done to them. */
const UPRIGHT = new Set<ContactKind>(['hug']);

/** Two in one scene, one doing something to the other: hit, thrown, lifted, slammed. */
const Contact: React.FC<{ p: ExplainPicture; t: number; until: number; r: Box; still: number; seed: number; disc: string }> = ({ p, t, until, r, still, seed, disc }) => {
  const style = useVisualStyle();
  const c = p.contact!;
  const kind = c.what as ContactKind;
  const [a, b] = [p.items[c.from]!, p.items[c.to]!];
  const labelled = p.items.some((it) => it.label) ? LABEL + 8 : 0;
  const q = clamp((b.scale ?? 1) / (a.scale ?? 1), 0.25, 2.2);
  const need = roomOf(kind, q, c.stays);
  const tallA = Math.min((r.w + 90) / (need.back + need.ahead), (r.h - labelled) / need.up);
  const tallB = tallA * q;
  const dir = c.from < c.to ? 1 : -1;
  const floor = r.y + (r.h - labelled + need.up * tallA) / 2;
  const mid = r.x + r.w / 2 - (dir * (need.ahead - need.back) * tallA) / 2;
  const u = t - c.at;
  const h = holdAt(kind, u, q, c.stays);

  const shapeA = shapeOf(a.who as CharacterLayer, style.body);
  const ka = tallA / (820 * Math.max(0.8, shapeA.tall));
  const feels = a.who!.actions?.[0]?.expression;
  const layerA = {
    ...onTheSpot(a.who as CharacterLayer), kind: 'character', x: mid - 210 * ka, y: floor - 800 * ka, w: 420 * ka, h: 820 * ka, effect: 'none', delay: 0, exit: undefined, facing: dir > 0 ? 'right' : 'left', perch: undefined,
    actions: [...(DOING[kind][0]![0] + c.at > 0.05 ? [{ at: 0, action: 'idle', expression: feels }] : []), ...DOING[kind].map(([at, action]) => ({ at: Math.max(0, c.at + at), action, expression: feels }))],
  } as CharacterLayer;
  const aim: Aim | undefined = h.to && h.k > 0 ? { to: h.to, left: h.left, k: h.k, fix: 1, hand: 'grip', lk: 0.6 * h.k } : undefined;
  const fa = frameAt(layerA, Math.max(0, t), until, seed * 7 + c.from, aim);
  const palm = onScreen(layerA, fa, palmOf(bonesOf(fa, shapeA), fa).at, shapeA.tall);

  // Where they are by themselves, and where the hand has them.
  const thick = 0.085 * tallB;
  const free: [number, number] = [mid + dir * h.them.x * tallA, floor - h.them.y * tallA];
  const by = h.them.by ?? 0;
  const high = h.them.by === undefined ? 0 : lerp(by * tallB, floor - palm[1] + (h.them.over ?? 0) * tallB, h.them.k);
  const lean = h.them.by === undefined ? h.them.lean : onFloor(h.them.lean, Math.max(high, thick), tallB, by, thick);
  const at: [number, number] = h.them.by === undefined ? free : [lerp(free[0], palm[0], h.them.k), floor - Math.max(high, by > 0.1 ? 0 : thick * h.them.k)];
  const struck = u > (kind === 'catch' ? -9 : kind === 'hit' ? 0.14 : kind === 'kick' ? 0.38 : kind === 'push' ? 0.2 : 0);
  const landed = kind === 'hit' || kind === 'kick' || kind === 'push' ? u > 0.75 : false;
  const [inA, inB] = [cameIn(a.at, t, still), cameIn(b.at, t, still)];
  const jolt = h.blow && h.blow.since < 0.22 ? 16 * (1 - h.blow.since / 0.22) * Math.sin(h.blow.since * 90) * (c.stays ? 0.4 : 1) : 0;
  let them: React.ReactNode;
  if (b.is === 'person' && b.who) {
    const shape = shapeOf(b.who as CharacterLayer, style.body);
    const kb = tallB / (820 * Math.max(0.8, shape.tall));
    const mood = b.who.actions?.[0]?.expression;
    const own = b.who.actions?.[0]?.action ?? 'idle';
    const before = ['fall', 'lie', 'float', 'fly', 'collapse', 'faint', 'trip', 'slip', 'flail'].includes(own) ? 'idle' : own;
    const act = kind === 'hug' ? 'hug' : c.stays || !struck ? before : landed ? 'idle' : 'flail';
    const layer = {
      ...onTheSpot(b.who as CharacterLayer), kind: 'character', x: -210 * kb, y: -800 * kb + by * tallB, w: 420 * kb, h: 820 * kb, effect: 'none', delay: 0, exit: undefined, facing: dir > 0 ? 'left' : 'right', perch: undefined, shadow: false,
      actions: [{ at: 0, action: act, expression: landed && !c.stays ? 'confused' : struck && !UPRIGHT.has(kind) && !c.stays ? 'scared' : mood }],
    } as CharacterLayer;
    them = <ActorView layer={layer} t={t} sceneSeconds={until} index={seed * 7 + c.to} />;
  } else {
    // A car or a dog is as wide as it is: it is held up the way it stands.
    const wide = tallB * shapeOfItem(b);
    const box = { x: -wide / 2, y: -tallB + (by ? tallB / 2 : 0), w: wide, h: tallB };
    them = <svg width={1} height={1} style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible' }}><Item item={{ ...b, label: undefined }} box={box} t={t} seconds={until} index={seed * 7 + c.to} tone={p.tone} inK={1} /></svg>;
  }
  const upright = b.is !== 'person' && (h.them.by ?? 0) > 0.3 ? 90 * clamp01(h.them.k) : 0;
  const shade = clamp(1 - (floor - at[1]) / (tallA * 1.3), 0.25, 1);
  const headed = Math.sin((lean * Math.PI) / 180) * dir * tallB * (0.5 - by);
  const other = h.gone || inB <= 0 ? null : (
    <foreignObject key="them" x={0} y={0} width={1080} height={1920} style={{ overflow: 'visible' }}>
      <div style={{ position: 'absolute', left: at[0], top: at[1], width: 0, height: 0, transform: `rotate(${(dir * (lean - upright)).toFixed(2)}deg) scale(${inB.toFixed(3)})`, transformOrigin: '0 0' }}>{them}</div>
    </foreignObject>
  );
  const actor = inA > 0 ? (
    <foreignObject key="actor" x={0} y={0} width={1080} height={1920} style={{ overflow: 'visible' }}>
      <div style={{ position: 'absolute', left: 0, top: 0, width: 1080, height: 1920, transformOrigin: `${mid}px ${floor}px`, transform: `scale(${inA})` }}><ActorView layer={layerA} t={t} sceneSeconds={until} index={seed * 7 + c.from} aim={aim} /></div>
    </foreignObject>
  ) : null;
  const hit = h.blow;
  const spot: [number, number] | undefined = hit && [mid + dir * hit.x * tallA, floor - hit.y * tallA];
  const near = labelled ? undefined : closeUp(kind, q, u, c.stays);
  const cracked = kind === 'slam' && u > SLAMMED;
  return (
    <g>
      <ellipse cx={540} cy={floor - (need.up * tallA) / 2} rx={r.w / 2 + 40} ry={(need.up * tallA) / 2 + 60} fill={disc} opacity={p.tone ? 1 : 0} />
      <g transform={`${near ? `translate(540 ${floor}) scale(${near.by.toFixed(4)}) translate(${(-(mid + dir * near.ahead * tallA)).toFixed(1)} ${-floor}) ` : ''}translate(${(jolt * 0.4).toFixed(1)} ${jolt.toFixed(1)})`}>
        {cracked ? [-1, ...(u > SLAMMED * 2.2 ? [1] : [])].map((s) => <Cracks key={s} x={mid + s * dir * (0.24 + q * 0.6) * tallA} y={floor} w={tallB * 0.62} />) : null}
        {inB > 0 && !h.gone ? <ellipse cx={at[0] + headed} cy={floor + 4} rx={(0.12 + 0.3 * Math.abs(Math.sin((lean * Math.PI) / 180))) * tallB} ry={0.022 * tallB} fill="#0b0620" opacity={0.24 * shade} /> : null}
        {/* Whoever is carried lies in front of the arms; else the hand that does it is what we see. */}
        {ON_ARMS.has(kind) ? [actor, other] : [other, actor]}
        {hit && spot && hit.since < 0.26 ? <Burst x={spot[0]} y={spot[1]} k={hit.since / 0.26} size={tallA * (kind === 'slam' ? 0.24 : 0.16)} /> : null}
      </g>
      {p.items.map((it, i) => {
        // Theirs stays put, clear of the other one's, wherever they are flung.
        const flung = LYING_AFTER.has(kind) && !c.stays ? need.ahead * tallA * 0.72 : 0;
        const from = mid + dir * Math.max(250, flung);
        const k = cameIn(it.at, t, still);
        return it.label && k > 0 ? <Label key={`l${i}`} text={it.label} cx={i === c.from ? mid : from} y={floor + 18} w={r.w / 2 - 20} k={it.at <= still ? 1 : backOut(clamp01((t - it.at - 0.12) / 0.24))} /> : null;
      })}
    </g>
  );
};
const LYING_AFTER = new Set<ContactKind>(['hit', 'kick', 'push', 'drag', 'throw', 'slam']);
/** When the first swing has landed. */
const SLAMMED = 0.72;

/** Where a blow lands: a jagged star that is gone in a quarter of a second. */
const Burst: React.FC<{ x: number; y: number; k: number; size: number }> = ({ x, y, k, size }) => {
  const pts = Array.from({ length: 20 }, (_, i) => {
    const far = (i % 2 ? 0.5 : i % 4 ? 0.86 : 1) * size * (0.55 + 0.6 * easeOut(k));
    const a = (i / 20) * Math.PI * 2 + 0.2;
    return `${(x + far * Math.cos(a)).toFixed(1)} ${(y + far * Math.sin(a) * 0.86).toFixed(1)}`;
  });
  return <path d={`M${pts.join('L')}Z`} fill="#ffd84a" stroke="#17141f" strokeWidth={8} strokeLinejoin="round" opacity={1 - clamp01((k - 0.6) / 0.4)} />;
};

const Cracks: React.FC<{ x: number; y: number; w: number }> = ({ x, y, w }) => (
  <g fill="none" stroke="#17141f" strokeWidth={9} strokeLinecap="round" strokeLinejoin="round">
    <path d={`M${x - w * 0.5} ${y + 14}l${w * 0.2} -10l${w * 0.12} 16l${w * 0.18} -14l${w * 0.16} 16l${w * 0.2} -12`} />
    <path d={`M${x - w * 0.18} ${y + 20}l${-w * 0.08} 22M${x + w * 0.12} ${y + 20}l${w * 0.1} 24`} strokeWidth={7} />
  </g>
);

/** Two that something can happen between: the one who does it has hands. */
const touching = (p: ExplainPicture): boolean => {
  const c = p.contact;
  return !!c && (CONTACTS as readonly string[]).includes(c.what) && c.from !== c.to && p.items.length === 2 && p.items[c.from]?.is === 'person' && !!p.items[c.from]?.who && ['person', 'animal', 'thing'].includes(p.items[c.to]?.is ?? '');
};

const trim = (b: Box, label: boolean): Box => (label ? { ...b, h: b.h - LABEL - 8 } : b);

/** One picture: its items where they belong, with what joins them. */
const Picture: React.FC<{ p: ExplainPicture; t: number; until: number; r: Box; accent: string; /** Whatever comes in by then was already there. */ still: number; seed: number }> = ({ p, t, until, r, accent, still, seed }) => {
  const how = LIBRARY_HOWS.has(p.how) ? p.how : 'one';
  const { items } = p;
  const style = useVisualStyle();
  const n = items.length;
  // One leading to another of a very different size stands beside it too: down the frame the size is lost.
  const sized = (how === 'together' && n > 1) || ((how === 'side-by-side' || how === 'leads-to') && n > 1 && n < 4 && items.every((it) => it.scale));
  const compared = (how === 'side-by-side' || how === 'leads-to') && n > 1 && n < 4;
  const queues = compared && items.some(inRow);
  const people = items.filter((it) => it.is === 'person');
  const even = compared && !sized && !queues && people.length > 1 && items.every((it) => it.is !== 'number' && it.is !== 'words' && !it.close && !it.who?.perch?.ground);
  const beside = how === 'together' && n === 3 && !p.line && people.length === 1 && items.every((it) => !inRow(it) && !it.scale && it.is !== 'number' && it.is !== 'words' && !it.close && !it.who?.perch?.ground);
  const boxes = useMemo((): Array<Box & { tall?: number }> => (queues || even ? queues ? rows(r, items.map(shapeOfItem), items.some((it) => it.label) ? LABEL + 8 : 0, how === 'leads-to') : level(r, items.map((it) => shapeOfItem(it) * (it.is === 'person' ? 0.78 : 1)), items.some((it) => it.label) ? LABEL + 8 : 0) : beside ? besidePerson(r, items) : sized ? toScale(r, items.map(shapeOfItem), items.map((it) => (it.scale ?? 1) * (inRow(it) ? Math.max(1, shapeOfItem(it)) : 1)), items.some((it) => it.label) ? LABEL + 8 : 0, how === 'together' ? 0 : 30, how === 'together' ? 0.78 : 1) : layout(how, n, r, items.map(shapeOfItem), items.map((it) => it.spot))), [sized, queues, even, beside, how, n, r, items]);
  const k = (i: number) => cameIn(items[i]!.at, t, still);
  const shown = (i: number) => k(i) > 0;
  const disc = p.tone ? mix(p.tone, '#ffffff', lum(p.tone) > 0.6 ? 0.5 : 0.2) : '#fffaf0';
  /** The part of a to-scale box its item fills, feet on the shared line. */
  const stand = (b: Box & { tall?: number }): Box => ({ x: b.x, w: b.w, y: b.y + b.h - (items.some((it) => it.label) ? LABEL + 8 : 0) - b.tall!, h: b.tall! });
  const draw = (i: number, box: Box) => (shown(i) ? <Item key={`i${i}`} item={items[i]!} box={box} t={t} seconds={until} index={seed * 7 + i} tone={p.tone} inK={k(i)} tight={how === 'together' || even} /> : null);
  const label = (i: number, box: Box) => (shown(i) && items[i]!.label ? <Label key={`l${i}`} text={items[i]!.label!} cx={box.x + box.w / 2} y={box.y + box.h - LABEL} w={Math.max(box.w, 330)} k={items[i]!.at <= still ? 1 : backOut(clamp01((t - items[i]!.at - 0.12) / 0.24))} /> : null);
  const halo = (box: Box, i: number) => {
    const it = items[i]!;
    // Cut out with a border of its own, it reads on anything.
    if (!shown(i) || it.is === 'number' || it.is === 'words' || it.close || (style.set?.edge ?? 'none') !== 'none') return null;
    const b = trim(box, !!it.label);
    return <ellipse key={`h${i}`} cx={b.x + b.w / 2} cy={b.y + b.h / 2} rx={(b.w / 2) * 1.02 * k(i)} ry={Math.min(b.h / 2, b.w / 2) * 1.02 * k(i)} fill={disc} opacity={p.tone ? 1 : 0.93} />;
  };

  if (touching(p)) return <Contact p={p} t={t} until={until} r={r} still={still} seed={seed} disc={disc} />;
  if (how === 'steps' && n > 1) {
    return <>{items.map((it, i) => {
      if (!shown(i)) return null;
      const b = boxes[i]!;
      const x = (1 - easeOut(clamp01((t - it.at) / 0.28))) * (it.at <= still ? 0 : 900);
      const pic = { x: b.x + 118, y: b.y + 16, w: Math.min(250, b.h + 20), h: b.h - 32 };
      const words = it.is === 'words' || it.is === 'number';
      return (
        <g key={i} transform={`translate(${x} 0)`}>
          <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={36} fill="#fffdf6" stroke="#17141f" strokeWidth={6} />
          <circle cx={b.x + 62} cy={b.y + b.h / 2} r={42} fill={accent} stroke="#17141f" strokeWidth={5} />
          <Words text={String(i + 1)} box={{ x: b.x + 26, y: b.y + b.h / 2 - 36, w: 72, h: 72 }} fill={inkOn(accent)} max={58} />
          {words ? null : <Item item={it} box={pic} t={t} seconds={until} index={seed * 7 + i} tone="#fffdf6" inK={1} />}
          <Words text={it.label || it.text || ''} box={{ x: words ? b.x + 130 : pic.x + pic.w + 26, y: b.y + 14, w: b.x + b.w - (words ? b.x + 130 : pic.x + pic.w + 26) - 26, h: b.h - 28 }} fill="#17141f" max={76} align="start" />
        </g>
      );
    })}</>;
  }
  if (how === 'bars' && n > 1) {
    const most = Math.max(...items.map((it) => Math.max(0, it.amount ?? 0)), 1e-6);
    const foot = r.y + r.h - LABEL - 10;
    // A picture over every bar tells them apart; the same little ruler over each, or the amount again, says nothing.
    const plain = items.every((it) => it.is === 'number' || it.is === 'words' || (it.is === 'thing' && it.thing === items[0]!.thing));
    const head = plain ? 40 : 250;
    return <>{items.map((it, i) => {
      if (!shown(i)) return null;
      const b = boxes[i]!;
      const w = Math.min(b.w * 0.8, 260);
      const grown = easeInOut(clamp01((t - it.at) / 0.7)) || (it.at <= still ? 1 : 0);
      const h = Math.max(16, (foot - r.y - head - 90) * (Math.max(0, it.amount ?? 0) / most)) * grown;
      const cx = b.x + b.w / 2;
      return (
        <g key={i}>
          <rect x={cx - w / 2} y={foot - h} width={w} height={h} rx={16} fill={i === items.findIndex((q) => q.amount === most) ? accent : mix(accent, '#ffffff', 0.55)} stroke="#17141f" strokeWidth={6} />
          {it.text ? <Words text={counting(it.text, grown)} box={{ x: b.x, y: foot - h - 92, w: b.w, h: 86 }} fill="#ffffff" edge="#17141f" max={84} lines={1} /> : null}
          {plain ? null : <Item item={it} box={{ x: cx - 115, y: foot - h - 92 - head + 10, w: 230, h: head - 20 }} t={t} seconds={until} index={seed * 7 + i} tone={p.tone} inK={k(i)} />}
          {it.label ? <Label text={it.label} cx={cx} y={foot + 8} w={b.w} k={1} /> : null}
        </g>
      );
    })}</>;
  }
  if (how === 'many') {
    const few = items[1];
    const [total, lit] = outOf(items[0]!.amount ?? 10, few ? few.amount ?? 1 : 0);
    const hot = few ? clamp01((t - few.at) / 0.3) : 0;
    const said = hot > 0 && few?.label ? few.label : items[0]!.label;
    const area = trim(r, !!said);
    const cols = Math.max(1, Math.round(Math.sqrt((total * area.w) / area.h / clamp(shapeOfItem(items[0]!), 0.5, 2))));
    const rows = Math.ceil(total / cols);
    const [w, h] = [area.w / cols, area.h / rows];
    return (
      <>
        {Array.from({ length: total }, (_, i) => {
          const at = items[0]!.at + (still >= 0 ? 0 : i * Math.min(0.03, 0.7 / total));
          const inK = cameIn(at, t, still);
          if (!inK) return null;
          const last = Math.floor(i / cols) === rows - 1 ? (cols * rows - total) / 2 : 0;
          const box = { x: area.x + ((i % cols) + last) * w + 6, y: area.y + Math.floor(i / cols) * h + 6, w: w - 12, h: h - 12 };
          const one = i < lit;
          const others = items[0]!.others ?? [];
          const who = i % (others.length + 1) ? { ...items[0]!.who, ...others[(i % (others.length + 1)) - 1] } : undefined;
          return (
            <g key={i} opacity={one ? 1 : 1 - 0.72 * hot}>
              {one && hot ? <ellipse cx={box.x + box.w / 2} cy={box.y + box.h / 2} rx={(box.w / 2) * hot} ry={(Math.min(box.w, box.h) / 2) * hot} fill={accent} /> : null}
              <Item item={who ? { ...items[0]!, who } : items[0]!} box={box} t={t} seconds={until} index={i} tone={p.tone} inK={inK} />
            </g>
          );
        })}
        {said ? <Label text={said} cx={540} y={r.y + r.h - LABEL} w={r.w} k={1} /> : null}
      </>
    );
  }
  if (how === 'inside' && n > 1) {
    const lens = Math.min(r.w * 0.6, r.h * 0.6);
    const c: [number, number] = [r.x + r.w - lens / 2, r.y + r.h - lens / 2];
    const open = Math.min(1.04, cameIn(Math.min(...items.slice(1).map((q) => q.at)), t, still));
    const from: [number, number] = [boxes[0]!.x + boxes[0]!.w / 2, boxes[0]!.y + trim(boxes[0]!, !!items[0]!.label).h / 2];
    const lab = items.slice(1).find((q, i) => q.label && shown(i + 1));
    return (
      <>
        {halo(boxes[0]!, 0)}
        {draw(0, trim(boxes[0]!, false))}
        {open ? (
          <g>
            <path d={`M${from[0]} ${from[1]}L${c[0] - (lens / 2) * 0.72} ${c[1] - (lens / 2) * 0.68}M${from[0]} ${from[1]}L${c[0] + (lens / 2) * 0.62} ${c[1] - (lens / 2) * 0.77}`} stroke="#17141f" strokeWidth={8} strokeLinecap="round" />
            <circle cx={from[0]} cy={from[1]} r={17} fill={accent} stroke="#17141f" strokeWidth={7} />
            <circle cx={c[0]} cy={c[1]} r={(lens / 2 - 8) * open} fill="#fffdf6" stroke="#17141f" strokeWidth={16} />
            {items.slice(1).map((_, i) => draw(i + 1, boxes[i + 1]!))}
            {lab ? <Label text={lab.label!} cx={c[0]} y={r.y + r.h - LABEL + 10} w={lens} k={1} /> : null}
          </g>
        ) : null}
        {items[0]!.label ? <Label text={items[0]!.label} cx={r.x + 180} y={r.y - 30} w={360} k={1} /> : null}
      </>
    );
  }
  if (how === 'parts' && n > 1) {
    const c = boxes[0]!;
    const mid: [number, number] = [c.x + c.w / 2, c.y + c.h / 2];
    return (
      <>
        {halo(c, 0)}
        {draw(0, c)}
        {items.slice(1).map((it, i) => {
          if (!shown(i + 1)) return null;
          const b = boxes[i + 1]!;
          const q: [number, number] = [b.x + b.w / 2, b.y + (b.y < mid[1] ? b.h : 0)];
          // To the part itself where the plan says how far down it is, else towards the middle.
          const tall = Math.min(c.h, c.w / Math.max(0.2, shapeOfItem(items[0]!)));
          const to: [number, number] = it.spot === undefined ? [lerp(mid[0], q[0], 0.5), lerp(mid[1], q[1], 0.5)] : [mid[0] + Math.sign(q[0] - mid[0]) * 24, mid[1] + (it.spot - 0.5) * tall];
          const g = easeOut(clamp01((t - it.at) / 0.3));
          const pic = it.is === 'thing' || it.is === 'animal';
          return (
            <g key={i}>
              <path d={`M${q[0]} ${q[1]}L${lerp(q[0], to[0], g)} ${lerp(q[1], to[1], g)}`} stroke="#17141f" strokeWidth={8} strokeLinecap="round" />
              <circle cx={lerp(q[0], to[0], g)} cy={lerp(q[1], to[1], g)} r={15} fill={accent} stroke="#17141f" strokeWidth={6} />
              <g transform={`translate(${q[0]} ${b.y + b.h / 2}) scale(${k(i + 1)}) translate(${-q[0]} ${-(b.y + b.h / 2)})`}>
                <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={28} fill="#fffdf6" stroke="#17141f" strokeWidth={6} />
                {pic ? <Item item={it} box={{ x: b.x + 14, y: b.y + 12, w: 130, h: b.h - 24 }} t={t} seconds={until} index={seed * 7 + i + 1} tone="#fffdf6" inK={1} /> : null}
                <Words text={it.label || it.text || ''} box={{ x: b.x + (pic ? 156 : 18), y: b.y + 10, w: b.w - (pic ? 174 : 36), h: b.h - 20 }} fill="#17141f" max={52} />
              </g>
            </g>
          );
        })}
        {items[0]!.label ? <Label text={items[0]!.label} cx={mid[0]} y={c.y + c.h - LABEL} w={c.w - 200} k={1} /> : null}
      </>
    );
  }
  return (
    <>
      {how === 'together' && shown(0) ? <ellipse cx={540} cy={boxes[0]!.y + boxes[0]!.h / 2} rx={r.w / 2 + 40} ry={boxes[0]!.h / 2 + 60} fill={disc} opacity={p.tone && (style.set?.edge ?? 'none') === 'none' ? 1 : 0} /> : boxes.map((b, i) => halo(b.tall ? { ...stand(b), h: b.tall + (items[i]!.label ? LABEL + 8 : 0) } : b, i))}
      {how === 'leads-to' ? items.slice(1).map((it, i) => {
        const [a, b] = [trim(boxes[i]!, !!items[i]!.label), trim(boxes[i + 1]!, !!it.label)];
        const right = b.x > a.x;
        if (queues) return <Arrow key={`a${i}`} k={it.at <= still ? 1 : easeOut(clamp01((t - it.at + 0.15) / 0.35))} color={accent} edge="#17141f" from={[540, a.y + boxes[i]!.h + 14]} to={[540, b.y - 22]} />;
        if (sized || even) {
          const y = stand(boxes[i]!).y + Math.min(boxes[i]!.tall!, boxes[i + 1]!.tall!) * 0.12;
          return <Arrow key={`a${i}`} k={it.at <= still ? 1 : easeOut(clamp01((t - it.at + 0.15) / 0.35))} color={accent} edge="#17141f" from={[a.x + a.w * 0.72, y]} to={[b.x + b.w * 0.2, y]} />;
        }
        return <Arrow key={`a${i}`} k={it.at <= still ? 1 : easeOut(clamp01((t - it.at + 0.15) / 0.35))} color={accent} edge="#17141f"
          from={right ? [a.x + a.w + 10, a.y + a.h * 0.55] : [a.x - 10, a.y + a.h * 0.55]} to={right ? [b.x + b.w * 0.72, b.y - 4] : [b.x + b.w * 0.28, b.y - 4]} />;
      }) : null}
      {boxes.map((b, i) => draw(i, b.tall ? stand(b) : trim(b, !!items[i]!.label)))}
      {(() => {
        const j = p.line;
        const [a, b] = j ? [boxes[j.from], boxes[j.to]] : [];
        if (!j || !a || !b || !shown(j.from) || !shown(j.to)) return null;
        const [q, s] = [a.tall ? stand(a) : a, b.tall ? stand(b) : b];
        const way = s.x > q.x ? 1 : -1;
        // From the hand of the one to the hand, waist or ankles of the other, wherever those are now.
        const on = (n: number, c: Box, part: 'palm' | 'feet' | 'waist', dir: number): [number, number] => (items[n]!.is === 'person' && items[n]!.who
          ? partAt(standing(items[n]!, c, style.body, true), style.body, t, until, seed * 7 + n, part)
          : [c.x + c.w / 2 + dir * c.w * 0.2, c.y + c.h * 0.55]);
        const from = on(j.from, q, 'palm', way);
        const to = on(j.to, s, j.on === 'feet' ? 'feet' : j.on === 'waist' ? 'waist' : 'palm', -way);
        return <Tether a={from} b={to} what={j.what} color={j.color} k={j.at <= still ? 1 : easeOut(clamp01((t - j.at) / 0.25))} t={t} round={j.on !== 'hand'} ink="#17141f" />;
      })()}
      {boxes.map((b, i) => label(i, b))}
    </>
  );
};

/** The reel's loud colour, or the one of its colours that stands out most where that one would vanish. */
export function accentOn(tone: string | undefined, asked: string | undefined, palette: string[]): string {
  const far = (c: string) => (tone ? Math.hypot(...[1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) - parseInt(tone.slice(i, i + 2), 16))) : 999);
  const own = [asked, ...palette, '#ffb02e'].filter((c): c is string => /^#[0-9a-f]{6}$/i.test(c ?? '') && lum(c!) > 0.12);
  return own.find((c, i) => i === 0 && far(c) > 130) ?? own.slice().sort((a, b) => far(b) - far(a))[0]!;
}

/** A paper label has its shadow and nothing else, whatever the style. */
const HUNG = { fill: 'paper', set: { edge: 'none' } as StyleSet };

/** The style's own figure, on the floor beside the pictures, in every scene. */
const Host: React.FC<{ set: StyleSet; around: Around; pics: ExplainPicture[]; t: number; seconds: number; index: number }> = ({ set, around, pics, t, seconds, index }) => {
  const style = useVisualStyle();
  const n = Math.max(0, pics.reduce((last, p, i) => (t >= p.at ? i : last), 0));
  const u = n ? easeInOut(clamp01((t - pics[n]!.at) / 0.3)) : 1;
  const tall = lerp(hostTall(pics[Math.max(0, n - 1)]), hostTall(pics[n]), u);
  // Beside a single picture it keeps to its side; under a full one it stands in the middle.
  const spot = (p: ExplainPicture | undefined) => (hostTall(p) > 400 ? (around.left ? 262 : 818) : 540);
  const x = lerp(spot(pics[Math.max(0, n - 1)]), spot(pics[n]), u);
  const { act, since } = doing(around.acts, t);
  const host = set.host!;
  return (
    <>
    {host.kind === 'creature' ? <div style={{ position: 'absolute', left: x - tall * 0.36, top: FEET - tall * 0.04, width: tall * 0.72, height: tall * 0.09, borderRadius: '50%', background: '#120c14', opacity: 0.55 }} /> : null}
    <Drawn style={style} t={t} part="piece">
      <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
        {host.kind === 'creature'
          ? <g transform={`translate(${x.toFixed(1)} ${FEET}) scale(${((around.left ? 1 : -1) * tall) / 270} ${tall / 270})`}><Creature host={host} act={act} since={since} hat={around.hat} t={t} /></g>
          : around.figure ? <Item item={around.figure} box={{ x: x - tall * 0.42, y: FEET - tall * 1.28, w: tall * 0.84, h: tall * 1.28 }} t={t} seconds={seconds} index={900 + index} inK={1} /> : null}
      </svg>
    </Drawn>
    </>
  );
};

export const ExplainView: React.FC<{ layer: ExplainLayer; t: number; drawnAt: number; seconds: number; palette: string[]; index: number }> = ({ layer, t, drawnAt, seconds, palette, index }) => {
  const style = useVisualStyle();
  const pics = layer.pictures;
  const opening = !!layer.opening;
  const { set } = style;
  const around = layer.around ?? {};
  const room = !!(set && around.wall && around.tone);
  return (
    <AbsoluteFill>
      {room ? <RoomView around={around} set={set!} t={t} index={index} /> : null}
      {pics.map((p, i) => {
          const until = pics[i + 1]?.at ?? seconds;
          const over = i + 1 < pics.length ? SWAP : 0;
          if (t < p.at && !(i === 0) || t >= until + (p.tone ? over : 0)) return null;
          const still = opening && i === 0 ? 0.1 : p.same ? p.at + 0.05 : -1;
          const u = clamp01((t - p.at) / SWAP);
          const come = i === 0 || p.same ? 1 : easeOut(u);
          const titled = opening && i === 0 && !!layer.title;
          const top = titled ? 420 : around.heading ? 290 : 230;
          const r = set?.host ? besideHost(p, around, top) : { ...roomFor(titled), ...(around.heading ? { y: 290, h: 1035 } : {}) };
          // Always moving in a little, so a picture that stays never stands still.
          const z = (p.zoom ?? 1) + 0.05 * clamp01((t - p.at) / Math.max(1.5, until - p.at));
          const [dx, dy] = !p.tone || (set && set.swap !== 'slide') ? [0, 0] : (index + i) % 2 ? [1080 * (1 - come), 0] : [0, 1920 * (1 - come)];
          return (
            <div key={i} style={{ position: 'absolute', inset: 0, overflow: 'hidden', background: p.tone, opacity: p.same ? u : 1, transform: dx || dy ? `translate(${dx}px, ${dy}px)` : undefined }}>
              {p.how === 'side-by-side' && p.items.length === 2 && p.tone && !p.items[0]!.scale && !p.items.some(inRow) ? <div style={{ position: 'absolute', ...(stacks(2, r, p.items.map(shapeOfItem)) ? { left: 0, top: r.y + r.h / 2 - 12, width: 1080, height: 1920 } : { left: 540, top: 0, width: 540, height: 1920 }), background: mix(p.tone, lum(p.tone) > 0.5 ? '#17141f' : '#ffffff', 0.16) }} /> : null}
              <Drawn style={style} t={t} part="piece">
              <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
                <g transform={`translate(540 ${r.y + r.h / 2}) scale(${z.toFixed(4)}) translate(-540 ${-(r.y + r.h / 2)})`}>
                  <Picture p={p} t={drawnAt} until={until} r={r} accent={accentOn(p.tone, layer.accent ?? palette[3], palette)} still={still} seed={index * 5 + i} />
                </g>
              </svg>
              </Drawn>
            </div>
          );
      })}
      {set?.host ? <Host set={set} around={around} pics={pics} t={drawnAt} seconds={seconds} index={index} /> : null}
      {set && around.heading ? (
        <Drawn style={HUNG} t={t} part="piece">
          <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: 'absolute', inset: 0 }}><Heading around={around} set={set} t={t} index={index} /></svg>
        </Drawn>
      ) : null}
      {opening && layer.title && t < (pics[1]?.at ?? seconds) ? (
        <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: 'absolute', inset: 0 }}>
          {set && set.words !== 'outlined' ? <PaperCard text={layer.title} box={{ x: 90, y: 130, w: 900, h: 270 }} set={set} loud={false} seed={index + 2} lines={2} /> : <Words text={layer.title} box={{ x: 70, y: 150, w: 940, h: 230 }} fill={pics[0]?.tone ? inkOn(pics[0].tone) : '#ffffff'} edge={pics[0]?.tone ? undefined : '#17141f'} max={124} lines={2} />}
        </svg>
      ) : null}
    </AbsoluteFill>
  );
};
