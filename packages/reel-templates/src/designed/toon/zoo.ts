/**
 * What the animals in a scene get up to: they walk to things, jump onto them, knock them off,
 * sit in boxes, get picked up and stroked. The stage manager (director.ts) plays their moves in
 * order with everyone else's and asks where they are.
 */
import type { AnimalLayer } from '../schema';
import { BEAST_PACE, beastPose, creatureFor, extentOf, mixBeast, type BeastAct, type BeastPose, type Creature } from './creatures';
import { headOf } from './Beast';
import { clamp, lerp, smooth, type Pt } from './rig';

interface Step {
  t: number;
  dur: number;
  kind: 'go' | 'leap' | 'fly' | 'held';
  from: Pt;
  to: Pt;
  /** Which way it faces from here on. */
  flip: number;
  by?: number;
  /** How far up a leap goes. */
  high?: number;
}
export interface Animal {
  layer: AnimalLayer;
  index: number;
  id: string;
  c: Creature;
  /** px per unit */
  k: number;
  acts: BeastAct[];
  home: Pt;
  flip: number;
  steps: Step[];
  /** In something (a box): drawn behind its front. */
  inside?: string;
  /** On something that moves (a living shelf): where that spot is now, until it goes anywhere itself. */
  rides?: (t: number) => Pt;
}

const word = (s: string | undefined) => (s ?? '').trim().toLowerCase().replace(/[\s_]+/g, '-');

export function enrol(layer: AnimalLayer, index: number, scale: number, feet: number): Animal {
  const c = creatureFor(layer.species);
  const w = layer.w ?? 380;
  const floats = 'floats' in c && !!c.floats;
  const base = layer.y + w * 0.8;
  const acts = [...(layer.actions ?? [])].filter((a) => Number.isFinite(a.at)).sort((a, b) => a.at - b.at).map((a) => ({ ...a }));
  if (!acts.length || acts[0]!.at > 0.05) acts.unshift({ at: 0, action: 'idle' });
  // Swimmers and fliers hang where they were put; the rest stand on the floor.
  const y = floats ? (Math.abs(base - feet) < 120 || !(base > 0) ? feet - 480 * scale : base) : feet + 10;
  return { layer, index, id: word(layer.id) || word(layer.species) || 'animal', c, k: (scale * w) / 380, acts, home: [layer.x + w / 2, y], flip: layer.facing === 'left' ? -1 : 1, steps: [] };
}

function stepAt(a: Animal, t: number): Step | undefined {
  let out: Step | undefined;
  for (const s of a.steps) if (s.t <= t + 1e-6) out = s;
  return out;
}

/** It lets itself down on a thread. */
export const spins = (a: Animal): boolean => /spider/.test(word(a.layer.species));

export interface BeastMark {
  /** Still this far above where it is going to be. */
  hang: number;
  x: number;
  y: number;
  flip: number;
  f: BeastPose;
  gone: number;
  /** px off whatever it stands on, for its shadow */
  up: number;
  by?: number;
  act: BeastAct;
  u: number;
}

/** Where someone's arms are, for an animal being held. */
export type Arms = (who: number, t: number) => { p: Pt; flip: number };

export function beastAt(a: Animal, t: number, seconds: number, arms?: Arms): BeastMark {
  let i = 0;
  a.acts.forEach((q, n) => {
    if (q.at <= t + 1e-6) i = n;
  });
  const act = a.acts[i]!;
  const u = Math.max(0, t - act.at);
  const dur = (a.acts[i + 1]?.at ?? seconds) - act.at;
  const mood = a.layer.expression;
  const step = stepAt(a, t);
  const moving = step !== undefined && step.kind !== 'held' && t < step.t + step.dur;
  const pose = (n: number, v: number, d: number): BeastPose => {
    const q = a.acts[n]!;
    // Got there: whatever it was doing with its legs, it is standing now.
    if (BEAST_PACE[q.action] !== undefined && !moving && q.action !== 'fly' && n === i) return beastPose(a.c, [{ ...q, action: 'idle' }], 0, v, d, mood);
    return beastPose(a.c, a.acts, n, v, d, mood);
  };
  let f = pose(i, u + (i === 0 ? 0.4 : 0), dur);
  if (i > 0 && u < 0.26) {
    const p = a.acts[i - 1]!;
    f = mixBeast(pose(i - 1, act.at - p.at + u, act.at - p.at), f, smooth(u / 0.26));
  }
  if (a.layer.voice?.length && (act.action === 'talk' || (a.layer.speaks && act.action !== 'sleep'))) {
    // A talking animal says the narrator's words.
    const v = a.layer.voice[clamp(Math.floor(t * 30), 0, a.layer.voice.length - 1)] ?? 0;
    f = { ...f, open: 0.08 + 0.8 * v, pitch: f.pitch - 8 * v };
  }
  let [x, y] = a.rides?.(t) ?? a.home;
  let flip = a.flip;
  let gone = 0;
  let up = 0;
  let by: number | undefined;
  for (const s of a.steps) {
    if (s.t > t + 1e-6) break;
    const q = clamp((t - s.t) / Math.max(0.01, s.dur), 0, 1);
    by = undefined;
    flip = s.flip;
    if (s.kind === 'held') {
      by = s.by;
      continue;
    }
    const e = s.kind === 'go' ? q : s.kind === 'fly' ? smooth(q) : q;
    x = lerp(s.from[0], s.to[0], e);
    y = lerp(s.from[1], s.to[1], e);
    if (s.kind === 'go') gone += Math.abs(x - s.from[0]) / a.k;
    if (s.kind === 'leap' && q < 1) {
      const high = s.high ?? Math.max(70, Math.max(0, s.from[1] - s.to[1]) * 0.35 + 60);
      y -= 4 * high * q * (1 - q);
      up = Math.max(0, Math.max(s.from[1], s.to[1]) - y);
      f = { ...f, air: 0, stride: 1.4, hz: 0, gallop: 1, lift: 0.4, squash: 0.06 * Math.sin(q * Math.PI), ears: 0.4, pitch: s.to[1] < s.from[1] - 40 ? -10 * (1 - q) : 6, sit: 0, lie: 0 };
    }
    if (s.kind === 'fly' && q < 1) {
      y -= Math.sin(q * Math.PI) * 60;
      f = { ...f, flap: 1, flapHz: 3.4, stride: 0, sit: 0, lie: 0 };
      up = 300;
    }
  }
  if (by !== undefined && arms) {
    const at = arms(by, t);
    flip = at.flip;
    x = at.p[0];
    y = at.p[1];
    f = { ...f, sit: Math.max(f.sit, 0.9), stride: 0, air: 0, lie: 0 };
  } else {
    const leg = a.c.family === 'four' ? a.c.leg * 1.25 + 40 : 70;
    up += f.air * leg * a.k;
    y -= f.air * leg * a.k;
    if ('floats' in a.c && a.c.floats) {
      y += 13 * Math.sin(t * 2.1 + a.index) * a.k;
      up = 1000;
    }
  }
  let hang = 0;
  if (a.layer.comes !== undefined) {
    const q = (t - a.layer.comes) / (spins(a) ? 1.1 : 0.55);
    // Lowered on a thread with a little spring in it, or dropped.
    hang = q < 0 ? 4000 : spins(a) ? 1300 * Math.exp(-4.5 * q) * Math.abs(Math.cos(3.2 * q)) : 1300 * Math.max(0, 1 - q * q) + (q > 1 && q < 1.6 ? 130 * 4 * ((q - 1) / 0.6) * (1 - (q - 1) / 0.6) : 0);
    y -= hang;
    if (hang > 4) up += hang;
  }
  // It looks where it is about to go, or at whatever it has been told to.
  return { x, y, flip, f, gone, up, by, act, u, hang };
}

/** Its head in the frame: middle and size. */
export function beastHead(a: Animal, t: number, seconds: number, arms?: Arms): { p: Pt; r: number } {
  const m = beastAt(a, t, seconds, arms);
  const h = headOf(a.c, m.f, t, m.gone, a.index);
  return { p: [m.x + h.at[0] * a.k * m.flip, m.y + h.at[1] * a.k], r: h.r * a.k };
}

export function beastBounds(a: Animal, t: number, seconds: number, arms?: Arms): [number, number, number, number] {
  const m = beastAt(a, t, seconds, arms);
  const e = extentOf(a.c);
  const h = beastHead(a, t, seconds, arms);
  const w = (e.w / 2) * a.k * (a.c.family === 'crab' ? 1.55 : m.f.sit > 0.5 || a.c.family === 'bird' ? 0.72 : 0.9);
  return [Math.min(m.x - w, h.p[0] - h.r), h.p[1] - h.r * 1.5, Math.max(m.x + w, h.p[0] + h.r), m.y];
}

// ---- playing the moves -------------------------------------------------------------------

interface Spot { x: number; top: number; foot: number; half: number; kind: 'thing' | 'person' | 'animal'; id: string; face?: Pt; /** The edge of something open on top. */ rim?: number; /** In somebody's hand, and where that is. */ held?: Pt }

/** What the rest of the stage can tell an animal, and what it can do to it. */
export interface World {
  seconds: number;
  feet: number;
  /** Somewhere to go: a thing (its top, its foot, half its width), a person, another animal. */
  spot(name: string | undefined, t: number, self: Animal): Spot | undefined;
  shove(id: string, t: number, way: number): void;
  /** Into its mouth, or its arms if it has any. */
  grab(id: string, t: number, by: Animal): void;
  /** Out of its mouth again: at somebody's feet, into their hands, onto a thing. */
  letGo(t: number, by: Animal, target: string | undefined): void;
}

const RESTS = new Set(['sit', 'sleep', 'lie', 'flop', 'idle', 'stare', 'look', 'lick', 'scratch', 'stand']);
const TOUCHES = new Set(['paw', 'push', 'knock', 'swipe', 'eat', 'drink', 'sniff', 'peck', 'scratch', 'lick', 'take']);

/** How deep an animal sits in a box: head and shoulders over the edge. */
const sunk = (a: Animal, box: Spot): number => (box.rim === undefined ? lerp(box.foot, box.top, 0.24) : Math.min(box.foot - 10, box.rim + extentOf(a.c).back * a.k * 0.5));

/** Where it is when the scene opens. */
export function settleIn(a: Animal, world: World): void {
  const said = word(a.layer.place);
  const within = /^(in|inside)-/.test(said);
  const name = said.replace(/^(on|in|inside|on-top-of|under|by|at|front-of)-(the-)?/, '');
  const first = a.acts[0]!;
  const on = name && !['floor', 'air', 'wall', 'ground', 'front'].includes(name) ? world.spot(name, 0, a) : first.target && RESTS.has(first.action) && first.action !== 'look' && first.action !== 'stare' ? world.spot(first.target, 0, a) : undefined;
  if (on && on.kind === 'thing') {
    // A mat is lain on, not stood up on like a step.
    a.home = [clamp(a.home[0], on.x - on.half * 0.5, on.x + on.half * 0.5), on.foot - on.top < 70 ? Math.max(on.top, on.foot - 14) : on.top];
    if (within || (first.action !== 'look' && ['box', 'basket', 'suitcase', 'bucket', 'bath', 'bin'].some((k) => on.id.includes(k)) && !/^on-/.test(said))) {
      a.inside = on.id;
      a.home = [on.x, sunk(a, on)];
    }
  }
  if (said === 'air') a.home[1] = world.feet - 620 * Math.min(1.1, a.k);
  if (TOUCHES.has(first.action) && first.target) {
    const at = world.spot(first.target, 0, a);
    if (at) {
      const side = Math.sign(at.x - a.home[0]) || a.flip;
      a.home = [at.x - side * standOff(a, first.action, at.half), at.kind === 'thing' && !at.held && at.foot < world.feet - 60 ? at.foot : a.home[1]];
      a.flip = side;
    }
  } else if (first.target) {
    const at = world.spot(first.target, 0, a);
    if (at && Math.abs(at.x - a.home[0]) > 20) a.flip = Math.sign(at.x - a.home[0]);
  }
  if (first.facing) a.flip = first.facing === 'left' ? -1 : 1;
}

/** How far from the middle of a thing it stands to do something to it. */
function standOff(a: Animal, action: string, half: number): number {
  const e = extentOf(a.c);
  const nose = (e.w * 0.5 + (a.c.family === 'four' ? a.c.leg * 0.2 : 0)) * a.k;
  return action === 'eat' || action === 'drink' || action === 'sniff' || action === 'peck' || action === 'take' ? nose * 0.86 : nose * 0.94 + Math.min(half, 60);
}

export function playBeast(a: Animal, i: number, world: World): void {
  const act = a.acts[i]!;
  const t = act.at;
  const next = a.acts[i + 1]?.at ?? world.seconds;
  const now = beastAt(a, t, world.seconds);
  const here: Pt = [now.x, now.y];
  const at = world.spot(act.target, t, a);
  const leg = a.c.family === 'four' ? a.c.leg : a.c.family === 'bird' ? a.c.leg + 14 : 60;
  const face = act.facing ? (act.facing === 'left' ? -1 : 1) : at && Math.abs(at.x - here[0]) > 24 ? Math.sign(at.x - here[0]) : now.flip;
  const turn = () => {
    if (face !== now.flip && now.by === undefined) a.steps.push({ t, dur: 0, kind: 'go', from: here, to: here, flip: face });
  };
  const floaty = 'floats' in a.c && !!a.c.floats;
  const pace = BEAST_PACE[act.action];
  const leapTo = (to: Pt, when: number): number => {
    const d = Math.hypot(to[0] - here[0], to[1] - here[1]);
    const dur = clamp(0.34 + d / 1900, 0.4, 0.75);
    a.steps.push({ t: when, dur, kind: a.c.family === 'bird' && !a.c.flightless ? 'fly' : 'leap', from: here, to, flip: Math.abs(to[0] - here[0]) > 10 ? Math.sign(to[0] - here[0]) : now.flip });
    return dur;
  };

  if (act.action === 'carry' && at?.kind === 'thing' && t < 0.06) {
    // It walks in with it.
    world.grab(at.id, -4, a);
    act.target = undefined;
    return playBeast(a, i, world);
  }
  if ((act.action === 'fetch' || act.action === 'carry') && at?.kind === 'thing') {
    // Out to it, into the mouth, and back to where it came from (or off with it).
    const speed = pace! * leg * a.k;
    const goal: Pt = [at.x - face * standOff(a, 'take', at.half), at.foot < world.feet - 60 ? at.foot : here[1]];
    const time = clamp(Math.abs(goal[0] - here[0]) / speed, 0.15, (next - t) * 0.42);
    const got = t + time + 0.27;
    a.steps.push({ t, dur: time, kind: 'go', from: here, to: goal, flip: face });
    a.acts.splice(i + 1, 0, { at: t + time, action: 'take', expression: act.expression });
    world.grab(at.id, got, a);
    if (next - got > 0.5) {
      const back = got + 0.2;
      const home: Pt = act.to !== undefined ? [act.to, world.feet + 10] : act.action === 'carry' ? [goal[0] + face * speed * Math.min(2, next - back), world.feet + 10] : [here[0], world.feet + 10];
      a.steps.push({ t: back, dur: clamp(Math.abs(goal[0] - home[0]) / speed, 0.2, next - back), kind: 'go', from: goal, to: home, flip: Math.sign(home[0] - goal[0]) || -face });
      a.acts.splice(i + 2, 0, { at: back, action: act.action === 'carry' ? 'walk' : 'run', expression: act.expression });
    }
    return;
  }
  if (act.action === 'drop') {
    world.letGo(t + 0.2, a, act.target);
    return turn();
  }
  if (pace !== undefined) {
    const speed = pace * leg * a.k * (floaty ? 2.4 : 1);
    const dur = Math.max(0.2, next - t);
    let x: number;
    let y = here[1];
    if (at) x = at.x - face * (at.kind === 'thing' ? standOff(a, 'sniff', at.half) : at.half + extentOf(a.c).w * 0.5 * a.k);
    else if (act.to !== undefined) x = act.to;
    else x = here[0] + face * speed * Math.min(dur, act.action === 'walk' ? 2.2 : 3);
    if (act.action === 'fly' && !floaty) {
      y = at && at.kind === 'thing' ? at.top : world.feet - 700 * Math.min(1.2, Math.max(0.7, a.k));
      if (at) x = at.x;
      else if (act.to === undefined) [x, y] = [here[0] + face * 1300, here[1] - 1000]; // gone
    } else if (act.action === 'fly' && at) y = at.face ? at.face[1] : at.top - 40;
    else if (!floaty && here[1] < world.feet - 60) y = world.feet + 10; // off the furniture first
    const way = Math.sign(x - here[0]) || face;
    const far = Math.abs(x - here[0]) + (act.action === 'fly' ? Math.abs(y - here[1]) : 0);
    const time = clamp(far / speed, 0.15, dur);
    const reach = Math.min(1, (speed * 1.9 * time) / Math.max(1, far));
    a.steps.push({ t, dur: time, kind: act.action === 'fly' && !floaty ? 'fly' : 'go', from: here, to: [lerp(here[0], x, reach), y], flip: way });
    return;
  }
  if ((act.action === 'jump' || act.action === 'pounce') && (at || act.to !== undefined)) {
    const to: Pt = at ? (at.kind === 'thing' ? [at.x, at.top] : [at.x - face * (at.half + 40 * a.k), world.feet + 10]) : [act.to!, world.feet + 10];
    leapTo(to, t + 0.14);
    if (at && ['box', 'basket'].some((k) => at.id.includes(k))) {
      a.inside = at.id;
      a.steps[a.steps.length - 1]!.to = [at.x, sunk(a, at)];
    }
    return;
  }
  if (RESTS.has(act.action) && !['look', 'stare', 'idle'].includes(act.action) && at?.kind === 'thing' && t > 0.05) {
    const up: Pt = [at.x, at.top];
    if (Math.hypot(up[0] - here[0], up[1] - here[1]) > 60) {
      const boxy = ['box', 'basket', 'suitcase'].some((k) => at.id.includes(k));
      if (boxy) a.inside = at.id;
      const took = leapTo(boxy ? [at.x, sunk(a, at)] : up, t);
      a.acts.splice(i, 0, { ...act, action: 'jump', target: undefined });
      a.acts[i + 1] = { ...act, at: Math.min(t + took, next - 0.05), target: undefined };
    }
    return;
  }
  if (act.action === 'take' && at?.held && !floaty) {
    // Out of somebody's hand: birds fly by for it, everything else jumps.
    const wings = a.c.family === 'bird' && !a.c.flightless;
    const mouth = beastHead(a, t, world.seconds);
    const nose = Math.abs(mouth.p[0] - here[0]) + mouth.r;
    const goal: Pt = [at.held[0] - face * nose, wings ? at.held[1] + (here[1] - mouth.p[1]) : world.feet + 10];
    const time = clamp(Math.abs(goal[0] - here[0]) / 1100 + 0.22, 0.3, Math.max(0.3, (next - t) * 0.6));
    a.steps.push({ t, dur: time, kind: wings ? 'fly' : 'leap', from: here, to: goal, flip: face, ...(wings ? {} : { high: Math.max(90, mouth.p[1] - at.held[1]) }) });
    const got = t + time * (wings ? 0.96 : 0.5);
    world.grab(at.id, got, a);
    if (wings && next - t - time > 0.12) {
      // Off with it, and a look at whoever it was.
      a.steps.push({ t: t + time, dur: next - t - time, kind: 'fly', from: goal, to: [goal[0] - face * 190, goal[1] - 130], flip: face });
    }
    return;
  }
  if (TOUCHES.has(act.action) && at) {
    const want = standOff(a, act.action, at.half);
    const high = at.kind === 'thing' && at.foot < world.feet - 60;
    const goal: Pt = [at.x - face * want, high ? at.foot : world.feet + 10];
    const far = Math.abs(goal[0] - here[0]);
    let start = t;
    if (high && Math.abs(here[1] - goal[1]) > 60) start += leapTo([goal[0], goal[1]], t);
    else if (far > 40 && t > 0.05) {
      const time = clamp(far / (leg * a.k * 4.4), 0.15, (next - t) * 0.5);
      a.steps.push({ t, dur: time, kind: 'go', from: here, to: goal, flip: Math.sign(goal[0] - here[0]) || face });
      a.steps.push({ t: t + time, dur: 0, kind: 'go', from: goal, to: goal, flip: face });
      start += time;
    } else turn();
    if (start > t) {
      a.acts.splice(i, 0, { at: t, action: 'walk', expression: act.expression });
      a.acts[i + 1] = { ...act, at: start };
    }
    if (act.action === 'take') world.grab(at.id, start + 0.27, a);
    if (['paw', 'push', 'knock', 'swipe'].includes(act.action) && at.kind === 'thing') world.shove(at.id, start + 0.24, face);
    return;
  }
  if (act.action !== 'roll') turn();
}

/** Picked up by somebody, or put down again. */
export function carry(a: Animal, t: number, by: number | undefined, to: Pt, flip: number): void {
  if (by !== undefined) a.steps.push({ t, dur: 0, kind: 'held', from: to, to, flip, by });
  else a.steps.push({ t, dur: 0.25, kind: 'leap', from: to, to, flip });
}
export const holdable = (a: Animal) => extentOf(a.c).w * a.k < 470 && extentOf(a.c).h * a.k < 520;
