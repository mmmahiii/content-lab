/**
 * The stage manager. Reads a scene's choreography once and works out where every person, hand
 * and object is at any moment (a note is on the wall, then in someone's fingers, then in the
 * bin), what each person reaches for and looks at, and where the camera has to stand to show
 * it. Drawing (Stage.tsx) only asks it questions.
 */
import { placeFor } from './Places';
import type { CaptionsLayer, CharacterLayer, Layer, ObjectLayer, Scene, Shot } from '../schema';
import { bonesOf, frameAt, inFigure, momentOf, onScreen, paceOf, palmOf, sorted, type Act, type Aim, type Moment, type Shape } from './acting';
import { shapeOf } from './Actor';
import { aliveBounds, aliveOf, liveliness, placed, stanceOf, topAlive } from './alive';
import { homemade, SCREENS } from './Homemade';
import { LIBRARY, nameOf, thingFor } from './library';
import { block, dress, findProp, idOf, LIES, SEATS, staysPut, type Prop, FLAT, rimOf, surfaceOf } from './rehearse';
import { planShots, stayWith } from './shots';
import { MOUNTS } from './mounts';
import { SKILLS } from './skills';
import { equip, jobOf, onTool, playSkill, seatOf, siteOf, workAim, type Job } from './work';
import type { Thing } from './kit';
import { beastAt, beastBounds, beastHead, carry, enrol, holdable, playBeast, settleIn, type Animal, type Arms, type World } from './zoo';
import { BEAST_PACE, extentOf } from './creatures';
import { FALLS, getsOff, ON_FEET, PACE } from './poses';
import { clamp, lerp, smooth, turn, type Pt } from './rig';

export interface Mark {
  /** Base middle in frame px, px per unit, degrees. */
  x: number;
  y: number;
  k: number;
  rot: number;
  on: number;
  alpha: number;
  /** The animal holding it, if any. */
  pet?: number;
  /** The actor holding it, if any (then the actor draws it). */
  by?: number;
  /** Which way it is turned while somebody rides it. */
  flip?: number;
}

interface Seg {
  t: number;
  kind: 'rest' | 'held' | 'glide' | 'fall' | 'fly' | 'drive' | 'roll' | 'ridden';
  from: Pt;
  to: Pt;
  dur: number;
  by?: number;
  /** Left facing this way by whoever got off it. */
  flip?: number;
  /** In the other hand, while the front one works on it. */
  off?: true;
  /** Held by an animal instead of a person. */
  pet?: number;
  rot?: number;
  turnTo?: number;
  /** Where it ends up is on somebody (a mug on a living shelf): px off their base middle. */
  host?: Host;
  /** Rolling ahead of whoever runs after it: it never slows down. */
  steady?: boolean;
  /** It was not there before this: the camera is on where it ends up, not on where it came from. */
  enters?: boolean;
  /** Gone when it lands (into a bin, a box, off the edge). */
  gone?: boolean;
}
/** What it goes along with: somebody it stands on, or a trolley it is in. */
type Host = { who?: number; on?: Obj; dx: number; dy: number };
interface Change {
  t: number;
  what: 'on' | 'shake' | 'bounce' | 'spin' | 'size' | 'alpha';
  to: number;
  over: number;
}
interface Obj {
  layer: ObjectLayer;
  index: number;
  id: string;
  thing: Thing;
  k: number;
  segs: Seg[];
  changes: Change[];
  /** This is one of the cast, seen as a thing: others can stand on it. Never drawn as an object. */
  being?: number;
  /** Put down inside something, so its edge is in front. */
  inside?: boolean;
  /** Lies on the table it starts on. */
  flat?: boolean;
}
export interface Actor {
  layer: CharacterLayer;
  index: number;
  id: string;
  shape: Shape;
}
export interface Reach {
  /** When the action starts, when the hand arrives and when it lets go or is done. */
  t: number;
  touch: number;
  done: number;
  to: Pt;
  mode: 'grab' | 'touch' | 'point' | 'look' | 'place' | 'write' | 'type' | 'pet';
  /** Something large: a flat hand, not a finger. */
  big?: boolean;
}

export interface Stage {
  seconds: number;
  /** px per figure unit for things nobody is standing next to. */
  scale: number;
  /** Where the floor is, in frame px. */
  feet: number;
  actors: Actor[];
  objects: Obj[];
  animals: Animal[];
  reaches: Map<string, Reach>;
  /** What each go at a skill is done with and to (work.ts). */
  jobs: Map<string, Job>;
  shots: Shot[];
  frames: Framing[];
  zones: Zone[];
  captioned: boolean;
  /** What the scene brings itself, so the place leaves out its own. */
  taken: ReadonlySet<string>;
  /** Where its small things are, [x, y, w, h]. */
  mine: number[][];
  /** Somebody runs further than the place is wide. */
  roams: boolean;
}

const LAMPS = new Set(['lamp', 'ceiling-lamp', 'floor-lamp', 'desk-lamp', 'light-switch', 'bulb', 'candle', 'torch', 'lantern']);
const HOLDERS = new Set(['bin', 'waste-basket', 'box', 'bucket', 'basket', 'suitcase', 'shopping-bag', 'fridge', 'post-box', 'envelope', 'bowl', 'pot', 'cauldron', 'blender', 'mug', 'glass', 'jar', 'sink', 'washbasin', 'oven', 'washing-machine', 'toaster', 'microwave', 'piggy-bank']);
const takesThings = (o: Obj): boolean => HOLDERS.has(kindOf(o.layer)) || surfaceOf(o.layer.thing) !== undefined || ['pan', 'plate', 'chopping-board', 'baking-tray', 'campfire', 'fireplace', 'pond', 'river'].includes(kindOf(o.layer));
/** Doing these with a thing means it is already in your hand. */
const WITH = new Set(['read', 'scroll', 'drink', 'eat', 'carry', 'hold-out', 'write', 'stir', 'chop', 'shake', 'wave', 'celebrate', 'cheer', 'lift', 'talk', 'check-watch']);
/** Moves where whatever is in the hand goes along with the hand; otherwise it is held at the chest. */
const LOOSE = new Set(['drink', 'eat', 'read', 'scroll', 'hold-out', 'throw', 'drop', 'give', 'wave', 'celebrate', 'cheer', 'shake', 'stir', 'chop', 'write', 'lift', 'dance', 'jump', 'point', 'point-up', 'raise-hand', 'trip', 'fall', 'float', 'high-five', 'check-watch', 'flex', 'salute', 'sleep', 'carry']);
/** Done with a hand up at the face. */
const HANDS_UP = new Set(['celebrate', 'cheer', 'raise-hand']);

/** Made with one hand: with something in the front one, the other does it. */
const ONE_HANDED = new Set(['thumbs-up', 'facepalm', 'scratch-head', 'salute', 'think', 'wave', 'point', 'point-up', 'raise-hand', 'snap', 'point-self', 'whisper', 'press', 'open', 'knock', 'write', 'flex', 'cheer', 'cry', 'yawn', 'check-watch', 'high-five']);
const word = (s: string | undefined) => (s ?? '').trim().toLowerCase().replace(/[\s_]+/g, '-');
const COLOURS: Record<string, string> = {
  red: '#e0453c', blue: '#3f7fd8', green: '#4aa564', yellow: '#ffc93c', orange: '#ff8f3f', purple: '#8a5fd1', pink: '#ff7aa8', white: '#f4f1ea', black: '#33313c',
  brown: '#8a5a3a', grey: '#8b92a5', gray: '#8b92a5', silver: '#b9c0cc', gold: '#e0a83a', turquoise: '#2f9e8f', teal: '#2f9e8f', cream: '#f3e6c8', beige: '#d9c3a0',
};
/** "blue car": the script gave the colour in its name and nowhere else. */
function coloured(l: ObjectLayer): ObjectLayer {
  if (l.colors?.length) return l;
  const [first, ...rest] = word(l.id).split('-');
  const color = COLOURS[first!];
  return color && rest.length && nameOf(rest.join('-')) === nameOf(l.thing) ? { ...l, colors: [color] } : l;
}
/** What it is in the library, whatever the scene called it. */
export const kindOf = (l: ObjectLayer) => nameOf(l.thing) ?? word(l.thing);

function gripOf(thing: Thing): [number, number] {
  return thing.grip ?? [0, -Math.min(thing.h * 0.45, 90)];
}
/** Hands hold a thing the way round that keeps it clear of the body. */
export const mirrored = (thing: Thing) => !!thing.turn || gripOf(thing)[0] > 90;
/** How much a held thing leans with the sip, the pour or the read. */
function tip(action: string, u: number): number {
  if (action === 'drink') return -46 * smooth((u - 0.35) / 0.4) * (0.75 + 0.25 * Math.sin(u * 3));
  if (action === 'shake') return 14 * Math.sin(u * 22);
  if (action === 'stir') return 8 * Math.sin(u * 9);
  return 0;
}

// ---- where things are --------------------------------------------------------------------

export function floorLine(stage: Stage): number {
  return stage.feet;
}

/** What someone's own body looks like as a thing: where its base is and how it leans. */
let nested = 0;
function bodyAt(stage: Stage, who: number, t: number) {
  const a = stage.actors[who]!;
  const since = Math.max(0, t - Math.max(0, a.layer.delay ?? 0));
  // Reaching for what stands on you: the reach needs the thing and the thing needs the reach.
  nested++;
  const f = frameAt(a.layer, since, stage.seconds, a.index, nested > 1 ? undefined : aimOf(stage, who, t));
  nested--;
  return { a, f, st: stanceOf(f, a.shape.being!), px: (a.layer.h / 820) * a.shape.tall };
}
let carrying = 0;
function onHost(stage: Stage, h: Host, t: number): { p: Pt; rot: number } {
  if (h.on) {
    // The hand goes to what is in the pan, and the pan goes with the hand: one of them has to wait.
    const seg = segAt(h.on, t);
    if (carrying > 0 && seg.kind === 'held') return { p: [h.on.layer.x + h.dx, h.on.layer.y + h.dy], rot: 0 };
    carrying++;
    const m = markOf(stage, h.on, t);
    carrying--;
    const grown = m.k / h.on.k;
    return { p: turn([m.x + h.dx * grown, m.y + h.dy * grown], [m.x, m.y], m.rot), rot: m.rot };
  }
  const { a, f, st, px } = bodyAt(stage, h.who!, t);
  const way = f.moment.flip;
  const at = placed(st, [(h.dx / px) * way, h.dy / px]);
  return { p: onScreen(a.layer, f, at, a.shape.tall), rot: st.angle * way };
}

function held(stage: Stage, who: number, t: number): Obj | undefined {
  return stage.objects.find((o) => {
    const seg = segAt(o, t);
    return seg.kind === 'held' && seg.by === who && !seg.off;
  });
}
export const heldBy = held;
/** What somebody is on or in just now: a bike, a bath. */
export const mountOf = (stage: Stage, who: number, t: number): Obj | undefined => stage.objects.find((o) => segAt(o, t).kind === 'ridden' && segAt(o, t).by === who);

const FRAGILE = new Set(['mug', 'glass', 'plate', 'bowl', 'vase', 'tea-cup', 'wine-glass', 'jar', 'bulb', 'bottle', 'piggy-bank', 'mirror', 'picture', 'candle', 'cocktail', 'egg', 'juice', 'honey', 'fishbowl', 'flask', 'test-tube', 'potion', 'perfume', 'hand-mirror', 'crystal-ball', 'measuring-jug', 'snowball', 'pumpkin', 'watermelon', 'photo-frame', 'alarm-clock']);
/** Seconds since it hit the floor and broke; undefined while it is in one piece. */
export function brokenFor(o: Obj, t: number): number | undefined {
  // Cracked is still in one piece, and an artist who drew it broken has done so already.
  if (!o.layer.markup && /^(broken|smashed|shattered|cracked-(egg|vase|plate|mirror))/.test(word(o.layer.thing))) return 9;
  if (!FRAGILE.has(kindOf(o.layer))) return undefined;
  for (const s of o.segs) {
    if (s.kind !== 'fall' || s.gone || s.to[1] - s.from[1] < 170) continue;
    const hit = s.t + Math.sqrt((2 * (s.to[1] - s.from[1])) / 5200);
    if (t >= hit) return t - hit;
  }
  return undefined;
}

function segAt(o: Obj, t: number): Seg {
  let out = o.segs[0]!;
  for (const s of o.segs) if (s.t <= t + 1e-6) out = s;
  return out;
}

/** Whose body it is standing on, if anybody's. */
export const hostOf = (o: Obj, t: number): number | undefined => segAt(o, t).host?.who;
/** The thing it stands on or in, for as long as it does. */
export const carrierOf = (o: Obj, t: number): Obj | undefined => segAt(o, t).host?.on;

export function markOf(stage: Stage, o: Obj, t: number): Mark {
  const deep = asking.get(o) ?? 0;
  if (deep > 3) {
    // A hand that follows a thing which follows that hand: one of them has to hold still.
    const s = segAt(o, t);
    const p = s.kind === 'held' || s.host ? s.from : s.to;
    return { x: p[0], y: p[1], k: o.k, rot: 0, on: 1, alpha: 1 };
  }
  asking.set(o, deep + 1);
  try {
    return whereIs(stage, o, t);
  } finally {
    asking.set(o, deep);
  }
}
const asking = new WeakMap<Obj, number>();
function whereIs(stage: Stage, o: Obj, t: number): Mark {
  const seg = segAt(o, t);
  const u = t - seg.t;
  if (o.being !== undefined) {
    const { a, f, st } = bodyAt(stage, o.being, t);
    const p = onScreen(a.layer, f, st.base, a.shape.tall);
    return { x: p[0], y: p[1], k: o.k, rot: st.angle * f.moment.flip, on: 1, alpha: 1 };
  }
  if (seg.host) return markOn(stage, o, t, seg, u);
  return marked(stage, o, t, seg, u);
}
function markOn(stage: Stage, o: Obj, t: number, seg: Seg, u: number): Mark {
  const host = onHost(stage, seg.host!, t);
  const m = marked(stage, o, t, { ...seg, to: host.p, from: seg.kind === 'rest' ? host.p : seg.from }, u);
  if (seg.kind === 'rest' || u > Math.max(0.2, seg.dur)) m.rot += host.rot;
  return m;
}
function marked(stage: Stage, o: Obj, t: number, seg: Seg, u: number): Mark {
  const m: Mark = { x: seg.to[0], y: seg.to[1], k: o.k, rot: seg.rot ?? 0, on: o.layer.on ?? o.thing.lit ? 1 : 0, alpha: 1 };
  if (o.layer.on === false) m.on = 0;
  if (seg.flip) m.flip = seg.flip;
  if (seg.kind === 'held' && seg.pet !== undefined) {
    const at = mouthOf(stage, seg.pet, t, o);
    const q = seg.dur > 0 ? smooth(u / seg.dur) : 1;
    m.x = lerp(seg.from[0], at[0], q);
    m.y = lerp(seg.from[1], at[1], q);
    m.pet = seg.pet;
  } else if (seg.kind === 'held') {
    m.by = seg.by;
    if (stage.actors[seg.by!]!.shape.being) {
      const at = handAt(stage, seg.by!, t);
      const g = gripOf(o.thing);
      m.x = at.p[0] - g[0] * o.k * (mirrored(o.thing) ? -at.flip : at.flip);
      m.y = at.p[1] - g[1] * o.k;
    } else {
      const at = onTool(stage, seg.by!, o, t, [0, 0], !!seg.off);
      // Snatched up on the way: it meets the hand rather than jumping into it.
      const q = seg.dur > 0 ? smooth(u / seg.dur) : 1;
      m.x = lerp(seg.from[0], at.p[0], q);
      m.y = lerp(seg.from[1], at.p[1], q);
      m.rot = at.angle;
    }
  } else if (seg.kind === 'ridden') {
    const { layer } = stage.actors[seg.by!]!;
    const at = momentOf(layer, Math.max(0, t - Math.max(0, layer.delay ?? 0)), stage.seconds);
    m.flip = at.flip;
    m.x = layer.x + layer.w / 2 + at.moved - at.flip * seatOf(layer, o.k);
    m.y = seg.from[1] - (MOUNTS[kindOf(o.layer)]?.air ?? 0) * (layer.h / 820) * smooth(u / 0.5);
    m.on = at.walking ? 1 : 0;
  } else if (seg.kind === 'glide' || seg.kind === 'drive') {
    const q = seg.kind === 'drive' ? clamp(u / seg.dur, 0, 1) : smooth(u / seg.dur);
    m.x = lerp(seg.from[0], seg.to[0], q);
    m.y = lerp(seg.from[1], seg.to[1], q);
    m.rot = lerp(seg.rot ?? 0, seg.turnTo ?? 0, q);
    if (seg.gone && q >= 1) m.alpha = 0;
  } else if (seg.kind === 'roll') {
    const q = clamp(u / seg.dur, 0, 1);
    m.x = lerp(seg.from[0], seg.to[0], seg.steady ? q : 1 - (1 - q) ** 1.7);
    const hop = Math.abs(Math.sin(u * 6.4)) * 74 * o.k;
    m.y = lerp(seg.from[1], seg.to[1], q) - hop * (seg.steady ? 1 : (1 - q) ** 2);
    if (!seg.steady && q >= 1) m.on = 0;
  } else if (seg.kind === 'fall') {
    // Gravity, then two smaller bounces.
    const drop = Math.max(1, seg.to[1] - seg.from[1]);
    const first = Math.sqrt((2 * drop) / 5200);
    const q = u / first;
    const hop = (n: number, h: number, from: number, len: number) => (q > from && q < from + len ? -h * Math.min(drop, 800) * 4 * ((q - from) / len) * (1 - (q - from) / len) * n : 0);
    m.y = q < 1 ? seg.from[1] + drop * q * q : seg.to[1] + hop(1, 0.12, 1, 0.7) + hop(1, 0.03, 1.7, 0.35);
    m.x = lerp(seg.from[0], seg.to[0], clamp(q / 1.7, 0, 1));
    m.rot = lerp(seg.rot ?? 0, seg.turnTo ?? 0, clamp(q / 1.2, 0, 1));
    if (seg.gone && q >= 1) m.alpha = 0;
  } else if (seg.kind === 'fly') {
    const q = clamp(u / seg.dur, 0, 1);
    const high = Math.max(120, Math.abs(seg.to[0] - seg.from[0]) * 0.35);
    m.x = lerp(seg.from[0], seg.to[0], q);
    m.y = lerp(seg.from[1], seg.to[1], q) - 4 * high * q * (1 - q);
    m.rot = lerp(seg.rot ?? 0, seg.turnTo ?? 0, q);
    if (seg.gone && q >= 1) m.alpha = 0;
  }
  for (const c of o.changes) {
    if (c.t > t) continue;
    const q = clamp((t - c.t) / Math.max(0.01, c.over), 0, 1);
    if (c.what === 'on') m.on = lerp(m.on, c.to, smooth(q));
    if (c.what === 'alpha') m.alpha = lerp(m.alpha, c.to, q);
    if (c.what === 'size') m.k *= lerp(1, c.to, smooth(q));
    // A wardrobe that swings like a teacup looks broken: the bigger it is, the smaller the shake.
    if (c.what === 'shake' && q < 1) m.rot += 7 * Math.min(1, 150 / (Math.max(o.thing.w, o.thing.h) * o.k)) * Math.sin((t - c.t) * 46) * (1 - q);
    if (c.what === 'bounce' && q < 1) m.y -= Math.abs(Math.sin(q * Math.PI * 2)) * 46 * (1 - q);
    if (c.what === 'spin') m.rot += 360 * smooth(q);
  }
  return m;
}

/** Those with arms hold a thing in front of them; everybody else has a mouth. */
const ARMED = new Set(['robot', 'alien', 'monster', 'ghost', 'octopus']);
/** Where the foot of a thing goes when an animal has it. */
function mouthOf(stage: Stage, i: number, t: number, o: Obj): Pt {
  const a = stage.animals[i]!;
  const m = beastAt(a, t, stage.seconds, armsOf(stage));
  if (ARMED.has(a.c.family)) return [m.x + m.flip * extentOf(a.c).w * 0.16 * a.k, m.y - extentOf(a.c).h * (a.c.family === 'robot' ? 0.4 : 0.34) * a.k + (o.thing.h * o.k) / 2];
  const h = beastHead(a, t, stage.seconds, armsOf(stage));
  const g = gripOf(o.thing);
  const beak = a.c.family === 'bird' ? 1.3 : 0.74;
  return [h.p[0] + m.flip * h.r * beak - g[0] * o.k * (o.layer.flip ? -1 : 1), h.p[1] + h.r * (a.c.family === 'bird' ? 0.12 : 0.46) - g[1] * o.k];
}

/** Where someone's front palm is, in frame px. */
function handAt(stage: Stage, who: number, t: number): { p: Pt; flip: number } {
  const a = stage.actors[who]!;
  const since = Math.max(0, t - Math.max(0, a.layer.delay ?? 0));
  const f = frameAt(a.layer, since, stage.seconds, a.index, aimOf(stage, who, t), true);
  const b = bonesOf(f, a.shape);
  return { p: onScreen(a.layer, f, palmOf(b, f).at, a.shape.tall), flip: f.moment.flip };
}

function palmsAt(stage: Stage, who: number, t: number): Pt[] {
  const a = stage.actors[who]!;
  const since = Math.max(0, t - Math.max(0, a.layer.delay ?? 0));
  const f = frameAt(a.layer, since, stage.seconds, a.index, aimOf(stage, who, t), !!held(stage, who, t));
  const b = bonesOf(f, a.shape);
  return [b.pL, palmOf(b, f).at].map((p) => onScreen(a.layer, f, p, a.shape.tall));
}

// ---- what people reach for ---------------------------------------------------------------

const reachKey = (who: number, a: Act) => `${who}:${a.at}`;
/** What an action goes for, once the scene has been played through. */
export function reachOf(stage: Stage, who: number, a: Act): (Reach & { id?: string }) | undefined {
  const r = stage.reaches.get(reachKey(who, a));
  const id = find(stage, a.target, who).obj?.id;
  return r ? { ...r, id } : id ? { t: a.at, touch: a.at, done: a.at, to: [0, 0], mode: 'look', id } : undefined;
}

/** The hand (or the eyes) on its way to what an action goes for, there, and back again. */
function reaching(stage: Stage, who: number, a: Act, t: number, r: Reach, rest: { to: Pt; left?: Pt } | undefined, m: Moment): Aim | undefined {
  const actor = stage.actors[who]!;
  const to = inFigure(actor.layer, m, r.to, actor.shape.tall);
  const u = t - r.t;
  if (r.mode === 'pet') {
    const rub: Pt = [to[0] + 30 * Math.sin(u * 5.2), to[1] - 5 + 7 * Math.cos(u * 5.2)];
    return { to: rub, k: smooth(u / 0.35), look: [to[0], to[1] + 20], lk: smooth(u / 0.25), hand: 'flat' };
  }
  if (r.mode === 'look') return rest && !LOOSE.has(a.action) ? { to: rest.to, left: rest.left, k: 0.94, look: to, lk: smooth(u / 0.25) } : { to: [0, 0], k: 0, look: to, lk: smooth(u / 0.25) };
  if (r.mode === 'type') {
    const tap = (n: number) => 7 * Math.max(0, Math.sin(u * 17 + n));
    return { to: [to[0] + 34, to[1] - tap(0)], left: [to[0] - 30, to[1] - tap(2.1)], k: smooth(u / 0.3), look: [to[0], to[1] - 70], lk: smooth(u / 0.3) };
  }
  if (r.mode === 'write') {
    const pen: Pt = [to[0] + 26 * Math.sin(u * 2.3) + 5 * Math.sin(u * 19), to[1] + 6 * Math.cos(u * 23)];
    return { to: pen, k: smooth(u / 0.35), look: to, lk: smooth(u / 0.25) };
  }
  if (rest && !rest.left && ['point', 'touch'].includes(r.mode)) {
    // The front hand is full: the other one does it.
    const from: Pt = [-40, 345];
    const d = Math.max(1, Math.hypot(to[0] - from[0], to[1] - from[1]));
    const len = Math.min(d, r.mode === 'point' ? 186 : 400);
    const go: Pt = [from[0] + ((to[0] - from[0]) / d) * len, from[1] + ((to[1] - from[1]) / d) * len];
    const back = r.mode === 'point' ? 0 : smooth((t - r.done) / 0.4);
    return { to: rest.to, k: 1, free: go, kf: smooth(u / Math.max(0.15, r.touch - r.t || 0.3)) * (1 - back), look: to, lk: smooth(u / 0.2) * (1 - 0.6 * back) };
  }
  if (r.mode === 'point') {
    const from: Pt = [60, 345];
    const d = Math.max(1, Math.hypot(to[0] - from[0], to[1] - from[1]));
    const len = Math.min(d * 0.8, 188);
    return { to: [from[0] + ((to[0] - from[0]) / d) * len, from[1] + ((to[1] - from[1]) / d) * len], k: smooth(u / 0.32), look: to, lk: smooth(u / 0.2) };
  }
  const lead = Math.max(0.12, r.touch - r.t);
  if (t < r.touch) return { to: rest ? mid(rest.to, to, smooth(u / lead)) : to, k: rest ? 1 : smooth(u / lead), look: to, lk: smooth(u / 0.18) };
  if (r.mode === 'grab') {
    const back = smooth((t - Math.max(r.touch, r.done)) / 0.42);
    const hold = rest ?? { to: [112, 408] as Pt };
    return { to: mid(to, hold.to, back), k: 1, left: back > 0.4 ? hold.left : undefined, look: mid(to, hold.to, back), lk: 1 - 0.65 * back };
  }
  // A press or a put-down: arrive, push, let go.
  const push = r.mode === 'touch' ? 7 * Math.sin(clamp((t - r.touch) / 0.24, 0, 1) * Math.PI) : 0;
  const off = smooth((t - r.done) / 0.4);
  const big = r.big;
  return { to: [to[0] + push, to[1]], k: 1 - off, look: to, lk: 1 - 0.7 * off, hand: r.mode === 'touch' ? (big ? 'open' : 'point') : undefined };
}

function aimOfAction(stage: Stage, who: number, a: Act, t: number): Aim | undefined {
  const actor = stage.actors[who]!;
  const m = momentOf(actor.layer, Math.max(0, t - Math.max(0, actor.layer.delay ?? 0)), stage.seconds);
  const r = stage.reaches.get(reachKey(who, a));
  const has = held(stage, who, t);
  const rest = has ? holdAt(has, has.k / ((actor.layer.h / 820) * actor.shape.tall)) : undefined;
  const big = !!has && !!rest && Math.max(has.thing.w, has.thing.h) * (has.k / ((actor.layer.h / 820) * actor.shape.tall)) > 150;
  // A hand put up to somebody with a laptop in it: the laptop stays on their knees.
  if (big && !has!.thing.over && (HANDS_UP.has(a.action) || ['stop', 'wave', 'point', 'point-up', 'point-self', 'shrug', 'refuse'].includes(a.action))) return { to: rest!.to, left: rest!.left, k: 0.96, look: [260, 230], lk: 0 };
  if (SKILLS[a.action] && !actor.shape.being) {
    const work = workAim(stage, who, a, t);
    if (work || jobOf(stage, who, a)?.tool) return work;
  }
  if (r) {
    const aim = reaching(stage, who, a, t, r, rest, m);
    // Sitting down, the chest is a good way lower than where hands are counted from.
    if (aim) return m.posture === 'sit' && !actor.shape.being && r.mode !== 'look' ? { ...aim, fix: r.mode === 'grab' ? 1 - smooth((t - Math.max(r.touch, r.done)) / 0.42) : 1 } : aim;
  }
  const arms = petIn(stage, who, t);
  if (arms >= 0) {
    // Holding an animal: one hand under it, the other round it.
    const p = petAt(stage, arms, t);
    const at = inFigure(actor.layer, m, [p.x, p.y], actor.shape.tall);
    return { to: [at[0] + 34, at[1] - 18], left: [at[0] - 40, at[1] - 34], k: 0.97, look: [at[0] + 40, at[1] - 150], lk: ['idle', 'love', 'hug', 'pet'].includes(a.action) ? 0.55 : 0 };
  }
  if (has && rest && (a.action === 'read' || a.action === 'scroll')) {
    // Held up to be read, but under the chin: the face is what we came to see.
    const wide = has.thing.w * (has.k / ((actor.layer.h / 820) * actor.shape.tall));
    if (wide < 110) return { to: [100, 392], k: 0.96, look: [150, 380], lk: 0.55 };
    return { to: rest.to, left: [rest.to[0] - 52, rest.to[1] + 8], k: 0.96, look: [150, 400], lk: 0.5 };
  }
  if (has && rest && (HANDS_UP.has(a.action) || (!has.thing.over && !['throw', 'drop', 'give', 'hold-out', 'carry', 'lift'].includes(a.action))) && has.thing.w * (has.k / ((actor.layer.h / 820) * actor.shape.tall)) > 150) {
    // Glad about the laptop they are holding: a fist in the air would put it in front of their face.
    return { to: rest.to, left: rest.left ?? [rest.to[0] - 60, rest.to[1] + 8], k: 0.96, look: [260, 230], lk: 0 };
  }
  if (has && rest && a.action === 'hold-out' && has.thing.h * (has.k / ((actor.layer.h / 820) * actor.shape.tall)) > 170) {
    // A sack held out at arm's length covers a face, theirs or the other one's: held out low.
    return { to: [Math.max(170, rest.to[0]), Math.max(470, rest.to[1])], k: 0.96, look: [260, 230], lk: 0 };
  }
  if (rest && !rest.left && ONE_HANDED.has(a.action)) return { to: rest.to, k: 0.96, swap: true, look: [120, 240], lk: 0 };
  if (rest && (!LOOSE.has(a.action) || (has!.thing.over && !['throw', 'drop', 'give'].includes(a.action)))) return { to: rest.to, left: rest.left, k: 0.94, look: [260, 230], lk: 0 };
  return undefined;
}

const mid = (a: Pt, b: Pt, k: number): Pt => [lerp(a[0], b[0], k), lerp(a[1], b[1], k)];

function holdAt(o: Obj, size: number): { to: Pt; left?: Pt } {
  const w = o.thing.w * size;
  const h = o.thing.h * size;
  const g = gripOf(o.thing);
  if (o.thing.over) return { to: [106, 372] };
  if (g[1] * size < -190) return { to: [104, 520] }; // carried by a handle, arm hanging
  const over = h + g[1] * size;
  // Whatever its size, the top of it stays under the chin.
  const y = clamp(342 + over, 408, over > 190 ? 560 : 512);
  if ((w > 190 || h > 300) && Math.abs(g[0]) < 40 && h < 300) return { to: [116, Math.max(424, y)], left: [44, Math.max(424, y) + 16] };
  return { to: [112, y] };
}

export function aimOf(stage: Stage, who: number, t: number): Aim | undefined {
  const actor = stage.actors[who];
  if (!actor) return undefined;
  const since = Math.max(0, t - Math.max(0, actor.layer.delay ?? 0));
  const m = momentOf(actor.layer, since, stage.seconds);
  const now = aimOfAction(stage, who, m.cur, t);
  if (!m.prev || m.u > 0.32) return now;
  // Carry the last reach over, so the hand never jumps between two moves.
  const was = aimOfAction(stage, who, m.prev, t - m.u);
  if (!was) return now ? { ...now, k: now.k * smooth(m.u / 0.32), lk: (now.lk ?? now.k) * smooth(m.u / 0.32) } : undefined;
  const q = smooth(m.u / 0.32);
  if (!now) return { ...was, k: was.k * (1 - q), lk: (was.lk ?? was.k) * (1 - q) };
  return { to: mid(was.to, now.to, was.k < 0.05 ? 1 : now.k < 0.05 ? 0 : q), k: lerp(was.k, now.k, q), left: now.left, look: mid(was.look ?? was.to, now.look ?? now.to, q), lk: lerp(was.lk ?? was.k, now.lk ?? now.k, q) };
}

// ---- reading the choreography ------------------------------------------------------------

export function find(stage: Stage, name: string | undefined, from?: number): { obj?: Obj; who?: number; animal?: number } {
  const id = word(name);
  if (!id) return {};
  const kind = nameOf(name);
  const exact = stage.actors.findIndex((a) => a.id === id);
  const obj = exact >= 0 ? undefined : stage.objects.find((o) => o.id === id) ?? stage.objects.find((o) => kind !== undefined && kindOf(o.layer) === kind) ?? stage.objects.find((o) => id.includes(o.id) || o.id.includes(id));
  if (exact >= 0) return { who: exact };
  const pet = stage.animals.findIndex((a) => a.id === id);
  if (pet >= 0 && obj?.id !== id) return { animal: pet };
  if (obj?.being !== undefined && obj.being !== from) return { who: obj.being };
  if (obj && obj.being === undefined) return { obj };
  if (id === 'lead') return { who: 0 };
  if (id === 'other' || id === 'them') return { who: stage.actors.findIndex((_, i) => i !== (from ?? 0)) };
  const animal = stage.animals.findIndex((a) => a.id === id || word(a.layer.species) === id || id.includes(a.id));
  return animal >= 0 ? { animal } : {};
}

/** The top of a thing something can stand on. */
function topOf(stage: Stage, o: Obj, t: number): Pt {
  const m = markOf(stage, o, t);
  if (o.being !== undefined) return [m.x, m.y - o.thing.h * m.k * topAlive(stage.actors[o.being]!.layer)];
  const seat = /sofa|bed|bench|chair/.test(kindOf(o.layer)) ? 0.5 : kindOf(o.layer) === 'climbing-rope' ? 0.42 : 1;
  return [m.x, m.y - o.thing.h * m.k * seat];
}

/** Still lying where it was put before the scene began. */
export const lyingAt = (o: Obj, t: number): boolean => !!o.flat && segAt(o, t) === o.segs[0];
function gripAt(stage: Stage, o: Obj, t: number): Pt {
  const m = markOf(stage, o, t);
  const g = gripOf(o.thing);
  return [m.x + g[0] * m.k * (o.layer.flip ? -1 : 1), m.y + g[1] * m.k * (lyingAt(o, t) ? FLAT : 1)];
}

function chestOf(stage: Stage, who: number, t: number): Pt {
  const a = stage.actors[who]!;
  const m = momentOf(a.layer, t, stage.seconds);
  const body = ghostOf(stage, who);
  if (body) {
    const at = middle(stage, body, t);
    return [at[0] + (m.flip * body.thing.w * body.k) / 2 * 0.9, at[1]];
  }
  return [a.layer.x + a.layer.w / 2 + m.moved + m.flip * 90 * (a.layer.h / 820), a.layer.y + (a.layer.h * 400) / 820 - (a.layer.aboard ? m.up : 0)];
}

/** One of the cast as something to stand on, press and lean against. */
export const ghostOf = (stage: Stage, who: number): Obj | undefined => stage.objects.find((o) => o.being === who);
const PATTED = new Set(['pet', 'stroke', 'press', 'open', 'knock', 'reach', 'pat', 'take', 'pick-up', 'lift', 'push', 'pull', 'peel', 'hug']);

const unitOf = (stage: Stage, who: number) => (stage.actors[who]!.layer.h / 820) * stage.actors[who]!.shape.tall;

/** Knocked: off the edge of what it stands on, or along the floor. */
function topple(stage: Stage, o: Obj, t: number, way: number): void {
  const from = base(stage, o, t);
  if (from[1] < floorLine(stage) - 60) {
    const under = stage.objects.find((q) => q !== o && Math.abs(q.layer.x - from[0]) < (q.thing.w * q.k) / 2 + 10 && Math.abs(q.layer.y - q.thing.h * q.k - from[1]) < q.thing.h * q.k * 0.6);
    const edge = under ? under.layer.x + way * ((under.thing.w * under.k) / 2 + 60) : from[0] + way * 170;
    o.segs.push({ t, kind: 'glide', from, to: [lerp(from[0], edge, 0.8), from[1]], dur: 0.26 });
    o.segs.push({ t: t + 0.26, kind: 'fall', from: [lerp(from[0], edge, 0.8), from[1]], to: [edge + way * 30, floorLine(stage) + 10], dur: 1, turnTo: way * 96 });
  } else if (o.thing.w * o.k < 420) o.segs.push({ t, kind: 'glide', from, to: [from[0] + way * 110, from[1]], dur: 0.35 });
  else o.changes.push({ t, what: 'shake', to: 1, over: 0.3 });
}

function perform(stage: Stage, who: number, a: Act, next: number, after: Act | undefined): void {
  const actor = stage.actors[who]!;
  const t = a.at + Math.max(0, actor.layer.delay ?? 0);
  const dur = Math.max(0.25, next - a.at);
  let has = held(stage, who, t + 1e-3);
  const named = find(stage, a.target, who);
  if (!has && ['throw', 'put-down', 'drop', 'give'].includes(a.action) && (named.obj ? takesThings(named.obj) : named.who !== undefined)) {
    // "Smash the garlic, throw it in the pan": it is whatever they had their hands on last.
    const last = sorted(actor.layer).filter((q) => q.at < a.at && q.target).map((q) => find(stage, q.target, who).obj).filter((o): o is Obj => !!o && o !== named.obj && o.being === undefined && !staysPut(o) && segAt(o, t).kind !== 'held').pop();
    if (last && Math.abs(markOf(stage, last, t).x - centreOf(stage, who, t)) < 420 * stage.scale) {
      last.segs.push({ t, kind: 'held', from: base(stage, last, t), to: [0, 0], dur: 0.14, by: who });
      has = last;
    }
  }
  // "Prods the cat with a broom": in the hand for it, whatever the move is.
  const said = a.tool && !SKILLS[a.action] ? find(stage, a.tool, who).obj : undefined;
  if (said && !has && said !== named.obj && said.being === undefined && !staysPut(said) && segAt(said, t).kind !== 'held') {
    said.segs.push({ t: a.at <= 0.05 ? -1 : t, kind: 'held', from: base(stage, said, t), to: [0, 0], dur: a.at <= 0.05 ? 0 : 0.14, by: who });
    has = said;
  }
  const put = (r: Omit<Reach, 't'>) => stage.reaches.set(reachKey(who, a), { t, ...r });
  const target = named.obj;
  const quick = (s: number) => Math.min(s, dur * 0.55);
  const flip = momentOf(actor.layer, a.at, stage.seconds).flip;

  if (FALLS.has(a.action)) {
    // Down they go, and what was in their hands goes flying.
    if (has) release(stage, has, who, t + quick(0.24), [centreOf(stage, who, t) + flip * 430, floorLine(stage) + 10]);
    const pet = petIn(stage, who, t + 1e-3);
    if (pet >= 0) {
      const p = stage.animals[pet]!;
      const m = beastAt(p, t + 0.2, stage.seconds, armsOf(stage));
      p.steps.push({ t: t + 0.2, dur: 0.34, kind: 'leap', from: [m.x, m.y], to: [m.x + flip * 300, floorLine(stage) + 10], flip });
    }
  }
  const on = mountOf(stage, who, t);
  if (on && getsOff(a.action)) {
    // Off it: it stays where it got to.
    const at = markOf(stage, on, t);
    on.segs.push({ t, kind: 'rest', flip: at.flip, from: [at.x, floorOf(stage, on, at.y)], to: [at.x, floorOf(stage, on, at.y)], dur: 0 });
  }
  if (a.action === 'ride' && target && !on && actor.layer.perch?.mount && !actor.layer.perch.lead) {
    const at = base(stage, target, t);
    target.segs.push({ t: a.at <= 0.05 ? -1 : t, kind: 'ridden', from: at, to: at, dur: 0, by: who });
    return;
  }
  if (a.action === 'ride' && actor.layer.perch?.mount) return;
  if (SKILLS[a.action] && !actor.shape.being) return playSkill(stage, who, a, t, next + Math.max(0, actor.layer.delay ?? 0), named, after);
  const pet = named.animal !== undefined ? stage.animals[named.animal]! : undefined;
  if (pet) {
    const head = beastHead(pet, t, stage.seconds, armsOf(stage));
    if (['pick-up', 'take', 'lift', 'carry', 'hug', 'catch'].includes(a.action) && holdable(pet)) {
      const touch = a.at <= 0.05 ? t - 1 : t + quick(0.45);
      put({ touch, done: touch, to: [head.p[0], head.p[1] + head.r], mode: 'grab' });
      carry(pet, touch, who, [head.p[0], floorLine(stage)], flip);
      return;
    }
    if (['pet', 'stroke', 'press', 'reach', 'hug', 'pat', 'take', 'pick-up'].includes(a.action)) {
      put({ touch: t + quick(0.35), done: t + dur, to: [head.p[0], head.p[1] - head.r * 0.8], mode: 'pet', big: true });
      return;
    }
    if (a.action === 'give' && has) {
      const at = t + quick(0.5);
      if (!staysPut(has)) {
        // Into its mouth, or its arms.
        const to = stage.animals.indexOf(pet);
        const g = gripOf(has.thing);
        const spot = mouthOf(stage, to, at, has);
        put({ touch: at, done: at + 0.12, to: [spot[0] + g[0] * has.k, spot[1] + g[1] * has.k], mode: 'place' });
        has.segs.push({ t: at + 0.04, kind: 'held', from: base(stage, has, at + 0.04), to: [0, 0], dur: 0.16, pet: to });
        return;
      }
      const spot: Pt = [head.p[0] - flip * (head.r + 30), floorLine(stage) + 6];
      put({ touch: at, done: at + 0.1, to: spot, mode: 'place' });
      has.segs.push({ t: at, kind: 'glide', from: base(stage, has, at), to: spot, dur: 0.18 });
      return;
    }
  }
  if (named.who !== undefined && bearerOf(stage, named.who) === who && (PATTED.has(a.action) || ['point', 'throw', 'hold-out', 'give'].includes(a.action))) {
    // Somebody on their own shoulder: a hand up to them.
    put({ touch: t + quick(0.35), done: t + dur, to: chestOf(stage, named.who, t), mode: 'touch', big: true });
    return;
  }
  const body = named.who !== undefined && named.who >= 0 && named.who !== who ? ghostOf(stage, named.who) : undefined;
  if (body && PATTED.has(a.action)) {
    // Somebody whose body is a thing: a hand on the nearest side of it, clear of the face.
    const m = markOf(stage, body, t);
    const side = Math.sign(centreOf(stage, who, t) - m.x) || 1;
    put({ touch: t + quick(0.35), done: t + dur, to: [m.x + side * body.thing.w * m.k * 0.42, m.y - body.thing.h * m.k * 0.72], mode: ['press', 'knock', 'open', 'push', 'pull'].includes(a.action) ? 'touch' : 'pet', big: true });
    return;
  }
  if (['hold-out', 'kneel'].includes(a.action) && !has && named.who !== undefined && named.who >= 0 && named.who !== who) {
    // A hand to somebody: down to them when they are on the floor.
    const face = faceOf(stage, named.who, t + 0.3);
    const me = chestOf(stage, who, t + 0.3);
    const low = face[1] > floorLine(stage) - 330 * unitOf(stage, who);
    const to: Pt = low ? [lerp(me[0], face[0], 0.72), face[1] - 60 * unitOf(stage, who)] : [lerp(me[0], face[0], 0.62), me[1] + 40 * unitOf(stage, who)];
    put({ touch: t + quick(0.45), done: t + dur, to, mode: 'touch', big: true });
    return;
  }
  const mine = petIn(stage, who, t + 1e-3);
  if (mine >= 0 && ['put-down', 'drop', 'give'].includes(a.action)) {
    const p = stage.animals[mine]!;
    const at = t + quick(0.4);
    const m = beastAt(p, at, stage.seconds, armsOf(stage));
    p.steps.push({ t: at, dur: 0.3, kind: 'leap', from: [m.x, m.y], to: [m.x + flip * 90, floorLine(stage) + 10], flip });
    return;
  }
  if (['pick-up', 'take', 'catch', 'reach', 'peel', 'lift'].includes(a.action) && target && target !== has) {
    const touch = t + (a.action === 'catch' ? Math.max(0.05, landing(target, t) - t) : quick(0.42));
    const free = a.action === 'peel' ? touch + quick(0.55) : touch;
    put({ touch, done: free, to: gripAt(stage, target, t), mode: 'grab' });
    if (a.action === 'peel') target.changes.push({ t: touch, what: 'on', to: 1, over: free - touch }, { t: free + 0.1, what: 'on', to: 0, over: 0.3 });
    if (a.action !== 'reach') {
      if (has) release(stage, has, who, free, floorDrop(stage, has, who, free));
      target.segs.push({ t: free, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who });
    }
    return;
  }
  if (['press', 'open', 'knock'].includes(a.action) && target) {
    const touch = t + quick(0.4);
    put({ touch, done: touch + 0.3, to: pressPoint(stage, target, t, centreOf(stage, who, t)), mode: 'touch', big: a.action === 'press' && target.thing.w * target.k > 170 });
    const key = kindOf(target.layer);
    const lit = markOf(stage, target, t).on > 0.5;
    if (a.action === 'open') target.changes.push({ t: touch, what: 'on', to: 1, over: 0.45 });
    else if (a.action === 'knock' && !staysPut(target) && !(target.layer.moves ?? []).some((m) => m.at > t - 0.2)) topple(stage, target, touch, flip);
    else if (a.action === 'knock') target.changes.push({ t: touch, what: 'shake', to: 1, over: 0.3 });
    // A hand on a laptop doesn't switch it off; one on a dark screen wakes it.
    else if (SCREENS.has(key) && lit) target.changes.push({ t: touch, what: 'bounce', to: 0.4, over: 0.2 });
    else if (LAMPS.has(key) || target.thing.lit) target.changes.push({ t: touch + 0.08, what: 'on', to: lit ? 0 : 1, over: 0.08 });
    else if (key === 'note') target.changes.push({ t: touch, what: 'on', to: 0, over: 0.2 });
    else target.changes.push({ t: touch, what: 'bounce', to: 1, over: 0.3 });
    return;
  }
  if (has && ['put-down', 'drop', 'throw', 'give'].includes(a.action)) {
    const dest = target && target !== has ? target : body;
    if (a.action === 'give') {
      const to = named.who ?? stage.actors.findIndex((_, i) => i !== who);
      const at = t + quick(0.5);
      if (to >= 0) {
        const meet = mid(chestOf(stage, who, at), chestOf(stage, to, at), 0.5);
        put({ touch: at, done: at + 0.15, to: meet, mode: 'place' });
        const other = stage.actors[to]!;
        const theirs = sorted(other.layer).filter((q) => q.at + Math.max(0, other.layer.delay ?? 0) <= at).pop();
        if (theirs && !stage.reaches.has(reachKey(to, theirs))) stage.reaches.set(reachKey(to, theirs), { t: at - 0.4, touch: at, done: at + 0.05, to: meet, mode: 'grab' });
        has.segs.push({ t: at, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: to });
      }
      return;
    }
    if (a.action === 'put-down') {
      const at = t + quick(0.45);
      const feet = floorLine(stage);
      const hand = chestOf(stage, who, at);
      const spot: Pt = dest ? topOf(stage, dest, at) : [hand[0] + flip * 60, feet];
      const g = gripOf(has.thing);
      put({ touch: at, done: at + 0.08, to: [spot[0] + g[0] * has.k, spot[1] + g[1] * has.k], mode: 'place' });
      const inside = dest && HOLDERS.has(kindOf(dest.layer));
      const under = dest && markOf(stage, dest, at);
      const host: Host | undefined = dest?.being !== undefined ? { who: dest.being, dx: 0, dy: spot[1] - under!.y } : dest ? { on: dest, dx: spot[0] - under!.x, dy: spot[1] - under!.y } : undefined;
      has.segs.push({ t: at, kind: 'glide', from: base(stage, has, at), to: spot, dur: 0.16, gone: !!inside, host });
      return;
    }
    if (a.action === 'drop') {
      release(stage, has, who, t + quick(0.18), floorDrop(stage, has, who, t));
      return;
    }
    const at = t + quick(0.44);
    const from = base(stage, has, at);
    const met = named.who ?? (dest && segAt(dest, at).by);
    if (met !== undefined && met !== who && stage.actors[met] && !(dest && HOLDERS.has(kindOf(dest.layer))) && (!dest || segAt(dest, at).kind === 'held')) {
      // It hits them, or what they hold up, and goes on from there: it doesn't hang in the air on their face.
      const guard = dest ?? held(stage, met, at);
      const stops = guard && GUARDS.has(kindOf(guard.layer)) ? guard : undefined;
      const hit = stops ? middle(stage, stops, at) : chestOf(stage, met, at);
      const lasts = (p: Pt, q: Pt) => clamp(Math.hypot(q[0] - p[0], q[1] - p[1]) / 1500, 0.32, 0.75);
      const lands = at + lasts(from, hit);
      has.segs.push({ t: at, kind: 'fly', from, to: hit, dur: lands - at, rot: 0, turnTo: flip * 20 });
      if (sorted(stage.actors[met]!.layer).some((q) => ['catch', 'take', 'pick-up'].includes(q.action) && q.at + Math.max(0, stage.actors[met]!.layer.delay ?? 0) > t - 0.2)) return;
      const feet = floorLine(stage) + 10;
      if (!stops) {
        has.segs.push({ t: lands, kind: 'fall', from: hit, to: [hit[0] - flip * 70, feet], dur: 1, rot: flip * 20, turnTo: 86 });
        return;
      }
      stops.changes.push({ t: lands, what: 'shake', to: 1, over: 0.3 });
      const back = chestOf(stage, who, lands);
      const returns = lands + lasts(hit, back);
      has.segs.push({ t: lands, kind: 'fly', from: hit, to: back, dur: returns - lands, rot: flip * 20, turnTo: -flip * 340 });
      has.segs.push({ t: returns, kind: 'fall', from: back, to: [back[0] + flip * 40, feet], dur: 1, rot: -flip * 340, turnTo: -flip * 274 });
      return;
    }
    const goal: Pt = dest ? topOf(stage, dest, at) : named.who !== undefined ? chestOf(stage, named.who, at) : [from[0] + flip * 1100, from[1] - 80];
    const gone = dest ? HOLDERS.has(kindOf(dest.layer)) : named.who === undefined;
    has.segs.push({ t: at, kind: 'fly', from, to: goal, dur: clamp(Math.hypot(goal[0] - from[0], goal[1] - from[1]) / 1500, 0.32, 0.75), rot: 0, turnTo: flip * (gone ? 300 : 20), gone });
    if (dest && gone) dest.changes.push({ t: at + 0.5, what: 'shake', to: 1, over: 0.25 });
    return;
  }
  if (body && a.action === 'throw' && !has) {
    put({ touch: t, done: t + dur, to: middle(stage, body, t), mode: 'look' });
    return;
  }
  if (a.action === 'type' && target && target !== has) {
    const m = markOf(stage, target, t);
    put({ touch: t + quick(0.35), done: t + dur, to: [m.x, m.y - (kindOf(target.layer) === 'laptop' ? 16 : 10) * m.k], mode: 'type' });
    return;
  }
  if (a.action === 'write' && target && target !== has) {
    // A pen appears for as long as it takes to write on the thing.
    const pen = stage.objects.find((o) => o.id === `${actor.id}-pen`);
    if (pen && has && has !== pen && !staysPut(has)) {
      // The phone goes to the other hand for it.
      has.segs.push({ t, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who, off: true }, { t: t + dur, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who });
      has.segs.sort((p, q) => p.t - q.t);
      has = undefined;
    }
    if (pen && !has) {
      pen.segs.push({ t: t + 0.02, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who });
      pen.changes.push({ t: t + 0.02, what: 'alpha', to: 1, over: 0.01 }, { t: t + dur, what: 'alpha', to: 0, over: 0.01 });
      pen.segs.push({ t: t + dur, kind: 'rest', from: [-900, 0], to: [-900, 0], dur: 0 });
    }
    const m = markOf(stage, target, t);
    const wide = target.thing.sits === 'wall' && target.thing.w * m.k > 300;
    const near = Math.sign(centreOf(stage, who, t) - m.x) * target.thing.w * m.k;
    put({ touch: t + quick(0.4), done: t + dur, to: wide ? [m.x + near * 0.32, m.y - target.thing.h * m.k * 0.36] : middle(stage, target, t), mode: 'write' });
    return;
  }
  if (WITH.has(a.action) && target && target !== has && !staysPut(target)) {
    target.segs.push({ t: a.at <= 0.05 ? -1 : t, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who });
    return;
  }
  // Pointing, looking, talking to: the eyes and the hand know where it is.
  const spot = target ? middle(stage, target, t) : named.who !== undefined && named.who >= 0 && named.who !== who ? (a.action === 'point' ? chestOf(stage, named.who, t) : faceOf(stage, named.who, t)) : named.animal !== undefined ? beast(stage, named.animal, t) : undefined;
  if (spot) put({ touch: t, done: t + dur, to: spot, mode: a.action === 'point' ? 'point' : 'look' });
}

const landing = (o: Obj, t: number) => {
  const s = segAt(o, t);
  return s.kind === 'fly' ? s.t + s.dur : t + 0.3;
};
const floorOf = (stage: Stage, o: Obj, y: number) => (MOUNTS[kindOf(o.layer)]?.air ? stage.feet : y);
function base(stage: Stage, o: Obj, t: number): Pt {
  const m = markOf(stage, o, t - 1e-3);
  return [m.x, m.y];
}
function middle(stage: Stage, o: Obj, t: number): Pt {
  const m = markOf(stage, o, t);
  return [m.x, m.y - (o.thing.h * m.k * (lyingAt(o, t) ? FLAT : 1)) / 2];
}
const centreOf = (stage: Stage, who: number, t: number) => {
  const { layer } = stage.actors[who]!;
  return layer.x + layer.w / 2 + momentOf(layer, t, stage.seconds).moved;
};
function pressPoint(stage: Stage, o: Obj, t: number, from: number): Pt {
  const key = kindOf(o.layer);
  const m = markOf(stage, o, t);
  if (key === 'door') return [m.x + 128 * m.k * (o.layer.flip ? -1 : 1), m.y - 420 * m.k];
  if (key === 'fridge') return [m.x - 138 * m.k, m.y - 420 * m.k];
  // Something stuck to a wall is smoothed down at the corner nearest whoever is doing it.
  if (o.thing.sits === 'wall' && o.thing.w * m.k > 150) return [m.x + Math.sign(from - m.x) * o.thing.w * m.k * 0.36, m.y - o.thing.h * m.k * 0.16];
  return o.thing.grip ? gripAt(stage, o, t) : middle(stage, o, t);
}
/** Held up in front of somebody, these send back what is thrown at them. */
const GUARDS = new Set(['shield', 'round-shield', 'pan', 'umbrella', 'tray', 'tennis-racket', 'baseball-bat', 'skateboard']);
function floorDrop(stage: Stage, o: Obj, who: number, t: number): Pt {
  const from = base(stage, o, t);
  return [from[0] + 26 * momentOf(stage.actors[who]!.layer, t, stage.seconds).flip, floorLine(stage) + 10];
}
function release(stage: Stage, o: Obj, _who: number, t: number, to: Pt): void {
  o.segs.push({ t, kind: 'fall', from: base(stage, o, t), to, dur: 1, rot: 0, turnTo: o.thing.h > o.thing.w * 1.3 ? 86 : 12 });
}
/** Where a held animal sits: against the chest of whoever has it. */
const armsOf = (stage: Stage): Arms => (who, t) => {
  const a = stage.actors[who]!;
  const since = Math.max(0, t - Math.max(0, a.layer.delay ?? 0));
  const f = frameAt(a.layer, since, stage.seconds, a.index);
  const b = bonesOf(f, a.shape);
  return { p: onScreen(a.layer, f, [b.chest[0] + 42, b.chest[1] + 176], a.shape.tall), flip: f.moment.flip };
};
export const petAt = (stage: Stage, i: number, t: number) => beastAt(stage.animals[i]!, t, stage.seconds, armsOf(stage));
export const petHead = (stage: Stage, i: number, t: number) => beastHead(stage.animals[i]!, t, stage.seconds, armsOf(stage));
export const petBounds = (stage: Stage, i: number, t: number) => beastBounds(stage.animals[i]!, t, stage.seconds, armsOf(stage));
export function beast(stage: Stage, i: number, t = 0): Pt {
  return beastHead(stage.animals[i]!, t, stage.seconds, armsOf(stage)).p;
}
const petIn = (stage: Stage, who: number, t: number): number => stage.animals.findIndex((a) => a.steps.some((s) => s.kind === 'held') && beastAt(a, t, stage.seconds, armsOf(stage)).by === who);

/** The gull on the left and the rat on the crate on the left are two pictures, not one: the one on
 *  the floor moves along until it covers neither the crate nor anybody else. */
function elbowRoom(stage: Stage, a: Stage['animals'][number], others: Stage['animals']): void {
  const low = (q: typeof a) => q.home[1] > stage.feet - 40 && !q.inside && !/^(hand|hands|arms|lap)/.test(word(q.layer.place));
  if (!low(a) || (a.acts[0]?.target && a.acts[0].at < 0.1 && !['wave', 'look', 'stare', 'talk', 'speak'].includes(a.acts[0].action)) || word(a.layer.place).startsWith('under')) return;
  const half = (q: typeof a) => (extentOf(q.c).w * q.k) / 2;
  const taken: Pt[] = others.filter(low).map((q) => [q.home[0], half(q) * 0.9]);
  for (const o of stage.objects) {
    if (o.being !== undefined || o.thing.sits === 'wall' || o.thing.sits === 'float' || o.layer.y < stage.feet - 40 || segAt(o, 0).kind === 'held' || o.thing.w * o.k > 640) continue;
    if (stage.animals.some((q) => q !== a && Math.abs(q.home[0] - o.layer.x) < (o.thing.w * o.k) / 2 && word(q.layer.place).includes(o.id))) taken.push([o.layer.x, (o.thing.w * o.k) / 2]);
  }
  const mine = half(a) * 0.9;
  const free = (x: number) => taken.every(([at, wide]) => Math.abs(at - x) > wide + mine);
  if (free(a.home[0])) return;
  const spot = Array.from({ length: 24 }, (_, i) => a.home[0] + (i % 2 ? -1 : 1) * 36 * (1 + (i >> 1))).find((x) => x > 90 && x < 990 && free(x));
  if (spot !== undefined) a.home[0] = spot;
}

/** An animal that starts on somebody (a spider on a living shelf) stays on them while they move. */
function rideOn(stage: Stage, a: Stage['animals'][number]): void {
  const on = stage.objects.find((o) => o.being !== undefined && o.id === find(stage, word(a.layer.place).replace(/^on-(the-)?/, '')).obj?.id) ?? stage.objects.find((o) => o.being !== undefined && word(a.layer.place).replace(/^on-(the-)?/, '') === stage.actors[o.being]!.id);
  if (!on) {
    // On or in something that gets pushed about.
    const under = stage.objects.find((o) => o.being === undefined && (a.inside ? o.id === a.inside : Math.abs(topOf(stage, o, 0)[1] - a.home[1]) < 6 && Math.abs(o.layer.x - a.home[0]) < (o.thing.w * o.k) / 2 && a.home[1] < stage.feet - 40));
    if (!under) return;
    const m = markOf(stage, under, 0);
    const go: Host = { on: under, dx: a.home[0] - m.x, dy: a.home[1] - m.y };
    a.rides = (t) => onHost(stage, go, t).p;
    return;
  }
  const start = markOf(stage, on, 0);
  const host = { who: on.being!, dx: a.home[0] - start.x, dy: a.home[1] - start.y };
  a.rides = (t) => onHost(stage, host, t).p;
}

/** What the animals can see and do (zoo.ts). */
function worldOf(stage: Stage): World {
  return {
    seconds: stage.seconds,
    feet: floorLine(stage),
    spot(name, t, self) {
      const n = find(stage, name);
      if (n.obj) {
        const m = markOf(stage, n.obj, t);
        const top = topOf(stage, n.obj, t);
        return { x: m.x, top: m.by !== undefined ? floorLine(stage) : top[1], foot: m.by !== undefined ? floorLine(stage) : m.y, half: (n.obj.thing.w * m.k) / 2, kind: 'thing', id: n.obj.id, ...(rimOf(n.obj.layer.thing) !== undefined ? { rim: m.y - n.obj.thing.h * m.k * rimOf(n.obj.layer.thing)! } : {}), ...(m.by !== undefined ? { held: gripAt(stage, n.obj, t) } : {}) };
      }
      if (n.who !== undefined && n.who >= 0) {
        const face = faceOf(stage, n.who, t);
        const own = stage.objects.find((o) => o.being === n.who);
        // A living shelf is still a shelf: a spider on it sits on its top.
        if (own) {
          const top = topOf(stage, own, t);
          return { x: top[0], top: top[1], foot: markOf(stage, own, t).y, half: (own.thing.w * own.k) / 2, kind: 'thing', id: own.id, face };
        }
        return { x: face[0], top: face[1], foot: floorLine(stage), half: 90 * stage.scale, kind: 'person', id: stage.actors[n.who]!.id, face };
      }
      if (n.animal !== undefined && stage.animals[n.animal] !== self) {
        const o = stage.animals[n.animal]!;
        const m = beastAt(o, t, stage.seconds, armsOf(stage));
        return { x: m.x, top: m.y - extentOf(o.c).back * o.k, foot: m.y, half: extentOf(o.c).w * 0.5 * o.k, kind: 'animal', id: o.id, face: beast(stage, n.animal, t) };
      }
      return undefined;
    },
    grab(id, t, by) {
      const o = stage.objects.find((q) => q.id === id);
      const pet = stage.animals.indexOf(by);
      if (o && pet >= 0 && !staysPut(o)) o.segs.push({ t, kind: 'held', from: base(stage, o, t), to: [0, 0], dur: 0.12, pet });
    },
    letGo(t, by, target) {
      const pet = stage.animals.indexOf(by);
      const o = stage.objects.find((q) => segAt(q, t).pet === pet && segAt(q, t).kind === 'held');
      if (!o) return;
      const n = find(stage, target);
      const from = base(stage, o, t);
      const on = n.obj && n.obj !== o ? topOf(stage, n.obj, t) : undefined;
      if (on) o.segs.push({ t, kind: 'glide', from, to: on, dur: 0.2 });
      else o.segs.push({ t, kind: 'fall', from, to: [from[0], floorLine(stage) + 10], dur: 1, turnTo: 6 });
    },
    shove(id, t, way) {
      const o = stage.objects.find((q) => q.id === id);
      // The scene may already say what becomes of it.
      if (!o || (o.layer.moves ?? []).some((m) => ['fall', 'slide', 'fly'].includes(m.do) && m.at > t - 1.2)) return;
      topple(stage, o, t, way);
    },
  };
}

function figureAt(stage: Stage, who: number, t: number) {
  const a = stage.actors[who]!;
  return { a, f: frameAt(a.layer, Math.max(0, t - Math.max(0, a.layer.delay ?? 0)), stage.seconds, a.index) };
}
/** Middle of someone's face, in frame px. */
export function faceOf(stage: Stage, who: number, t: number): Pt {
  const a = stage.actors[who]!;
  const since = Math.max(0, t - Math.max(0, a.layer.delay ?? 0));
  const f = frameAt(a.layer, since, stage.seconds, a.index);
  return onScreen(a.layer, f, bonesOf(f, a.shape).head, a.shape.tall);
}

const NOTES = ['#ffd84a', '#ff9eb5', '#8fe3c0', '#9ecbff', '#ffb26b', '#d6b3ff'];
/** Many of one thing: scattered over a wall or the air, or piled up on the floor. */
function lots(l: ObjectLayer, thing: Thing, k: number, n: number, index: number): Array<Prop & { index: number }> {
  const rnd = (i: number) => {
    const x = Math.sin((i + 1) * 91.7 + index * 13.1 + n) * 43758.5453;
    return x - Math.floor(x);
  };
  const said = (l.says ?? '').split(/[|\n]/).map((x) => x.trim()).filter(Boolean);
  const w = thing.w * k;
  const h = thing.h * k;
  const where = word(l.place) || (thing.sits === 'wall' ? 'wall' : thing.sits === 'float' ? 'air' : 'floor');
  const out: Array<Prop & { index: number }> = [];
  const one = (i: number, x: number, y: number, rotate: number, size = 1) => {
    const own = l.colors?.length ? [l.colors[i % l.colors.length]!, ...l.colors.slice(1)] : ['note', 'balloon', 'book', 'gift'].includes(kindOf(l)) ? [NOTES[Math.floor(rnd(i + 300) * NOTES.length)]!] : undefined;
    out.push({ index: index + i / 100, thing, k: k * size, id: `${idOf(l)}${i ? `-${i + 1}` : ''}`, fixed: true, layer: { ...l, many: undefined, says: said[i], colors: own, x, y, rotate, moves: l.moves?.map((m) => ({ ...m, at: m.at + i * Math.min(0.09, 1.6 / n) })) } });
  };
  if (!['wall', 'air', 'floor', 'front', 'ahead'].includes(where)) {
    // On the desk, on the shelf: papers in a stack, anything else in a small pyramid.
    const lies = LIES.has(kindOf(l)) && !l.says;
    const size = lies ? 1 : Math.min(1, 150 / w, 190 / h);
    const cols = lies ? 1 : clamp(Math.ceil(Math.sqrt(n * 1.5)), 2, Math.max(2, Math.floor(430 / (w * size))));
    const step = Math.min(9, 190 / n);
    let row = 0;
    let col = 0;
    for (let i = 0; i < n && row < (lies ? 99 : 5); i++) {
      const here = Math.max(1, cols - row);
      const dx = lies ? (rnd(i) - 0.5) * w * 0.16 : (col - (Math.min(here, n - i + col) - 1) / 2) * w * size * 0.98;
      one(i, l.x + dx, 0, lies ? 0 : (rnd(i + 50) - 0.5) * 5, size);
      const p = out[i]!;
      if (i) p.heap = { of: out[0]!, dx: dx - (lies ? (rnd(0) - 0.5) * w * 0.16 : -(Math.min(cols, n) - 1) / 2 * w * size * 0.98), dy: lies ? -i * step : -row * h * size * 0.96 };
      else Object.assign(p, { fixed: false, span: lies ? w * 1.2 : Math.min(cols, n) * w * size });
      if (++col >= here) { row++; col = 0; }
    }
    return out;
  }
  if (where === 'wall' || where === 'air') {
    // A loose grid over the wall, denser the more there are.
    const cols = Math.max(2, Math.round(Math.sqrt((n * 1000) / 800)));
    const rows = Math.ceil(n / cols);
    const area = where === 'wall' ? { x: 40, y: 430, w: 1000, h: 800 } : { x: 20, y: 260, w: 1040, h: 1000 };
    const fit = Math.min(1, (area.w / cols / w) * 1.12, (area.h / rows / h) * 1.12);
    for (let i = 0; i < n; i++) {
      const c = i % cols;
      const r = Math.floor(i / cols);
      one(i, area.x + ((c + 0.5 + (rnd(i) - 0.5) * 0.4 + (r % 2 ? 0.16 : -0.16)) * area.w) / cols, area.y + ((r + 0.5 + (rnd(i + 99) - 0.5) * 0.36) * area.h) / rows + (h * fit) / 2, (rnd(i + 200) - 0.5) * 13, fit);
    }
    return out;
  }
  const feet = 1572;
  let left = n;
  let base_ = Math.min(n, Math.max(1, Math.ceil(Math.sqrt(n * 1.6 * (h / w)))));
  base_ = Math.max(1, Math.min(base_, Math.floor(1100 / (w * 0.9))));
  let i = 0;
  for (let row = 0; left > 0 && row < 20; row++) {
    const here = Math.min(left, Math.max(1, base_ - (n > base_ * 3 ? row >> 1 : row)));
    for (let c = 0; c < here; c++, i++) one(i, l.x + (c - (here - 1) / 2) * w * 0.96 + (rnd(i) - 0.5) * w * 0.12, feet - row * h * 0.97, row && thing.h < thing.w * 1.4 ? (rnd(i + 50) - 0.5) * 7 : 0);
    left -= here;
  }
  return out;
}

/** Where nobody has a bed: they lie on the ground. */
const OUTSIDE = new Set(['street', 'alley', 'rooftop', 'park', 'garden', 'forest', 'camp', 'beach', 'field', 'mountain', 'snow', 'playground', 'farm', 'market', 'outdoors', 'doorstep', 'garage', 'gym', 'stage', 'workshop', 'club', 'studio']);
/** Where there isn't a wall in sight. */
const WALLESS = new Set(['rooftop', 'park', 'garden', 'forest', 'camp', 'beach', 'field', 'mountain', 'snow', 'playground', 'farm', 'market', 'outdoors', 'space', 'sky']);
/** The bed or the chair somebody needs, when the scene forgot it. */
function furnish(scene: Scene, everyone: CharacterLayer[], props: Array<Prop & { index: number }>, add: (l: ObjectLayer, index: number) => void): void {
  const place = scene.background.world ?? '';
  const seats: Record<string, string> = { 'living-room': 'sofa', bedroom: 'armchair', park: 'bench', garden: 'bench', street: 'bench', beach: 'bench', playground: 'bench', hallway: 'chair', cafe: 'chair', restaurant: 'chair', kitchen: 'chair', classroom: 'chair', library: 'armchair', office: 'office-chair', boardroom: 'office-chair', hospital: 'chair', airport: 'bench', room: 'armchair' };
  let bedded = false;
  everyone.forEach((layer, who) => {
    if (layer.being || layer.aboard) return; // it sits down wherever it is
    const list = sorted(layer);
    const up = list.findIndex((a) => ON_FEET.has(a.action));
    const inBed = list.slice(0, up < 0 ? undefined : up);
    if (layer.perch?.ground) return;
    if (!layer.perch?.bed && inBed.some((a) => a.action === 'lie' || a.action === 'sleep') && !findProp(props, 'bed') && OUTSIDE.has(place) && !layer.place) {
      layer.perch = { ground: true };
      return;
    }
    const asked = layer.perch?.bed || inBed.some((a) => a.action === 'lie') || (inBed.some((a) => a.action === 'sleep') && (findProp(props, 'bed') !== undefined || ['bedroom', 'hospital', 'room', 'space'].includes(place)));
    if (asked && !bedded && !layer.perch?.seat && (scene.background.front ?? 'none') === 'none') {
      bedded = true;
      let bed = findProp(props, 'bed');
      const mid_ = layer.x + layer.w / 2;
      if (!bed) {
        add({ kind: 'object', thing: 'bed', id: 'bed', x: clamp(mid_, 480, 600), y: 0, place: 'floor', flip: mid_ > 640, colors: scene.background.colors?.[2] ? [scene.background.colors[2]] : undefined }, 970);
        bed = findProp(props, 'bed');
      }
      if (bed) {
        bed.layer.x = clamp(bed.layer.x || mid_, 440, 640);
        const way = bed.layer.flip ? -1 : 1;
        layer.perch = { bed: true };
        layer.facing = way < 0 ? 'left' : 'right';
        // What is on the nightstand is within reach of the pillow, not at their feet.
        const stand = props.find((p) => nameOf(p.layer.thing) === 'nightstand');
        if (stand) {
          bed.layer.x = way > 0 ? 700 : 380;
          stand.layer.x = bed.layer.x - way * ((bed.thing.w * bed.k + stand.thing.w * stand.k) / 2 + 4);
        }
        layer.x = bed.layer.x + 5 * way * bed.k - layer.w / 2;
        return;
      }
    }
    if (layer.perch?.bed) layer.perch = undefined;
    const sits = list.find((a) => a.action === 'sit');
    if (sits && !findProp(props, sits.target) && !props.some((p) => SEATS.has(nameOf(p.layer.thing) ?? '')) && seats[place]) add({ kind: 'object', thing: seats[place]!, id: 'seat', x: clamp(layer.x + layer.w / 2, 260, 820), y: 0, place: 'floor' }, 960 + who);
  });
}
/** The bed someone is in at this moment, and how flat they are lying (0 sitting up .. 1). */
export function bedOf(stage: Stage, who: number, t: number): { bed: Obj; flat: number } | undefined {
  const a = stage.actors[who]!;
  if (!a.layer.perch?.bed) return undefined;
  const m = momentOf(a.layer, Math.max(0, t - Math.max(0, a.layer.delay ?? 0)), stage.seconds);
  if (m.posture !== 'bed' && m.posture !== 'lie') return undefined;
  const bed = stage.objects.find((o) => kindOf(o.layer) === 'bed');
  if (!bed) return undefined;
  const now = m.posture === 'lie' ? 1 : 0;
  const was = m.prevPosture === 'lie' ? 1 : m.prev ? 0 : now;
  return { bed, flat: lerp(was, now, smooth(m.u / 0.4)) };
}

/** The one somebody tiny is on, or the one who has somebody on them. */
export const bearerOf = (stage: Stage, who: number): number => {
  const on = word(stage.actors[who]?.layer.aboard?.on);
  return on ? stage.actors.findIndex((a, i) => i !== who && a.id === on) : -1;
};
const aboardOf = (stage: Stage, who: number): number[] => stage.actors.flatMap((_, i) => (bearerOf(stage, i) === who ? [i] : []));

/** Up on a shoulder, a head, a hand or a table: they go where it goes, and stay on the side they
 *  started on when it turns to look at them. */
function climbAboard(stage: Stage, who: number): void {
  const { layer } = stage.actors[who]!;
  if (!layer.aboard) return;
  const acts = sorted(layer).map((a) => ({ ...a }));
  for (const a of acts) {
    // There is nowhere to walk to up there, and no bed.
    if (a.action === 'back-away' || a.action === 'run') a.action = 'shock';
    else if (PACE[a.action] || ['ride', 'climb'].includes(a.action)) a.action = 'idle';
    else if (['lie', 'sleep', 'kneel'].includes(a.action)) a.action = 'sit';
    delete a.to;
  }
  layer.actions = acts;
  layer.shadow = false;
  layer.perch = undefined;
  const host = bearerOf(stage, who);
  const on = host < 0 ? find(stage, layer.aboard.on).obj : undefined;
  if (host < 0 && !on) {
    delete layer.aboard;
    return;
  }
  // Sitting, the seat is what they are on and their feet hang over it.
  if (acts.some((a) => a.action === 'sit')) layer.perch = { seat: 150 };
  const sat = (t: number) => (acts.filter((a, i) => i === 0 || a.at <= t).some((a) => a.action === 'sit') ? 150 * (layer.h / 820) : 0);
  const home: Pt = [layer.x + layer.w / 2, layer.y + (layer.h * 800) / 820];
  const mates = stage.actors.filter((a, i) => i < who && a.layer.aboard && word(a.layer.aboard.on) === word(layer.aboard!.on)).length;
  if (on) {
    layer.carried = (t) => {
      const [x, y] = topOf(stage, on, t);
      return [x + (mates ? (mates % 2 ? 1 : -1) * 70 : 0) - home[0], y + sat(t) - home[1]];
    };
    return;
  }
  const by = stage.actors[host]!;
  // The shoulder away from the hand they do everything with, or the other when that is taken.
  const side = (by.layer.facing === 'left' ? 1 : -1) * (mates % 2 ? -1 : 1);
  const part = layer.aboard.part ?? 'shoulder';
  layer.carried = (t) => {
    const f = frameAt(by.layer, Math.max(0, t - Math.max(0, by.layer.delay ?? 0)), stage.seconds, by.index);
    const b = bonesOf(f, by.shape);
    const way = f.moment.flip;
    const at: Pt = part === 'head' ? [b.head[0], b.head[1] - 88 * by.shape.head]
      : part === 'hand' ? palmOf(b, f).at
        : [(b.sL[0] + b.sR[0]) / 2 + side * way * Math.max(100 * by.shape.head, Math.abs(b.sR[0] - b.sL[0]) / 2 + 34), Math.max(b.sL[1], b.sR[1]) - 14];
    const p = onScreen(by.layer, f, at, by.shape.tall);
    return [p[0] - home[0], p[1] + sat(t) - home[1]];
  };
  // They look at each other's side, whichever way they were standing.
  for (const a of acts) if (word(a.target) === by.id) a.facing = side > 0 ? 'left' : 'right';
  by.layer.actions = sorted(by.layer).map((a) => (word(a.target) === stage.actors[who]!.id ? { ...a, facing: side > 0 ? 'right' : 'left' } : a));
}

/** Everything `Stage.tsx` needs about a scene, worked out once. */
export function setStage(scene: Scene, body: string | undefined): Stage {
  const actors: Actor[] = [];
  const objects: Obj[] = [];
  const animals: Stage['animals'] = [];
  // Work on copies: the blocking moves people and things to where they have to be.
  const cast: Array<{ layer: CharacterLayer; index: number }> = [];
  const props: Array<Prop & { index: number }> = [];
  scene.layers.forEach((l: Layer, index) => {
    if (l.kind === 'character') cast.push({ layer: { ...l, ...(l.actions ? { actions: l.actions.map((q) => ({ ...q })) } : {}) }, index });
  });
  // A pot plant has no back to lie on: it tips over, and is down already when the scene starts with it.
  for (const { layer } of cast) if (layer.being) for (const a of layer.actions ?? []) if (a.action === 'lie') Object.assign(a, { action: 'collapse', at: a.at <= 0.1 ? -2 : a.at });
  // Whoever is on somebody comes last: the blocking is for those with their feet on the floor.
  cast.sort((a, b) => Number(!!a.layer.aboard) - Number(!!b.layer.aboard));
  const people = cast.filter((c) => !c.layer.being);
  // Everything is measured by somebody of ordinary size, when there is one.
  const human = (people.find((c) => Math.abs(c.layer.h - 820) < 160) ?? people[0])?.layer;
  if (human) for (const c of cast) if (c.layer.being) c.layer.among = true;
  const scale = cast[0] ? (human && Math.abs(human.h - 820) >= 160 ? 820 : (human ?? cast[0].layer).h) / 820 : 1.02;
  // A world of small things is filmed from close by: what stands about grows with them.
  const world_ = human || !cast.length ? 1 : liveliness(cast.map((c) => c.layer));
  const wantedBy = (l: ObjectLayer) => word(l.place).startsWith('hand') || scene.layers.some((q) => (q.kind === 'character' || q.kind === 'animal') && (q.actions ?? []).some((a) => a.target && [word(l.id), word(l.thing)].includes(word(a.target))));
  const add = (l: ObjectLayer, index: number) => {
    const known = l.markup ? homemade(l, nameOf(l.thing)) : thingFor(l.thing);
    // Nobody has drawn it. A box with its name on is worse than nothing, unless somebody has it in their hands.
    if (!known && !wantedBy(l)) return;
    const thing = known ?? LIBRARY.box!;
    const layer: ObjectLayer = known ? { ...l } : { ...l, thing: 'box', says: undefined, size: (l.size ?? 1) * 0.72 };
    const k = scale * (layer.size ?? 1) * (thing.h > 330 || thing.w > 420 ? 1 : world_);
    if ((l.many ?? 1) > 1 && !word(l.place).startsWith('hand')) {
      props.push(...lots(layer, thing, k, Math.min(60, Math.round(l.many!)), index));
      return;
    }
    const same = props.filter((p) => p.id === idOf(l)).length;
    props.push({ layer: coloured(layer), index, thing, k, id: same ? `${idOf(l)}-${same + 1}` : idOf(l) });
  };
  scene.layers.forEach((l: Layer, index) => {
    if (l.kind === 'object') add(l, index);
  });
  const ids = cast.map((c, i) => word(c.layer.id) || (i ? `person-${i + 1}` : 'lead'));
  // What someone walks in with.
  const free = (p: Prop) => !p.hand && !word(p.layer.place).startsWith('hand');
  cast.forEach(({ layer }, who) => {
    if (!layer.prop || layer.prop === 'none') return;
    const mine = findProp(props.filter(free), layer.prop);
    if (mine) mine.hand = ids[who]!;
    else add({ kind: 'object', thing: layer.prop, id: `${ids[who]}-${word(layer.prop)}`, x: layer.x, y: layer.y + layer.h, place: `hand of ${ids[who]}` }, 900 + who);
  });
  scene.layers.forEach((l, i) => {
    if (l.kind !== 'animal' || !l.prop || l.prop === 'none') return;
    const id = word(l.id) || word(l.species) || 'animal';
    const mine = findProp(props.filter(free), l.prop);
    if (mine) mine.hand = id;
    else add({ kind: 'object', thing: l.prop, id: `${id}-${word(l.prop)}`, x: l.x, y: 1500, place: `hand of ${id}` }, 930 + i);
  });
  // Whoever writes on something needs a pen for it.
  cast.forEach(({ layer }, who) => {
    if (sorted(layer).some((a) => a.action === 'write' && a.target) && !props.some((p) => ['pen', 'pencil'].includes(nameOf(p.layer.thing) ?? '')))
      add({ kind: 'object', thing: 'pen', id: `${ids[who]}-pen`, x: -900, y: 1, size: 1, moves: [{ at: 99, do: 'appear' }] }, 950 + who);
  });
  // Out in the open there is no wall to paint or knock a nail into.
  if (WALLESS.has(scene.background.world ?? '')) cast.forEach(({ layer }, who) => {
    const a = sorted(layer).find((q) => (q.action === 'paint' || q.action === 'hammer') && !findProp(props, q.target) && !ids.includes(word(q.target)));
    if (!a) return;
    const thing = a.action === 'paint' && word(a.target) !== 'fence' ? 'easel' : 'fence';
    const way = layer.facing === 'left' ? -1 : 1;
    add({ kind: 'object', thing, id: `${ids[who]}-${thing}`, x: clamp(layer.x + layer.w / 2 + way * 300, 200, 880), y: 0, place: 'floor' }, 940 + who);
    a.target = `${ids[who]}-${thing}`;
  });
  equip(cast.map((c) => c.layer), ids, props, add);
  const first = human ?? cast[0]?.layer;
  const feet = first ? first.y + first.h * (800 / 820) : 1580;
  cast.forEach(({ layer, index }, who) => {
    if (!layer.being) return;
    const roams = sorted(layer).some((a) => PACE[a.action] || ['jump', 'dance', 'fall', 'trip'].includes(a.action));
    const hangs = word(layer.place) === 'wall' || (!layer.place && !roams && !layer.markup && thingFor(layer.being)?.sits === 'wall');
    if (hangs) {
      layer.place = 'wall';
      layer.limbs = layer.limbs === 'none' ? 'none' : 'arms';
      layer.shadow = false;
    }
    const it = aliveOf(layer)!;
    const k = (it.being.s * it.tall * layer.h) / 820;
    props.push({ layer: { kind: 'object', thing: layer.being!, id: ids[who], x: layer.x + layer.w / 2, y: 0, place: layer.place ?? 'floor', rotate: 0 }, index: index + 0.5, thing: it.being.thing, k, id: ids[who]!, being: who, up: topAlive(layer) });
  });
  furnish(scene, cast.map((c) => c.layer), props, add);
  dress(scene, props, feet);
  // The living ones go where their bodies were put: on the table, up on the wall.
  for (const p of props) {
    if (p.being === undefined) continue;
    const l = cast[p.being]!.layer;
    l.x = p.layer.x - l.w / 2;
    l.y = p.layer.y - (l.h * 800) / 820;
  }
  scene.layers.forEach((l: Layer, index) => {
    if (l.kind !== 'animal') return;
    const a = enrol(l, index, scale * Math.min(world_, 1.7), feet);
    if (animals.some((q) => q.id === a.id)) a.id = `${a.id}-${animals.length + 1}`;
    animals.push(a);
  });
  // What an animal turns up with is in proportion to it: chips as big as the gull hide the gull.
  for (const p of props) {
    const a = p.hand ? animals.find((q) => q.id === p.hand) : undefined;
    if (!a) continue;
    const size = extentOf(a.c);
    p.k = Math.min(p.k, Math.max(0.3 * p.k, (0.56 * Math.max(size.w, size.h) * a.k) / Math.max(p.thing.w, p.thing.h)));
  }
  const race = goesOn(scene) ? roam(cast.map((c) => c.layer), animals, scene.seconds) ?? convoy(props, cast.length + animals.length, scene.seconds) : undefined;
  const roams = race !== undefined;
  const grounded = cast.filter((c) => !c.layer.aboard).length;
  block(cast.slice(0, grounded).map((c) => c.layer), ids.slice(0, grounded), props, scene.seconds, animals.map((a) => ({ id: a.id, x: a.home[0], half: (extentOf(a.c).w * a.k) / 2 })), /^(moving-)?car(-open-door)?$/.test(placeFor(scene.background.world) ?? ''));
  load(props);
  cast.forEach((c, i) => actors.push({ ...c, id: ids[i]!, shape: shapeOf(c.layer, body) }));
  const made = new Map<Prop, Obj>();
  for (const p of props) {
    if (p.heap) {
      const { of, dx, dy } = p.heap;
      Object.assign(p.layer, { x: of.layer.x + dx, y: of.layer.y + dy });
      Object.assign(p, { on: of.on, flat: of.flat });
    }
    const at: Pt = [p.layer.x, p.layer.y];
    const host = p.on?.being !== undefined ? { who: p.on.being, dx: p.layer.x - p.on.layer.x, dy: p.layer.y - p.on.layer.y } : undefined;
    const o: Obj = { layer: p.layer, index: p.index, id: p.id, thing: p.thing, k: p.k, being: p.being, segs: [{ t: -10, kind: 'rest', from: at, to: at, dur: 0, rot: p.layer.rotate ?? 0, host }], changes: [] };
    const by = p.hand ? Math.max(0, p.hand === 'other' ? 1 : ids.indexOf(p.hand)) : -1;
    if (p.hand && actors[by]) o.segs.push({ t: -5, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by });
    const pet = p.hand ? animals.findIndex((a) => a.id === p.hand) : -1;
    if (pet >= 0) o.segs[1] = { t: -5, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, pet };
    made.set(p, o);
    objects.push(o);
  }
  // What stands on a table or lies in a trolley goes where that goes.
  for (const [p, o] of made) {
    const on = p.on && p.on.being === undefined ? made.get(p.on) : undefined;
    if (on && !p.hand) o.segs[0]!.host = { on, dx: p.layer.x - p.on!.layer.x, dy: p.layer.y - p.on!.layer.y };
    o.inside = p.inside;
    o.flat = p.flat;
  }
  if (race && !race.convoy) shed(made, race);
  // Painting the wall, or knocking a nail in: the big furniture has been moved out of the way.
  const onTheWall = actors.some(({ layer }) => sorted(layer).some((a) => ['paint', 'hammer', 'drill'].includes(a.action) && !findProp(props, a.target)));
  const stage: Stage = { roams, seconds: scene.seconds, scale, feet, actors, objects, animals, reaches: new Map(), jobs: new Map(), shots: [], frames: [], zones: [], captioned: scene.layers.some((l) => l.kind === 'captions'), taken: new Set([...takenBy(objects), ...(titled(scene) ? ['lettering'] : []), ...(onTheWall ? BULKY : [])]), mine: objects.filter((o) => o.segs.length < 2 || o.segs[1]!.t > 0).filter((o) => o.being !== undefined || o.thing.w * o.k < 420).map((o) => [o.layer.x - (o.thing.w * o.k) / 2 - 12, o.layer.y - o.thing.h * o.k - 10, o.thing.w * o.k + 24, o.thing.h * o.k + 10]) };
  if (race) {
    // The ball they are after stays just ahead of them for as long as they run.
    for (const o of objects) {
      const nth = race.convoy?.indexOf(o.id) ?? -1;
      if (nth >= 0) {
        const own = o.layer.moves!.find((q) => q.do === 'drive')!;
        o.layer.moves = o.layer.moves!.filter((q) => q !== own);
        const [x, y] = [o.layer.x, o.layer.y];
        const way = Math.sign((own.x ?? x + (o.layer.flip ? -1 : race.dir)) - x) || race.dir;
        const pace = race.pace * (nth ? 0.8 : 1);
        o.segs.push({ t: own.at, kind: 'drive', steady: true, flip: way, from: [x, y], to: [x + way * pace * (race.until - own.at), y], dur: race.until - own.at });
        o.changes.push({ t: own.at, what: 'on', to: 1, over: 0.05 });
        continue;
      }
      if (race.convoy) continue;
      const mv = (o.layer.moves ?? []).find((q) => ['fly', 'roll', 'slide', 'drive'].includes(q.do));
      if (!mv || mv.at > race.at + 0.8 || Math.sign((mv.x ?? o.layer.x + race.dir) - o.layer.x) !== race.dir) continue;
      // Wheels that come off roll on ahead of the car; whatever goes along with somebody keeps beside them.
      const car = race.convoy ? undefined : objects.find((q) => q !== o && OPEN_TOPS.has(kindOf(q.layer)));
      const off = !!car && mv.do === 'roll';
      const ahead = (off ? car.layer.x : race.x) + race.dir * ((off ? car.thing.w * car.k * 0.5 : race.half + 80 * scale) + (o.thing.w * o.k) / 2);
      o.layer.moves = (o.layer.moves ?? []).filter((q) => q !== mv);
      const y = o.layer.y;
      o.segs.push({ t: race.at - 0.01, kind: mv.do === 'drive' || mv.do === 'slide' ? 'drive' : 'roll', steady: true, from: [ahead, y], to: [ahead + race.dir * race.pace * (off ? 1.45 : 1) * (race.until - race.at), y], dur: race.until - race.at });
      o.changes.push({ t: race.at, what: 'on', to: 1, over: 0.05 });
    }
  }
  actors.forEach((_, who) => climbAboard(stage, who));
  // Play the choreography through in order: every move knows what the ones before it did.
  const cues: Array<{ t: number; go: () => void }> = [];
  actors.forEach((a, who) => {
    const list = sorted(a.layer);
    list.forEach((act, i) => cues.push({ t: act.at + Math.max(0, a.layer.delay ?? 0), go: () => perform(stage, who, act, list[i + 1]?.at ?? scene.seconds, list[i + 1]) }));
  });
  const world = worldOf(stage);
  animals.forEach((a) => {
    settleIn(a, world);
    rideOn(stage, a);
    if (!race) elbowRoom(stage, a, animals.slice(0, animals.indexOf(a)));
    if (a.inside) objects.find((o) => o.id === a.inside)?.changes.push({ t: -5, what: 'on', to: 1, over: 0.01 });
    const by = /^(hand|hands|arms|lap)/.test(word(a.layer.place)) ? Math.max(0, ids.findIndex((id) => word(a.layer.place).endsWith(id))) : -1;
    if (by >= 0 && actors[by] && holdable(a)) carry(a, -1, by, a.home, a.flip);
    // Moves are looked up when their turn comes: playing one can add a step before it.
    [...a.acts].forEach((act) => cues.push({ t: act.at, go: () => playBeast(a, Math.max(0, a.acts.findIndex((q) => q.at === act.at && q.action === act.action)), world) }));
  });
  objects.forEach((o) => (o.layer.moves ?? []).forEach((mv) => cues.push({ t: mv.at, go: () => moveBy(stage, o, mv) })));
  cues.sort((a, b) => a.t - b.t).forEach((c) => c.go());
  // Later changes win, whichever was written down first.
  objects.forEach((o) => o.changes.sort((a, b) => a.t - b.t));
  stage.shots = stayWith(stage, shotsOf(scene) ?? planShots(stage, scene));
  stage.shots.forEach((s, i) => {
    const end = stage.shots[i + 1]?.at ?? scene.seconds;
    const zone = zoneOf(scene, s.at, end);
    stage.zones.push(zone);
    stage.frames.push(clearOf(stage, s, end, zone, frameShot(stage, s, end, zone)));
  });
  return stage;
}

/** Words of its own up where shops have their names: two sets of letters in one spot read as neither. */
const titled = (scene: Scene): boolean => scene.layers.some((l) => l.kind === 'text' && l.y < 900);

const BULKY = ['sofa', 'bookshelf', 'armchair', 'wardrobe', 'drawers', 'bed', 'desk', 'monitor', 'mug', 'floor-lamp', 'fridge', 'table', 'round-table', 'chair', 'plant'];
/** Things a place has one of. What stands on them in the place goes with them. */
const GOES_WITH: Record<string, string[]> = { nightstand: ['lamp', 'alarm-clock', 'books'], desk: ['monitor', 'laptop', 'lamp', 'desk-lamp', 'mug', 'keyboard', 'books', 'photo-frame'], table: ['vase', 'bowl', 'plate', 'mug', 'candle'], drawers: ['tv', 'lamp', 'photo-frame', 'vase'], lamp: ['floor-lamp', 'desk-lamp'] };
function takenBy(objects: Obj[]): ReadonlySet<string> {
  const out = new Set<string>();
  for (const o of objects) {
    const kind = kindOf(o.layer);
    if (['plant', 'tree', 'pine', 'palm', 'bush', 'cloud', 'building', 'house', 'chair', 'table', 'books', 'shelf', 'picture', 'poster'].includes(kind) && o.k < 0.4) continue;
    out.add(kind);
    (GOES_WITH[kind] ?? []).forEach((k) => out.add(k));
  }
  return out;
}

function moveBy(stage: Stage, o: Obj, mv: NonNullable<ObjectLayer['moves']>[number]): void {
  const from = base(stage, o, mv.at);
  const to: Pt = [mv.x ?? from[0], mv.y ?? from[1]];
  const dur = mv.seconds ?? 0.6;
  const change = (what: Change['what'], v: number, over = 0.35): void => {
    o.changes.push({ t: mv.at, what, to: v, over });
  };
  switch (mv.do) {
    case 'on': case 'open': return change('on', 1, mv.do === 'open' ? 0.45 : 0.08);
    case 'off': case 'close': return change('on', 0, mv.do === 'close' ? 0.45 : 0.08);
    case 'slide': o.segs.push({ t: mv.at, kind: 'glide', from, to, dur }); return;
    case 'roll': o.segs.push({ t: mv.at, kind: 'roll', from, to: [mv.x ?? from[0] + 560, to[1]], dur: mv.seconds ?? 1.6 }); change('on', 1, 0.05); return;
    case 'drive': o.segs.push({ t: mv.at, kind: 'drive', from, to: [mv.x ?? from[0] + 1500, to[1]], dur: mv.seconds ?? 2.4 }); change('on', 1, 0.05); return;
    case 'fly': {
      const seg = segAt(o, mv.at);
      if (seg.kind === 'held' && seg.by !== undefined && mv.x === undefined) {
        // Out of somebody's hands and across the room.
        const way = momentOf(stage.actors[seg.by]!.layer, mv.at, stage.seconds).flip;
        const far = clamp(from[0] + way * 620, 90, 990);
        const goal: Pt = [Math.abs(far - from[0]) > 200 ? far : clamp(from[0] - way * 620, 90, 990), floorLine(stage) + 10];
        o.segs.push({ t: mv.at, kind: 'fly', from, to: goal, dur: 0.75, rot: 0, turnTo: way * 450 });
      } else if (mv.x === undefined && mv.y === undefined) {
        // Nobody said where to: up and away.
        o.segs.push({ t: mv.at, kind: 'fly', from, to: [from[0] + (from[0] < 540 ? 420 : -420), from[1] - 1700], dur: mv.seconds ?? 1.3, turnTo: 24 });
      } else o.segs.push({ t: mv.at, kind: 'fly', from, to, dur, turnTo: 0 });
      return;
    }
    case 'fall': o.segs.push({ t: mv.at, kind: 'fall', from, to: [mv.x ?? from[0], mv.y ?? floorLine(stage) + 10], dur: 1, turnTo: o.thing.h > o.thing.w * 1.3 ? 84 : 10 }); return;
    case 'land': case 'arrive': {
      // Not there, and then it is: dropped in from above, or slid in from the nearer side.
      const down = mv.do === 'land';
      const away: Pt = down ? [to[0], Math.min(to[1] - 900, -200)] : [to[0] < 540 ? -420 : 1500, to[1]];
      o.changes.push({ t: -9, what: 'alpha', to: 0, over: 0.01 });
      change('alpha', 1, 0.01);
      o.segs.push({ t: mv.at, kind: down ? 'fall' : 'glide', from: away, to, dur: down ? 1 : mv.seconds ?? 0.7, enters: true, host: mv.x === undefined && mv.y === undefined ? segAt(o, mv.at).host : undefined });
      return;
    }
    case 'grow': return change('size', 1.5, dur);
    case 'shrink': return change('size', 0.55, dur);
    case 'vanish': return change('alpha', 0, 0.2);
    case 'appear': o.changes.push({ t: -9, what: 'alpha', to: 0, over: 0.01 }); return change('alpha', 1, 0.15);
    case 'shake': return change('shake', 1, dur);
    case 'bounce': return change('bounce', 1, dur);
    case 'spin': return change('spin', 1, dur);
  }
}

/** How lit the room is, 0..1, when something in the scene switches its light. */
export function lampsAt(stage: Stage, t: number): number | undefined {
  const lamps = stage.objects.filter((o) => LAMPS.has(kindOf(o.layer)));
  if (!lamps.length || !lamps.some((o) => o.changes.some((c) => c.what === 'on'))) return undefined;
  return Math.max(...lamps.map((o) => markOf(stage, o, t).on));
}

// ---- the camera --------------------------------------------------------------------------

export interface Cam {
  /** The point of the scene in shot, where it sits on the screen, how close, and any roll. */
  c: Pt;
  s: Pt;
  z: number;
  roll: number;
}
interface Framing extends Cam {
  /** Track this actor sideways, or this animal. */
  follow?: number;
  chase?: number;
  /** A thing that drives by itself, and the camera beside it. */
  tail?: number;
  /** Where the middle of the shot is, seen from whoever is tracked. */
  off?: number;
}
interface Zone {
  top: number;
  bottom: number;
}
type Box = [number, number, number, number]; // left top right bottom

const SIZES: Record<string, number> = { full: 1.42, medium: 2.2, close: 3.5, extreme: 5.6 };
export const CAPTION_TOP = 1285;
/** As far back as the camera can go before it sees past the edge of the drawing. */
const FURTHEST = 0.84;

function shotsOf(scene: Scene): Shot[] | undefined {
  const list = [...(scene.shots ?? [])].filter((s) => Number.isFinite(s.at)).sort((a, b) => a.at - b.at);
  if (list.length) return list.map((s, i) => (i === 0 ? { ...s, at: 0 } : s));
  return undefined;
}

/** The part of the screen the words leave to the picture during a shot. */
function zoneOf(scene: Scene, from: number, to: number): Zone {
  const zone = { top: 190, bottom: 1500 };
  for (const l of scene.layers) {
    if (l.kind === 'captions') {
      const c = l as CaptionsLayer;
      const lines = Math.max(1, ...c.chunks.filter((q) => q.end > from && q.at < to).map((q) => (q.words.length > 2 ? 2 : 1)));
      if (c.chunks.some((q) => q.end > from && q.at < to)) {
        if (c.y > 860) zone.bottom = Math.min(zone.bottom, c.y - 24);
        else zone.top = Math.max(zone.top, c.y + (c.size ?? 84) * 1.1 * lines + 24);
      }
      continue;
    }
    if (l.kind === 'character' || l.kind === 'animal' || l.kind === 'object' || l.kind === 'svg' || l.kind === 'media' || l.kind === 'explain' || l.kind === 'neon') continue;
    const at = l.delay ?? 0;
    const until = 'until' in l && l.until !== undefined ? l.until : scene.seconds;
    if (at > to - 0.1 || until < from + 0.1) continue;
    if (l.kind === 'shape') continue;
    const y = l.y;
    const h = l.kind === 'text' ? Math.min(l.max_h ?? 1e9, textHeight(l)) : l.kind === 'sticker' ? 0 : ('h' in l && l.h) || ('max_h' in l && l.max_h) || 420;
    if (!h) continue;
    if (y + h / 2 < 820) zone.top = Math.max(zone.top, y + h + (l.kind === 'text' && l.plate && l.plate !== 'none' ? 64 : 26));
    else zone.bottom = Math.min(zone.bottom, y - 26);
  }
  if (zone.bottom - zone.top < 420) {
    // The words need most of the screen: the picture keeps the lower half and they sit over it.
    zone.top = Math.min(zone.top, 760);
    zone.bottom = Math.max(zone.bottom, zone.top + 520);
  }
  return zone;
}
function textHeight(l: { text?: string; size?: number; w: number; line_height?: number }): number {
  const size = l.size ?? 90;
  const room = Math.max(4, l.w / (size * 0.52));
  const lines = (l.text ?? '').split('\n').reduce((n, part) => n + Math.max(1, Math.ceil(part.length / room)), 0);
  return lines * size * (l.line_height ?? 1.05);
}

const join = (a: Box | undefined, b: Box): Box => (a ? [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])] : b);

/** All of somebody whose body is a thing. */
function bodyBox(stage: Stage, who: number, t: number): Box {
  const { a, f } = bodyAt(stage, who, t);
  const b = aliveBounds(f, a.shape.being!);
  const p = onScreen(a.layer, f, [b[0], b[1]], a.shape.tall);
  const q = onScreen(a.layer, f, [b[2], b[3]], a.shape.tall);
  return [Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.max(p[0], q[0]), Math.max(p[1], q[1])];
}

const lies = (stage: Stage, who: number, t: number): boolean => {
  const { layer } = stage.actors[who]!;
  return momentOf(layer, Math.max(0, t - Math.max(0, layer.delay ?? 0)), stage.seconds).posture === 'lie';
};
/** All of somebody lying on the ground, from their hair to their shoes. */
function flatBox(stage: Stage, who: number, t: number): Box {
  const { a, f } = figureAt(stage, who, t);
  const ends = [[0, 0], [0, 810]].map((p) => onScreen(a.layer, f, p as Pt, a.shape.tall));
  const unit = unitOf(stage, who);
  return [Math.min(ends[0]![0], ends[1]![0]), stage.feet - 270 * unit, Math.max(ends[0]![0], ends[1]![0]), stage.feet + 10];
}
function headBox(stage: Stage, who: number, t: number): Box {
  const a = stage.actors[who]!;
  const [x, y] = faceOf(stage, who, t);
  if (a.shape.being) {
    const r = a.shape.being.face.size * (a.layer.h / 820) * a.shape.tall;
    const all = bodyBox(stage, who, t);
    // The face and a good part of what it is a face on, or nobody can tell who is talking.
    return [Math.max(all[0], x - r * 1.1), Math.max(all[1], y - r * 1.05), Math.min(all[2], x + r * 1.1), Math.min(all[3], y + r * 0.8)];
  }
  const k = (a.layer.h / 820) * a.shape.tall * a.shape.head;
  const hair = a.layer.hair === 'afro' ? 58 : ['bun', 'mohawk', 'quiff'].includes(a.layer.hair ?? '') || (a.layer.accessory ?? 'none') !== 'none' ? 34 : 0;
  const lying = lies(stage, who, t);
  if (lying) return [x - (120 + hair * 0.6) * k, y - 128 * k, x + 128 * k, y + 132 * k];
  return [x - (92 + hair * 0.6) * k, y - (112 + hair) * k, x + (92 + hair * 0.6) * k, y + 92 * k];
}
const spot = (p: Pt) => ({ x: p[0], y: p[1] });
function objBox(stage: Stage, o: Obj, t: number): Box {
  const seg = segAt(o, t);
  // On its way in: what counts is where it lands.
  const m = seg.enters ? { ...markOf(stage, o, t), ...spot(seg.host ? onHost(stage, seg.host, t).p : seg.to) } : markOf(stage, o, t);
  const w = (o.thing.w * m.k) / 2;
  return [m.x - w, m.y - o.thing.h * m.k, m.x + w, m.y];
}
const beastBox = (stage: Stage, i: number, t: number): Box => beastBounds(stage.animals[i]!, Math.max(t, (stage.animals[i]!.layer.comes ?? -9) + 1.3), stage.seconds, armsOf(stage));

/** How far somebody has turned to dust, 0..1. */
export const dustAt = (layer: CharacterLayer, t: number): number => {
  const from = layer.fx?.find((q) => q.do === 'crumble')?.at;
  return from === undefined ? 0 : clamp((t - from) / 0.8, 0, 1);
};

/** Turned to dust, or past the edge of the place: not here yet, or gone. Out in the open nobody runs out of place. */
export function awayAt(stage: Stage, id: string, t: number): boolean {
  const who = stage.actors.findIndex((a) => a.id === id);
  const beast = stage.animals.findIndex((a) => a.id === id);
  if (who < 0 && beast < 0) return false;
  if (who >= 0 && dustAt(stage.actors[who]!.layer, t) >= 1) return true;
  if (stage.roams) return false;
  const x = who >= 0 ? faceOf(stage, who, t)[0] : petAt(stage, beast, t).x;
  return x < -360 || x > 1440;
}

function frameShot(stage: Stage, shot: Shot, end: number, zone: Zone): Framing {
  const on = word(shot.on) || 'lead';
  // Everybody and everything, on the road, is them and all of what they drive.
  const driving = on === 'all' && shot.size === 'medium' && !!stage.roams && stage.actors.some((_, i) => mountOf(stage, i, Math.min(end, shot.at + 0.1)));
  const size = driving ? 'full' : shot.size ?? 'medium';
  const mid0: Framing = { c: [540, 960], s: [540, 960], z: 1, roll: 0 };
  const times: number[] = [];
  const span = Math.max(0.1, end - shot.at);
  for (let i = 0; i <= 6; i++) times.push(shot.at + 0.06 + (span - 0.12) * (i / 6));

  const all_ = on === 'all' || (on === 'both' && stage.actors.length < 2);
  // "leo+robot": him and what he is hitting.
  const [first, along] = on.split('+') as [string, string | undefined];
  const named = on === 'both' || all_ || on === 'place' ? {} : on === 'lead' && !stage.actors.length && stage.animals.length ? { animal: 0 } : find(stage, first);
  const beasts = all_ ? stage.animals.map((_, i) => i) : named.animal !== undefined ? [named.animal] : [];
  const people = on === 'both' || all_ ? stage.actors.map((_, i) => i) : named.who !== undefined && named.who >= 0 ? [named.who] : [];
  const mainObj = named.obj ?? (along ? find(stage, along).obj : undefined);
  const stirring = all_ ? stage.objects.filter((o) => (o.layer.moves ?? []).some((m) => ['fall', 'fly', 'drive', 'slide', 'roll', 'appear', 'grow', 'bounce', 'shake', 'spin', 'open', 'shrink', 'land', 'arrive'].includes(m.do) && m.at < end && m.at + (m.seconds ?? 1.5) > shot.at) || o.segs.some((s) => s.steady) || o.segs.some((s) => s.kind === 'fall' && s.t < end && s.t + 0.6 > shot.at && s.to[1] - s.from[1] > 170)) : [];

  // Close on a thing: it fills the picture, whoever is holding it.
  // The car in the shot is on the move: beside it all the way, with whoever is at the wheel.
  const moving = stage.roams && mainObj && !along ? times.map((t) => segAt(mainObj, t)).find((s) => s.kind === 'ridden' || s.steady) : undefined;
  if (moving?.kind === 'ridden') return alongside(stage, [moving.by!], [], [mainObj!], times, size, zone);
  const alone = stage.roams && !stage.actors.length && !stage.animals.length ? (moving ? mainObj : stage.objects.find((o) => o.segs.some((s) => s.steady))) : undefined;
  if (alone && (moving || !mainObj)) return alongside(stage, [], [], [alone, ...stage.objects.filter((o) => o !== alone && all_ && o.segs.some((s) => s.steady))], times, size, zone);
  if (mainObj && !along && size !== 'wide' && size !== 'full') {
    let box: Box | undefined;
    for (const t of times) box = join(box, objBox(stage, mainObj, t));
    if (!box) return mid0;
    const room = zone.bottom - zone.top;
    const fill = size === 'medium' ? 0.42 : size === 'close' ? 0.66 : 0.86;
    const z = clamp(Math.min((940 * fill) / (box[2] - box[0]), (room * fill) / (box[3] - box[1])), 1, 6);
    return within({ c: [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2], s: [540, (zone.top + zone.bottom) / 2], z, roll: 0 }, stage);
  }
  if (stage.roams && !mainObj && !(people.length + beasts.length === 1 && ['close', 'extreme', people.length ? 'medium' : ''].includes(size))) {
    const nobody = !people.length && !beasts.length;
    return alongside(stage, nobody && stage.actors.length ? [0] : people, nobody && !stage.actors.length ? [0] : beasts, stage.objects.filter((o) => stirring.includes(o) || o.segs.some((s) => s.steady)), times, size, zone);
  }
  // An animal: its face, or all of it, and the camera runs along when it runs.
  if (named.animal !== undefined && size !== 'wide') {
    const i = named.animal;
    const stirs = times.some((t) => ['eat', 'jump', 'pounce', 'take'].includes(petAt(stage, i, t).act.action)) || Math.max(...times.map((t) => petAt(stage, i, t).x)) - Math.min(...times.map((t) => petAt(stage, i, t).x)) > 90 * stage.scale;
    // Getting up for the sausage, all of it is worth seeing: its face alone was half out of the picture.
    const tight = (size === 'close' || size === 'extreme') && !stirs;
    let box: Box | undefined;
    let lo = Infinity;
    let hi = -Infinity;
    for (const t of times) {
      const h = beastHead(stage.animals[i]!, t, stage.seconds, armsOf(stage));
      // A crab is mostly face: claws and all, or it is a red wall with eyes.
      const b: Box = tight && stage.animals[i]!.c.family !== 'crab' ? [h.p[0] - h.r * 1.2, h.p[1] - h.r * 1.5, h.p[0] + h.r * 1.2, h.p[1] + h.r * 1.2] : beastBox(stage, i, t);
      const x = petAt(stage, i, t).x;
      lo = Math.min(lo, x);
      hi = Math.max(hi, x);
      box = join(box, b);
      if (!tight) {
        const act = petAt(stage, i, t).act;
        const o = act.target ? find(stage, act.target).obj : undefined;
        if (o && o.thing.w * o.k < 560 && markOf(stage, o, t).alpha > 0.5) box = join(box, objBox(stage, o, t));
      }
    }
    const runs = hi - lo > 260 * stage.scale;
    if (box && runs) {
      const b = beastBox(stage, i, times[3]!);
      const x = petAt(stage, i, times[3]!).x;
      box = tight ? [x - 200, box[1], x + 200, box[3]] : [b[0], box[1], b[2], box[3]];
    }
    if (box) {
      const room = zone.bottom - zone.top;
      const fill = size === 'extreme' ? 0.86 : size === 'close' ? 0.6 : size === 'medium' ? 0.72 : 0.5;
      const z = clamp(Math.min((940 * Math.min(1, fill + 0.16)) / (box[2] - box[0]), (room * fill) / (box[3] - box[1])), 1, tight ? 5.2 : 3.4);
      const cy = (box[1] + box[3]) / 2;
      return within({ c: [(box[0] + box[2]) / 2, cy], s: [540, lerp(zone.top, zone.bottom, tight ? 0.5 : 0.56)], z, roll: 0, chase: runs ? i : undefined }, stage);
    }
  }
  if (size === 'wide' || (!people.length && !beasts.length && !mainObj && !stage.actors.length)) {
    // The whole place; slide it down if the words would sit on someone's face.
    let head = Infinity;
    stage.actors.forEach((_, i) => times.forEach((t) => (head = Math.min(head, headBox(stage, i, t)[1]))));
    const shift = Number.isFinite(head) ? clamp(zone.top - head, 0, 250) : 0;
    return within({ c: [540, 1040], s: [540, 960 + shift], z: 1.1, roll: 0 }, stage);
  }
  // Whoever has somebody tiny on them is never filmed without them, nor the tiny one without what they are on.
  const asked = people.length || beasts.length || mainObj ? people : [0];
  const pairs = asked.flatMap((i) => [bearerOf(stage, i), ...aboardOf(stage, i)]).filter((i) => i >= 0 && !asked.includes(i));
  const who = [...asked, ...new Set(pairs)];
  const paired = pairs.length > 0 || asked.some((i) => stage.actors[i]?.layer.aboard);
  // A person of another size is filmed from nearer by, or from further off.
  const tallest = Math.max(...who.map((i) => stage.actors[i]?.layer.h ?? 820));
  const k = stage.scale * (who.length && Math.abs(tallest - 820) >= 160 ? clamp(tallest / 820, 0.3, 1.6) : 1);
  const room0 = zone.bottom - zone.top;
  let faces: Box | undefined;
  let all: Box | undefined;
  let feet = 0;
  let lo = Infinity;
  let hi = -Infinity;
  const absent = (i: number, t: number) => awayAt(stage, stage.actors[i]!.id, t);
  // Whoever is still outside, or has left, takes no room in the picture.
  const staying = who.filter((i) => times.filter((t) => !absent(i, t)).length > times.length * 0.4);
  for (const t of times) {
    for (const i of who) {
      const a = stage.actors[i]!;
      if (staying.length && (!staying.includes(i) || absent(i, t))) continue;
      const h = headBox(stage, i, t);
      faces = join(faces, h);
      all = join(all, h);
      if (!a.layer.aboard) feet = Math.max(feet, a.layer.y + (a.layer.h * 806) / 820);
      else {
        // All of them: they are the size of a face.
        const m = momentOf(a.layer, Math.max(0, t - Math.max(0, a.layer.delay ?? 0)), stage.seconds);
        all = join(all, [h[0], h[1], h[2], a.layer.y + (a.layer.h * 806) / 820 - m.up]);
      }
      if (i === who[0]) {
        lo = Math.min(lo, (h[0] + h[2]) / 2);
        hi = Math.max(hi, (h[0] + h[2]) / 2);
      }
      // What their hands are busy with belongs in the picture.
      if (a.shape.being && size !== 'close' && size !== 'extreme') {
        const b = bodyBox(stage, i, t);
        // Something the size of a door is shown from the top down to just under its face.
        all = join(all, size === 'full' || b[3] - b[1] < 560 * k ? b : [b[0], b[1], b[2], h[3] + 60 * k]);
        for (const o of stage.objects) if (segAt(o, t).host?.who === i && markOf(stage, o, t).alpha > 0.5) all = join(all, objBox(stage, o, t));
      }
      if (a.layer.perch?.ground && size !== 'close' && size !== 'extreme' && lies(stage, i, t)) all = join(all, flatBox(stage, i, t));
      if (size !== 'close' && size !== 'extreme') {
        const m = momentOf(a.layer, Math.max(0, t - Math.max(0, a.layer.delay ?? 0)), stage.seconds);
        const r = stage.reaches.get(reachKey(i, m.cur));
        const has = held(stage, i, t);
        if (has && has.thing.w * has.k < 520) all = join(all, objBox(stage, has, t));
        const site = siteOf(stage, i, m.cur, t);
        if (site) all = join(all, [site[0] - 50 * k, site[1] - 40 * k, site[0] + 50 * k, site[1] + 60 * k]);
        const ride = size === 'full' ? mountOf(stage, i, t) : undefined;
        if (ride) all = join(all, objBox(stage, ride, t));
        // Hands up and talking are half of the acting.
        if (!m.walking && !paceOf(a.layer, m.cur.action)) for (const p of palmsAt(stage, i, t)) if (p[1] < a.layer.y + (a.layer.h * 455) / 820) all = join(all, [p[0] - 34 * k, p[1] - 34 * k, p[0] + 34 * k, p[1] + 34 * k]);
        if (r && r.mode !== 'look' && t < r.done + 0.4) {
          const o = stage.objects.find((q) => q.id === find(stage, m.cur.target, i).obj?.id);
          all = join(all, o && o.thing.w * o.k < 520 && o.thing.h * o.k < 620 ? objBox(stage, o, t) : [r.to[0] - 40, r.to[1] - 40, r.to[0] + 40, r.to[1] + 40]);
        }
      }
    }
    for (const i of beasts) {
      const b = beastBox(stage, i, t);
      if (b[2] < -40 || b[0] > 1120 || b[3] < 200) continue; // off and away
      all = join(all, b);
      feet = Math.max(feet, b[3]);
    }
    for (const o of stirring) {
      const b = objBox(stage, o, t);
      if (b[0] > 0 && b[2] < 1080 && b[1] > 60 && markOf(stage, o, t).alpha > 0.5) all = join(all, b);
    }
    if (mainObj) {
      all = join(all, objBox(stage, mainObj, t));
      feet = Math.max(feet, objBox(stage, mainObj, t)[3]);
    }
  }
  if (!all) return mid0;
  if (size === 'medium' || size === 'full') {
    // What the scene is about to do something with: in the picture too, if it fits.
    const box = all as Box;
    const roomy = (b: Box) => 960 / (b[2] - b[0]) >= ((SIZES[size] ?? 2.2) / k) * 0.62 && (size === 'full' || (room0 * 0.96) / (b[3] - b[1]) >= ((SIZES[size] ?? 2.2) / k) * 0.62);
    const about = who.flatMap((i) => sorted(stage.actors[i]?.layer ?? { actions: [] } as never).map((a) => ({ at: a.at, obj: find(stage, a.target, i).obj })))
      .filter((q): q is { at: number; obj: Obj } => !!q.obj && q.at >= shot.at - 1.5 && q.at <= end + 0.6)
      .sort((p, q) => Math.abs(p.at - shot.at) - Math.abs(q.at - shot.at));
    for (const q of about) {
      const m = markOf(stage, q.obj, times[3]!);
      if (m.alpha < 0.1 || m.by !== undefined) continue;
      const more = join(box, objBox(stage, q.obj, times[3]!));
      if (roomy(more)) { all = more; break; }
    }
  }
  // Sitting up moves a head just as far as walking does, and nobody has gone anywhere.
  const walks = !paired && who.length === 1 && hi - lo > (size === 'close' || size === 'extreme' ? 100 : 190) * k && !times.some((t) => stage.actors[who[0]!] && lies(stage, who[0]!, t));
  if (walks && faces) {
    // Someone on the move: the camera goes with them instead of backing away.
    const wideFace = faces[2] - faces[0] - (hi - lo);
    const cx = (hi + lo) / 2;
    all = [cx - wideFace / 2, faces[1], cx + wideFace / 2, faces[3]];
  }
  // A rat and a gull by themselves are filmed as rats and gulls are, not as small people in a big place.
  const small = beasts.length > 0 && !staying.length;
  const want = (small ? { full: 2.3, medium: 3.2 }[size as 'full'] ?? SIZES[size] ?? 2.2 : SIZES[size] ?? SIZES.medium!) / k;
  const room = zone.bottom - zone.top;
  // People and animals together: heads high and low, so the words go between or below them.
  // Up on a wall or a table there are no feet to stand at the bottom of the picture.
  const there = staying.length ? staying : who;
  const aloft = there.length > 0 && there.every((i) => stage.actors[i]!.shape.being && (bodyBox(stage, i, shot.at + 0.1)[3] < 1440 - 60 * k)); // clear of the floor
  // Something short (a sock on the floor) fits above the words, feet and all.
  const short = there.length > 0 && there.every((i) => stage.actors[i]!.shape.being) && (Math.max(feet, all[3]) - all[1]) * want * 0.9 < room;
  if (short && size === 'full') all = [all[0], all[1], all[2], Math.max(feet, all[3])];
  if ((size === 'full' || (beasts.length > 0 && who.length > 0)) && !aloft && !short) {
    const top = all[1] - 14 * k;
    const low = Math.max(feet || all[3], all[3]);
    const z = clamp(Math.min(want, (1720 - zone.top) / (low - top), 960 / (all[2] - all[0])), FURTHEST, 3);
    const cx = (all[0] + all[2]) / 2;
    return within({ c: [cx, top], s: [540, Math.max(zone.top, 1700 - (low - top) * z)], z, roll: 0, follow: walks ? who[0] : undefined }, stage);
  }
  const z = clamp(Math.min(want, (room * 0.96) / (all[3] - all[1]), 950 / (all[2] - all[0])), 1, 6.5);
  const cx = (all[0] + all[2]) / 2;
  const high = (all[3] - all[1]) * z;
  // Faces sit a little above the middle of what the words leave free.
  const slack = room - high;
  const sTop = zone.top + slack * (size === 'medium' ? 0.42 : 0.5);
  return within({ c: [cx, all[1]], s: [540, sTop], z, roll: 0, follow: walks ? who[0] : undefined }, stage);
}

/** Everyone in the shot is running: the camera runs beside them, and whoever is behind stays in it. */
function alongside(stage: Stage, who: number[], beasts: number[], things: Obj[], times: number[], size: string, zone: Zone): Framing {
  const lead = (t: number) => (who.length ? faceOf(stage, who[0]!, t)[0] : beasts.length ? petAt(stage, beasts[0]!, t).x : markOf(stage, things[0]!, t).x);
  const k = stage.scale;
  let all: Box | undefined;
  let heads: Box | undefined;
  for (const t of times) {
    const x = lead(t);
    const past = (b: Box): Box => [b[0] - x, b[1], b[2] - x, b[3]];
    for (const i of who) {
      const a = stage.actors[i]!;
      const h = past(headBox(stage, i, t));
      const mid = (h[0] + h[2]) / 2;
      heads = join(heads, h);
      all = join(all, [mid - 170 * k, h[1], mid + 150 * k, size !== 'medium' ? a.layer.y + (a.layer.h * 806) / 820 : h[3] + 150 * k]);
    }
    // All of what they are riding, unless the shot is about their face.
    if (size === 'wide' || size === 'full') for (const o of who.flatMap((i) => mountOf(stage, i, t) ?? [])) all = join(all, past(objBox(stage, o, t)));
    for (const i of beasts) all = join(all, past(beastBox(stage, i, t)));
    for (const o of things) {
      const b = past(objBox(stage, o, t));
      if (markOf(stage, o, t).alpha > 0.5 && b[0] > -900 && b[2] < 900) all = join(all, b);
    }
  }
  const box = all as Box;
  const z = clamp(Math.min((size === 'wide' ? 1.1 : SIZES[size] ?? 2.2) / k, (1720 - zone.top) / (box[3] - box[1]), 985 / (box[2] - box[0])), FURTHEST, 3);
  const off = (box[0] + box[2]) / 2;
  const at = times[3]!;
  return within({ c: [lead(at) + off, box[1] - 14 * k], s: [540, Math.max(zone.top, 1700 - (box[3] - box[1]) * z)], z, roll: 0, off, ...(who.length ? { follow: who[0] } : beasts.length ? { chase: beasts[0] } : { tail: stage.objects.indexOf(things[0]!) }) }, stage);
}

/**
 * The words stay where they are, so the picture makes room: if a face would sit under them or
 * be sliced by the edge of the screen, slide or widen the shot by as little as it takes.
 */
function clearOf(stage: Stage, shot: Shot, end: number, zone: Zone, f: Framing): Framing {
  if (shot.size === 'extreme') return f;
  const on = word(shot.on);
  const heads: Array<{ box: Box; mine: boolean }> = [];
  const t = (shot.at + end) / 2;
  const every = !on || ['both', 'all', 'lead'].includes(on);
  const down = stage.actors.some((a, i) => (every || a.id === on) && !awayAt(stage, a.id, t) && lies(stage, i, t));
  stage.actors.forEach((a, i) => awayAt(stage, a.id, t) || heads.push({ box: headBox(stage, i, t), mine: every || a.id === on }));
  stage.animals.forEach((a, i) => {
    const h = beastHead(a, t, stage.seconds, armsOf(stage));
    heads.push({ box: [h.p[0] - h.r, h.p[1] - h.r * 1.5, h.p[0] + h.r, h.p[1] + h.r], mine: on === a.id || on === 'all' });
  });
  const bands: Array<[number, number]> = [];
  if (zone.top > 200) bands.push([Math.min(250, zone.top - 60), zone.top - 22]);
  if (zone.bottom < 1490) bands.push([zone.bottom + 16, zone.bottom + 170]);
  const wrong = (g: Framing): number => {
    let sum = 0;
    for (const { box: b, mine } of heads) {
      const [l, tp, r, bt] = [(b[0] - g.c[0]) * g.z + g.s[0], (b[1] - g.c[1]) * g.z + g.s[1], (b[2] - g.c[0]) * g.z + g.s[0], (b[3] - g.c[1]) * g.z + g.s[1]];
      const h = bt - tp;
      const seen = (Math.max(0, Math.min(1080, r) - Math.max(0, l)) / (r - l)) * (Math.max(0, Math.min(1920, bt) - Math.max(0, tp)) / h);
      if (!mine) {
        // Somebody else is in the shot or out of it: an arm at the edge is a mistake.
        const [x0, x1] = [(l + r) / 2 - (r - l) * 0.85, (l + r) / 2 + (r - l) * 0.85];
        const slice = Math.max(0, Math.min(1080, x1) - Math.max(0, x0)) / (x1 - x0);
        if (slice > 0.02 && slice < 0.4) sum += 0.5;
      }
      if (seen < 0.06) {
        sum += mine ? 3 : 0;
        continue;
      }
      for (const [from, to] of bands) sum += (mine ? 3 : 2) * seen * clamp((Math.min(bt, to) - Math.max(tp, from)) / h, 0, 1);
      sum += (1 - seen) * (mine ? 3 : 1.1);
    }
    // Nothing but floor from halfway down is a picture of the floor, unless that is where they are lying.
    const floor = down ? 1500 : (1580 - g.c[1]) * g.z + g.s[1];
    return sum + Math.max(0, 1500 - floor) / 450;
  };
  const was = wrong(f);
  if (was < 0.22) return f;
  let best = { f, cost: was };
  for (const zoom of [1, 0.88, 0.76, 0.64, 1.2, 1.4]) {
    const z = Math.max(Math.min(1, f.z), f.z * zoom);
    for (let dy = -520; dy <= 420; dy += 47) {
      for (const dx of f.follow !== undefined || f.chase !== undefined || f.tail !== undefined ? [0] : [0, -120, 120, -240, 240, -360, 360]) {
        const g = within({ ...f, z, c: [f.c[0] + dx / z, f.c[1]], s: [f.s[0], f.s[1] + dy] }, stage);
        const cost = wrong(g) + Math.abs(dy) / 1300 + Math.abs(dx) / 1100 + (zoom > 1 ? Math.log(z / f.z) * 0.35 : Math.log(f.z / z) * 0.9);
        if (cost < best.cost - 0.02) best = { f: g, cost };
      }
    }
  }
  return best.f;
}

/** Places without walls that can go on for ever: seen again in the mirror, nobody can tell. */
const OPEN = new Set(['park', 'field', 'forest', 'beach', 'snow', 'mountain', 'garden', 'camp', 'desert', 'underwater', 'space', 'street', 'farm', 'road', 'outdoors']);
/** The same of a place the script described, a country road or the open sea, if it is out of doors. */
const goesOn = ({ background: bg }: Scene): boolean => OPEN.has(bg.world ?? '') || bg.made?.indoor === false;

const PARTS = /\b(?:bumper|door|bonnet|hood|boot|wing|mirror|exhaust|roof|number-plate|licence-plate)\b/;
const OPEN_TOPS = new Set(['convertible', 'bare-car']);
interface Race {
  at: number;
  until: number;
  x: number;
  dir: number;
  pace: number;
  /** Half the width of whoever is in front. */
  half: number;
  /** Things that drive by themselves, whoever the camera goes with first. */
  convoy?: string[];
}

/** What falls off or flies up while they drive was on the car until then, and is left behind on the road. */
function shed(made: Map<Prop, Obj>, race: Race): void {
  const [car, on] = [...made].find(([p]) => p.ridden && OPEN_TOPS.has(nameOf(p.layer.thing) ?? '')) ?? [];
  if (!car || !on) return;
  for (const [p, o] of made) {
    // A door off the car is no bigger than the door it had.
    if (p !== car && !p.hand && p.being === undefined && PARTS.test(p.id)) p.k = o.k = Math.min(p.k, (car.thing.w * car.k * 0.42) / Math.max(p.thing.w, p.thing.h));
    const mv = p.on || p.hand || p.being !== undefined || p === car ? undefined : (p.layer.moves ?? []).find((q) => q.do === 'fall' || q.do === 'fly');
    if (!mv) continue;
    const front = mv.do === 'fly' || /^(?:front-|loose-)?bumper/.test(p.id) || (p.layer.x - car.layer.x) * race.dir > 0 ? 1 : -1;
    // On it long enough to see where it came from.
    mv.at = Math.max(mv.at, race.at + 0.85);
    p.k = o.k = Math.min(p.k, (car.thing.w * car.k * 0.42) / p.thing.w);
    o.segs[0]!.host = { on, dx: race.dir * front * car.thing.w * car.k * (mv.do === 'fly' ? 0.3 : 0.44), dy: -car.thing.h * car.k * (mv.do === 'fly' ? 0.7 : 0.2) };
  }
}

/** What comes along in an open car is piled up behind the driver, not in their lap. */
function load(props: Prop[]): void {
  for (const car of props) {
    if (!car.ridden || !OPEN_TOPS.has(nameOf(car.layer.thing) ?? '')) continue;
    const way = car.layer.flip ? -1 : 1;
    let top = car.layer.y - 168 * car.k;
    for (const p of props) {
      if (p.on !== car || p.hand || p.being !== undefined) continue;
      p.k = Math.min(p.k, (215 * car.k) / Math.max(p.thing.w, p.thing.h * 0.8));
      p.layer.x = car.layer.x - way * 262 * car.k;
      p.layer.y = top;
      top -= p.thing.h * p.k;
    }
  }
}

/** Whoever is left to run with nowhere to get to keeps running, and the world goes by. */
function roam(cast: CharacterLayer[], animals: Animal[], seconds: number): Race | undefined {
  type Run = { act: { at: number; action: string; to?: number; target?: string; still?: boolean }; from: number; dir: number; pace: number; until: number };
  const runs: Array<Run | undefined> = [];
  const pick = (acts: Run['act'][], pace: (action: string) => number | undefined, at: (t: number) => { x: number; dir: number }) => {
    const aboard = acts.findIndex((a) => a.action === 'ride' && !a.still && pace('ride') !== undefined);
    const i = aboard >= 0 ? aboard : acts.findIndex((a) => pace(a.action) !== undefined && !a.still && a.action !== 'fly');
    const act = acts[i];
    if (!act || (act.target && act.action !== 'ride')) return runs.push(undefined);
    // Waving from the car doesn't stop it: only getting out does.
    const until = (act.action === 'ride' ? acts.slice(i + 1).find((a) => a.action === 'ride' || getsOff(a.action)) : acts[i + 1])?.at ?? seconds;
    const speed = pace(act.action)!;
    const { x, dir } = at(act.at);
    const way = act.to === undefined ? dir : Math.sign(act.to - x) || dir;
    const long = until - act.at;
    // A mark they reach in good time is a mark; one they pass in a blink is a direction.
    const fast = ['run', 'chase', 'ride'].includes(act.action);
    if (long < 1.1 || (act.to !== undefined && (!fast || Math.abs(act.to - x) / speed > long * 0.62))) return runs.push(undefined);
    return runs.push({ act, from: x, dir: way, pace: speed, until });
  };
  cast.forEach((l) => pick(sorted(l), (a) => { const pace = paceOf(l, a); return pace === undefined ? undefined : pace * (l.h / 820); }, (t) => ({ x: l.x + l.w / 2 + momentOf(l, t, seconds).moved, dir: momentOf(l, t, seconds).flip })));
  animals.forEach((a) => pick(a.acts, (q) => (BEAST_PACE[q] === undefined ? undefined : BEAST_PACE[q]! * (a.c.family === 'four' ? a.c.leg : a.c.family === 'bird' ? a.c.leg + 14 : 60) * a.k), () => ({ x: a.home[0], dir: a.flip })));
  // One left standing would be out of the picture in a second.
  if (!runs.length || runs.some((r) => !r)) return undefined;
  const lead = runs[0]!;
  for (const r of runs as Run[]) r.act.to = r.from + lead.dir * (r === lead ? r.pace : Math.min(r.pace, lead.pace * 1.04)) * (r.until - r.act.at);
  const front = (runs as Run[]).reduce((a, b) => (b.from * lead.dir > a.from * lead.dir ? b : a));
  const n = (runs as Run[]).indexOf(front);
  const beast = animals[n - cast.length];
  return { at: lead.act.at, until: lead.until, x: front.from, dir: lead.dir, pace: lead.pace, half: beast ? (extentOf(beast.c).w * beast.k) / 2 : 90 * ((cast[n]?.h ?? 820) / 820) };
}

/** Nobody about, only things that drive: the camera goes along with the first, and the rest fall behind or go the other way. */
function convoy(props: Prop[], others: number, seconds: number): Race | undefined {
  if (others) return undefined;
  const going = props.flatMap((p) => {
    const mv = (p.layer.moves ?? []).find((q) => q.do === 'drive');
    return mv && !p.hand ? [{ p, mv }] : [];
  }).sort((a, b) => a.mv.at - b.mv.at);
  const lead = going[0];
  if (!lead) return undefined;
  const from = lead.p.layer.x;
  const dir = Math.sign((lead.mv.x ?? from + (lead.p.layer.flip ? -1 : 1)) - from) || 1;
  const pace = MOUNTS.car!.pace!;
  const long = seconds - lead.mv.at;
  // Pulling up at a mark in the picture is not a journey.
  const mark = lead.mv.x !== undefined && lead.mv.x > 0 && lead.mv.x < 1080;
  if (long < 1.1 || (mark && Math.abs(lead.mv.x! - from) / pace < long * 0.62)) return undefined;
  return { at: lead.mv.at, until: seconds, x: from, dir, pace, half: 0, convoy: going.map(({ p }) => p.id) };
}

/** Never show past the edge of the drawing. */
function within(f: Framing, stage: Stage): Framing {
  const halfL = (f.s[0]) / f.z;
  const halfR = (1080 - f.s[0]) / f.z;
  // Out in the open a runner takes the place along with them: it repeats for as long as they run.
  const x = stage.roams ? f.c[0] : clamp(f.c[0], -300 + halfL, 1380 - halfR);
  const up_ = f.s[1] / f.z;
  const down_ = (1920 - f.s[1]) / f.z;
  const y = clamp(f.c[1], -240 + up_, 2150 - down_);
  return { ...f, c: [x, y] };
}

const easeIO = (x: number) => {
  const t = clamp(x, 0, 1);
  return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
};

function during(stage: Stage, i: number, t: number): Cam {
  const shot = stage.shots[i]!;
  const f = stage.frames[i]!;
  const end = stage.shots[i + 1]?.at ?? stage.seconds;
  const u = Math.max(0, t - shot.at);
  const p = clamp(u / Math.max(0.2, end - shot.at), 0, 1);
  const cam: Cam = { c: [...f.c], s: [...f.s], z: f.z, roll: 0 };
  if (f.follow !== undefined) {
    const at = faceOf(stage, f.follow, f.off === undefined ? Math.max(shot.at, t - 0.12) : t)[0] + (f.off ?? 0);
    cam.c[0] = within({ ...f, c: [at, f.c[1]] }, stage).c[0];
  }
  if (f.chase !== undefined) {
    const at = petAt(stage, f.chase, stage.roams ? t : Math.max(shot.at, t - 0.1)).x + (f.off ?? 0);
    cam.c[0] = within({ ...f, c: [at, f.c[1]] }, stage).c[0];
  }
  if (f.tail !== undefined) cam.c[0] = within({ ...f, c: [markOf(stage, stage.objects[f.tail]!, t).x + (f.off ?? 0), f.c[1]] }, stage).c[0];
  switch (shot.move ?? 'drift') {
    case 'push': cam.z *= 1 + 0.09 * p; break;
    case 'pull': cam.z *= 1.09 - 0.09 * p; break;
    case 'drift': cam.z *= 1 + 0.025 * p; cam.c[0] += (16 / f.z) * (p - 0.5) * (i % 2 ? -1 : 1) * 2; break;
    case 'pan': cam.c[0] += (150 / f.z) * (easeIO(p) - 0.5); break;
    case 'rise': cam.c[1] += (150 / f.z) * (1 - easeIO(p * 1.3)); break;
    case 'sink': case 'washbasin': cam.c[1] -= (150 / f.z) * (1 - easeIO(p * 1.3)); break;
    case 'handheld':
      cam.c[0] += (Math.sin(t * 1.7) * 7 + Math.sin(t * 4.3) * 3) / f.z;
      cam.c[1] += (Math.cos(t * 1.3) * 6 + Math.sin(t * 5.1) * 2) / f.z;
      cam.roll = Math.sin(t * 0.9) * 0.5;
      break;
    case 'shake': {
      const q = Math.max(0, 1 - u / 0.5);
      cam.c[0] += (Math.sin(t * 71) * 20 * q) / f.z;
      cam.c[1] += (Math.cos(t * 83) * 16 * q) / f.z;
      break;
    }
    case 'tilt': cam.roll = -3.5 + 2 * p; cam.z *= 1.06; break;
  }
  return cam;
}

export function cameraAt(stage: Stage, t: number): Cam {
  let i = 0;
  stage.shots.forEach((s, n) => {
    if (s.at <= t + 1e-6) i = n;
  });
  const now = during(stage, i, t);
  if (i === 0) return now;
  const u = t - stage.shots[i]!.at;
  const enter = stage.shots[i]!.enter ?? 'cut';
  if (enter === 'whip') {
    const q = 1 - (1 - clamp(u / 0.24, 0, 1)) ** 3;
    now.c[0] -= ((1 - q) * 620) / now.z;
    return now;
  }
  if (enter === 'cut') {
    now.z *= 1 + 0.035 * (1 - clamp(u / 0.13, 0, 1)) ** 2; // the frame lands, it doesn't just appear
    return now;
  }
  const long = enter === 'snap' ? 0.17 : 0.6;
  if (u >= long) return now;
  const was = during(stage, i - 1, stage.shots[i]!.at);
  const q = enter === 'snap' ? 1 - (1 - u / long) ** 3 : easeIO(u / long);
  // Zoom evenly by ratio, and keep the same point under the lens on the way.
  const z = was.z * (now.z / was.z) ** q;
  const w = Math.abs(now.z - was.z) < 1e-3 ? q : (1 / was.z - 1 / z) / (1 / was.z - 1 / now.z);
  return { c: mid(was.c, now.c, clamp(w, 0, 1)), s: mid(was.s, now.s, clamp(w, 0, 1)), z, roll: lerp(was.roll, now.roll, q) };
}

/** How one plane of the place moves under the camera: `depth` 1 is where people stand. */
export function planeAt(cam: Cam, depth: number): { x: number; y: number; z: number } {
  // Walls and furniture are close behind people; only the outdoors is really far away.
  const d = depth < 1 && depth > 0.78 ? 1 - (1 - depth) * 0.55 : depth;
  const z = cam.z ** d;
  const sx = 540 + (cam.s[0] - 540) * d;
  const sy = 960 + (cam.s[1] - 960) * d;
  const cx = 540 + (cam.c[0] - 540) * d;
  const cy = 960 + (cam.c[1] - 960) * d;
  return { x: sx - cx * z, y: sy - cy * z, z };
}

export { tip as tipOf };
export type { Obj as StageObject };
